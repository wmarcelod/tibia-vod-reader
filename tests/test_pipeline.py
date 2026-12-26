import json
from collections import Counter
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from tibia_vod_reader import fetch, layout, pipeline, video, view, vitals
from tibia_vod_reader.reader import Known
from tibia_vod_reader.text import Scale


def test_names_of_a_long_video_are_learned_in_windows(monkeypatch):
    asked = []

    def fake(path, lay, o, a, b, known, n=40):
        asked.append((a, b, known['players']))
        return {'creatures': ['Rat'] if a < 1200 else ['Dragon', 'Aya'], 'players': known['players'] + (['Aya'] if a < 1200 else ['Bo']),
                'me': 'Aya' if a < 1200 else None, 'client': False}
    monkeypatch.setattr(pipeline, 'learn_names', fake)
    info = video.VideoInfo('x.mp4', 100, 50, 30., 3600., 'h264', None)
    lay = layout.Layout(100, 50, Scale(1., 1., .1), {})
    k = pipeline.all_names(info, lay, pipeline.Options(), 0., 3600., Known())
    assert [e for e, _ in k] == [1200., 2400., 3600.] and len(asked) == 3 and asked[1][2] == ['Aya']
    assert all(w.me == 'Aya' and w.players == ['Aya', 'Bo'] for _, w in k)
    assert [w.creatures for _, w in k] == [['Rat'], ['Dragon'], ['Dragon']]


def test_health_and_mana_have_their_own_confidence(monkeypatch):
    """The mana number was not read: only its bar, which is not sure enough."""
    monkeypatch.setitem(vitals.READERS, 'stub', lambda q, box, gl, bases: (3500, 7000, .95) if box == 'health' else None)
    monkeypatch.setattr(vitals, 'fill', lambda q, box, *_: .5)
    r = vitals.read(None, {'numbers': 'stub', 'hp': 'health', 'mana': 'mana', 'hp_base': 0, 'mana_base': 0}, None)
    assert (r['hp'], r['hp_pct'], r['hp_conf'], r['mana'], r['mana_pct'], r['mana_conf'], r['conf']) == (3500, 50., .95, None, 50., .35, .35)
    assert set(pipeline.SELF) == set(r)


def test_a_number_without_its_maximum_is_compared_with_the_bar():
    """``2`` of 7146 was read without the maximum, while the bar is full."""
    v = lambda hp, full, pct: {'hp': hp, 'hp_max': full, 'hp_pct': pct, 'hp_conf': .74, 'mana': None, 'mana_max': None, 'mana_pct': None, 'mana_conf': .6, 'conf': .6}
    V = [v(2, None, 99.8), v(7146, 7146, 100.), None, v(2, None, 99.8), v(6900, None, 95.)]
    V, old = vitals.check(V), V
    assert old[3]['hp_conf'] == .74                                  # below: nothing is known at the first one
    assert [q and (q['hp_conf'], q['conf']) for q in V] == [(.74, .6), (.74, .6), None, (.37, .37), (.74, .6)]
    out = pipeline.records([{'t': k / 2, 'ok': 1., 'vitals': q} for k, q in enumerate([v(7146, 7146, 100.), v(2, None, 99.8)])], Known(),
                           {'empty': {}, 'looks': {}}, pipeline.Options())
    assert [r['self']['hp_conf'] for r in out] == [.74, .37]


def test_records_of_a_covered_client():
    frames = [{'t': 0., 'ok': 1., 'vitals': {'hp': 50, 'hp_max': 100, 'hp_pct': 50., 'hp_conf': .9, 'mana': None, 'mana_max': None, 'mana_pct': None,
                                           'mana_conf': .35, 'conf': .35}},
              {'t': .5, 'ok': 0.}, {'t': 1., 'ok': 0.}, {'t': 1.5, 'ok': 1., 'vitals': None}]
    out = pipeline.records(frames, Known(), {'empty': {}, 'looks': {}}, pipeline.Options())
    assert [r['type'] for r in out] == ['frame', 'gap', 'frame'] and out[1]['end'] == 1.
    assert out[0]['self']['hp'] == 50 and out[0]['self']['hp_conf'] == .9 and out[2]['self'] is None


def test_why_there_is_no_health():
    v = lambda hp, mana, hp_pct=50., mana_pct=50.: {**dict.fromkeys(pipeline.SELF, .35), 'hp': hp, 'mana': mana, 'hp_pct': hp_pct, 'mana_pct': mana_pct}
    full, plain = {'bars': True, 'numbers': True}, {'bars': True, 'numbers': False}
    assert pipeline.missing(v(10, 20), full) is None
    assert pipeline.missing(v(None, 20), full) == 'unreadable' and pipeline.missing(v(None, None), full) == 'unreadable'
    assert pipeline.missing(v(None, None, 0., 0.), full) == 'covered' and pipeline.missing(None, full) == 'covered'
    assert pipeline.missing(v(None, None), plain) == pipeline.missing(None, {}) == 'not in this layout'
    r, = pipeline.records([{'t': 0., 'ok': 1., 'vitals': v(None, None, 0., 0.)}], Known(), {'empty': {}, 'looks': {}, 'own': full}, pipeline.Options())
    assert (r['self'], r['self_why']) == (None, 'covered')           # an empty bar is not a health of 0


