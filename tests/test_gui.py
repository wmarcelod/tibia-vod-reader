"""The parts of the window that work without a window."""
import json
import os
import re

import pytest

from tibia_vod_reader import cli, gui


def test_every_text_is_in_both_languages():
    a, b = gui.TEXT['en'], gui.TEXT['pt']
    assert a.keys() == b.keys()
    for k in a:
        assert re.findall(r'\{\d\}', a[k]) == re.findall(r'\{\d\}', b[k]), k


def test_the_command_line_accepts_the_arguments_of_the_window():
    p = cli._parser()
    a = p.parse_args(gui.arguments('run', 'hunt.mp4', 'out', 60., 90.5, 'Some Knight', False, 3))
    assert (a.cmd, a.start, a.end, a.me, a.no_client, a.jobs, a.numbers) == ('run', 60., 90.5, 'Some Knight', True, 3, False)
    assert p.parse_args(gui.arguments('run', 'hunt.mp4', 'out', numbers=True)).numbers
    assert a.out.endswith('hunt_60-90.jsonl')
    a = p.parse_args(gui.arguments('run', 'hunt.mp4', 'out', layout='x.json'))
    assert (a.cmd, a.layout, a.start, a.no_client) == ('read', 'x.json', None, False)
    a = p.parse_args(gui.arguments('layout', 'https://www.twitch.tv/videos/1', 'out', 60., 90.))
    assert (a.cmd, a.dir, a.out) == ('layout', 'out', None)
    assert p.parse_args(gui.arguments('layout', 'hunt.mp4', 'out')).out.endswith('hunt.layout.json')


def test_a_correction_on_the_command_line():
    p = cli._parser()
    a = p.parse_args(gui.fix_arguments('hunt.mp4', 'out', 60., 90., 'x.layout.json', 2, 'minimap', (-3., 4., 100., 120.26)))
    assert (a.cmd, a.layout, a.screen, a.part, a.box, a.none, a.exact, a.start, a.out) == ('fix', 'x.layout.json', 2, 'minimap', (-3., 4., 100., 120.3), False, False, 60., None)
    a = p.parse_args(gui.fix_arguments('hunt.mp4', 'out', None, None, 'x.json', 1, 'chat', None))
    assert a.none and a.box is None
    assert p.parse_args(gui.fix_arguments('hunt.mp4', 'out', None, None, 'x.json', 1, 'chat', (0, 0, 9, 9), False)).exact
    assert {k for k in gui.FIXABLE} <= gui.TEXT['pt'].keys()


def test_analyse_arguments():
    p = cli._parser()
    a = p.parse_args(gui.analyse_arguments(['v/my hunt.jsonl'], 'pt'))
    assert (a.cmd, a.files, a.html, a.lang, a.json, a.anonymous) == ('analyse', ['v/my hunt.jsonl'], 'v/my hunt.report.html', 'pt', None, False)
    a = p.parse_args(gui.analyse_arguments(['v/a.b.jsonl', 'w/c.jsonl'], 'en'))
    assert (a.files, a.html) == (['v/a.b.jsonl', 'w/c.jsonl'], 'v/a.b.comparison.html')
    a = p.parse_args(gui.tables_arguments('v/my hunt.jsonl'))
    assert (a.cmd, a.files, a.out, a.csv, a.anonymous) == ('tables', ['v/my hunt.jsonl'], None, True, False)


class Fields:
    """The window without a window: only what the choice of the result file needs."""
    fields, results, tr = gui.App.fields, gui.App.results, gui.TEXT['en']
    result = result_of = None

    def __init__(self, **k):
        for n in ('video', 'from', 'to', 'folder'):
            setattr(self, f'v_{n}', type('V', (), {'get': lambda _, v=k.get(n, ''): v})())


