"""The board: the rows of a small invented reading, a page that loads and sends nothing, and its script run by node with a fake canvas."""
import base64
import hashlib
import json
import re
import shutil
import subprocess
from collections import Counter
from pathlib import Path

import pytest

from synthetic import D, Hunt, K, file, frame, monster, write
from test_html import Page
from tibia_vod_reader import board, board_rows as br, cli, slots
from tibia_vod_reader.analysis.html import CSS
from tibia_vod_reader.board_text import STYLE, TEXT

HERE = Path(__file__).resolve().parent
SCRIPT = (HERE.parent / 'src' / 'tibia_vod_reader' / 'data' / 'board.js').read_text(encoding='utf-8')
player = lambda i, n, x, y, hp=90, **k: {**monster(i, x, y, hp, **k), 'name': n, 'kind': 'player'}
cast = lambda t, who, spell, x=0, y=0, **k: {'type': 'cast', 't': t, 'who': who, 'spell': spell, 'x': x, 'y': y, 'seen': 3, 'conf': .9, **k}
place = lambda x, y: {'position': {'x': 32000 + x, 'y': 31000 + y, 'z': 7, 'conf': .9, 'error': 1}, 'track': {'x': x, 'y': y}}


def scene() -> list[dict]:
    """Some seconds with everything that a reading can have, also the records that only newer readers write."""
    rats = lambda i: [monster(10, 3 - i, 1, [90, 80, 80, 55, 20][i]), monster(11, 3 - i, 0, 90, seen=i != 3), monster(12, 4 - i, 0, [100, 100, 100, 70, 60][i])]
    rows = []
    for i in range(5):                                               # he walks one tile to the east with each picture, so what stands moves to the west
        C = [player(1, K, 2, 0, 60 if i == 2 else 95), *rats(i)]
        if i == 1:
            C += [{**monster(20, -2, 2, 50), 'name': None, 'kind': 'unknown', 'name_from': 'part'}, {**monster(21, -3, 1, 100), 'name': 'Bone Imp', 'kind': 'summon'},
                  monster(22, -4, -4, None, single=True), monster(23, -5, -4, 40, conf=.3)]
        rows.append(frame(i / 2, C, **place(i, 0), groups=['attack'], party_list=[{'name': 'Some Kni...', 'hp': 95., 'mana': 50., 'conf': .9}, {'name': 'Some Monk', 'hp': 40., 'mana': 10., 'conf': .9}]))
    rows += [cast(.5, K, 'exori mas', 2), cast(1., D, f'exura sio "{K}"'), cast(1.5, D, 'exevo tera hur'), cast(1.5, K, 'exori gran', 2, conf=.3),
             {'type': 'result', 't': 1., 'who': D, 'spell': 'exura sio', 'target': K, 'on': [{'id': 1, 'x': 2, 'y': 0, 'hp0': 60, 'hp1': 95, 'value': 812, 'by': 'number'}], 'conf': .9},
             {'type': 'result', 't': 1.5, 'who': D, 'spell': 'exevo tera hur', 'dir': 'e', 'tiles': [[1, 0], [2, 0], [2, 1], [2, -1]], 'in_area': 3, 'struck': 2, 'damage': None,
              'on': [{'id': 10, 'x': 0, 'y': 1, 'hp0': 80, 'hp1': 55, 'value': None, 'by': 'bar'}, {'id': 12, 'x': 1, 'y': 0, 'hp0': 100, 'hp1': 70, 'value': 1234, 'by': 'bar'},
                                                                  {'id': 11, 'x': 0, 'y': 0, 'hp0': 80, 'hp1': 90, 'value': None, 'by': None}], 'conf': .8},
             {'type': 'result', 't': 2., 'who': D, 'spell': 'avalanche', 'tiles': [[0, 0]], 'in_area': 1, 'struck': 1, 'damage': 50, 'shared': True, 'on': []},
             {'type': 'target', 't': .5, 'id': 10}, {'type': 'attacker', 't': 1., 'id': 11}, {'type': 'target', 't': 2., 'id': None}, {'type': 'cut', 't': 2., 'conf': .9, 'why': ['clock']},
             {'type': 'use', 't': 1., 'item': 'mana potion', 'left': 94, 'count': 1, 'conf': .9}, {'type': 'equip', 't': 1., 'slot': 'ring', 'from': 1, 'to': 2, 'empty_before': False, 'empty_after': True},
             {'type': 'log', 't': 1.5, 'kind': 'hit', 'who': D, 'by': 'Cave Rat', 'value': 77, 'unit': 'hp'}, {'type': 'log', 't': 1.5, 'kind': 'xp', 'who': D, 'value': 5},
             {'type': 'log', 't': 1.5, 'kind': 'loot', 'who': None, 'by': 'Cave Rat', 'value': None, 'unit': None, 'what': '3 gold coins, a cheese'},
             {'type': 'message', 't': 1.5, 'text': 'You see Some Neighbour.', 'kind': 'other'},
             {'type': 'chat', 't': 1.5, 'time': '20:01', 'who': 'Some Monk', 'level': 100, 'text': 'exura gran tio', 'conf': .9}]
    order = {'frame': 0, 'cast': 2}
    return sorted(rows, key=lambda q: (q['t'], order.get(q['type'], 1)))


