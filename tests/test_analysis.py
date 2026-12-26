"""The analysis against an invented hunt whose truth is known (see synthetic.py)."""
import json
import re
import subprocess
import sys

import pytest

from synthetic import D, K, Hunt, file, frame, monster, write
from tibia_vod_reader import analysis, cli
from tibia_vod_reader.analysis import data, report, roles, stats, stops
from tibia_vod_reader.analysis.texts import TEXT

near = lambda v, w, e=.02: v == pytest.approx(w, rel=e)


@pytest.fixture(scope='module')
def run(tmp_path_factory):
    """Results for one kind of hunt, each made once."""
    d, done = tmp_path_factory.mktemp('hunts'), {}

    def f(**k):
        key = repr(k)
        if key not in done:
            h = Hunt(**k)
            r = analysis.read(write(d / f'{len(done)}.jsonl', h.rows()))
            done[key] = analysis.measure(r), h.truth, r
        return done[key]
    return f


# -- the sections against the truth -----------------------------------------------------------------------------------------

def test_coverage(run):
    m = run()[0]['coverage']
    assert (m['minutes'], m['holes'], m['own_place'], m['own_health'], m['layouts']) == (10., {'n': 0, 'minutes': 0.}, 1., 1., 1)
    assert (m['leader'], m['leader_how']) == (K, 'knight') and .8 < m['leader_seen'] < .9
    assert {n: p['vocation'] for n, p in m['players'].items()} == {D: 'druid', K: 'knight'} and m['players'][D]['on_screen'] == 1.
    assert [n['code'] for n in m['notes']] == ['no_chat']


def test_own_casts(run):
    p = run()[0]['casts']['players'][D]
    assert near(p['attack_interval']['median'], 2.5) and p['attack_interval']['n'] == p['groups']['attack'] - 1
    assert near(p['attack_turns_used']['share'], 2 / 2.5)
    assert {w: s['low'] for w, s in p['spells'].items() if w.startswith('exura')} == {'exura sio': 2400., 'exura vita': 360.}
    assert all(s['low'] == s['high'] for s in p['spells'].values())


def test_casts_of_another_player_are_two_estimates(run):
    """He casts 1,800 attacks per hour and is silent while he is off the screen."""
    for k in ({}, {'hidden': tuple(range(3, 40, 4))}):
        m = run(**k)[0]
        p = m['casts']['players'][K]
        low, high = (sum(s[e] for s in p['spells'].values()) for e in ('low', 'high'))
        assert low < 1800 < high * 1.01 and near(p['attack_interval']['median'], 2.)
        assert near(high, 1800, .03) and p['heard_share'] < .85
        assert {'code': 'two_estimates'} in m['casts']['notes']
        assert p['spells']['exori']['n'] * 3600 / m['seconds'] < .9 * 450          # casts per hour of video would be wrong


def test_chat_and_text_are_one_cast(run):
    a, b = run()[0]['casts']['players'], run(chat=True)[0]['casts']['players']
    assert a[D]['n'] == b[D]['n']                                    # every spell was read twice
    assert b[K]['n'] == 300 and near(sum(s['high'] for s in b[K]['spells'].values()), 1800)          # and heard behind the border of the screen


def test_choice(run):
    m = run()[0]['choice']['players'][D]
    assert m['priority']['order'] == ['exevo ulus tera', 'exevo fur tera', 'exevo tera hur', 'exori frigo']
    assert m['priority']['hit_rate'] > .95 > .4 > m['priority']['most_common']
    assert sum(c['n'] for c in m['within_3'].values()) <= m['n'] and all(c['n'] >= 15 for c in m['within_3'].values())
    s = m['slow_spells']['exevo fur tera']                           # 6 s are ready after 7.5 s, because he casts every 2.5 s
    assert s['cooldown']['seconds'] == 6. and s['ready_before_cast']['median'] == 1.5 and s['possible_per_hour'] == 600.
    assert 'exori frigo' not in m['slow_spells']


