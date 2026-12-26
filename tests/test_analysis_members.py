"""The sections about each member of the party: panel totals, health, places and monsters beside, with small invented files."""
import json

import pytest

from synthetic import D, K, POINTS, Hunt, file, frame, monster, write
from tibia_vod_reader import analysis
from tibia_vod_reader.analysis import html, report
from tibia_vod_reader.analysis.texts import TEXT

codes = lambda q: [n['code'] for n in q['notes']]
measure = lambda p, *only, **k: analysis.measure(analysis.read(p, **k), list(only) or None)
player = lambda name, x=1, y=0, hp=100, **k: {'id': 900 + x, 'name': name, 'kind': 'player', 'x': x, 'y': y, 'hp': hp, 'conf': .9, **k}
member = lambda t, name, healing, damage=None, **k: {'type': 'member', 't': t, 'name': name, 'healing': healing, 'damage': damage, 'balance': None, 'conf': .9, **k}
cast = lambda t, who, spell, **k: {'type': 'cast', 't': t, 'who': who, 'spell': spell, 'conf': .9, **k}
NEW = 'members', 'party_health', 'places', 'beside'


# -- healing and damage -----------------------------------------------------------------------------------------------------

def test_points_of_the_members_against_the_truth(tmp_path):
    """The panel is reset after 5 of 10 minutes."""
    m = measure(write(tmp_path / 'h.jsonl', Hunt(panel=True).rows()), 'members')['members']
    for name, (heal, damage) in POINTS.items():
        for kind, v, all_ in (('healing', heal, 2500), ('damage', damage, 3900)):
            s = m['players'][{'druid': D, 'knight': K}[name]][kind]
            assert (s['per_second'], s['per_hour'], s['restarts'], s['left_out']) == (v, v * 3600, 1, 0) and s['share'] == pytest.approx(v / all_, abs=.001)
            assert s['seconds'] == 596. and s['grown'] == v * 596    # 2 s around the reset are not known
            assert s['minutes'] == {'n': 8, 'median': v, 'p10': v, 'p90': v}
    assert m['together']['healing'] == {'members': 2, 'seconds': 596.} and codes(m) == ['members_what']


def test_a_minute_can_be_far_from_the_mean(tmp_path):
    rows = [member(2. * k, D, 100 * min(k, 150)) for k in range(301)]         # he heals for 5 minutes and then no more
    s = measure(file(tmp_path, *[frame(t / 2) for t in range(1202)], *rows), 'members')['members']['players'][D]
    assert s['healing']['per_second'] == 25. and (s['healing']['minutes']['p10'], s['healing']['minutes']['p90'], s['healing']['minutes']['n']) == (0., 50., 10)
    assert s['damage'] is None and s['healing']['share'] is None     # he is the only one: there is no party to compare


def test_a_total_that_was_not_read(tmp_path):
    t = report.text(measure(file(tmp_path, *[frame(t / 2) for t in range(400)], *[member(2. * k, D, 100 * k) for k in range(90)]), 'members'))
    assert 'Points of damage  not measured' in t and 'Points healed\n' in t


def test_a_share_is_from_the_time_in_which_all_lines_were_read(tmp_path):
    rows = [member(2. * k, D, 1000 * k) for k in range(301)] + [member(2. * k, K, 1000 * (k - 200)) for k in range(200, 301)]
    m = measure(file(tmp_path, *[frame(t / 2) for t in range(1202)], *rows), 'members')['members']
    assert {k: v['healing']['share'] for k, v in m['players'].items()} == {D: .5, K: .5} and m['together']['healing']['seconds'] == 200.
    assert codes(m) == ['members_what', 'members_apart']
    m = measure(file(tmp_path, *[frame(t / 2) for t in range(1202)], *rows[:-80]), 'members')['members']
    assert m['players'][D]['healing']['share'] is None               # less than a minute together