@pytest.fixture
def small(tmp_path):
    return lambda *more, **k: board.build(file(tmp_path, *sorted([*scene(), *more], key=lambda q: q['t'])), **k)


# -- the rows ---------------------------------------------------------------------------------------------------------------

def _named(d, row):
    """A creature row with its name, number and kind."""
    e = d['who'][row[0]]
    return (e[1], None if e[3] is None else d['names'][e[3]][0], e[2], *row[1:])


def test_a_picture(small):
    d = small()
    assert [f[0] for f in d['frames']] == [0, .5, 1, 1.5, 2] and d['map'] and d['names'][d['me']][0] == D
    f = d['frames'][1]
    assert f[1:9] == [.5, 0, 0, 32001, 31000, 7, [100, None, None, None, None, None, 0], 1]
    C = [_named(d, f[10][i:i + 5]) for i in range(0, len(f[10]), 5)]
    assert C[:4] == [(1, K, 1, 2, 0, 95, 0), (10, 'Cave Rat', 2, 2, 1, 80, 0), (11, 'Cave Rat', 2, 2, 0, 90, 0), (12, 'Cave Rat', 2, 3, 0, 100, 0)]
    assert C[4:] == [(20, None, 4, -2, 2, 50, br.PART), (21, 'Bone Imp', 3, -3, 1, 100, 0), (22, 'Cave Rat', 2, -4, -4, None, br.SINGLE), (23, 'Cave Rat', 2, -5, -4, 40, br.UNSURE)]
    assert [(d['names'][n][0], *v) for n, *v in f[9]] == [(K, 95, 50), ('Some Monk', 40, 10)]          # the name that the client cut is the known player
    assert _named(d, d['frames'][3][10][10:15])[-1] == br.FILLED


def test_actions_and_their_results(small):
    d = small()
    n = lambda k: None if k is None else d['names'][k][0]
    assert d['leader'] is None and [n(k) for k in d['members']] == [D, K, 'Some Monk'] and [(m[0], m[1], *map(n, m[2:3])) for m in d['marks'] if m[1] != 'c'] == []
    casts = [(a[0], n(a[2]), a[3], a[4], n(a[5]), *a[6:9]) for a in d['acts'] if a[1] == 'c']
    assert casts == [(.5, K, 'exori mas', 'attack', None, 2, 0, 1), (1, D, 'exura sio', 'healing', K, 0, 0, 1), (1.5, D, 'exevo tera hur', 'attack', None, 0, 0, 1),
                     (1.5, K, 'exori gran', 'attack', None, 2, 0, 0), (1.5, 'Some Monk', 'exura gran tio', 'healing', None, None, None, 2), (2, D, 'avalanche', 'attack', None, None, None, 1)]
    r = {a[3]: a[9] for a in d['acts'] if a[1] == 'c'}
    uid = {e[1]: e[0] for e in d['who']}
    assert r['exori mas'] is None and r['exura sio'][7] == [[uid[1], 2, 0, 60, 95, 812, 1, None]]
    assert r['exevo tera hur'] == ['e', .8, 3, 2, None, 0, [1, 0, 2, 0, 2, 1, 2, -1], [[uid[10], 0, 1, 80, 55, None, 2, None], [uid[12], 1, 0, 100, 70, 1234, 2, None], [uid[11], 0, 0, 80, 90, None, 0, None]], None]
    assert r['avalanche'][2:7] == [1, 1, 50, 1, [0, 0]]
    rat = [k for k, *_ in d['names']].index('Cave Rat')
    assert [a[1:] for a in d['acts'] if a[1] in 'uelm'] == [['u', 'mana potion', 94, 1, d['me']], ['e', 'ring', 0, 1, d['me']], ['l', 'hit', d['me'], rat, 77, None, 1, None],
                                                            ['l', 'xp', d['me'], None, 5, None, 1, None], ['l', 'loot', rat, None, None, None, 1, '3 gold coins, a cheese'],
                                                            ['m', 'You see Some Neighbour.', 'other']]
    assert d['target'] == [[.5, uid[10]], [2, None]] and d['attacker'] == [[1, uid[11]]] and d['cuts'] == [2] and not d['numbers']


def test_numbers_begin_again_in_each_part(tmp_path):
    rows = Hunt(minutes=1, layouts=2).rows()
    d = board.build(write(tmp_path / 'x.jsonl', rows))
    assert len({e[0] for e in d['who'] if e[1] == 2}) == 2           # the knight is number 2 in both parts, and is not followed from one to the other
    assert not [e for e in d['who'] if e[3] == d['me']]              # the own character is not among the creatures


def test_a_picture_without_the_bars_keeps_them(small):
    f = frame(2.2, **place(4, 0))
    del f['self']
    d = small(f, frame(4., **place(4, 0), self=None))
    assert d['frames'][5][7] == d['frames'][4][7] is not None and d['frames'][6][7] is None


def test_errors(tmp_path):
    with pytest.raises(ValueError, match='no pictures'):
        board.build(file(tmp_path))
    with pytest.raises(ValueError, match='missing or a wrong field'):
        board.build(file(tmp_path, frame(0.), {'type': 'cast', 't': 0., 'who': D}))


# -- the page ---------------------------------------------------------------------------------------------------------------

