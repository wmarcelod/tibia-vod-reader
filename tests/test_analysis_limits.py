"""Readings with errors, holes and rare events: places where a simple measure gives a wrong number, or a name would leak."""
import copy
import itertools
import json
import os
import re
import subprocess
import sys

import numpy as np
import pytest

from synthetic import BAR, D, K, Hunt, file, frame, monster, write
from tibia_vod_reader import analysis, cli
from tibia_vod_reader.analysis import data, fight, html, report, roles, stats
from tibia_vod_reader.analysis.texts import TEXT

codes = lambda q: [n['code'] for n in q['notes']]
measure = lambda p, *only, **k: analysis.measure(analysis.read(p, **k), list(only) or None)


def cast(t, who, spell, **k):
    return {'type': 'cast', 't': t, 'who': who, 'spell': spell, 'conf': .9, **k}


def chat(t, who, text):
    return {'type': 'chat', 't': t, 'time': '20:00', 'who': who, 'text': text, 'conf': .9}


def panel(t, name, **values):
    return {'type': 'panel', 't': t, 'panel': name, 'values': [{'label': k.replace('_', ' '), 'value': v, 'conf': .9} for k, v in values.items()]}


def player(name, x=1, y=0, hp=100, **k):
    return {'id': 900 + x, 'name': name, 'kind': 'player', 'x': x, 'y': y, 'hp': hp, 'conf': .9, **k}


# -- counters ---------------------------------------------------------------------------------------------------------------

def bursts(n=360, seed=1):
    """Loot grows a lot at a few moments, supplies a little at many."""
    rng = np.random.default_rng(seed)
    loot = 50_000 + np.cumsum(np.where(rng.random(n) < .1, rng.integers(5_000, 60_000, n), 0))
    supplies = 20_000 + np.cumsum(np.where(rng.random(n) < .6, rng.integers(300, 900, n), 0))
    return [5. * k for k in range(n)], [int(v) for v in loot], [int(v) for v in supplies]


def test_a_counter_that_grows_in_bursts(tmp_path):
    T, L, S = bursts()
    true = lambda V: (V[-1] - V[0]) * 3600 / (T[-1] - T[0])
    m = measure(file(tmp_path, *[frame(t / 2) for t in range(3600)],
                     *[panel(t, 'Hunt Analyser', Loot=a, Supplies=b, Balance=a - b) for t, a, b in zip(T, L, S)]),
                'supplies')['supplies']['panels']['Hunt Analyser']
    assert m['Loot']['per_hour'] == pytest.approx(true(L), rel=.05) and m['Supplies']['per_hour'] == pytest.approx(true(S), rel=.01)
    assert m['Balance']['per_hour'] == m['Loot']['per_hour'] - m['Supplies']['per_hour']


def test_wrong_numbers_do_not_change_the_growth():
    T, L, _ = bursts()
    true = (L[-1] - L[0]) * 3600 / (T[-1] - T[0])
    for i in (0, 1, -2, -1):                                         # the ends count most
        for f in (.1, .5, 3, 10):
            V = list(L)
            V[i] = int(V[i] * f)
            assert stats.growth(T, V)['per_hour'] == pytest.approx(true, rel=.04), (i, f)      # with a wrong last number the loot of the last 5 s is lost
    V = [v / 1000 if k % 2 else v for k, v in enumerate(L)]          # a comma that was read as a point
    assert stats.growth(T, V)['per_hour'] == pytest.approx(true, rel=.06) and stats.growth(T, [None] * len(T)) is None


def misread(V, rng, part=.09):
    """A digit less or more, or a wrong first digit, in 9 % of the numbers.  A number is read the same way as long as it does not change."""
    wrong = {v: int(v * rng.choice([.1, .5, 3, 10])) if rng.random() < part else v for v in dict.fromkeys(V)}
    return [wrong[v] for v in V]