def test_which_result_is_analysed(tmp_path, monkeypatch):
    """The file that belongs to the fields, or the files that the person chooses."""
    dialog = pytest.importorskip('tkinter.filedialog')
    asked = []
    monkeypatch.setattr(dialog, 'askopenfilenames', lambda **k: asked.append(k) or ('x/a.jsonl', 'x/b.jsonl'))
    d, chosen = str(tmp_path), [os.path.normpath(p) for p in ('x/a.jsonl', 'x/b.jsonl')]
    (tmp_path / 'my_hunt.jsonl').write_text('')
    (tmp_path / 'my_hunt_60-90.jsonl').write_text('')
    get = lambda **k: Fields(folder=d, **k).results()
    assert get(video='C:/not here any more/my_hunt.mp4') == [os.path.join(d, 'my_hunt.jsonl')] and not asked
    assert get(video='my_hunt.mp4', **{'from': '1:00', 'to': '1:30'}) == [os.path.join(d, 'my_hunt_60-90.jsonl')] and not asked
    v = {'video': 'my_hunt.mp4'}
    for k in ({}, v | {'from': 'x'}, v | {'to': '0:10'}, {'video': 'other.mp4'}, {'video': 'https://www.twitch.tv/videos/1'}):
        n = len(asked)
        assert get(**k) == chosen and len(asked) == n + 1 and asked[-1]['initialdir'] == d
    f = Fields(folder=d, video='https://www.twitch.tv/videos/1')     # an address: the name of its file is known only after the reading
    f.result, f.result_of = str(tmp_path / 'my_hunt.jsonl'), f.fields()
    assert f.results() == f.results(several=False) == [f.result]
    monkeypatch.setattr(dialog, 'askopenfilename', lambda **k: 'x/c.jsonl')
    assert Fields(folder=d).results(several=False) == [os.path.normpath('x/c.jsonl')]
    monkeypatch.setattr(dialog, 'askopenfilename', lambda **k: '')
    assert Fields(folder=d).results(several=False) == []             # the person closed the window


def test_messages_become_progress():
    assert gui.progress('looking for the parts of the screen ...', 0., 60.) == ('looking', (), None)
    assert gui.progress('part 1 of 2: 0-60 s, learning names ...', 0., 60.) == ('learning', ('1', '2'), None)
    k, v, done = gui.progress('  40 / 70 s   (0.50 x real time)', 10., 70.)
    assert k == 'reading' and v == ('0:30', '1:00', 60.) and done == .5
    assert gui.progress('video: 1920x1080, 60 fps, 68 s', 0., None) is None


def test_known_errors_are_translated():
    tr = gui.TEXT['pt']
    assert gui.error_text(['a', 'tibia-vod: no game client was found in this video'], tr) == tr['no_client']
    assert gui.error_text(['tibia-vod: ffprobe was not found. Install ffmpeg and put it on the PATH.'], tr) == tr['no_ffmpeg']
    assert gui.error_text(['tibia-vod: something else'], tr) == 'something else'


def test_summary_of_a_result(tmp_path):
    parts = dict.fromkeys(('game_window', 'minimap', 'chat'), True)
    rec = [{'type': 'meta', 't': 0, 'start': 0, 'end': 65}, {'type': 'layout', 't': 0, 'me': 'Aya', 'players': ['Aya', 'Bo'], 'available': {**parts, 'chat': False}},
           {'type': 'frame', 't': 0, 'self': {'hp_pct': 80.}, 'creatures': [{'name': 'Rat', 'kind': 'monster'}, {'name': 'Bo', 'kind': 'player'}]},
           {'type': 'frame', 't': 1, 'self': None}, {'type': 'cast', 't': 1, 'who': 'Aya', 'spell': 'exura'}, {'type': 'cast', 't': 1, 'who': 'Bo', 'spell': 'exori'},
           {'type': 'gap', 't': 2, 'end': 7}]
    p = tmp_path / 'r.jsonl'
    p.write_text('\n'.join(map(json.dumps, rec)), encoding='utf-8')
    r = gui.summary(str(p))
    assert (r['time'], r['me'], r['players'], dict(r['monsters']), dict(r['spells']), r['hp'], r['hidden'], r['missing']) == (65, 'Aya', ['Bo'], {'Rat': 1}, {'exura': 1}, 80., 5, {'chat'})
    s = gui.summary_text(r, gui.TEXT['en'])
    assert 'Time read: 1:05' in s and 'exura (1)' in s and gui.TEXT['en']['no_window'] not in s
    r['missing'] = {'game_window'}
    assert gui.TEXT['en']['no_window'] in gui.summary_text(r, gui.TEXT['en'])