def test_nothing_is_loaded_or_sent(small):
    s = board.page(small())
    p = Page(re.sub(r'<script.*?</script>', '', s, flags=re.S))
    assert s.startswith('<!doctype html>') and s.rstrip().endswith('</html>') and 'http' not in s.replace('http-equiv', '') and 'url(' not in s and '@import' not in s
    assert not [a for _, a, _ in p.all for k in a if k in ('src', 'href', 'srcset', 'action') or k.startswith('on')]
    code = re.findall(r'<script>(.*?)</script>', s, re.S)
    rule = next(a['content'] for a, _ in p.find('meta') if 'http-equiv' in a)
    assert len(code) == 1 and f"'sha256-{base64.b64encode(hashlib.sha256(code[0].encode()).digest()).decode()}'" in rule
    assert "default-src 'none'" in rule and "media-src blob:" in rule and "form-action 'none'" in rule and 'connect-src' not in rule
    assert not re.search(r'fetch|XMLHttp|WebSocket|sendBeacon|EventSource|innerHTML|insertAdjacent|document\.write|\beval\b|import\(|localStorage|cookie', SCRIPT)
    assert '</script' not in SCRIPT and '<!--' not in SCRIPT
    assert 'toLocale' not in SCRIPT                                   # it makes a new formatter for each number: 86 ms for a picture instead of some 10


def test_both_languages(small):
    a, b = TEXT['en'], TEXT['pt']
    assert a.keys() == b.keys() and len(a['notes']) == len(b['notes']) and len(a['kinds']) == len(b['kinds'])
    for k in a:
        if isinstance(a[k], str):
            assert re.findall(r'\{\w+\}', a[k]) == re.findall(r'\{\w+\}', b[k]), k
    used = {*re.findall(r'\bT\.(\w+)', SCRIPT), *(k for k in re.findall(r"say\('(\w+)'", SCRIPT) if k != 'log_'), *(f'log_{k}' for k in ('hit', 'heal', 'mana', 'xp', 'loot', 'death', 'effect'))}
    assert len(used) > 30 and used <= a.keys() and {k for k in a if k.startswith('slot_')} == {f'slot_{k}' for k in slots.WORN}
    p = Page(re.sub(r'<script.*?</script>', '', board.page(small(lang='pt')), flags=re.S))
    assert p.find('html')[0][0]['lang'] == 'pt-BR' and p.find('h1')[0][1] == 'Tabuleiro de uma hunt gravada' and '{' not in p.find('main')[0][1]


def test_names_are_text(tmp_path):
    bad = 'Some </script><b>Knight</b>'
    s = board.page(board.build(write(tmp_path / 'x.jsonl', Hunt(minutes=1, knight=bad).rows())))
    assert s.count('</script>') == 2 and '<b>Knight' not in s
    assert bad in [n for n, *_ in json.loads(re.search(r'id="data">(.*?)</script>', s, re.S)[1])['names']]


def test_anonymous(tmp_path):
    rows = scene()
    rows[0]['creatures'] += [{**monster(30, 1, 1, 9), 'name': 'Some Stranger', 'kind': 'unknown'}]
    rows += [cast(2., D, 'hello Some Friend'), cast(2., 'Some Passer', 'exori'), frame(2.5, [monster(40, 1, 1, 9), monster(41, 1, 2, 9), {**monster(42, 1, 3, 9), 'name': 'Some Rogue'}], **place(4, 0))]
    p = file(tmp_path, *rows)
    for lang in ('en', 'pt'):
        d = board.build(p, anonymous=True, lang=lang)
        s = board.page(d)
        assert not re.search(r'Some (?!of)|Neighbour|Friend|Bone Imp|cheese|x\.jsonl', s[s.index('<body>'):]), lang
        shown = [n for n, *_ in d['names']]
        assert 'Cave Rat' in shown and {'en': 'player 1', 'pt': 'jogador 1'}[lang] in shown and {'en': 'other 1', 'pt': 'outro 1'}[lang] in shown
    assert board.build(p)['names'] != d['names'] and any(n == 'Some Rogue' for n, *_ in board.build(p)['names'])


def test_program(tmp_path, capsys):
    a = file(tmp_path, *scene())
    assert cli.main(['board', a, '--lang', 'en']) == 0 and capsys.readouterr().out.strip() == str(tmp_path / 'x.board.html')
    assert 'Board of a recorded hunt' in (tmp_path / 'x.board.html').read_text(encoding='utf-8')
    before = Path(a).read_bytes()
    assert cli.main(['board', a, '--out', a]) == 1 and Path(a).read_bytes() == before
    assert cli.main(['board', str(tmp_path / 'no.jsonl')]) == 1 and capsys.readouterr().err.count('\n') == 2
    assert cli.main(['board', a, '--start', '1', '--end', '1.5', '-o', str(tmp_path / 'y.html'), '--lang', 'pt']) == 0
    assert 'de 0:01 a 0:01' in (tmp_path / 'y.html').read_text(encoding='utf-8')


# -- the script -------------------------------------------------------------------------------------------------------------