@pytest.mark.parametrize('n, median, p90, lost', [(48, .01, .5, .1), (360, .01, .05, .05)])
def test_growth_against_the_truth(n, median, p90, lost):
    """Many hunts of 4 and 30 minutes with loot in bursts.  docs/ANALYSIS.md has the numbers of 400 of them."""
    E, none = [], 0
    for seed in range(60):
        T, L, _ = bursts(n, seed + 100)
        s = stats.growth(T, misread(L, np.random.default_rng(seed)))
        none += s is None
        if s:
            E.append(abs(s['per_hour'] * (T[-1] - T[0]) / 3600 / (L[-1] - L[0]) - 1))
    assert np.median(E) <= median and np.quantile(E, .9) <= p90 and none <= lost * 60


@pytest.mark.parametrize('run', [4, 5, 10])
@pytest.mark.parametrize('factor', [10, .1])
def test_a_number_that_is_read_wrong_for_a_while_is_no_new_start(run, factor):
    """While a number does not change, it is often misread in the same way each time."""
    T, V = [5. * k for k in range(48)], [100_000 + 2000 * k for k in range(48)]
    for at in (0, 20, 48 - run):
        W = [int(V[at] * factor) if at <= k < at + run else v for k, v in enumerate(V)]
        s = stats.growth(T, W)
        assert s is None or s['restarts'] == 0 and s['per_hour'] == pytest.approx(1_440_000, rel=.01), at
        assert s is not None or run >= 5 and at != 20                # many equal wrong numbers at an end: no answer is better than a wrong one


