"""The clock of the client, other floors and jumps of the video."""
from tibia_vod_reader import signs
from tibia_vod_reader.view import Pair


def lines(*L):
    return [(t, t - .5, k) for t, k in L]


def test_the_clock_changes_with_the_minute():
    out, jumps = signs.clocks(lines((3., '17:02'), (20., '17:02'), (61.5, '17:03'), (70., None), (125., '17:04')))
    assert [(e['t'], e['client']) for e in out] == [(3., '17:02'), (61.5, '17:03'), (125., '17:04')] and not jumps
    assert [e['client'] for e in signs.clocks(lines((1., '23:59:58'), (4., '00:00:01')))[0]] == ['23:59', '00:00']


def test_an_old_line_is_not_a_jump():
    """The chat was scrolled back, or one digit was read wrong."""
    out, jumps = signs.clocks(lines((3., '17:02'), (20., '16:40'), (30., '17:02'), (40., '17:52'), (70., '17:03')))
    assert [e['client'] for e in out] == ['17:02', '17:03'] and not jumps


def test_the_clock_jumps_when_the_video_was_cut():
    out, (j,) = signs.clocks(lines((3., '17:02'), (30., '17:02'), (40., '17:31'), (44., '17:31'), (100., '17:32')))
    assert (j['after'], j['t'], j['known']) == (30., 40., 44.) and 25 * 60 < j['seconds'] < 31 * 60
    assert [(e['client'], e.get('known')) for e in out] == [('17:02', None), ('17:31', 44.), ('17:32', None)]
    assert not signs.clocks(lines((3., '17:02'), (30., '17:02'), (40., '16:31'), (44., '16:31'), (45., '17:02')))[1]            # back in time: ten seconds
    assert signs.clocks(lines((3., '17:02'), (30., '17:02'), (40., '16:31'), (46., '16:31'), (52., '16:31')))[1][0]['known'] == 52.


def test_another_floor():
    F = [{'pos': (1, 1, 7, .9, 1.)}, {'pos': None, 'floor': (7, .9)}, {}, {'floor': (8, .2)}, {'floor': (8, .9)}, {'pos': (1, 1, 8, .9, 1.)}]
    assert [i for i, f in enumerate(F) if id(f) in signs.floors(F)] == [4]


def scene(x, conf=.9, pos=True):
    return {'pair': Pair(False, .5, .02, 1., 0., conf), 'skip': conf, 'pos': (x, 100, 7, .9, 1.) if pos else None}


def run(S, tracks=None, jumps=()):
    F = [{**f, 't': i / 2} for i, f in enumerate(S)]
    return [(c['t'], c['why'], c['known']) for c in signs.cuts(F, tracks or [[]] * len(F), list(jumps))]


def test_a_jump_of_the_place():
    assert run([scene(100), scene(101), scene(300), scene(301), scene(302)]) == [(1., ['place'], 1.5)]
    assert run([scene(100), scene(101), scene(300), scene(101), scene(102)]) == []             # one wrong reading
    assert run([scene(100), scene(103), scene(106), scene(109)]) == []                         # a fast run


def test_a_jump_without_the_map():
    old, new = [[{'id': k + i, 'seen': True} for i in range(4)] for k in (1, 11)]
    S = [scene(0, pos=False), scene(0, pos=False), scene(0, .2, False), {**scene(0, pos=False), 'skip': .2}, scene(0, pos=False)]
    assert run(S, [old, old, new, new, new]) == [(1., ['picture', 'creatures'], 1.5)]
    assert run(S) == [] and run(S, [old] * 5) == []                                            # a picture alone is not enough
    S[3]['skip'] = .9                                                                          # a big spell hid one picture
    assert run(S, [old, old, new, new, new]) == []


def test_the_clock_finds_the_moment_with_the_picture():
    j = {'after': .5, 't': 1.5, 'known': 2., 'seconds': 600}
    assert run([scene(100), scene(101), scene(300), scene(301), scene(302)], jumps=[j]) == [(1., ['place'], 1.5), (1., ['clock'], 2.)]
    assert run([scene(100)] * 5, jumps=[j]) == [(1.5, ['clock'], 2.)]