@pytest.fixture
def run(tmp_path):
    """Page of these rows, looked at in these moments -> what it shows."""
    node = shutil.which('node')
    if not node:
        pytest.skip('node is not on this computer')

    def f(d: dict, *asked) -> dict:
        p = tmp_path / 'page.html'
        p.write_text(board.page(d), encoding='utf-8', newline='\n')
        r = subprocess.run([node, str(HERE / 'board_check.js'), str(p), json.dumps(asked)], capture_output=True, encoding='utf-8', timeout=100)
        assert r.returncode == 0, r.stderr[-2000:]
        return json.loads(r.stdout)
    return f


def test_what_the_board_shows(small, run):
    q = run(small(), {'t': .5}, {'t': 1.}, {'t': 1.5}, {'t': 2., 'labels': 'numbers'}, {'t': 2., 'labels': 'none'}, {'t': 1.5, 'view': 'map', 'labels': 'names'})
    a, b, c, numbers, none, fixed = q['shown']
    assert {'Cave', 'Rat', '80 %', '?', K, D, 'exori mas', '95', '100'} <= set(a['texts']) and a['dashed'] == ['2:1']     # the single sighting has dots
    assert '+812' in b['texts'] and 'exura sio' in b['texts'] and c['dashed'] == ['2:4']                # points of the heal; the hidden rat has dashes
    assert {'−25 %', '−1,234'} <= set(c['texts']) and '−10 %' not in c['texts']     # change of the bar, points when they were read, and nothing when nothing is known
    assert {'10', '11', '12'} <= set(numbers['texts']) and 'Cave' not in numbers['texts'] and not {'10', 'Cave', K, '95'} & set(none['texts'])
    assert fixed['count'] == 'picture 4 of 5' and fixed['kinds']['strokeRect'] == 2        # the frame of the game, and the target
    acts = [k[1] for k in c['acts']]
    assert acts[0].endswith('Some Monk exura gran tio only in the chat') and f'0:01.5{K} exori gran unsure' in acts
    assert any(k.endswith(f'{D} exevo tera hur 3 in the area, 2 with a sign of a hit (bar or number); damage not read; to the east') for k in acts)
    assert f'0:01.0{D} exura sio → {K} health 60 to 95 %, +812' in acts and f'0:01.0{D} takes off: ring' in acts and f'0:01.5Cave Rat hits {D}: 77' in acts and '0:01.5Cave Rat loot: 3 gold coins, a cheese' in acts
    assert any('avalanche 1 in the area, 1 with a sign of a hit (bar or number); 50 damage; together with another spell' in k[1] for k in numbers['acts'])
    assert [k[0] for k in c['acts'] if 'exura sio' in k[1]] == ['now'] and [k[0] for k in numbers['acts'] if 'exura sio' in k[1]] == ['']     # the turn of a heal is 1 s
    rows = a['all']
    assert rows[0] == ['', D, 'own character', '0, 0', '100 %', '', 'read'] and rows[1] == ['1', K, 'player', '+2, 0', '95 %', '50 %', 'read']
    assert ['', 'Some Monk', 'player', 'not in the picture', '40 %', '10 %', 'party list'] in rows and ['22', 'Cave Rat', 'monster', '−4, −4', 'not read', '', 'seen in one picture only'] in rows
    assert ['20', '?', 'not known', '−2, +2', '50 %', '', 'read; name from a part of its letters'] in rows
    assert a['own'] == ['Health100 %', 'Mananot read', 'Place (x, y, floor): 32001, 31000, 7', 'Cooldown groups: attackhealingsupport']


def test_a_heal_of_many(tmp_path, run):
    """One of them is out of the picture: only the list can show it.  The own character has no number."""
    row = lambda n, x, a, b, by, **k: {'id': None, 'x': x, 'y': None if x is None else 0, 'hp0': a, 'hp1': b, 'value': None, 'by': by, 'name': n, **k}
    rows = [frame(0., [player(1, K, 2, 0, 50)]), frame(.5, [player(1, K, 2, 0, 90)]), cast(.5, D, 'exura gran mas res'),
            {'type': 'result', 't': .5, 'who': D, 'spell': 'exura gran mas res', 'target': None, 'tiles': [[0, 0], [1, 0], [2, 0]], 'in_area': 3, 'struck': 2, 'damage': None, 'conf': .9,
             'on': [row(D, 0, 70, 100, 'bar'), row(K, 2, 50, 90, 'number', value=640), row('Some Monk', None, 30, 80, None)]},
            {'type': 'use', 't': .5, 'item': 'Avalanche Runes', 'left': 90, 'count': 1}, {'type': 'result', 't': .5, 'who': D, 'spell': 'avalanche rune', 'on': [], 'tiles': None}]
    q = run(board.build(file(tmp_path, *rows)), {'t': .5})['shown'][0]
    assert {'+30 %', '+640'} <= set(q['texts']) and '+50 %' not in q['texts']
    assert any(k[1].endswith(f'{D}: health 70 to 100 %; {K}: health 50 to 90 %, +640; Some Monk: health 30 to 80 %') for k in q['acts'])
    d = board.build(file(tmp_path, *rows), anonymous=True)
    assert 'avalanche rune' in [a[3] for a in d['acts'] if a[1] == 'c'] and not re.search('Some ', json.dumps(d))