def test_a_large_loot_at_the_end_is_kept():
    V = [100_000 + 20_000 * (k // 3) for k in range(48)] + [500_000, 520_000]             # 5 times the usual step
    s = stats.growth([5. * k for k in range(50)], V)
    assert (s['last'], s['left_out']) == (520_000, 0)


def test_a_comma_that_was_read_as_a_point_with_zeros_behind_it():
    """15,193,000 was read as 15193.0: a whole number, but with a point in it.  At the start such numbers rise together with the others."""
    V = [15015., 15065., 15193., 15347., 15473000, 15602000, 15790000, 15905000, 16010000, 16122000, 16301000, 16390000]
    s = stats.growth([20. * k for k in range(12)], V)
    assert s['first'] == 15473000 and s['per_hour'] == round((16390000 - 15473000) * 3600 / 140)
    V[:4] = [15015, 15065, 15193, 15347]                             # the same without any point
    s = stats.growth([20. * k for k in range(12)], V)
    assert s is None or s['first'] == 15473000


def test_a_balance_needs_loot_and_supplies(tmp_path):
    """A balance goes up and down, so nobody can see that a number of it is wrong: only the two counters are used."""
    F = [frame(t / 2) for t in range(600)]
    wrong = [-2441508, 4, 4, 4, -2844303, 4, 4, 4]
    m = measure(file(tmp_path, *F, *[panel(5. * k, 'Party Hunt', Balance=v, Supplies=1000 * k) for k, v in enumerate(wrong)]), 'supplies')['supplies']
    assert list(m['panels']['Party Hunt']) == ['Supplies']
    m = measure(file(tmp_path, *F, *[panel(5. * k, 'Party Hunt', Loot=3000 * k, Balance=v, Supplies=1000 * k) for k, v in enumerate(wrong)]), 'supplies')
    assert m['supplies']['panels']['Party Hunt']['Balance'] == {'n': 8, 'per_hour': 1_440_000, 'grown': 14_000, 'seconds': 35.}


def test_nothing_grows_across_a_cut(tmp_path):
    """The video jumps at 100 s: an hour is missing there, so the time between the two readings is not known."""
    P = [panel(5. * k, 'Hunt Analyser', Loot=1000 * k + (10_000_000 if k >= 20 else 0)) for k in range(40)]
    F = [frame(t / 2) for t in range(400)]
    cut = {'type': 'cut', 't': 100., 'conf': .9, 'why': ['clock']}
    m = measure(file(tmp_path, *F, cut, *P))
    s = m['supplies']['panels']['Hunt Analyser']['Loot']
    assert (s['per_hour'], s['grown'], s['seconds'], s['restarts']) == (720_000, 38_000, 190., 0) and m['coverage']['holes']['n'] == 1


# -- intervals --------------------------------------------------------------------------------------------------------------

def test_a_rare_own_heal_has_a_long_interval(tmp_path):
    """Two at once now and then, and 30 s between them: the few short times are not the usual ones."""
    T = [t for k in range(10) for t in ((40. * k, 40. * k + 1.5) if k < 3 else (40. * k,))]
    h = measure(file(tmp_path, *[frame(t / 2) for t in range(800)], *[cast(t, D, 'exura vita') for t in T]), 'heals')['heals']['list'][0]
    assert h['interval']['median'] == pytest.approx(40, abs=1) and h['interval']['n'] == h['interval']['of'] == 12


def test_a_heal_that_was_not_heard_makes_no_long_interval(tmp_path):
    """The knight attacks every 2 s and heals every 4 s.  He is silent from 40 to 60 s."""
    C = [cast(float(t), K, 'exori' if t % 4 else 'exura ico') for t in range(0, 100, 2) if not 40 < t < 60]
    m = measure(file(tmp_path, *[frame(t / 2) for t in range(200)], *C), 'heals', 'casts')
    h, a = m['heals']['list'][0]['interval'], m['casts']['players'][K]['attack_interval']
    assert (h['median'], h['n'], h['of']) == (4., h['of'] - 1, h['of']) and h['p90'] <= 4.5 and a['of'] == a['n'] + 1
    text = report.text(m)
    assert f"n = {h['n']} of {h['of']}" in text
    s = fight.interval(analysis.read(str(tmp_path / 'x.jsonl')), [2., None, None], ['exori'])
    assert (s['n'], s['of'], s['median'], s['p90']) == (1, 3, None, None)          # most of them are lost: no median from the rest
    assert report.Words('en').spread(s) == 'not measured (n = 1 of 3)' and report.Words('en').short(s) == 'not measured'


def test_no_attack_is_faster_than_the_game_allows():
    s = stats.spread([1.5] * 5 + [2.] * 30 + [2.5] * 20, .5, wide=True, least=2.)
    assert s['p10'] == 2. and 2 <= s['median'] < 2.2
    assert stats.spread([.5] * 9, .5, wide=True, least=2.)['median'] < 1          # that is a wrong reading, and it can be seen


def test_a_count_is_a_whole_number():
    assert stats.spread([3, 4, 4, 5, 9, 10], whole=True) == {'n': 6, 'median': 4, 'q1': 4, 'q3': 9}


def test_two_estimates_are_in_order(tmp_path):
    """exori amp kor has 18 s in the table.  This knight casts it more often, and only while he is heard well."""
    C = [cast(t, K, 'exori amp kor') for t in (0., 10., 20., 30., 40., 50.)] + [cast(t * 2 + 1., K, 'exori') for t in range(26)]
    C += [cast(60. + 7 * k, K, 'exori') for k in range(8)]
    r = analysis.read(file(tmp_path, *[frame(t / 2) for t in range(240)], *C))
    m = analysis.measure(r, ['casts'])
    S = m['casts']['players'][K]['spells']
    assert all(v['low'] <= v['high'] for v in S.values()) and S['exori amp kor']['high'] > 200
    p = fight.pace(r, K)
    assert p.possible('exori amp kor', 18.) is None and p.possible('exori amp kor', 5.) == 720.


# -- which spell when -------------------------------------------------------------------------------------------------------

def fights(seed: int, n: int = 160):
    """Casts of a druid who follows a list of priorities in most cases -> [(t, spell)]."""
    rng = np.random.default_rng(seed)
    cool, ready, out = dict(BAR), {}, []
    for k in range(n):
        t = 2.5 * k
        free = [w for w in cool if ready.get(w, 0) <= t]
        w = free[0] if rng.random() < .7 else free[rng.integers(len(free))]
        ready[w] = t + cool[w]
        out.append((t, w))
    return out


def test_the_priority_list_explains_as_many_casts_as_any_other(tmp_path):
    cool = dict(BAR)
    for seed in range(12):
        C = fights(seed)
        r = analysis.read(file(tmp_path, *[frame(t / 2) for t in range(820)], *[cast(t, D, w) for t, w in C]))
        p = analysis.measure(r, ['choice'])['choice']['players'][D]['priority']

        def explained(order):
            last, n = {}, 0
            for t, w in C:
                n += next((k for k in order if t - last.get(k, -1e9) >= cool[k] - .3), order[-1]) == w
                last[w] = t
            return n
        assert set(p['order']) == set(cool) and explained(p['order']) == max(explained(o) for o in itertools.permutations(cool)), seed


def test_an_order_that_is_not_clear_is_marked(tmp_path):
    """Two spells without a cooldown that matters, each used in half of the cases."""
    rng = np.random.default_rng(5)
    W = [str(w) for w in rng.choice(['exori frigo', 'exori tera'], 100)]
    m = measure(file(tmp_path, *[frame(t / 2) for t in range(600)], *[cast(3. * k, D, w) for k, w in enumerate(W)]), 'choice')
    p = m['choice']['players'][D]['priority']
    assert p['unclear'] == [p['order']] and ' = ' in report.text(m)
    m = measure(write(tmp_path / 'h.jsonl', Hunt().rows()), 'choice')      # after the first cast, the first two spells are never ready together
    assert m['choice']['players'][D]['priority']['unclear'] == [['exevo ulus tera', 'exevo fur tera']]
    assert 'exevo ulus tera = exevo fur tera > exevo tera hur > exori frigo' in report.text(m)


# -- own health -------------------------------------------------------------------------------------------------------------

def self_(points, full=7000, conf=.9, **k):
    return {'hp': points, 'hp_max': full, 'hp_pct': None if points is None else round(100 * points / full, 1), 'mana_pct': 90., 'conf': conf, **k}


def test_almost_dead_for_one_picture(tmp_path):
    F = [frame(t / 2, self=self_(1 if t == 30 else 7000)) for t in range(200)]
    m = measure(file(tmp_path, *F), 'life')
    h = m['life']['health']
    assert (h['min_points'], h['full_points'], h['min_t'], m['life']['largest_loss']['1']['t']) == (1, 7000, 15., 15.) and 0 < h['min'] < .02
    s = report.text(m)
    assert '1 of 7,000 points (0.01 %), at 0:15' in s and ' 100 %, at' not in s and 'Time below 70 / 50 / 30 % health  0.5 % / 0.5 % / 0.5 %' in s
    r = analysis.read(str(tmp_path / 'x.jsonl'))
    assert '0.01 % to 100 %' in html.page([r], [analysis.measure(r)]) and '0 % to' not in html.page([r], [analysis.measure(r)])


def test_a_bar_that_is_low_for_one_picture_was_read_wrong(tmp_path):
    bar = lambda v: self_(None) | {'hp_pct': v}
    L = {30: 5., 60: 40., 61: 40., 90: 70.}                          # wrong; two pictures; a hit that is not large
    F = [frame(t / 2, self=bar(L.get(t, 100.))) for t in range(200)]
    r = analysis.read(file(tmp_path, *F))
    assert [f.hp for f in r.frames if f.hp != 100.] == [None, 40., 40., 70.]
    m = analysis.measure(r)
    assert m['coverage']['health_unsure'] == .005 and 'in 0.5 % more it was not sure enough' in report.text(m)
    F = [frame(t / 2, self=bar(5. if t == 30 else 100.) | {'hp_max': None}) for t in range(200)]
    F[0]['self'] = self_(7000)
    r = analysis.read(file(tmp_path, *F, panel(15.2, 'Skills', Hit_Points=350)))
    assert r.frames[30].hp == 5.                                     # the skills window shows the same


def test_a_number_that_lost_its_digits_is_not_the_lowest_health(tmp_path):
    """2 of 7146 without the 7146.  The bar beside it is full, and the next picture is not sure, so the test for single pictures can not find it."""
    F = [frame(t / 2, self=self_(7146, 7146)) for t in range(200)]
    F[60]['self'] = self_(2, conf=.74) | {'hp_max': None, 'hp_pct': 99.8}
    F[61]['self'] = self_(7146, 7146, .26)
    r = analysis.read(file(tmp_path, *F))
    m = analysis.measure(r, ['life'])['life']
    assert (r.frames[60].hp, r.frames[60].points) == (99.8, None) and m['health']['min'] == 99.8 and m['largest_loss']['1']['loss'] == pytest.approx(.2)
    F[60]['self'] = self_(3573) | {'hp_max': None, 'hp_pct': 47.}              # the bar says about the same: the number is better
    r = analysis.read(file(tmp_path, *F))
    assert (r.frames[60].hp, r.frames[60].points) == (50., 3573)


def test_health_and_mana_have_their_own_confidence(tmp_path):
    good = self_(3500, conf=.2, hp_conf=.9, mana_conf=.2)            # only the mana is not sure
    old = self_(3500, conf=.2)                                       # an older reader: nobody knows which one
    r = analysis.read(file(tmp_path, frame(0., self=good), frame(.5, self=old), frame(1., self=self_(7000))))
    assert [(f.hp, f.mana) for f in r.frames] == [(50., None), (None, None), (100., 90.)] and r.unsure == 1
    assert analysis.measure(r)['coverage']['health_unsure'] == .333


def test_damage_of_the_input_analyser(tmp_path):
    P = [panel(5. * k, 'Input Analyser', Total=100_000 + 3500 * k) for k in range(20)]
    m = measure(file(tmp_path, *[frame(t / 2, self=self_(7000)) for t in range(200)], *P), 'life')
    assert m['life']['damage'] == {'n': 20, 'seconds': 95., 'points_per_second': 700., 'per_second': 10.} and m['life']['loss']['per_second'] == 0.
    assert '700 points, 10 % of the full health' in report.text(m)
    assert measure(write(tmp_path / 'h.jsonl', Hunt(minutes=1.).rows()), 'life')['life']['damage'] is None


def test_nothing_is_said_about_a_loss_that_can_not_be_seen(tmp_path):
    m = measure(file(tmp_path, *[frame(t * 10.) for t in range(20)]), 'life')
    assert m['life']['largest_loss'] == {'1': None, '2': None, '5': None} and m['life']['loss']['per_second'] is None
    assert re.search(r'Health lost per second +not measured\n', report.text(m)) and re.search(r'Largest loss within 5 s +not measured\n', report.text(m))


def test_health_before_a_heal_is_from_the_newest_picture(tmp_path):
    """The party list is read once per second.  The bar over him in the picture after it is newer, so it counts; in the same picture the list counts."""
    lists = lambda t, hp: {'party_list': [{'name': K, 'hp': hp, 'conf': .9}]} if t % 2 == 0 else {}
    F = [frame(t / 2, [player(K, hp=70)], **lists(t, 95.)) for t in range(60)]
    first = lambda *C: measure(file(tmp_path, *F, *C), 'heals')['heals']['list'][0]
    assert first(*(cast(t + 1., D, f'exura sio "{K}"') for t in range(0, 28, 2)))['hp']['median'] == 70.         # the picture half a second before
    assert first(*(cast(t + 1.5, D, f'exura sio "{K}"') for t in range(0, 28, 2)))['hp']['median'] == 95.       # list and bar half a second before


# -- a leader who is not there, and readings that can not be compared -------------------------------------------------------

def without(rows, name):
    rows = copy.deepcopy(rows)
    for r in rows:
        if r['type'] == 'frame':
            r['creatures'] = [c for c in r['creatures'] if c['name'] != name]
    return rows


def test_stops_of_a_leader_who_is_never_seen_are_not_zero(tmp_path):
    p = write(tmp_path / 'a.jsonl', without(Hunt(minutes=3., chat=True).rows(), K))
    r = analysis.read(p, leader=K)
    m = analysis.measure(r)
    assert not m['boxes']['measured'] and codes(m['boxes']) == ['leader_hidden'] and 'per_hour' not in m['boxes']
    other = measure(write(tmp_path / 'b.jsonl', Hunt(minutes=3.).rows()))
    assert dict(report.compare([m, other])[1])['Stops of the leader per hour *'] == ['not measured', '240 (n = 12)']
    assert re.search(r'Stops of the leader \(experimental\)\n=+\n  not measured', report.text(m)) and html.page([r], [m])


def test_numbers_that_depend_on_the_camera_are_marked(tmp_path):
    a, b = (measure(write(tmp_path / n, Hunt(minutes=5., hidden=h).rows())) for n, h in (('a.jsonl', ()), ('b.jsonl', tuple(range(0, 20, 2)))))
    small = copy.deepcopy(a)
    small['camera']['small_video'] = True
    for M in ([a, b], [a, small]):
        names = [k for k, _ in report.compare(M)[1]]
        assert {'Stops of the leader per hour *', 'Kills seen per hour *', 'Length of a stop *', 'Most monsters in a stop *'} <= set(names)
        assert 'Tiles per minute' in names and 'The numbers with * depend on' in report.comparison(M)
    assert not any('*' in k for k, _ in report.compare([a, a])[1]) and 'The numbers with *' not in report.comparison([a, a])
    only = [measure(str(tmp_path / n), 'boxes', 'kills') for n in ('a.jsonl', 'b.jsonl')]          # also without the section coverage
    assert 'Kills seen per hour *' in dict(report.compare(only)[1]) and 'The numbers with * depend on' in report.comparison(only)
    other = {**a, 'vocations': {**a['vocations'], a['me']: 'knight'}}
    assert 'different vocations' in report.comparison([a, other]) and 'different vocations' not in report.comparison([a, a])
    R = [analysis.read(str(tmp_path / n)) for n in ('a.jsonl', 'b.jsonl')]
    s = html.page(R, [a, b])
    assert '<h4>Stops of the leader per hour *</h4>' in s and '<h4>Tiles per minute</h4>' in s and 'The numbers with * depend on' in s
    assert a['movement']['laps']['n'] < 3 and 'Lap' not in dict(report.compare([a, b])[1]) and '<h4>Lap</h4>' not in s          # two laps say nothing


# -- names ------------------------------------------------------------------------------------------------------------------

STRANGER = 'Lonely Stranger'


def anonymous(tmp_path, rows) -> tuple[str, dict]:
    r = analysis.read(write(tmp_path / 'hunt.jsonl', rows), anonymous=True, number=1)
    m = analysis.measure(r)
    return json.dumps(m) + ''.join(report.text(m, l) + report.comparison([m, m], l) + html.page([r], [m], l) for l in TEXT), m


def test_anonymous_when_the_reader_took_a_player_for_a_monster(tmp_path):
    base = Hunt(minutes=3.).rows()
    known = copy.deepcopy(base)                                      # a stranger in the list of monsters, who casts in the chat
    known[1]['monsters'].append(STRANGER)
    s, m = anonymous(tmp_path, known + [chat(10. + 2 * k, STRANGER, 'exori gran') for k in range(8)])
    assert STRANGER not in s and 'knight 2' in m['casts']['players'] and m['kills']['monsters'] == {'Cave Rat': 24, 'Stone Golem': 24}
    gone = copy.deepcopy(base)                                       # one that is seen as a monster and leaves with 30 % health
    for r in gone:
        if r['type'] == 'frame' and 30 <= r['t'] < 33:
            r['creatures'].append({**monster(777, 1, 1, 30), 'name': STRANGER})
    s, m = anonymous(tmp_path, gone)
    assert STRANGER not in s and m['kills']['monsters']['other'] == 1 and 'other 1' in s and 'outro 1' in s
    friend = copy.deepcopy(base)                                     # a member of the party, without a party list
    friend[1].update(players=[D], monsters=['Stone Golem', 'Cave Rat', K])
    for r in friend:
        r.pop('party_list', None)
        for c in r.get('creatures') or ():
            if c['name'] == K:
                c['kind'] = 'monster'
    s, m = anonymous(tmp_path, friend + [chat(10. + 2 * k, K, 'exori gran') for k in range(8)])
    assert K not in s and 'knight' in m['casts']['players'] and 'knight' not in m['kills']['monsters']


def test_a_spell_that_was_given_to_a_monster_removes_no_kills(tmp_path):
    rows = Hunt(minutes=3.).rows() + [cast(180., 'Cave Rat', 'exori')]
    assert measure(write(tmp_path / 'a.jsonl', rows), 'kills')['kills']['monsters'] == {'Cave Rat': 24, 'Stone Golem': 24}
    s, m = anonymous(tmp_path, rows)                                 # it could be a name: then it is not written, but it counts
    assert m['kills']['monsters'] == {'Stone Golem': 24, 'other': 24} and 'Cave Rat' not in s
    boss = copy.deepcopy(rows)                                       # only one of this name, and one spell
    for r in boss:
        if r['type'] == 'frame' and 30 <= r['t'] < 33:
            r['creatures'].append({**monster(777, 1, 1, 30), 'name': 'Old Boss'})
    assert measure(write(tmp_path / 'b.jsonl', boss + [cast(180., 'Old Boss', 'exori')]), 'kills')['kills']['monsters']['Old Boss'] == 1
    assert 'Old Boss' not in measure(write(tmp_path / 'c.jsonl', boss + [cast(170. + k, 'Old Boss', 'exori') for k in range(0, 9, 3)]), 'kills')['kills']['monsters']


def test_roles_are_counted_in_the_order_of_the_table(tmp_path):
    F = [frame(t / 2, [player('Aa', 1)] * (t % 3 == 0) + [player('Bb', 2)] + [player('Cc', 3)] * (t % 2)) for t in range(40)]
    r = analysis.read(file(tmp_path, *F), leader='Aa', anonymous=True)
    m = analysis.measure(r)
    assert list(m['coverage']['players']) == ['player 1', 'leader', 'player 2', 'player 3', 'player 4']
    assert m['coverage']['players']['player 2']['on_screen'] == 1.
    s, pt = report.text(m), report.text(m, 'pt')
    assert 'leader (vocation not read)' in s and 'player 2 (vocation not read)' in s and 'líder (vocação não lida)' in pt
    assert 'can be another person in the next reading' in ' '.join(report.comparison([m, m]).split()) and 'another person' not in s


def test_a_name_in_a_panel_is_no_experience(tmp_path):
    P = [{'type': 'panel', 't': 5. * k, 'panel': 'Party Hunt', 'values': [{'label': n, 'value': 1000 * k, 'conf': .9} for n in ('Maxpower Hero', 'Xp Hero')]}
         for k in range(20)]
    assert measure(file(tmp_path, *[frame(t / 2) for t in range(200)], *P), 'xp')['xp']['gain'] == {}


# -- files and the program --------------------------------------------------------------------------------------------------

def test_an_output_never_destroys_a_reading_or_an_old_report(tmp_path, capsys, monkeypatch):
    a = write(tmp_path / 'a.jsonl', Hunt(minutes=1.).rows())
    before = (tmp_path / 'a.jsonl').read_bytes()
    same = os.path.join(str(tmp_path), '.', 'a.jsonl')
    for args in ([a, '--json', a], [a, '--html', same], [a, '--html', str(tmp_path / 'o'), '--json', str(tmp_path / 'o')]):
        assert cli.main(['analyse', *args]) == 1 and capsys.readouterr().err.startswith('tibia-vod: ')
    if os.path.normcase('A') == 'a':                                 # Windows: the same file
        assert cli.main(['analyse', a, '--html', str(tmp_path / 'OUT.X'), '--json', str(tmp_path / 'out.x')]) == 1
        assert 'for two outputs' in capsys.readouterr().err
    os.link(a, tmp_path / 'link.jsonl')
    assert cli.main(['analyse', a, '--json', str(tmp_path / 'link.jsonl')]) == 1
    assert (tmp_path / 'a.jsonl').read_bytes() == before and not (tmp_path / 'o').exists()
    old = tmp_path / 'old.html'
    old.write_text('old')
    monkeypatch.setattr(html, 'page', lambda *_: '\ud800')           # can not be written as UTF-8
    assert cli.main(['analyse', a, '--html', str(old)]) == 1 and old.read_text() == 'old'
    assert sorted(p.name for p in tmp_path.iterdir()) == ['a.jsonl', 'link.jsonl', 'old.html']


def test_a_console_that_can_not_show_the_file_name(tmp_path):
    a, out = write(tmp_path / 'a.jsonl', Hunt(minutes=1.).rows()), tmp_path / 'охота.html'
    env = {**os.environ, 'PYTHONUTF8': '0', 'PYTHONIOENCODING': 'cp1252'}
    q = subprocess.run([sys.executable, '-m', 'tibia_vod_reader', 'analyse', a, '--html', str(out)], capture_output=True, env=env)
    assert q.returncode == 0 and out.stat().st_size > 1000, q.stderr


def test_a_file_that_was_cut(tmp_path):
    rows = Hunt(minutes=2.).rows()
    p = tmp_path / 'a.jsonl'
    write(p, rows)
    whole = p.read_bytes()
    assert 'incomplete' not in codes(measure(str(p))['coverage'])
    p.write_bytes(b'\xef\xbb\xbf' + whole)                           # an editor put a mark at the start
    assert measure(str(p))['coverage']['minutes'] == 2.
    L = whole.splitlines(keepends=True)
    for part in (b''.join(L[:len(L) // 2]), b''.join(L[:len(L) // 2]) + L[len(L) // 2][:20]):
        p.write_bytes(part)
        m = measure(str(p))['coverage']
        assert not m['complete'] and 'incomplete' in codes(m) and m['holes'] == {'n': 0, 'minutes': 0.} and .8 < m['minutes'] < 1.2
        assert 'incomplete' not in codes(measure(str(p), end=30.)['coverage'])          # the asked time is whole
    p.write_bytes(L[0] + L[1] + b'{"type": \n' + L[2])
    with pytest.raises(ValueError, match='line 3 is not a record'):
        analysis.read(str(p))


def test_a_time_range_without_pictures(tmp_path):
    p = write(tmp_path / 'a.jsonl', Hunt(minutes=2.).rows())
    for a, b, text in ((90., 60., r'end of the time range \(1:00\) is not after its start \(1:30\)'),
                       (3600., None, 'no pictures from 1:00:00 on; .* from 0:00 to 2:00'),
                       (60.1, 60.2, 'no pictures from 1:00 to 1:00')):
        with pytest.raises(ValueError, match=text):
            analysis.read(p, start=a, end=b)
    assert measure(p, start=60.)['seconds'] == 60.


@pytest.mark.parametrize('kind, field', [('frame', 'creatures'), ('cast', 'who'), ('panel', 'panel'), ('use', 'item'), ('layout', 'players')])
def test_a_record_with_a_wrong_field(tmp_path, kind, field):
    rows = Hunt(minutes=1.).rows()
    for r in rows:
        if r['type'] == kind:
            r[field] = [None]
            if field in ('panel', 'who', 'item'):
                del r[field]
    with pytest.raises(ValueError, match='a.jsonl: a record has a missing or a wrong field'):
        analysis.read(write(tmp_path / 'a.jsonl', rows))


def test_a_file_without_its_times(tmp_path):
    rows = Hunt(minutes=1.).rows()
    rows[0].update(start=None, end=None)
    assert measure(write(tmp_path / 'a.jsonl', rows))['seconds'] == 60.


def test_a_small_share_is_not_zero():
    w = report.Words('en')
    assert stats.share(1, 9000) == .0001 and stats.share(8999, 9000) == .9999 and stats.share(0, 9) == 0 and stats.share(9, 9) == 1
    assert w.pct(.0001) == '0.01 %' and w.pct(.9999) == '99.99 %' and w.pct(1.) == '100 %' and w.percent(.014) == '0.01 %'