def test_a_familiar_is_a_summon():
    L = [{'name': n, 'x': x, 'y': 1, 'hp': None, 'conf': .9} for x, n in enumerate(('Druid Familiar', 'Cave Rat', 'Some Knight'))]
    F = [{'t': t / 2, 'ok': 1., 'vitals': None, 'labels': L, 'players': {'Some Knight': (2., 1.)}, 'talk': []} for t in range(3)]
    out = pipeline.records(F, Known(['Druid Familiar', 'Cave Rat'], ['Some Knight']), {'empty': {}, 'looks': {}, 'tile': (64., 64.)}, pipeline.Options())
    assert [(q['kind'], q.get('cast_visible'), q['hp']) for q in out[-1]['creatures']] == [('summon', None, None), ('monster', None, None), ('player', True, None)]


def test_names_from_a_file(tmp_path):
    a, b, c = tmp_path / 'a.json', tmp_path / 'b.jsonl', tmp_path / 'c.json'
    a.write_text(json.dumps({'me': 'Some Druid', 'players': ['Some Knight'], 'monsters': ['Cave Rat']}))
    b.write_text('\n'.join(json.dumps(r) for r in ({'type': 'meta', 't': 0}, {'type': 'layout', 't': 0, 'me': None, 'players': ['Some Knight'], 'monsters': ['Cave Rat']},
                                                   {'type': 'layout', 't': 9, 'me': 'Some Druid', 'players': ['Some Knight'], 'monsters': ['Stone Golem']})))
    c.write_text('[1, 2]')
    one, two = pipeline.names_file(str(a)), pipeline.names_file(str(b))
    assert one == {'me': 'Some Druid', 'players': ['Some Knight', 'Some Druid'], 'monsters': ['Cave Rat']}
    assert two == {**one, 'monsters': ['Cave Rat', 'Stone Golem']}
    with pytest.raises(ValueError, match='no lists'):
        pipeline.names_file(str(c))
    o = pipeline.Options(client='-', vocabulary=one)
    v = pipeline.vocabulary(o, [Known(one['monsters'], one['players'])])
    assert v['players']['from'] == ['file'] and v['players']['names'] == 2 and v['creatures'] == {**v['creatures'], 'from': [], 'names': 0}
    same = pipeline.vocabulary(o, [Known(one['monsters'], one['players'][::-1])])
    assert same == v and pipeline.vocabulary(o, [Known(two['monsters'], one['players'])])['monsters']['sha256'] != v['monsters']['sha256']


def test_the_confidences_of_a_file():
    assert pipeline.spread(Counter({.2: 1, .5: 4, .9: 5})) == {'n': 10, 'p10': .2, 'median': .5}
    r = {'type': 'frame', 't': 0, 'self': {'conf': .8}, 'position': None, 'step': {'conf': .9}, 'creatures': [{'conf': .7}, {'conf': .4, 'seen': False}]}
    assert list(pipeline.confidences(r)) == [('self', .8), ('step', .9), ('creatures', .7)]
    assert list(pipeline.confidences({'type': 'cast', 't': 0, 'conf': .6})) == [('cast', .6)]


def test_where_a_video_comes_from(tmp_path):
    p = str(tmp_path / 'x.mp4')
    assert fetch.origin(None, p) == {'platform': 'file', 'id': None, 'published': None, 'start_utc': None}
    assert [fetch.origin(u, p)['id'] for u in ('https://www.youtube.com/watch?v=AAAAAAAAAAA', 'https://youtu.be/AAAAAAAAAAA?t=5', 'https://www.twitch.tv/videos/123')] == [
        'AAAAAAAAAAA', 'AAAAAAAAAAA', '123']
    about = {'extractor_key': 'TwitchVod', 'id': 'v123', 'timestamp': 86400, 'release_timestamp': None, 'upload_date': '19700102', 'start': 60.}
    with open(p + fetch.BESIDE, 'w') as f:
        json.dump(about, f)
    assert fetch.origin('https://www.twitch.tv/videos/123', p) == {'platform': 'twitch', 'id': '123', 'published': '1970-01-02', 'start_utc': '1970-01-02T00:01:00Z'}
    with open(p + fetch.BESIDE, 'w') as f:
        json.dump({**about, 'extractor_key': 'Youtube', 'id': 'AAAAAAAAAAA'}, f)
    assert fetch.origin(None, p)['start_utc'] is None                # an upload, not a live stream


