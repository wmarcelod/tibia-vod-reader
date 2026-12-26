"""The board from hunt folders: one screen, two screens, a game log, holes, and things that are not in the data.  All hunts are invented."""
import gzip
import json
import random
import re
import shutil
from collections import Counter
from html import unescape
from importlib.util import find_spec
from urllib.parse import unquote

import numpy as np
import pytest
from synthetic import D, Hunt, K, file, frame, monster, write
from test_board import player, run  # noqa: F401  (run is a fixture)

from tibia_vod_reader import board, board_hunt, board_rows as br, cli
from tibia_vod_reader.board_text import TEXT
from tibia_vod_reader.tables import hunt, store

AHEAD = random.Random(4).choices(range(1, 7), k=200)                  # how many tiles the knight is ahead, second by second


def place(t: float) -> tuple[int, int, int, int]:
    """Tiles of the druid and the knight: the knight is 1 to 6 tiles ahead in the east."""
    a, b = int(t // 1.5), int(t // 1.5) + AHEAD[int(t)]
    return a, a % 7 // 3, b, b % 5 // 2


def rats(t: float) -> list[tuple[int, int, int, float]]:
    """(number, x, y, health): three around the knight, and one that only his screen can show."""
    n = int(t // 12)
    x, y = place(n * 12.)[2:]
    age = t - 12 * n
    return [*((10 * n + k, x + dx, y + dy, 100 - 7 * int(age)) for k, (dx, dy) in enumerate(((1, 0), (0, 1), (2, 1)))), (10 * n + 7, x + 8, y - 2, 100.)]


def screen(me: str, seconds: float, late: float = 0., local: bool = True) -> list[dict]:
    """The hunt on the screen of one of the two.  ``late``: the second in his video at which the hunt begins."""
    rows = [{'type': 'meta', 't': 0., 'format': 2, 'fps': 2, 'start': 0., 'end': seconds + late},
            {'type': 'layout', 't': 0., 'end': 1e6, 'me': me, 'players': [D, K], 'monsters': [], 'scale': [1., 1.], 'available': {}}]
    for i in range(int(seconds * 2)):
        t = i / 2
        a, b = place(t)[:2], place(t)[2:]
        (x, y), other, name = (a, b, K) if me == D else (b, a, D)
        C = [{**monster(100 + n if me == D else 500 + n, p - x, q - y, hp), 'name': 'Cave Rat' if n % 2 else 'Stone Golem'} for n, p, q, hp in rats(t) if abs(p - x) <= 7 and abs(q - y) <= 5]
        f = frame(t + late, [player(2 if me == D else 1, name, other[0] - x, other[1] - y, 90. if me == D else 100.), *C], hp=95. if me == D else 70.,
                  track={'x': x - place(0)[0 if me == D else 2], 'y': y - place(0)[1 if me == D else 3]})
        if not local:
            f['position'] = {'x': 32000 + x, 'y': 31000 + y, 'z': 7, 'conf': .9, 'error': 1}
        rows.append(f)
        if t % 4 == 2:
            at = (0, 0) if me == D else (other[0] - x, other[1] - y)
            rows.append({'type': 'cast', 't': t + late, 'who': D, 'spell': 'exevo gran mas tera', 'x': at[0], 'y': at[1], 'seen': 3, 'conf': .9})
        if t % 2 == 1 and me == K:                                   # only his own screen shows this one
            rows.append({'type': 'cast', 't': t + late, 'who': K, 'spell': 'exori gran', 'x': 0, 'y': 0, 'seen': 3, 'conf': .9})
    return [*rows, {'type': 'summary', 't': seconds + late}]


def two(tmp_path, seconds: float = 60., late: float = 7., **k):
    return hunt.convert([write(tmp_path / 'a.jsonl', screen(D, seconds, **k)), write(tmp_path / 'b.jsonl', screen(K, seconds, late, **k))], -late)


def add(t: dict, table: str, rows: list[dict]) -> None:
    more = store.table(table, rows)
    t[table] = {c: np.concatenate([v, more[c]]) for c, v in t[table].items()}


def with_log(t: dict, seconds: float = 60.) -> dict:
    """Lines of the game log of the druid, as another program adds them."""
    add(t, 'sources', [{'source': 11, 'kind': 'game_log', 'viewer': 1, 't0_ms': 0, 't1_ms': int(seconds * 1000), 'offset_ms': 0, 'made_by': 'x'}])
    event = lambda at, kind, **k: {'event': 90_000 + at, 'kind': kind, 't_ms': at, 'lo_ms': at - 1000, 'hi_ms': at + 999, 'known_ms': at + 999, 'source': 11, 'origin': 'observed', **k}
    L = []
    for at in range(2000, int(seconds * 1000), 4000):                # each spell of the druid hits three monsters for 100
        L.append(event(at, 'cast', actor=1, name='exevo gran mas tera', group='attack'))
        L += [event(at, 'hit', actor=1, value=100, detail=json.dumps({'target_species': 'cave rat', 'via': 'log'})) for _ in range(3)]
    L += [event(10_000, 'heal', actor=1, target=2, value=400), event(11_000, 'xp', target=1, value=1500), event(12_000, 'loot', target=None, name='gold coin', value=30, detail='{"target_species": "Cave Rat"}'),
          event(12_000, 'loot', name='meat', value=1, detail='{"target_species": "Cave Rat"}'), event(13_000, 'mana', actor=1, target=1, value=250), event(14_000, 'hit', target=2, value=333, detail='{"actor_species": "Cave Rat"}')]
    add(t, 'events', L)
    return t


def folder(tmp_path, made: tuple, name: str = 'h', kind: str = 'csv') -> str:
    t, info = made
    store.write(str(tmp_path / name), t, {**info, 'hunt': name}, kind)
    return str(tmp_path / name)


def people(d: dict, f: list) -> dict:
    """Name -> creature row of everybody with a name in one picture."""
    return {d['names'][d['who'][f[10][k]][3]][0]: f[10][k + 1:k + 5] for k in range(0, len(f[10]), 5) if d['who'][f[10][k]][2] == br.PLAYER}


# -- one screen -------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('kind', ['csv', 'parquet'])
def test_a_folder_shows_the_same_as_its_reading(tmp_path, run, kind):
    if kind == 'parquet':
        pytest.importorskip('pyarrow')
    p = write(tmp_path / 'x.jsonl', Hunt(minutes=2, gap=(60., 70.)).rows())
    a, b = board.build(p, lang='en'), board.build(folder(tmp_path, hunt.convert([p]), kind=kind), lang='en')
    who = {'druid-1': D, 'knight-1': K}
    assert who.keys() <= {n[0] for n in b['names']} and b['map'] and b['leader'] is not None
    assert len(a['frames']) == len(b['frames']) == 220
    for f, g in zip(a['frames'], b['frames']):
        assert f[:3] == g[:3] and f[4:7] == g[4:7] and f[7][:2] == g[7][:2]
        rows = lambda d, h: sorted([d['who'][h[10][k]][2], who.get(n := d['names'][d['who'][h[10][k]][3]][0], n), *h[10][k + 1:k + 5]] for k in range(0, len(h[10]), 5))
        assert rows(a, f) == rows(b, g)
    casts = lambda d: [(q[0], who.get(d['names'][q[2]][0], d['names'][q[2]][0]), q[3], *q[6:9]) for q in d['acts'] if q[1] == 'c']
    assert casts(a) == casts(b) and len(casts(a)) > 100
    q = run(b, {'t': 5.}, {'t': 65.})
    assert q['holes'] == [[60, 70]] and q['shown'][1]['texts'][-1] == 'The client was not visible' and q['shown'][0]['party'][0][0] == 'druid-1'


def test_minutes_and_a_packed_reading(tmp_path):
    rows = Hunt(minutes=3).rows()
    with gzip.open(tmp_path / 'x.jsonl.gz', 'wt', encoding='utf-8') as f:
        f.write('\n'.join(map(json.dumps, rows)))
    d = board.build(str(tmp_path / 'x.jsonl.gz'), minutes=(1, 2))
    assert (d['frames'][0][0], d['frames'][-1][0]) == (60, 120)
    late = [{**r, 't': r['t'] + 600, **({'end': r['end'] + 600} if 'end' in r else {})} for r in rows]
    h = folder(tmp_path, hunt.convert([write(tmp_path / 'late.jsonl', late)]))
    d = board.build(h, minutes=(.5, 1))                              # the video begins at minute 10, and its first picture is minute 0
    first = store.read(h, 'frames')['t_ms'].min() / 1000
    assert (d['frames'][0][0], d['frames'][-1][0]) == (first + 30, first + 60)
    with pytest.raises(ValueError, match='no pictures from'):
        board.build(h, minutes=(50, 60))
    with pytest.raises(ValueError, match='has one screen'):
        board.build(str(tmp_path / 'late.jsonl'), screen='druid-1')


# -- two screens ------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('local', [True, False])
def test_two_screens_are_one_board(tmp_path, run, local):
    t, info = two(tmp_path, local=local)
    h = folder(tmp_path, (t, info))
    d = board.build(h, lang='en')
    assert [d['names'][n][0] for n in d['screens']] == ['knight-1'] and all(f[11] == 1 for f in d['frames'])
    for f in d['frames']:
        a, b, true = *place(f[0])[:2], rats(f[0])
        want = {(p - a, q - b) for _, p, q, hp in true if abs(p - place(f[0])[2]) <= 7 and abs(q - place(f[0])[3]) <= 5}
        rows = [f[10][k:k + 5] for k in range(0, len(f[10]), 5)]
        got = Counter((x, y) for w, x, y, _, _ in rows if d['who'][w][2] == br.MONSTER)
        assert set(got) == want | {(p - a, q - b) for _, p, q, _ in true if abs(p - a) <= 7} and max(got.values()) == 1, f[0]      # nobody is there twice
        k = people(d, f)['knight-1']
        assert k[:2] == [place(f[0])[2] - a, place(f[0])[3] - b] and k[3] == 0
    only = [f[10][k + 4] for f in d['frames'] for k in range(0, len(f[10]), 5) if f[10][k + 4] & br.OTHER]
    assert only and all(g >> br.SCREEN == 0 for g in only)
    casts = Counter((d['names'][q[2]][0], q[3], q[8]) for q in d['acts'] if q[1] == 'c')
    assert casts == {('druid-1', 'exevo gran mas tera', 1): 15, ('knight-1', 'exori gran', br.ELSEWHERE): 30}                        # what both screens show is there once
    for q in d['acts']:
        if q[3] == 'exori gran':
            assert (q[6], q[7]) == (place(q[0])[2] - place(q[0])[0], place(q[0])[3] - place(q[0])[1])
    assert 'joined in 120 of 120 pictures' in d['sentences'][1] and re.search(r'100\s?% on the same tile, 0\s?% one or two tiles beside', d['sentences'][1])
    q = run(d, {'t': 3., 'view': 'map'}, {'t': 3., 'view': 'me'})
    assert any(c[-1].endswith('on the screen of knight-1') for c in q['shown'][0]['all']) and '2:8' in q['shown'][0]['dashed'] or '8:6' in str(q['shown'][0]['dashed'])
    alone = board.build(h, screen='knight-1', lang='en')
    assert alone['names'][alone['me']][0] == 'knight-1' and not alone['screens'] and len(alone['frames']) == 120 and alone['film'] == 7
    with pytest.raises(ValueError, match="no screen of 'monk-1'; there are: druid-1, knight-1"):
        board.build(h, screen='monk-1')


def test_clocks_that_do_not_fit_are_not_joined(tmp_path):
    t, info = two(tmp_path, 120.)
    for n, C in (('frames', ('t_ms',)), ('positions', ('t_ms', 'known_ms')), ('events', ('t_ms', 'lo_ms', 'hi_ms', 'known_ms')), ('vitals', ('t_ms', 'known_ms'))):
        for c in C:
            t[n][c][t[n]['source'] == 2] -= 8000                     # somebody wrote a wrong offset for the second screen
    d = board_hunt.tables(t, info, lang='en')
    assert d['screens'] == [] and not any(f[11] for f in d['frames']) and not any(q[3] == 'exori gran' for q in d['acts'] if q[1] == 'c')
    assert 'The clocks of the two sources do not fit' in d['sentences'][1] and re.search(r'With its times 8.0 s later they would agree in 100\s?%', d['sentences'][1])


def test_screens_that_never_see_each_other(tmp_path):
    a, b = screen(D, 60.), screen(K, 60.)
    for R, name in ((a, K), (b, D)):
        for r in R:
            if r['type'] == 'frame':
                r['creatures'] = [c for c in r['creatures'] if c['name'] != name]
    t, info = hunt.convert([write(tmp_path / 'a.jsonl', a), write(tmp_path / 'b.jsonl', b)], 0.)
    d = board_hunt.tables(t, info, lang='en')
    assert not any(f[11] for f in d['frames']) and 'cannot be compared: the two see each other in 0 pictures only' in d['sentences'][1]
    assert sum(q[3] == 'exori gran' for q in d['acts'] if q[1] == 'c') == 30 and all(q[6] is None for q in d['acts'] if q[3] == 'exori gran')      # its times are good, its places are not
    assert any(n == d['names'].index(next(k for k in d['names'] if k[0] == 'knight-1')) and hp == 70 for f in d['frames'] for n, hp, _ in f[9] or ())


# -- the log, and what is not there ------------------------------------------------------------------------------------------

def test_lines_of_the_game_log(tmp_path, run):
    t, info = two(tmp_path)
    d = board_hunt.tables(with_log(t), info, lang='en')
    casts = Counter((q[3], q[8]) for q in d['acts'] if q[1] == 'c')
    assert casts == {('exevo gran mas tera', 1): 15, ('exori gran', br.ELSEWHERE): 30}       # the log has the same 15
    q = run(d, {'t': 14.5}, {'t': 58.5}, {'t': 14.5, 'lines': 'no'})
    assert q['shown'][2]['acts'] and not any('lines' in k[1] or 'loot' in k[1] for k in q['shown'][2]['acts'])
    said = [k[1] for k in q['shown'][0]['acts']]
    for line in ('druid-1 hits Cave Rat: 300 3 lines', 'druid-1 heals knight-1: 400', 'druid-1 gains 1,500 experience', 'loot: 30 gold coin, meat', 'druid-1 gets 250 mana', 'Cave Rat hits knight-1: 333'):
        assert any(line in k for k in said), (line, said)
    row = {k[0]: k for k in q['shown'][1]['party']}
    assert row['druid-1'][4:6] == ['90', '0'] and row['knight-1 (leader)'][4:6] == ['not in the data'] * 2       # 3 x 300 in the last 10 s, and nobody knows the damage of the knight
    assert d['totals'][0][1] == 1 and any('whole seconds' in s for s in d['sentences'])


def test_things_that_are_not_in_the_data(tmp_path, run):
    """The health of the knight is there every 10 s only, his mana, spells and potions are not, and no line of coverage says that they could be read."""
    t, info = two(tmp_path)
    V, E, C, P = t['vitals'], t['events'], t['coverage'], t['positions']
    keep = (V['entity'] != 2) | (V['t_ms'] % 10_000 == 0)
    t['vitals'] = store.pick(V, keep)
    for c in ('mana', 'mana_max', 'mana_pct'):
        t['vitals'][c][t['vitals']['entity'] == 2] = np.nan
    t['events'] = store.pick(E, E['actor'] != 2)
    t['coverage'] = store.pick(C, C['entity'] != 2)
    P['hp_pct'][(P['entity'] == 2)] = np.nan
    d = board_hunt.tables(t, info, lang='en')
    knight = next(i for i, n in enumerate(d['names']) if n[0] == 'knight-1')
    assert set(d['absent'][knight]) == {'mana', 'attack', 'healing', 'support'}
    q = run(d, {'t': 10.5}, {'t': 16.})
    a, b = ({k[0]: k for k in s['party']}['knight-1 (leader)'] for s in q['shown'])
    assert a[1] == '70 %' and b[1] == 'not read' and a[3] == b[3] == 'not in the data' and 'not in the data: mana, attack spells, healing spells, support spells' in a[-1]


def test_a_monster_that_walks_is_there_once(tmp_path):
    """The second screen shows a walking monster 2 tiles further, because its picture is of another instant.  One that is 3 tiles away is another one."""
    for far, there in ((2, 1), (3, 2)):
        a = [frame(i / 2, [player(2, K, AHEAD[i], 0, 90), monster(5, i % 4, 3, 50)]) for i in range(80)]
        b = [frame(i / 2, [player(1, D, -AHEAD[i], 0, 90), monster(6, i % 4 + far - AHEAD[i], 3, 50)], track={'x': AHEAD[i], 'y': 0}) for i in range(80)]
        (tmp_path / 'b').mkdir(exist_ok=True)
        p, q = file(tmp_path, *a), file(tmp_path / 'b', *b)
        rows = [json.loads(k) for k in open(q, encoding='utf-8')]
        rows[1]['me'] = K
        t, info = hunt.convert([p, write(tmp_path / 'b' / 'x.jsonl', rows)], 0.)
        d = board_hunt.tables(t, info)
        n = Counter(sum(d['who'][f[10][k]][2] == br.MONSTER for k in range(0, len(f[10]), 5)) for f in d['frames'] if f[11])
        assert n == {there: 80}, far


def test_the_bar_over_the_head_is_health(tmp_path, run):
    t, info = hunt.convert([file(tmp_path, *(frame(i / 2, [player(1, K, 2, 0, 90)]) for i in range(9)))])
    t['people']['party'][:] = 1
    d = board_hunt.tables(t, info, lang='en')
    knight = [n[0] for n in d['names']].index('player-2')
    assert 'hp' not in d['absent'][knight] and 'mana' in d['absent'][knight]
    d['cover'] = [[knight, c, [0, 10, 1]] for c in ('hp', 'mana')]                     # his own screen did not give them: no word against the 90 % beside it
    row = next(r for r in run(d, {'t': 1.})['shown'][0]['party'] if r[0].startswith('player-2'))
    assert row[1] == '90 %' and 'not read' not in row[-1] and row[-1].count('mana') == 1


def test_what_was_not_read_now(tmp_path, run):
    rows = [frame(i / 2, [player(1, K, 2, 0, 90)] if i < 20 else [], position={'x': 32000, 'y': 31000, 'z': 7, 'conf': .9, 'error': 1}) for i in range(60)]
    for r in rows[40:]:
        r['self'] = {'hp_pct': None, 'conf': .9}
    t, info = hunt.convert([file(tmp_path, *rows)])
    q = run(board_hunt.tables(t, info, lang='en'), {'t': 5.}, {'t': 15.}, {'t': 25.})
    state = lambda k: q['shown'][k]['party'][0][-1]
    assert 'health' not in state(0).split('not in')[0] and 'not read: health' in state(2), [state(k) for k in range(3)]
    d = board_hunt.tables(t, info, lang='en')
    assert all(s in (0, 1, 2) for _, _, F in d['cover'] for s in F[2::3]) and not any(c == 'position' and 0 in F[2::3] for _, c, F in d['cover'])


def test_damage_from_the_party_panel(tmp_path, run):
    rows = []
    for i in range(120):
        rows.append(frame(i / 2, [player(1, K, 2, 0, 90)]))
        if i % 4 == 0:
            rows.append({'type': 'member', 't': i / 2, 'name': K, 'damage': 5000 + 1000 * i, 'healing': 10 * i, 'balance': 0, 'conf': .9})
    p = file(tmp_path, *rows)
    row = lambda d, name: next(k for k in run(d, {'t': 30.})['shown'][0]['party'] if k[0].startswith(name))
    assert row(board.build(p, lang='en'), K)[4:6] == ['2,000', '20']
    t, info = hunt.convert([p])
    assert row(board_hunt.tables(t, info, lang='en'), 'player-2')[4:6] == ['2,000', '20']


def test_one_picture_without_the_client_is_a_hole(tmp_path):
    t, info = hunt.convert([file(tmp_path, *(frame(i / 2) for i in range(10)))])
    t['frames']['client'][4] = False
    d = board_hunt.tables(t, info)
    assert [(f[0], f[1], f[2]) for f in d['frames']][2:5] == [(1, .5, 0), (1.5, .5, 0), (2.5, .5, 1)] and [m[1:] for m in d['marks']] == [['x', .5]]


def test_a_hunt_without_a_screen_and_a_broken_folder(tmp_path):
    t, info = two(tmp_path)
    with_log(t)
    t['sources'] = store.pick(t['sources'], t['sources']['kind'] == 'game_log')
    with pytest.raises(ValueError, match='needs at least one video'):
        board_hunt.tables(t, info)
    h = folder(tmp_path, two(tmp_path))
    (tmp_path / 'h' / 'positions.csv').unlink(missing_ok=True)
    for f in (tmp_path / 'h').glob('positions*'):
        f.unlink()
    with pytest.raises(ValueError, match='not complete'):
        board.build(h)


def test_no_name_in_a_page_without_names(tmp_path):
    """A stranger was read as a monster: his name is the species of one entity."""
    rows = [frame(i / 2, [player(1, K, 2, 0, 90), monster(5, 1, 1, 80), monster(6, 2, 1, 80), {**monster(7, 3, 1, 80), 'name': 'Some Stranger'}]) for i in range(20)]
    t, info = hunt.convert([file(tmp_path, *rows)])
    with_log(t, 10.)
    s = [board.page(board_hunt.tables(t, info, lang='en', anonymous=k)) for k in (False, True)]
    assert 'Some Stranger' in s[0] and 'Some Stranger' not in s[1] and all('Cave Rat' in k and D not in k and K not in k for k in s)


# -- several hunts ----------------------------------------------------------------------------------------------------------

def test_a_folder_of_hunts_gives_a_list(tmp_path, capsys):
    home, out = tmp_path / 'hunts', tmp_path / 'pages'
    home.mkdir()
    folder(home, two(tmp_path), 'h2')
    folder(home, hunt.convert([write(tmp_path / 'x.jsonl', Hunt(minutes=2).rows())]), 'h10')
    write(home / 'raw.jsonl', Hunt(minutes=1).rows())
    shutil.copytree(home / 'h2', home / 'h3')
    for f in (home / 'h3').glob('frames*'):
        f.unlink()
    (home / 'notes.txt').write_text('x')
    assert cli.main(['board', str(home)]) == 1 and '-o FOLDER' in capsys.readouterr().err
    assert cli.main(['board', str(home), '-o', str(out), '--lang', 'en']) == 1               # one of them could not be shown
    said = capsys.readouterr()
    assert [k.name for k in sorted(out.iterdir())] == ['h10.html', 'h2.html', 'index.html', 'raw.html'] and said.err.count('tibia-vod:') == 1
    s = (out / 'index.html').read_text('utf-8')
    assert re.findall(r'href="([^"]+)"', s) == ['h2.html', 'h10.html', 'raw.html'] and 'no page: ' in s and str(tmp_path) not in s
    assert '1.0 min' in s and 'druid-1, knight-1' in s and re.search(r'knight-1 100\s?%', s) and '<script' not in s and 'http' not in s.split('</head>')[1]
    assert 'href="index.html"' in (out / 'h2.html').read_text('utf-8')
    assert cli.main(['board', str(home / 'h2'), str(home / 'h10'), '-o', str(out / 'b'), '--anonymous', '--minutes', '0-1', '--lang', 'pt']) == 0
    assert [k.name for k in sorted((out / 'b').iterdir())] == ['hunt-1.html', 'hunt-2.html', 'index.html']
    for bad in (['--minutes', '0-1', '--start', '5'], ['-o', str(home / 'h2')]):
        assert cli.main(['board', str(home / 'h2'), str(home / 'h10'), '-o', str(out), *bad]) == 1
    with pytest.raises(SystemExit):
        cli.main(['board', str(home), '--minutes', '5-2'])


def test_one_folder_gives_a_page_beside_it(tmp_path, capsys):
    h = folder(tmp_path, two(tmp_path))
    assert cli.main(['board', h, '--lang', 'en']) == 0 and capsys.readouterr().out.strip() == str(tmp_path / 'h.board.html')
    assert sorted(k.name for k in (tmp_path / 'h').iterdir()) == sorted(k.name for k in (tmp_path / 'h').iterdir() if 'html' not in k.name)


def test_two_screens_and_a_log_stay_small(tmp_path, monkeypatch, run):
    """10 minutes with 15 creatures; 90 minutes have to stay below 15 MB."""
    monkeypatch.setitem(globals(), 'AHEAD', random.Random(4).choices(range(1, 7), k=900))
    few = rats
    monkeypatch.setitem(globals(), 'rats', lambda t: [*few(t), *((10_000 + 20 * int(t // 12) + k, place(t // 12 * 12.)[2] + k % 5 - 2, k // 5 - 1, 100 - 7 * int(t % 12)) for k in range(12))])
    t, info = two(tmp_path, 600.)
    d = board_hunt.tables(with_log(t, 600.), info)
    q = run(d)
    assert len(board.page(d).encode()) < 15e6 / 9 and q['frames'] == 1200 and q['opened'] < 2000 and all(f[11] for f in d['frames'])


# -- what is there and was not shown -----------------------------------------------------------------------------------------

def monsters(d: dict, f: list) -> dict:
    """(species, x, y) -> [(entity, health, flags), ...] of one picture."""
    out: dict = {}
    for k in range(0, len(f[10] or ()), 5):
        w = d['who'][f[10][k]]
        if w[2] == br.MONSTER:
            out.setdefault((d['names'][w[3]][0], *f[10][k + 1:k + 3]), []).append((w[0], *f[10][k + 3:k + 5]))
    return out


def without(rows: list[dict], name: str, after: float = 0.) -> list[dict]:
    """The same screen, but from this second on nobody sees this player."""
    for r in rows:
        if r['type'] == 'frame' and r['t'] >= after:
            r['creatures'] = [c for c in r['creatures'] if c['name'] != name]
    return rows


def both(tmp_path, a: list[dict], b: list[dict], offset: float = 0.):
    return hunt.convert([write(tmp_path / 'a.jsonl', a), write(tmp_path / 'b.jsonl', b)], offset)


def test_own_bars_that_were_read_between_the_pictures(tmp_path, run):
    """Another reader reads the own bars 5 times a second, not in the moments of the game window, and knows the points but not how many are full."""
    t, info = two(tmp_path)
    V = t['vitals']
    t['vitals'] = store.pick(V, V['entity'] != 1)
    row = lambda at, **k: {'t_ms': at, 'known_ms': at, 'source': 1, 'entity': 1, 'via': 'own_bar', 'conf': .9, **k}
    add(t, 'vitals', [row(at + (0 if at < 30_000 else 70), hp=18_000 + at // 200, mana=900) for at in range(70, 60_000, 200)])
    d = board_hunt.tables(t, info, lang='en')
    assert [f[7] for f in d['frames'][1:3]] == [[None, None, 18_002, None, 900, None, 0], [None, None, 18_004, None, 900, None, 0]] and all(f[7] for f in d['frames'][1:])
    q = run(d, {'t': 5.}, {'t': 5., 'view': 'me', 'tip': [54 * 7.5, 54 * 5.5]})
    s = q['shown'][0]
    assert s['own'][:2] == ['Health18,024 points', 'Mana900 points'] and s['all'][0][4:6] == ['18,024 points', '900 points'] and '18,024' in s['texts']
    assert next(k for k in s['party'] if k[0] == 'druid-1')[1:4] == ['18,024 points', '', '900 points'] and 'Health: 18,024 points' in q['shown'][1]['tip'][0]
    # the list of the party on the other screen has the percentage
    add(t, 'vitals', [{**row(at, hp_pct=87. if at % 5000 else None, mana_pct=55.), 'source': 2, 'via': 'party_list'} for at in range(170, 60_000, 500)])
    d = board_hunt.tables(t, info, lang='en')
    assert d['frames'][10][7] == [87, 55, 18_024, None, 900, None, br.FROM_LIST | 2 * br.FROM_LIST]
    s = run(d, {'t': 5.})['shown'][0]
    assert s['own'][:2] == ['Health87 % (from the party list), 18,024 points', 'Mana55 % (from the party list), 900 points']
    assert next(k for k in s['party'] if k[0] == 'druid-1')[1:4] == ['87 %', '87 %', '55 %']


def test_own_bars_that_are_read_less_often_than_the_pictures(tmp_path):
    """Every 2 s one value stays until the next one.  Every 10 s it stays for 2 s, and then nobody knows it."""
    for every, there in ((2000, 1.), (10_000, .25)):
        t, info = two(tmp_path)
        V = t['vitals']
        t['vitals'] = store.pick(V, (V['entity'] != 1) | (V['t_ms'] % every == 0) & (V['via'] == 'own_bar'))
        F = board_hunt.tables(t, info)['frames']
        assert sum(f[7] is not None for f in F) == pytest.approx(there * len(F), abs=.06 * len(F)) and F[3][7] == F[0][7] is not None and F[30][7] == (F[28][7] if every < 9000 else None)


def test_points_of_the_others_and_groups_between_the_pictures(tmp_path, run):
    t, info = two(tmp_path)
    for c in ('hp_pct', 'hp_max', 'mana_pct', 'mana_max'):
        t['vitals'][c][t['vitals']['entity'] == 2] = np.nan
    for c, v in (('hp', 21_000.), ('mana', 450.)):
        t['vitals'][c][t['vitals']['entity'] == 2] = v
    t['positions']['hp_pct'][t['positions']['entity'] == 2] = np.nan
    add(t, 'counters', [{'t_ms': at, 'known_ms': at, 'source': 1, 'panel': 'cooldowns', 'name': 'active groups', 'text': 'attack'} for at in range(170, 60_000, 500)])
    d = board_hunt.tables(t, info, lang='en')
    s = run(d, {'t': 5.})['shown'][0]
    assert next(k for k in s['party'] if k[0].startswith('knight-1'))[1:4] == ['21,000 points', '', '450 points'] and all(f[8] == 1 for f in d['frames'][1:])


# -- the same monster on two screens -----------------------------------------------------------------------------------------

def test_a_place_on_the_map_that_is_one_tile_wrong(tmp_path):
    """From second 20 on they do not see each other, and the places of the second screen are one tile too far in the east."""
    t, info = both(tmp_path, without(screen(D, 60., local=False), K, 20.), without(screen(K, 60., local=False), D, 20.))
    F = t['frames']
    F['x'][(F['source'] == 2) & (F['t_ms'] >= 20_000)] += 1
    d = board_hunt.tables(t, info, lang='en')
    assert re.search(r'(100|99)\s?% on the same tile', d['sentences'][1]), d['sentences'][1]
    for f in d['frames'][60:]:
        assert people(d, f)['knight-1'][:2] == [place(f[0])[2] - place(f[0])[0], place(f[0])[3] - place(f[0])[1]] and max(map(len, monsters(d, f).values())) == 1


def test_a_monster_that_one_screen_only_filled_in(tmp_path):
    """The own reader gives each monster a new number every 4 s, so no number of one screen belongs to one of the other for long."""
    a, b = screen(D, 60.), screen(K, 60.)
    for r in a:
        for c in r.get('creatures', ()):
            c['id'] += 1000 * int(r['t'] % 12 // 4) * (c['name'] != K)
    for r in b:                                                      # the other screen hides them for one picture
        for c in r.get('creatures', ()):
            if c['name'] != D and r['t'] % 12 in (1.5, 5.5, 9.5):
                c.update(seen=False, hp=None, fill='both')
    d = board_hunt.tables(*both(tmp_path, a, b), lang='en')
    true = lambda f, reach: {(p - place(f[0])[0], q - place(f[0])[1]) for _, p, q, _ in rats(f[0]) if abs(p - place(f[0])[reach]) <= 7}
    for f in d['frames']:
        M = monsters(d, f)
        assert max(map(len, M.values())) == 1 and {k[1:] for k in M} == true(f, 0) | true(f, 2), f[0]
        assert all(m[0][1] is not None and not m[0][2] & br.FILLED for k, m in M.items() if k[1:] in true(f, 0))


def test_what_the_other_screen_read_is_better_than_a_guess(tmp_path):
    """The own screen fills in a golem for some pictures, on a wrong tile and without health.  The other one reads it all the time."""
    a, b = screen(D, 60.), screen(K, 60.)
    for r in a:
        for c in r.get('creatures', ()):
            if c['name'] == 'Stone Golem' and r['t'] % 12 in (5., 5.5, 6.):
                c.update(seen=False, hp=None, fill='both', x=c['x'] - 1)
    d = board_hunt.tables(*both(tmp_path, a, b), lang='en')
    n = 0
    for f in d['frames']:
        M = monsters(d, f)
        assert max(map(len, M.values())) == 1, f[0]
        if f[0] % 12 in (5., 5.5, 6.):
            for k, p, q, hp in rats(f[0]):
                x, y = p - place(f[0])[0], q - place(f[0])[1]
                if k % 2 == 0 and abs(x) <= 7 and abs(p - place(f[0])[2]) <= 7:
                    (_, health, flag), = M['Stone Golem', x, y]
                    assert health == hp and flag & br.OTHER and not flag & br.FILLED
                    n += 1
    assert n >= 20


def test_a_guess_does_not_take_the_place_of_what_was_read(tmp_path):
    """The own reader keeps an old number of a rat as a guess on the tile where it reads the rat: the rat of the other screen is the one that was read."""
    a, b = screen(D, 30.), screen(K, 30.)
    for r in a:
        rat = next((c for c in r.get('creatures', ()) if c['name'] == 'Cave Rat'), None)
        if rat:
            r['creatures'].insert(0, {**rat, 'id': 9000, 'hp': None, 'seen': False, 'fill': 'both'})
    t, info = both(tmp_path, a, b)
    P = t['positions']
    t['positions'] = store.pick(P, np.argsort(P['obs'] == 'seen', kind='stable'))             # a table can have its rows in any order
    d = board_hunt.tables(t, info, lang='en')
    twice = [v for f in d['frames'] for v in monsters(d, f).values() if len(v) > 1]
    assert len(twice) > 30 and not any(k[2] & br.OTHER for v in twice for k in v)


def test_clocks_of_two_that_never_see_each_other(tmp_path):
    """Both places are on the map, so the screens could be joined with any offset: the monsters say if the clocks fit."""
    a, b = without(screen(D, 200., local=False), K), without(screen(K, 200., local=False), D)
    d = board_hunt.tables(*both(tmp_path, a, b), lang='en')
    assert all(f[11] == 1 for f in d['frames']) and re.search(r'100\s?% on the same tile', d['sentences'][1]) and 'could not be checked' not in d['sentences'][1]
    d = board_hunt.tables(*both(tmp_path, a, b, -8.), lang='en')
    assert d['screens'] == [] and not any(f[11] for f in d['frames']) and 'The clocks of the two sources do not fit' in d['sentences'][1]
    assert re.search(r'With its times 8.0 s later they would agree in 100\s?%', d['sentences'][1])
    d = board_hunt.tables(*both(tmp_path, a, b, 25.), lang='en')
    assert d['screens'] == [] and 'do not fit' in d['sentences'][1] and 'With its times' not in d['sentences'][1]
    for R in (b, a):                                                 # one of them has no monsters: the places stay, and the page says that nobody checked them
        t, info = both(tmp_path, a, b)
        P = t['positions']
        t['positions'] = store.pick(P, (P['source'] != 2 - (R is a)) | (P['entity'] < 3))
        d = board_hunt.tables(t, info, lang='en')
        assert all(f[11] == 1 for f in d['frames']) and 'If the clocks of the two sources fit could not be checked' in d['sentences'][1]
        assert 'on the same tile' not in d['sentences'][1]


# -- the page of a folder ----------------------------------------------------------------------------------------------------

def test_the_second_of_the_video_for_a_hunt_folder(tmp_path, run):
    """The hunt begins at second 7 of the video of the knight, so the field has 7 and is right for that file."""
    t, info = two(tmp_path)
    for lang, words in (('en', 'Second of the chosen file at time 0 of the hunt. The number that is there now is right for the video of this screen'),
                        ('pt', 'Segundo do arquivo escolhido no tempo 0 da hunt. O número que já está aí é o certo para o vídeo desta tela')):
        d = board_hunt.tables(t, info, lang=lang, screen='knight-1')
        s = board.page(d)
        assert words in s and 'id="offset" value="7"' in s and TEXT[lang]['offset'] not in s
    assert run(d, {'t': 20.}, {'t': 20., 'film': 7})['shown'][1]['film'] == pytest.approx(27, abs=.01)


def test_what_nobody_could_read_of_the_view(tmp_path, run):
    t, info = two(tmp_path)
    d = board_hunt.tables(t, info, lang='en')
    assert 'something else not read' not in board.page(d)
    t['coverage'] = store.pick(t['coverage'], t['coverage']['channel'] != 'monsters')          # else the other screen read them all the time
    line = lambda channel, a, b, state='not_read': {'source': 1, 'entity': None, 'channel': channel, 't0_ms': a, 't1_ms': b, 'state': state}
    add(t, 'coverage', [line('monsters', 10_000, 20_000), line('loot', 15_000, 30_000), line('xp_analyser Raw XP/h', 0, 60_000), line('death', 0, 60_000, 'read')])
    d = board_hunt.tables(t, info, lang='en')
    a, b, c = run(d, {'t': 5.}, {'t': 18.}, {'t': 25.})['shown']
    assert [k['unread'] for k in (a, b, c)] == ['Not read at this moment: xp analyser Raw XP/h.', 'Not read at this moment: monsters, loot, xp analyser Raw XP/h.',
                                                'Not read at this moment: loot, xp analyser Raw XP/h.']
    s = board.page(d)
    assert 'something else not read' in s and 'game window or monsters not read' in s


def test_no_areas_in_the_data(tmp_path):
    assert any('The areas of the spells' in s and 'not in the data' in s for s in board_hunt.tables(*two(tmp_path), lang='en')['sentences'])


# -- the list and the files --------------------------------------------------------------------------------------------------

def test_no_path_in_the_list(tmp_path, capsys):
    """The message of an error has the path, and a path can have names in it: it is for the console only."""
    home = tmp_path / 'Home of Some Person' / 'Some Channel 1'
    home.mkdir(parents=True)
    folder(home, two(tmp_path), 'good')
    for name, table in (('nopos', 'positions'), ('noevents', 'events')):
        shutil.copytree(home / 'good', home / name)
        for f in (home / name).glob(table + '*'):
            f.unlink()
    shutil.copytree(home / 'good', home / 'cell')
    L = (home / 'cell' / 'frames.csv').read_text('utf-8').splitlines()
    L[5] = L[5].replace(',', ',Q,', 1)
    (home / 'cell' / 'frames.csv').write_text('\n'.join(L), 'utf-8')
    shutil.copytree(home / 'good', home / 'packed')
    (home / 'packed' / 'frames.csv').unlink()
    (home / 'packed' / 'frames.parquet').write_bytes(b'PAR1xxxx')
    t, info = two(tmp_path)
    t['sources']['kind'][:] = 'game_log'
    folder(home, (t, info), 'novideo')
    (home / 'broken.jsonl').write_text('not json\nxx\n')
    for more, out in ([], 'a'), (['--anonymous'], 'b'), (['--screen', 'Some Stranger'], 'c'), (['--lang', 'pt'], 'd'):
        assert cli.main(['board', str(home), '-o', str(tmp_path / out), '--lang', 'en', *more]) == 1
        s, said = (tmp_path / out / 'index.html').read_text('utf-8'), capsys.readouterr().err
        for part in ('Some Person', 'Some Channel', 'Some Stranger', tmp_path.name, 'Errno', 'Error', *(k for k in tmp_path.parts if len(k) > 3)):
            assert part not in s, (out, part)
        assert said.count('tibia-vod:') == s.count(TEXT['pt' if out == 'd' else 'en']['i_failed'].split('{')[0]) >= 6 and 'Some Person' in said
    s = (tmp_path / 'a' / 'index.html').read_text('utf-8')
    assert s.count('a table is missing') == 2 and s.count('no screen has pictures') == 1 and s.count('damaged or not of this kind') == (3 if find_spec('pyarrow') else 2)
    assert 'no screen of this person' in (tmp_path / 'c' / 'index.html').read_text('utf-8')


def test_a_cell_that_is_no_number(tmp_path):
    h = folder(tmp_path, two(tmp_path))
    p = tmp_path / 'h' / 'positions.csv'
    head, *L = p.read_text('utf-8').splitlines()
    names = head.lstrip('\ufeff').split(',')
    for column, value, words in (('dx', '1,5"', 'is not a whole number'), ('t_ms', '', 'is not a whole number'), ('conf', 'high', 'is not a number'), ('entity', '9' * 30, 'too large')):
        row = L[6].split(',')
        row[names.index(column)] = '"' + value.replace('"', '""') + '"'
        p.write_text('\n'.join([head, *L[:6], ','.join(row), *L[7:]]), 'utf-8')
        with pytest.raises(ValueError, match=rf'positions\.csv, column {column}.*{words}') as e:
            board.build(h)
        assert 'row 8' in str(e.value) or 'too large' in words
    p.write_text('\n'.join([head, *L[:6], L[6] + ',1', *L[7:]]), 'utf-8')
    with pytest.raises(ValueError, match=r'positions\.csv, row 8: \d+ cells, but the table has \d+ columns'):
        board.build(h)
    p.write_text('\n'.join([head, *L, '', '']), 'utf-8')             # some programs write empty lines at the end
    assert len(board.build(h)['frames']) == 120


def test_a_folder_of_folders_with_readings(tmp_path, capsys):
    """The untouched data: one folder for each hunt, and in it one reading for each screen."""
    raw = tmp_path / 'raw'
    for h, n in (('h02', 2), ('h10', 1), ('h1', 1)):
        (raw / h).mkdir(parents=True)
        for k in range(n):
            write(raw / h / f'screen-{k + 1}.jsonl', Hunt(minutes=1).rows())
    (raw / 'pictures').mkdir()
    out = tmp_path / 'pages'
    assert cli.main(['board', str(raw), '-o', str(out), '--lang', 'en']) == 0
    assert re.findall(r'href="([^"]+)"', (out / 'index.html').read_text('utf-8')) == ['h1-screen-1.html', 'h02-screen-1.html', 'h02-screen-2.html', 'h10-screen-1.html']
    assert cli.main(['board', str(raw / 'h02'), str(raw / 'h10'), '-o', str(out / 'b')]) == 0        # the same names in two folders
    assert [k.name for k in sorted((out / 'b').iterdir())] == ['h02-screen-1.html', 'h02-screen-2.html', 'h10-screen-1.html', 'index.html']
    assert cli.main(['board', str(raw / 'pictures'), '-o', str(out / 'c')]) == 1 and 'in this folder is no hunt' in capsys.readouterr().err


def test_links_of_the_list(tmp_path):
    """A file name can have signs that mean something in an address, and one hunt can have another name in its folder."""
    (tmp_path / 'in').mkdir()
    for name in ('hunt #3', '100% loot', 'a & b', "c'd"):
        write(tmp_path / 'in' / f'{name}.jsonl', Hunt(minutes=1).rows())
    t, info = two(tmp_path)
    store.write(str(tmp_path / 'in' / 'z'), t, {**info, 'hunt': 'the cave'}, 'csv')
    assert cli.main(['board', str(tmp_path / 'in'), '-o', str(tmp_path / 'out'), '--lang', 'en']) == 0
    s = (tmp_path / 'out' / 'index.html').read_text('utf-8')
    L = [unquote(unescape(k)) for k in re.findall(r'href="([^"]+)"', s)]
    assert len(L) == 5 and all((tmp_path / 'out' / k).is_file() for k in L) and not re.search(r'href="[^"]*[#? ]', s)
    assert '>z</a><small> the cave</small>' in s and s.count('<small>') == 1