def test_marks_of_target_and_tooltip(small, run):
    q = run(small(), {'t': 1.}, {'t': 2.}, {'t': 1., 'tip': [54 * 9.5, 54 * 5.5]}, {'t': 1., 'tip': [54 * .5, 54 * .5]})
    assert q['shown'][0]['kinds']['strokeRect'] == 1 and 'strokeRect' not in q['shown'][1]['kinds']
    tip = q['shown'][2]['tip']
    assert K in tip[0] and 'Health: 60 %' in tip[0] and tip[-1] == 'Tile +2, 0 (32004, 31000, 7)' and q['shown'][3]['tip'] is None


def test_an_area_stays_on_its_tiles(small, run):
    """Half a second later he is one tile further: the area is drawn one tile to the west."""
    q = run(small(), {'t': 1.5, 'ops': 1}, {'t': 2., 'ops': 1})
    first, second = q['shown']

    def tiles(ops, alpha):
        out, path = set(), None
        for k, v, s in ops:
            if k == 'moveTo':
                path = v
            elif k == 'fill' and s['globalAlpha'] == alpha and s['fillStyle'] == '#f47230':
                out.add((round(path[0] // 54) - 7, round(path[1] // 54) - 5))
        return out
    assert tiles(first['ops'], .34) == {(1, 0), (2, 0), (2, 1), (2, -1)} and tiles(second['ops'], .16) == {(0, 0), (1, 0), (1, 1), (1, -1)}
    assert tiles(second['ops'], .34) == {(0, 0)}                      # the rune of this picture


def test_play_alone_and_with_the_video(tmp_path, run):
    q = run(board.build(write(tmp_path / 'x.jsonl', Hunt(minutes=2, gap=(20., 40.)).rows()), lang='en'), {'t': 19.5}, {'t': 25.}, {'t': 90.}, {'t': 90., 'view': 'map'})
    assert q['holes'] == [[20, 40]]
    a, hole, *_ = q['shown']
    assert a['count'] == hole['count'] == 'picture 40 of 200' and 'The client was not visible' in hole['texts'] and 'The client was not visible' not in a['texts']
    p = q['play']
    assert p['alone'] == p['paused'] == '0:10.0 / 2:00' and (p['next'], p['back']) == ('0:10.5 / 2:00', '0:09.5 / 2:00')
    assert p['there'] == pytest.approx(9.5, abs=.01) and p['later'] == pytest.approx(39.5, abs=.01)      # the offset moves the video, not the board
    assert p['both'][0] == '0:19.5 / 2:00' and p['both'][1] == pytest.approx(49.5, abs=.05) and p['both'][2] == 'Pause'       # 5 s with double speed
    assert p['stopped'] == 'Play' and p['sought'] == '0:02.0 / 2:00'


def test_without_a_place(tmp_path, run):
    rows = [frame(i / 2, [monster(1, i % 3, 0, 50)]) for i in range(4)]
    for r in rows:
        del r['track']
    rows[2]['creatures'] = []
    q = run(board.build(file(tmp_path, *rows)), {'t': 1.}, {'t': 1.5, 'view': 'map'})
    assert len(q['shown']) == 2


def late(rows: list[dict], by: float) -> list[dict]:
    """The same reading from a later part of its file."""
    return [{**r, 't': r['t'] + by, **{k: r[k] + by for k in ('start', 'end') if k in r}} for r in rows]


def test_the_offset_is_second_0_of_the_file(tmp_path, run):
    """A reading from second 300 to 310 of a file: with that file the field stays 0, and with a copy that has 1000 s before it the field is 1000."""
    p = write(tmp_path / 'x.jsonl', late(Hunt(minutes=1).rows(), 300))
    q = run(board.build(p, lang='en'), {'t': 304.}, {'t': 304., 'film': 0}, {'t': 304., 'film': 1000}, {'t': 304., 'film': .25})
    assert [round(k['film'], 2) for k in q['shown'][1:]] == [304, 1304, 304.25] and all(k['time'].startswith('5:04.0') for k in q['shown'])
    s = board.page(board.build(p, lang='en'))
    assert 'Second 0 of the file that was read is this second of the chosen file (0 for the same file)' in s and 'id="offset" value="0" step="0.05"' in s


def test_every_attacker_is_marked_and_only_for_a_moment(tmp_path, run):
    rats = [monster(10 + k, k + 1, 0, 90) for k in range(3)]
    rows = [frame(i / 2, rats) for i in range(20)] + [{'type': 'attacker', 't': 1., 'id': k} for k in (10, 11)]
    a, b = run(board.build(file(tmp_path, *sorted(rows, key=lambda r: r['t'])), lang='en'), {'t': 1., 'ops': 1}, {'t': 6., 'ops': 1})['shown']
    corners = lambda q: sum(o[0] == 'lineTo' for o in q['ops'] if o[2]['strokeStyle'] == '#191919' and o[2]['lineWidth'] == 2)
    assert corners(a) == 2 * 8 and corners(b) == 0
    assert [k[1] for k in a['acts']] == [f'0:01.0Cave Rat 11 attacks {D}', f'0:01.0Cave Rat 10 attacks {D}']


def test_an_area_without_readable_bars(tmp_path, run):
    result = lambda t, **k: {'type': 'result', 't': t, 'who': D, 'spell': 'exevo gran mas tera', 'on': [], 'tiles': None, 'damage': None, **k}
    rows = [frame(0.), frame(.5), cast(.5, D, 'exevo gran mas tera'), result(.5, in_area=4, struck=None), frame(1.), result(1., in_area=4, struck=0), frame(1.5), result(1.5, in_area=None, struck=1)]
    acts = [k[1] for k in run(board.build(file(tmp_path, *rows), lang='en'), {'t': 1.5})['shown'][0]['acts']]
    assert [k.split('tera ')[1] for k in acts] == ['1 with a sign of a hit; damage not read', '4 in the area, 0 with a sign of a hit (bar or number)', '4 in the area, bars not read']


def test_a_number_stands_where_it_was_read(tmp_path, run):
    """Newer readers give the place of a number with parts of a tile, older ones the tile of the creature."""
    number = lambda v, **k: {'type': 'number', 't': 1., 'kind': 'damage', 'value': v, 'conf': .9, **k}
    d = board.build(file(tmp_path, *(frame(i / 2, [monster(1, 2, 1, 50)]) for i in range(3)), number(111, at=[2.4, .25]), number(222, x=2, y=1)), lang='en')
    q = run(d, {'t': 1., 'ops': 1})['shown'][0]
    at = {o[1][0]: o[1][1:] for o in q['ops'] if o[0] == 'fillText'}
    assert at['111'] == [round(54 * (7 + 2.4 + .5), 3), round(54 * (5 + .25 + .5), 3)] and at['222'][0] == 54 * 9.5 and at['222'][1] < 54 * 6.5


def test_a_creature_that_was_not_seen_again(tmp_path, run):
    """It is read at 0 and 0.5 s, and then kept for 1.5 s although nobody knows if it is still there."""
    gone = lambda n: monster(10, 1, 0, 40, seen=False, fill='past', since=n / 2, conf=.4)
    there = monster(12, 3, 0, 80)
    rows = [frame(0., [monster(10, 1, 0, 40), there]), frame(.5, [monster(10, 1, 0, 40), there]), *(frame(.5 + n / 2, [gone(n), there]) for n in (1, 2, 3)), frame(2.5, [there]),
            frame(3., [{**there, 'seen': False, 'fill': 'both', 'conf': .4}]), frame(3.5, [there])]
    d = board.build(file(tmp_path, *rows), lang='en')
    q = run(d, {'t': .5, 'ops': 1}, {'t': 1., 'ops': 1}, {'t': 3.}, {'t': 1., 'tip': [54 * 8.5, 54 * 5.5]})
    a, b, c, tip = q['shown']
    assert not a['dashed'] and not b['dashed'] and c['dashed'] == ['2:4']                    # dashes are only for what was there before and after
    cross = lambda k: sum(o[0] == 'stroke' and o[2]['strokeStyle'] == '#666' and o[2]['lineWidth'] == 2 for o in k['ops'])
    assert cross(a) == 0 and cross(b) == 2                                                   # the cross is at the last place where it was read, and comes at once
    how = {k[0]: k[-1] for k in b['all']}
    assert how['10'] == 'not seen again, last read 0.5 s ago' and how['12'] == 'read' and {k[0]: k[-1] for k in c['all']}['12'] == 'hidden, filled in, last read 0.5 s ago'
    assert 'not seen again, last read 0.5 s ago' in tip['tip'][0] and b['species'] == 'Monsters in this picture: 1. 1 Cave Rat'
    assert q['strip'] == [2, 2, 1, 1, 1, 1, 1, 1]                                            # the grey area counts what was read or was there before and after


def test_no_name_of_a_stranger_that_was_read_twice(tmp_path):
    """The track of a stranger broke, so one picture has him twice: once read and once filled in, or seen in one picture only."""
    for more in ({'seen': False}, {'single': True}, {'conf': .3}):
        twice = [{**monster(50, 1, 1, 90, **more), 'name': 'Some Stranger'}, {**monster(51, 2, 1, 90), 'name': 'Some Stranger'}]
        s = board.page(board.build(file(tmp_path, frame(0., [monster(1, 3, 3, 90), monster(2, 4, 3, 90), *twice])), anonymous=True))
        assert 'Some Stranger' not in s and 'Cave Rat' in s, more


def test_the_name_of_a_page_without_names(tmp_path, capsys):
    p = write(tmp_path / 'Some Druid hunt.jsonl', Hunt(minutes=1).rows())
    for name in ('reading.board.html', 'reading-2.board.html'):      # an existing page stays
        assert cli.main(['board', p, '--anonymous']) == 0 and capsys.readouterr().out.strip() == str(tmp_path / name)
    assert not [k.name for k in tmp_path.iterdir() if 'Some' in k.name and k.name != 'Some Druid hunt.jsonl']


def test_a_window_that_was_not_read_is_not_an_empty_one(tmp_path, run):
    blind = frame(.5)
    del blind['creatures']
    d = board.build(file(tmp_path, frame(0., [monster(1, 1, 0, 9)]), blind, frame(1.)), lang='en')
    q = run(d, {'t': .5}, {'t': 1.})
    a, b = q['shown']
    assert [f[10] for f in d['frames']][1:] == [None, []] and 'The game window was not read' in a['texts'] and 'The game window was not read' not in b['texts']
    assert a['all'][1][1] == a['species'] == 'The game window was not read' and len(b['all']) == 1 and q['strip'] == [1, None, 0]


def test_a_video_of_another_shape(tmp_path, run):
    d = board.build(file(tmp_path, frame(0.), frame(.5), video={'width': 1920, 'height': 1010, 'duration': 600}), lang='en')
    assert run(d)['note'].startswith('This file (10:00, 1920 x 1080) does not look like the video of the reading (10:00, 1920 x 1010).')


def test_text_of_the_first_row_stays_on_the_board(tmp_path, run):
    q = run(board.build(file(tmp_path, frame(0., [player(1, K, 0, -5)]), cast(0., K, 'exori', 0, -5), frame(.5, [player(1, K, 0, -5)]))), {'t': 0., 'ops': 1})['shown'][0]
    assert {o[1][0]: o[1][2] for o in q['ops'] if o[0] == 'fillText'}[K] >= 6 and all(o[1][2] >= 6 for o in q['ops'] if o[0] == 'fillText')


def test_a_heal_between_two_pictures_and_the_creature_of_a_strike(tmp_path, run):
    C = [player(1, K, 3, 0), monster(10, 1, 0, 50), monster(11, 2, 0, 50)]
    rows = [frame(0., C), cast(.1, D, f'exura sio "{K}"'), cast(.2, D, 'exori frigo'), {'type': 'result', 't': .2, 'who': D, 'spell': 'exori frigo', 'target': 11, 'in_area': 1, 'struck': 1, 'on': []},
            frame(.5, C), frame(1., C)]
    a, b = run(board.build(file(tmp_path, *rows), lang='en'), {'t': .5, 'ops': 1}, {'t': 1., 'ops': 1})['shown']
    lines = lambda q: sum(o[0] == 'stroke' and o[2]['lineWidth'] == 2.5 and o[2]['strokeStyle'] == '#00b894' for o in q['ops'])
    ring = lambda q: sum(o[0] == 'stroke' and o[2]['strokeStyle'] == '#f47230' and o[2]['lineWidth'] == 1.5 for o in q['ops'])
    assert (lines(a), lines(b)) == (2, 0) and (ring(a), ring(b)) == (1, 0)                   # the line and the ring at the target, in the first picture after it
    assert any('exori frigo → Cave Rat 11 1 in the area' in k[1] for k in a['acts'])


def full(**k) -> list[dict]:
    """An invented hunt with 23 creatures in the middle picture, more than a real one has, and a result with 37 tiles and 9 creatures for each spell."""
    rows = Hunt(**k).rows()
    tiles, more = [[a, b] for a in range(-3, 4) for b in range(-3, 4) if abs(a) + abs(b) < 5], []
    for i, r in enumerate(rows):
        if r['type'] == 'frame':
            r['creatures'] += [monster(1000 + k + i // 40 * 20, k % 7 - 3, k // 7 - 1, 100 - i % 40) for k in range(18)]
        elif r['type'] == 'cast':
            on = [{'id': 1000 + k + i // 40 * 20, 'x': k % 7 - 3, 'y': k // 7 - 1, 'hp0': 71.4, 'hp1': 64.3, 'value': 1234 + k, 'by': 'number'} for k in range(9)]
            more.append({'type': 'result', 't': r['t'], 'who': r['who'], 'spell': r['spell'], 'dir': None, 'tiles': tiles, 'in_area': 9, 'struck': 9, 'damage': 11142, 'on': on, 'conf': .8})
    return [*rows[:-1], *more, rows[-1]]


def test_fifteen_minutes_are_small_and_open_fast(tmp_path, run):
    d = board.build(write(tmp_path / 'x.jsonl', full(minutes=15)))
    q = run(d)
    assert len(board.page(d).encode()) < 2.5e6 and q['frames'] == 1800 and q['opened'] < 2000


# -- colours, size and place of the view, and addresses -----------------------------------------------------------------------

COLOUR = {k: v for style in (CSS, STYLE) for k, v in re.findall(r'--([a-z]+): ?(#[0-9a-f]{3,6})', style.split('@media')[0])}


def test_each_species_has_a_colour_and_a_bar_shows_its_value(tmp_path, run):
    names = ['Stone Golem', 'Cave Rat', 'Bone Imp', 'Moss Toad', 'Salt Crab', 'Ash Moth', 'Rare Newt', 'Rare Newt']
    rows = [frame(i / 2, [{**monster(10 + k, k - 3, 1, [90, 45, 10, None][k % 4]), 'name': n} for k, n in enumerate(names) if k < 6 or i == 0]) for i in range(4)]
    d = board.build(file(tmp_path, *rows), lang='en')
    assert [d['names'][n][0] for n in d['species']] == names[:6]     # most rows first; the seventh has the colour of the others
    a, *_ = run(d, {'t': 0., 'ops': 1})['shown']
    used = {o[2]['strokeStyle'] for o in a['ops'] if o[0] == 'stroke'}
    assert {COLOUR['s' + k] for k in 'abcdef'} | {COLOUR['monster']} <= used and len({COLOUR['s' + k] for k in 'abcdef'}) == 6
    bars = [o[2]['fillStyle'] for o in a['ops'] if o[0] == 'fillRect' and round(o[1][3], 2) == round(54 * .09, 2) and o[2]['fillStyle'] not in (COLOUR['grid'], COLOUR['card'])]
    assert Counter(bars) == {COLOUR['well']: 3, COLOUR['hurt']: 2, COLOUR['health']: 2}                # 90, 45 and 10 %, the own bar, and no colour without a value
    assert sorted(filter(None, a['dots'])) == [f'var(--s{k})' for k in 'abcdef'] and len(a['dots']) == 7
    s = board.page(d)
    keys = s[s.index('class="keys"'):s.index('</p>', s.index('class="keys"'))]
    assert all(f'--k:var(--s{k})"></i>{n}<' in keys for k, n in zip('abcdef', names)) and 'other monsters' in keys and '60 % or more' in keys
    assert 'other monsters' not in board.page(board.build(file(tmp_path, *rows[1:]), lang='en')).split('id="film"')[0].split('class="keys"')[1]


def test_size_and_place_of_the_view(small, run):
    """The board of the test is 810 x 594: 54 for a tile of the game window, and its middle is 405, 297."""
    q = run(small(), {'t': 1., 'ops': 1}, {'t': 1., 'ops': 1, 'press': 'zoom_in'}, {'t': 1., 'ops': 1, 'mouse': [['wheel', 405 + 108, 297, -1]]},
            {'t': 1., 'ops': 1, 'mouse': [['down', 400, 300], ['move', 454, 300], ['up', 454, 300], ['click', 454, 300]]},
            {'t': 1., 'ops': 1, 'mouse': [['down', 513, 297], ['move', 515, 298], ['up', 515, 298], ['click', 515, 298]]},
            {'t': 1., 'ops': 1, 'mouse': [['down', 305, 297, 1], ['down', 505, 297, 2], ['move', 205, 297, 1], ['move', 605, 297, 2]]}, {'t': 1., 'ops': 1})['shown']

    def at(k: int) -> tuple[float, float, float]:
        """Place of the name of the knight, who is 2 tiles in the east, and the size of his circle."""
        ops = q[k]['ops']
        x = next(o[1][1] for o in ops if o[0] == 'fillText' and o[1][0] == K)
        r = max(o[1][2] for o in ops if o[0] == 'arc' and abs(o[1][0] - x) < .01 and o[2]['fillStyle'])
        return round(x, 1), round(r / .48, 1)
    size = lambda k: round(max(o[1][2] for o in q[k]['ops'] if o[0] == 'fillRect' and o[2]['globalAlpha'] == .06), 1)
    assert at(0)[0] == 513 and size(0) == 54
    assert size(1) == 67.5 and at(1)[0] == 540                       # larger, from the middle
    assert size(2) == 62.1 and at(2)[0] == 513                       # the wheel keeps the tile under the mouse
    assert size(3) == 54 and at(3)[0] == 567 and not any(o[2]['lineWidth'] == 2.5 and o[2]['strokeStyle'] == COLOUR['ink'] for o in q[3]['ops'])      # moved, and nobody chosen
    assert at(4)[0] == 513 and any(o[2]['lineWidth'] == 2.5 and o[2]['strokeStyle'] == COLOUR['ink'] for o in q[4]['ops'])                            # an unsteady click still chooses
    assert size(5) == 108 and at(5)[0] == 405 + 2 * 108              # two fingers: twice as far, twice as large
    assert at(6)[0] == 513 and size(6) == 54                         # "1:1" goes back


def test_the_whole_floor(tmp_path, run):
    """He walks 100 tiles.  One picture has a wrong place far away, and the view does not grow for it."""
    rows = [frame(i / 2, [player(1, K, 2, 0)], **place(i if i != 50 else 5000, 0)) for i in range(100)]
    a, b, far = run(board.build(file(tmp_path, *rows), lang='en'), {'t': 5., 'view': 'whole', 'ops': 1}, {'t': 45., 'view': 'whole', 'ops': 1}, {'t': 25., 'view': 'whole', 'ops': 1})['shown']
    dark = lambda q: [o[1] for o in q['ops'] if o[0] == 'fillRect' and o[2]['globalAlpha'] == .06]
    assert len(dark(a)) == len(dark(b)) == 102 and dark(a)[0][2] == pytest.approx(810 / 104, abs=.01) and len(dark(far)) == 2
    name = lambda q: next(o[1][1] for o in q['ops'] if o[0] == 'fillText' and o[1][0] == K)
    assert name(b) - name(a) == pytest.approx(80 * 810 / 104, abs=.1) and min(x for x, *_ in dark(a)) > 0 and max(x + w for x, _, w, _ in dark(a)) < 810


def test_an_address_for_a_moment(small, run):
    d = small()
    q = run(d, {'hash': '#t=1.5', 't': .5}, {'t': 0., 'goto': '#t=1'}, {'t': 0., 'goto': '#t=900'}, {'t': 0., 'goto': '#x'})
    assert q['first'] == '0:01.5 / 0:02' and q['shown'][0]['link'] == '#t=0.5' and [k['time'].split(' ')[0] for k in q['shown'][1:]] == ['0:01.0', '0:02.0', '0:00.0']
    assert run(d)['first'].startswith('0:00.0')
    d['marks'] = [[1.5, 'x', 2.]]
    assert run(d, {'t': 0.})['shown'][0]['links'] == ['#t=1.5']