def test_the_first_pictures_of_a_chunk_are_compared_with_the_chunk_before(monkeypatch):
    """The video is read in pieces: each piece starts without the pictures before it."""
    F = np.random.default_rng(0).integers(60, 180, (400, 400, 3), np.uint8)
    small = lambda i: view.Small(cv2.resize(F[i:i + 200], view.WHOLE), cv2.GaussianBlur(F[100:100 + 176, 16 * i:16 * i + 240], (0, 0), 1.5))

    def work(path, lay, known, o, a, b):
        S = [small(int(2 * a) % 7 + i) for i in range(3)]
        return {'frames': [{'t': a + i / 2} for i in range(3)], 'worn': {}, 'icons': [], 'worn_now': {}, 'first': S[:2], 'last': S[-2:], 'cover': view.Cover()}
    monkeypatch.setattr(pipeline, '_work', work)
    info = video.VideoInfo('x.mp4', 240, 135, 30., 40., 'h264', None)
    frames, _ = pipeline.read_segment(info, layout.Layout(240, 135, Scale(1., 1., .1), {}), [(40., Known())], pipeline.Options(end=40., chunk=20.), say=lambda *_: None)
    assert ['pair' in f for f in frames] == [False, True, False, True, True, False] and 'skip' in frames[3] and 'skip' in frames[4]
    assert round(frames[1]['pair'].dx) == 1


def test_a_whole_run(tmp_path, monkeypatch):
    """The first and the last line of a file, with fixed names: nothing is learned."""
    v = {'hp': 50, 'hp_max': 100, 'hp_pct': 50., 'hp_conf': .9, 'mana': 5, 'mana_max': 10, 'mana_pct': 50., 'mana_conf': .8, 'conf': .8}
    L = [{'name': 'Cave Rat', 'x': 1, 'y': 1, 'hp': 80, 'conf': .7}]
    F = [{'t': t / 2, 'ok': 1., 'vitals': v, 'labels': L, 'players': {}, 'talk': []} for t in range(4)]
    monkeypatch.setattr(video, 'probe', lambda p: video.VideoInfo(p, 100, 50, 30., 2., 'h264', None))
    monkeypatch.setattr(pipeline, 'read_segment', lambda *_: (F, {'empty': {}, 'looks': {}}))
    monkeypatch.setattr(pipeline, 'learn', None)
    monkeypatch.setattr(video, 'sample', lambda *_: [])                # there is no video, and no ffmpeg is needed
    names = {'me': 'Some Druid', 'players': ['Some Druid'], 'monsters': ['Cave Rat']}
    o = pipeline.Options(client='-', vocabulary=names, official=True)
    pipeline.run('x.mp4', str(tmp_path / 'x.jsonl'), o, [layout.Layout(100, 50, Scale(1., 1., .1), {}, end=2.)], {'address': 'https://youtu.be/AAAAAAAAAAA', 'start': 0}, lambda *_: None)
    R = [json.loads(r) for r in (tmp_path / 'x.jsonl').read_text(encoding='utf-8').splitlines()]
    assert [r['type'] for r in R] == ['meta', 'layout', *['frame'] * 4, 'summary']
    assert R[0]['official'] is True and R[0]['source']['id'] == 'AAAAAAAAAAA' and R[0]['vocabulary']['monsters']['from'] == ['file']
    assert R[1]['me'] == 'Some Druid' and R[1]['monsters'] == ['Cave Rat']
    assert R[-1]['conf'] == {'creatures': {'n': 4, 'p10': .7, 'median': .7}, 'self': {'n': 4, 'p10': .8, 'median': .8}}


def test_numbers_are_read_between_two_full_readings(monkeypatch):
    asked = []

    class Fake:
        def __init__(self, lay, known, client, lists_every, tables_every, members_every, numbers):
            self.first, self.last, self.cover = [], [], None
            self.numbers, self.equipment, self.cooldowns = numbers, SimpleNamespace(looks={}, now={}), SimpleNamespace(looks=SimpleNamespace(seen={}))

        def read(self, t, q):
            return {'t': t, 'gap': 'covered'} if q == 4 else {'t': t, 'numbers': [('full', t)]} if self.numbers else {'t': t}

        def between(self, t, q):
            return 'between', t

    def frames(info, fps, a, b):
        asked.append(fps)
        return [(a + i / fps, i) for i in range(int((b - a) * fps))]

    monkeypatch.setattr(pipeline, 'FrameReader', Fake)
    monkeypatch.setattr(pipeline.video, 'probe', lambda p: None)
    monkeypatch.setattr(pipeline.video, 'frames', frames)
    lay = layout.Layout(100, 50, Scale(1., 1., .1), {}).as_dict()
    work = lambda **k: pipeline._work('v', lay, vars(Known()), vars(pipeline.Options(**k)), 0., 2.)['frames']
    assert [f['t'] for f in work()] == [0, .5, 1, 1.5]
    F = work(numbers=True)
    assert asked == [2.0, 4.0] and [f['t'] for f in F] == [0, .5, 1, 1.5]                      # as many full readings as before
    assert F[0]['numbers'] == [('full', 0), ('between', .25)] and 'numbers' not in F[2]       # nothing is read while the client is covered