@pytest.mark.parametrize('every, expect', [(8., 8.), (12., 16.), (30., 16.)])
def test_cooldown_shorter_than_the_table(tmp_path, every, expect):
    """exori gran mas pug: 16 s in the table.  A shorter interval that is usual is a shorter cooldown, a longer one is a habit."""
    A = [every * k + (4.5 if expect == 16. and every < 16 and k % 2 else 0.) + (4.5 if every == 12. else 0) * (k // 2) * 2 for k in range(20)]
    r = analysis.read(file(tmp_path, *[frame(t / 2) for t in range(int(A[-1] * 2) + 4)],
                           *[{'type': 'cast', 't': t, 'who': D, 'spell': 'exori gran mas pug', 'conf': .9} for t in A]))
    from tibia_vod_reader.analysis.fight import cooldowns
    assert cooldowns(r, r.of(D))['exori gran mas pug']['seconds'] == pytest.approx(expect, abs=.3)


def test_heals(run):
    a, b = run()[0]['heals']['list']
    assert (a['healer'], a['spell'], a['target'], a['n']) == (D, 'exura sio', K, 400) and near(a['interval']['median'], 1.5) and a['full_share'] > .1
    assert (b['spell'], b['target'], b['n']) == ('exura vita', None, 60)
    assert b['hp']['median'] == 80.                                  # the picture of the cast already shows 100 %
    assert b['below'] == {'95': 1., '80': 0., '60': 0.} and (a['low'], a['high'], b['low'], b['high']) == (2400., 2400., 360., 360.)


def test_life(run):
    m = run()[0]['life']
    assert (m['health']['median'], m['health']['min'], m['health']['below']) == (100., 80., {'70': 0., '50': 0., '30': 0.})
    assert near(m['loss']['per_second'], 2.) and m['largest_loss'] == {k: {'loss': 20., 't': 4.} for k in '125'} and m['health']['min_t'] == 4.
    assert m['reaction']['after_loss'] == {'n': 60, 'median': .5, 'q1': .5, 'q3': .5} and m['reaction']['any_moment']['median'] > 4
    assert m['mana']['median'] == 90. and m['mana']['below'] == {'50': .1, '25': 0.}


def test_a_heal_between_two_pictures_hides_a_loss(tmp_path):
    """Known error: the character loses 40 % and gets 30 % back before the next picture."""
    m = analysis.measure(analysis.read(file(tmp_path, frame(0.), frame(.5, hp=90.), frame(1., hp=90.))), ['life'])['life']
    assert m['largest_loss']['1']['loss'] == 10. and {'code': 'loss_low'} in m['notes']


def test_supplies(run):
    m = run()[0]['supplies']
    assert m['items'] == {'great mana potion': {'n': 119, 'used': 119, 'per_hour': 714.}}
    assert len(m['slots']) == 1 and m['slots'][0]['slots'] == ['1/4', '2/9'] and m['slots'][0]['used'] == 118          # the refill is not counted
    assert {k: v['per_hour'] for k, v in m['panels']['Hunt Analyser'].items()} == {'Loot': 720000, 'Supplies': 288000, 'Balance': 432000}


def test_a_number_that_was_read_wrong_is_not_used(tmp_path):
    V = [90, 89, 88, 80, 87, 86, 186, 185, 5, 184]                   # 80 and 5 are wrong, 186 is a refill
    A = [{'type': 'amount', 't': float(i), 'bar': 1, 'slot': 1, 'from': a, 'to': b} for i, (a, b) in enumerate(zip(V, V[1:]))]
    m = analysis.measure(analysis.read(file(tmp_path, *[frame(t / 2) for t in range(20)], *A)), ['supplies'])['supplies']
    assert (m['slots'][0]['used'], m['notes']) == (6, [{'code': 'item_unknown'}])


def test_xp(run):
    m = run()[0]['xp']
    assert near(m['gain']['XP Analyser']['XP Gain']['per_hour'], 36e6, .001)       # one of eleven numbers has lost a digit
    assert m['shown']['XP Analyser']['Raw XP/h']['median'] == 20_000_000


def test_movement(run):
    m, h, _ = run()
    m = m['movement']
    assert near(m['tiles_per_minute'], 80.) and near(m['standing_share'], 2 / 3, .01)
    assert m['laps']['median_s'] == h['lap'] and m['laps']['n'] < 5 < 50 < m['laps']['starts']          # overlapping starts are not a sample


def test_party(run):
    m = run()[0]['party']
    assert m['distance'][D]['share']['2'] == 1. and m['distance'][D]['straight_at_2']['share'] == 1.
    assert m['distance_while_walking']['share']['5+'] > .5           # he is 1 s later
    assert m['monsters_beside'][K]['mean'] > 3 > m['monsters_beside'][D]['mean']


def test_boxes(run):
    m, h, _ = run()
    m = m['boxes']
    assert m['n'] == h['boxes'] and m['per_hour'] == 240. and abs(m['seconds']['median'] - h['box']) <= .5
    assert abs(m['seconds_start_seen']['median'] - h['box']) < .1 and m['cycle_s']['median'] == h['cycle']
    assert (m['monsters_start']['median'], m['monsters_most']['median'], m['monsters_end']['median'], m['health_left']['median']) == (6., 6., 2., 128.)
    assert m['own']['arrival']['median'] == 1. and m['own']['first_step']['median'] == 1.5          # he is 1 s later
    assert m['left_behind']['per_box'] == 2.
    a = m['spells'][D]['exevo fur tera']
    assert a['within_2s'] + a['from_2_to_5s'] + a['later'] == pytest.approx(1.)


def test_kills(run):
    m, h, _ = run()
    assert m['kills']['n'] == h['kills'] and m['kills']['monsters'] == {'Cave Rat': 80, 'Stone Golem': 80}


def test_a_monster_that_is_only_lost_is_no_kill(tmp_path):
    gone = [frame(t / 2, [monster(1, 2, 0, 80)] * (t < 6) + [monster(2, -2, 0, 20)] * (t < 6) + [monster(3, 0, 2, 20)] * (t < 6) + [monster(4, 0, 2,
                                                                                                                                            18)] * (t >= 7)
                  + [monster(5, 7, 0, 10)] * (t < 6)) for t in range(12)]
    m = analysis.measure(analysis.read(file(tmp_path, *gone)), ['kills'])['kills']
    assert m['n'] == 1                                               # 2; not 1 (80 %), 3 (it is 4 now), 5 (near the border of the view)


# -- other kinds of files ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('k', [{'place': 'pixel2'}, {'lost_steps': True}, {'place': None}, {'format': 1}, {'layouts': 2}, {'layouts': 2, 'place': None}],
                         ids=repr)
def test_the_truth_does_not_depend_on_the_file(run, k):
    m, h, r = run(**k)
    assert near(m['movement']['tiles_per_minute'], 80.) and m['movement']['laps']['median_s'] == h['lap'] and r.on_map == (k.get('place', 'map') is not None)
    assert m['boxes']['n'] == h['boxes'] and abs(m['boxes']['seconds']['median'] - h['box']) <= .5 and m['kills']['n'] == h['kills']
    assert ('format_1' in [n['code'] for n in m['coverage']['notes']]) == ('format' in k)


def test_the_map_repairs_lost_steps(run):
    r = run(lost_steps=True)[2]
    s = run()[2]
    assert [f.place for f in r.frames] == [f.place for f in s.frames] and not any(f.piece for f in r.frames)
    assert run(place=None, lost_steps=True)[0]['movement']['laps']['starts'] > 0


def test_old_file_without_a_map_has_no_movement(run):
    m = run(format=1, place=None)[0]
    assert not m['movement']['measured'] and m['movement']['notes'][0]['code'] == 'steps_unknown' and m['boxes']['n'] == 40


def test_hidden_leader_makes_boxes_per_hour_smaller(run):
    """Known error of the method: stops in which he is not seen are missing, the other numbers stay right."""
    m, h, _ = run(hidden=tuple(range(0, 40, 2)))
    assert m['boxes']['n'] == h['boxes'] / 2 and abs(m['boxes']['seconds']['median'] - h['box']) <= .5
    assert m['boxes']['cycle_s']['n'] == 0 and m['boxes']['cycle_s']['median'] is None         # no pair without a hole
    assert m['coverage']['leader_seen'] < .6 and 'leader_hidden' in [n['code'] for n in m['coverage']['notes']]
    assert m['kills']['n'] == h['kills'] and m['party']['distance'][D]['share']['2'] == 1.


def test_nothing_is_measured_across_a_hole(run):
    m = run(gap=(200., 260.))[0]
    assert m['coverage']['holes'] == {'n': 1, 'minutes': 1.} and m['coverage']['minutes'] == 9.
    assert m['casts']['players'][D]['spells']['exura sio']['low'] == 2400. and near(m['casts']['players'][D]['attack_interval']['p90'], 2.7)
    assert near(m['movement']['tiles_per_minute'], 80.) and max(b['seconds'] for b in m['boxes']['list']) <= 10.


def test_only_one_player(run):
    m = run(knight=None)[0]
    assert (m['leader'], m['coverage']['leader_how']) == (D, 'alone') and m['boxes']['n'] == 40 and 'own' not in m['boxes']
    assert m['party']['distance'] == {} and list(m['party']['monsters_beside']) == [D]


def test_no_place_at_all(tmp_path):
    R = [r for r in Hunt(minutes=2, format=1, place=None).rows()]
    for r in R:
        r.pop('creatures', None)
    m = analysis.measure(analysis.read(write(tmp_path / 'x.jsonl', R)))
    assert not any(m[k]['measured'] for k in ('movement', 'party', 'boxes', 'kills')) and m['life']['measured'] and m['casts']['measured']
    assert 'not measured' in report.text(m)


def test_health_that_was_not_read(tmp_path):
    F = [frame(t / 2, [{'id': 9, 'name': K, 'kind': 'player', 'x': 1, 'y': 0, 'hp': None, 'conf': .9},
                       *(monster(i, 2, i, None if i else 40) for i in range(3))]) for t in range(20)]
    m = analysis.measure(analysis.read(file(tmp_path, *F), leader=K))['boxes']
    assert m['health_left']['median'] == 120.                        # three monsters, the bar of one was read


def test_empty_and_tiny_files(tmp_path):
    with pytest.raises(ValueError, match='empty'):
        analysis.read(write(tmp_path / 'e.jsonl', []))
    for text in ('no json\n', '{"t": 1}\n', '3\n'):
        (tmp_path / 'b.jsonl').write_text(text)
        with pytest.raises(ValueError, match='line 1 is not a record'):
            analysis.read(str(tmp_path / 'b.jsonl'))
    for rows in ([], [frame(0.)], [frame(0.), frame(.5)], [{'type': 'frame', 't': 0., 'self': None}],
                 [{'type': 'cast', 't': 0., 'who': D, 'spell': 'exori', 'conf': .9}]):
        m = analysis.measure(analysis.read(file(tmp_path, *rows)))
        assert list(m)[-len(analysis.SECTIONS):] == list(analysis.SECTIONS) and json.dumps(m, allow_nan=False)
        assert all(report.text(m, l) and report.comparison([m, m], l) for l in TEXT)



# -- roles, names -----------------------------------------------------------------------------------------------------------

def test_vocation_needs_three_votes_and_80_percent():
    from tibia_vod_reader.spells import spell_table
    S = spell_table()
    v = lambda **k: roles.vocation({w.replace('_', ' '): n for w, n in k.items()}, S)
    assert v(exori_gran=3) == 'knight' and v(exori_gran=2) is None and v(exura_vita=50) is None
    assert v(exori_gran=8, exura_sio=2) == 'knight' and v(exori_gran=7, exura_sio=3) is None


def test_leader(tmp_path):
    p = lambda n, x: {'id': x, 'name': n, 'kind': 'player', 'x': x, 'y': 0, 'hp': 100, 'conf': .9}
    F = [frame(t / 2, [p(K, 1)] * (t % 2) + [p('Some Monk', 2)]) for t in range(40)]
    r = analysis.read(file(tmp_path, *F))
    assert (r.leader, r.leader_how) == ('Some Monk', 'seen')
    H = [{'type': 'cast', 't': k * 1., 'who': D, 'spell': f'exura sio "{K}"', 'conf': .9} for k in range(12)]
    r = analysis.read(file(tmp_path, *F, *H))
    assert (r.leader, r.leader_how) == (K, 'healed')
    assert analysis.read(file(tmp_path, *F, *H), leader='some monk').leader == 'Some Monk' and analysis.read(file(tmp_path, *F, *H), leader='druid').leader == D
    with pytest.raises(ValueError, match='Some Monk'):
        analysis.read(file(tmp_path, *F), leader='Nobody')
    with pytest.raises(ValueError) as e:
        analysis.read(file(tmp_path, *F), leader='Nobody', anonymous=True)
    assert 'Some' not in str(e.value)


ODD = {'knight': 'Some "Big" Knight & <b>Co</b>', 'druid': "Some O'Druid <script>"}


def test_odd_names(run):
    m = run(minutes=3., **ODD)[0]
    assert m['heals']['list'][0]['target'] == ODD['knight'] and set(m['casts']['players']) == set(ODD.values())
    assert all(n in report.text(m) for n in ODD.values()) and json.loads(json.dumps(m)) == m


def test_anonymous(tmp_path):
    for k in ({}, ODD):
        p = write(tmp_path / 'Some Druid hunt.jsonl', Hunt(minutes=3., chat=True, **k).rows())
        m = analysis.measure(analysis.read(p, anonymous=True, number=2))
        s = json.dumps(m, ensure_ascii=False) + report.text(m) + report.text(m, 'pt') + report.comparison([m, m])
        assert not re.search("Some (Druid|Knight|.?Big|O'Dr)|<b>|script", s) and m['file'] == 'reading 2' and 'Stone Golem' in s
        assert (m['me'], m['leader']) == ('druid', 'knight') and m['party']['distance']['druid']['share']['2'] == 1. and m['casts']['players']['knight']['n']


def test_a_broken_track_is_no_second_monster(tmp_path):
    """A stranger that was read as a monster is in one picture twice: read and filled in, or in this picture only.  He is not a species."""
    for more in ({'seen': False}, {'single': True}):
        C = [{**monster(5, 1, 1, 90), 'name': 'Some Stranger'}, {**monster(6, 2, 1, 90, **more), 'name': 'Some Stranger'}, monster(7, 3, 1, 90), monster(8, 4, 1, 90)]
        r = data.load(file(tmp_path, frame(0., C), frame(.5, C)))
        roles.assign(r)
        assert roles.labels(r).get('Some Stranger') == 'other 1' and 'Cave Rat' not in roles.labels(r), more


def test_labels(tmp_path):
    F = [frame(0., [{'id': i, 'name': n, 'kind': 'player', 'x': i, 'y': 0, 'hp': 100, 'conf': .9} for i, n in enumerate(('A', 'B', 'C'), 1)])]
    r = analysis.read(file(tmp_path, *F))
    r.vocations = {D: 'druid', 'B': 'druid'}
    r.leader = 'A'
    assert roles.labels(r) == {D: 'druid', 'A': 'leader', 'B': 'druid 2', 'C': 'player 1', K: 'player 2'}


def test_names_from_chat_and_party_list(tmp_path):
    assert data.nearest('Some Knlght', [D, K]) == K and data.nearest('Some Kni...', [D, K]) == K and data.nearest('Some...', [D, K]) == 'Some...'
    r = analysis.read(file(tmp_path, frame(0., party_list=[{'name': 'Some Kni...', 'hp': 70., 'conf': .9}])))
    assert r.frames[0].party == {K: 70.}


def test_old_chat_lines_are_not_new_casts(tmp_path):
    c = lambda t, clock: {'type': 'chat', 't': t, 'time': clock, 'who': K, 'text': 'exori gran', 'conf': .9}
    r = analysis.read(file(tmp_path, *[frame(t / 2) for t in range(40)], c(1., '20:10'), c(9., '20:07'), c(12., '20:10'), c(18., '20:11')))
    assert [x.t for x in r.of(K)] == [1., 12., 18.]                  # the chat was scrolled back at 9 s


# -- numbers ----------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('true', [2.05, 2.24, 2.4, 3.])
def test_a_median_between_two_pictures(true):
    """Intervals of 2.24 s are read as 2.0 or 2.5 s at 2 pictures per second."""
    T = [round((k * true + .1) * 2) / 2 for k in range(400)]
    assert abs(stats.quantile([b - a for a, b in zip(T, T[1:])], .5, .5) - true) < .06


def test_growth():
    T = [5. * k for k in range(100)]
    V = [1000 + 10 * k for k in range(100)]
    s = stats.growth(T, V)
    assert (s['per_hour'], s['grown'], s['seconds'], s['left_out']) == (7200, 990, 495., 0)
    assert stats.growth(T, [v // 10 if k % 7 == 3 else v for k, v in enumerate(V)])['per_hour'] == 7200
    s = stats.growth(T, [10 * k + 500 for k in range(60)] + [10 * k for k in range(40)])
    assert s['restarts'] == 1 and s['per_hour'] == 7200
    assert stats.growth(T, [v if k % 2 else v * 100 for k, v in enumerate(V)]) is None           # half of the numbers are wrong: no answer
    assert stats.growth(T, V[::-1]) is None                          # a counter never falls
    assert stats.growth(T, [5] * 100)['per_hour'] == 0 and stats.growth(T[:3], V[:3]) is None


def test_nothing_is_not_zero():
    assert stats.spread([]) == {'n': 0, 'median': None, 'q1': None, 'q3': None} and stats.share(0, 0) is None and stats.rate(0, 0) is None
    w = report.Words('en')
    assert w.pct(None) == w.num(None) == w.spread(stats.spread([])) == 'not measured' and w.pct(0) == '0 %'


# -- report and program -----------------------------------------------------------------------------------------------------

def test_both_languages_have_the_same_texts(run):
    en, pt = TEXT['en'], TEXT['pt']
    assert list(en) == list(pt)
    for k in en:
        assert sorted(re.findall(r'{\w+}', en[k])) == sorted(re.findall(r'{\w+}', pt[k])), k
    code = '\n'.join(p.read_text('utf-8') for p in __import__('pathlib').Path(analysis.__file__).parent.glob('*.py'))
    assert {k for k in re.findall(r"'code': '(\w+)'|note\('(\w+)'", code) for k in k if k} <= {k[5:] for k in en if k.startswith('note_')}


def test_text_report(run):
    m = run()[0]
    s = report.text(m)
    for k in ('240 per hour', '120 s (half of the times from 120 to 120; about 4 laps)', 'n = 239', '960 per hour (160 seen)', 'exevo fur tera > exevo tera hur'):
        assert k in s, k
    assert '{' not in s and 'None' not in s and 'nan' not in s
    s = report.text(m, 'pt')
    assert '2,5 (8 de cada 10 entre 2,3 e 2,7; n = 239)' in s and '720.000 por hora' in s and '{' not in s and 'None' not in s


def test_comparison(run):
    M = [run()[0], run(hidden=tuple(range(0, 40, 2)))[0], run(format=1, place=None)[0]]
    head, rows = report.compare(M)
    R = dict(rows)
    assert len(head) == 3 and all(len(v) == 3 for v in R.values())
    assert R['Stops of the leader per hour *'] == ['240 (n = 40)', '120 (n = 20)', '240 (n = 40)'] and R['Lap'] == ['120 s (n = 4)', '120 s (n = 4)',
                                                                                                                  'not measured']
    assert R['Own casts per hour: exura sio'] == ['2,400 (n = 400)'] * 3
    assert 'The leader was on the screen only' in report.comparison(M)


def test_program(tmp_path, capsys):
    a, b = (write(tmp_path / n, Hunt(minutes=3., stop=s).rows()) for n, s in (('a.jsonl', 10.), ('b.jsonl', 5.)))
    assert cli.main(['analyse', a, '--lang', 'en']) == 0 and 'Stops of the leader' in capsys.readouterr().out
    assert cli.main(['analyze', a, b, '--lang', 'pt', '--anonymous']) == 0
    s = capsys.readouterr().out
    assert 'Comparação de 2 leituras' in s and 'Some ' not in s and 'a.jsonl' not in s
    assert cli.main(['analyse', a, '--only', 'kills, xp', '--start', '1:00', '--end', '2:00', '--json', str(tmp_path / 'o.json')]) == 0
    m = json.loads((tmp_path / 'o.json').read_text('utf-8'))
    assert [k for k in m if k in analysis.SECTIONS] == ['xp', 'kills'] and m['seconds'] == 60.5 and capsys.readouterr().out.strip().endswith('o.json')
    assert cli.main(['analyse', a, b, '--json', str(tmp_path / 'o.json')]) == 0
    m = json.loads((tmp_path / 'o.json').read_text('utf-8'))
    assert m['analysis'] == analysis.VERSION and len(m['readings']) == 2
    capsys.readouterr()
    for bad in ([str(tmp_path / 'no.jsonl')], [a, '--only', 'nothing'], [a, '--leader', 'Nobody']):
        assert cli.main(['analyse', *bad]) == 1 and capsys.readouterr().err.startswith('tibia-vod: ')


def test_keys_for_other_programs(run):
    """A simulator reads these: do not rename them."""
    m = run()[0]
    for path in ('movement.laps.median_s', 'boxes.per_hour', 'boxes.seconds.median', 'boxes.cycle_s.median', 'boxes.monsters_most.median',
                 'boxes.health_left.median',
                 f'casts.players.{K}.attack_interval.median', f'party.distance.{D}.share.2', 'kills.per_hour', 'movement.tiles_per_minute'):
        v = m
        for k in path.split('.'):
            v = v[k]
        assert isinstance(v, (int, float)), path


def test_starts_without_opencv(tmp_path):
    p = write(tmp_path / 'a.jsonl', Hunt(minutes=1.).rows())
    code = f"import sys; from tibia_vod_reader import cli; cli.main(['analyse', {p!r}]); assert not [m for m in sys.modules if m.split('.')[0] in ('cv2', 'PIL', 'tkinter')]"
    q = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, env={**__import__('os').environ, 'PYTHONIOENCODING': 'utf-8'})
    assert q.returncode == 0, q.stderr


def test_stops_at_the_same_place_are_joined(tmp_path):
    """The leader steps aside for a moment and comes back: one stop."""
    k = lambda x: {'id': 9, 'name': K, 'kind': 'player', 'x': x, 'y': 0, 'hp': 100, 'conf': .9}
    X = [0] * 12 + [3, 3] + [1] * 12 + [6] * 12
    r = analysis.read(file(tmp_path, *[frame(t / 2, [k(x)]) for t, x in enumerate(X)]), leader=K)
    assert [(s.first, s.last, s.place) for s in stops.stops(r)] == [(0, 25, (0, 0)), (26, 37, (6, 0))]