def test_wrong_and_missing_values_of_a_line(tmp_path):
    rows = [member(50., 'Sorne Druid', 7), member(52., 'Xx', 9), member(54., D, 1, conf=.2)]          # a letter, another name, not sure
    rows += [member(2. * k, D, None if k % 7 == 3 else 100_000 * k // (10 if k % 9 == 5 else 1)) for k in range(100)]
    rows.sort(key=lambda r: r['t'])
    m = measure(file(tmp_path, *[frame(t / 2) for t in range(400)], *rows), 'members')['members']
    assert list(m['players']) == [D] and m['players'][D]['healing']['per_second'] == 50_000. and m['players'][D]['healing']['left_out'] == 11


# -- heals ------------------------------------------------------------------------------------------------------------------

def test_health_before_a_heal_is_from_before_the_words(tmp_path):
    """The words were hidden for one picture: the picture before the words were read already shows the healed bar."""
    F = [frame(t / 2, hp=40. if t % 8 in (4, 5) else 100.) for t in range(88)]
    late = [cast(4. * k + 3.5, D, 'exura vita', t_before=4. * k + 2.5) for k in range(10)]
    h = measure(file(tmp_path, *F, *late), 'heals')['heals']['list'][0]
    assert (h['hp']['n'], h['hp']['median'], h['below']) == (10, 40., {'95': 1., '80': 1., '60': 1.}) and h['full_share'] == 0.
    old = [{k: v for k, v in c.items() if k != 't_before'} for c in late]             # an older file does not say it
    assert measure(file(tmp_path, *F, *old), 'heals')['heals']['list'][0]['hp']['median'] == 100.
    for before in (None, 1.):                                        # not known, or too old
        h = measure(file(tmp_path, *F, *[{**c, 't_before': before and c['t'] - 2.5} for c in late]), 'heals')
        assert h['heals']['list'][0]['hp']['n'] == 0 and h['heals']['list'][0]['below'] == {'95': None, '80': None, '60': None}
        assert 'not measured' in report.text(h) and h['heals']['list'][0]['n'] == 10


def test_a_heal_from_the_chat_has_no_health_before(tmp_path):
    C = [{'type': 'chat', 't': 2. * k, 'time': '20:00', 'who': D, 'text': f'exura sio "{K}"', 'conf': .9} for k in range(10)]
    F = [frame(t / 2, party_list=[{'name': K, 'hp': 50., 'conf': .9}]) for t in range(60)]
    h = measure(file(tmp_path, *F, *C), 'heals')['heals']['list'][0]
    assert (h['target'], h['n'], h['hp']['n']) == (K, 10, 0)


# -- health of the party ----------------------------------------------------------------------------------------------------

def test_health_of_every_member(tmp_path):
    P = lambda t: {'party_list': [{'name': K, 'hp': 10. if 20 <= t < 23 or t == 50 else 90., 'conf': .9}]} if t % 1 == 0 else {}
    F = [frame(t / 2, [player(K, hp=5), player('Some Monk', 3, hp=40 if t % 4 else 60)], hp=15. if t in (7, 8) else 100., **P(t / 2)) for t in range(200)]
    m = measure(file(tmp_path, *F), 'party_health')['party_health']['players']
    assert [(k, v['source'], v['n']) for k, v in m.items()] == [(D, 'own', 200), (K, 'party_list', 100), ('Some Monk', 'bar', 200)]
    assert m[K]['low']['list'] == [{'t': 20., 'end': 22., 'seconds': 2., 'lowest': 10., 'pictures': 3}, {'t': 50., 'end': 50., 'seconds': 0., 'lowest': 10., 'pictures': 1}]
    assert (m[K]['low']['n'], m[K]['low']['one_picture'], m[K]['below']) == (2, 1, {'50': .04, '30': .04, '20': .04})
    assert m['Some Monk']['below'] == {'50': .75, '30': 0., '20': 0.} and m[D]['low']['n'] == 1 and m[D]['median'] == 100.
    s = report.text(measure(file(tmp_path, *F), 'party_health'))
    assert '0:20 (10 %, 2.0 s), 0:50 (10 %, 0.0 s)' in s and '2 (1 in one picture only)' in s


def test_a_name_that_stands_twice_in_the_list(tmp_path):
    """One of the two lines was read wrong.  Nobody was near death."""
    twice = [{'name': K, 'hp': 3.1, 'conf': .9}, {'name': K, 'hp': 66., 'conf': .9}]
    r = analysis.read(file(tmp_path, *[frame(float(t), party_list=twice if t == 5 else twice[1:]) for t in range(20)]))
    assert r.frames[5].party == {} and r.frames[6].party == {K: 66.}
    assert analysis.measure(r)['party_health']['players'][K]['low']['n'] == 0


def test_a_low_line_of_the_list_that_the_bar_over_him_denies(tmp_path):
    F = [frame(float(t), [player(K, hp=83)] * (t % 2), party_list=[{'name': K, 'hp': 6. if 5 <= t < 9 or t == 20 else 90., 'conf': .9}]) for t in range(40)]
    p = measure(file(tmp_path, *F), 'party_health')['party_health']['players'][K]
    assert (p['low']['n'], p['low']['one_picture'], p['low']['left_out'], p['n']) == (1, 1, 1, 36) and p['low']['list'][0]['t'] == 20.


# -- places -----------------------------------------------------------------------------------------------------------------

def test_time_on_the_screen_and_distances(tmp_path):
    F = [frame(t / 2, [player(K, 3 if t < 60 else 5)] * (t < 80) + [player('Some Monk', -1)] * (t % 2)) for t in range(100)]
    m = measure(file(tmp_path, *F), 'places', leader=K)['places']['players']
    assert (m[K]['seen'], m[K]['seconds'], m[K]['to_leader']) == (.8, 40., None) and m[K]['to_own'] == {'n': 80, 'median': 3, 'p10': 3, 'p90': 5}
    assert m[D]['seen'] == 1. and m[D]['to_own'] is None and m[D]['to_leader']['median'] == 3
    assert (m['Some Monk']['seen'], m['Some Monk']['to_own']['median'], m['Some Monk']['to_leader']) == (.5, 1, {'n': 40, 'median': 4, 'p10': 4, 'p90': 6})


# -- monsters beside --------------------------------------------------------------------------------------------------------

def test_monsters_beside_each_member(tmp_path):
    """One rat stands beside the druid from 10 to 40 s and is not read for 1 s, two golems stand beside the knight who is in view for 90 s."""
    golem = lambda i, x, y: {**monster(i, x, y, 80), 'name': 'Stone Golem'}
    F = []
    for i in range(240):
        t = i / 2
        C = [monster(1, 1, 1, 50)] * (10 <= t < 40 and not 20 <= t < 21) + [monster(2, 3, 0, 50)] + [golem(3, 5, 1)] + [golem(4, 5, -1)] * (t < 60)
        F.append(frame(t, C + [player(K, 5)] * (t < 90)))
    m = measure(file(tmp_path, *F), 'beside')['beside']
    d, k = m['players'][D], m['players'][K]
    assert (d['seconds'], d['mean']) == (120., .24) and d['species'] == {'Cave Rat': {'seconds': 29., 'share': .242, 'mean': .24, 'longest': {'seconds': 29.5, 't': 10.}}}
    assert (k['seconds'], k['mean']) == (90., 1.67) and list(k['species']) == ['Stone Golem']
    assert k['species']['Stone Golem'] == {'seconds': 90., 'share': 1., 'mean': 1.67, 'longest': {'seconds': 89.5, 't': 0.}}
    s = report.text(measure(file(tmp_path, *F), 'beside'))
    assert 'at least 30 s, at 0:10' in s and 'at least 1.5 min' in s and '"at least"' in s


def test_beside_only_where_it_can_be_seen(tmp_path):
    """At the border of the view the tiles around him are not visible, and less than a minute says nothing."""
    F = [frame(t / 2, [player(K, 7 if t < 100 else 2), monster(1, 6 if t < 100 else 3, 0, 80)]) for t in range(200)]
    m = measure(file(tmp_path, *F), 'beside')['beside']['players']
    assert m[K] == {'seconds': 50., 'mean': None, 'species': {}} and m[D] == {'seconds': 100., 'mean': 0., 'species': {}}
    F = [frame(t / 2, [monster(1, 1, 0, 80, single=t % 2 == 0, **({'seen': False, 'fill': 'past'} if t % 2 else {}))]) for t in range(200)]
    m = measure(file(tmp_path, *F))                                  # never confirmed, or not seen again
    assert not m['beside']['measured'] and m['coverage']['monsters_in_view']['median'] == 0


def test_a_player_who_was_read_as_a_monster_is_not_beside(tmp_path):
    F = [frame(t / 2, [{**monster(1, 1, 0, 80), 'name': K}, monster(2, 0, 1, 80), monster(3, 1, 1, 80)]) for t in range(200)]
    p = file(tmp_path, *F)
    assert list(measure(p, 'beside')['beside']['players'][D]['species']) == ['Cave Rat']
    F = [frame(t / 2, [{**monster(1, 1, 0, 80), 'name': 'Lonely Stranger'}]) for t in range(200)]
    m = measure(file(tmp_path, *F), 'beside', anonymous=True)
    assert list(m['beside']['players'][m['me']]['species']) == ['other']


# -- all of them ------------------------------------------------------------------------------------------------------------

def test_a_file_without_the_new_records(tmp_path):
    """Files of older readers: what they do not have is not measured, and never 0."""
    rows = Hunt(minutes=3., format=1).rows()
    m = measure(write(tmp_path / 'a.jsonl', rows))
    assert not m['members']['measured'] and codes(m['members']) == ['no_members'] and all(m[k]['measured'] for k in NEW[1:])
    s = report.text(m)
    assert 'Healing and damage by the Party Hunt panel\n==========================================\n  not measured' in s
    for r in rows:
        r.pop('creatures', None), r.pop('party_list', None), r.pop('self', None)
    m = measure(write(tmp_path / 'b.jsonl', rows))
    assert not any(m[k]['measured'] for k in NEW) and all(m[k]['notes'] for k in NEW)


def test_no_name_in_a_report_without_names(tmp_path):
    rows = Hunt(minutes=3., panel=True).rows() + [member(2. * k, 'Lonely Stranger', 100 * k, 5) for k in range(90)]
    r = analysis.read(write(tmp_path / 'a.jsonl', rows), anonymous=True)
    m = analysis.measure(r)
    s = json.dumps(m) + ''.join(report.text(m, l) + html.page([r], [m], l) for l in TEXT)
    assert D not in s and K not in s and 'Lonely' not in s and {'druid', 'knight', 'player 1'} == set(m['members']['players'])
    assert set(m['places']['players']) == set(m['beside']['players']) == {'druid', 'knight'}
    assert 'None' not in s and '{' not in report.text(m) and json.loads(json.dumps(m)) == m
