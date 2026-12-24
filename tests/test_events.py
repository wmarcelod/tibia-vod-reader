from tibia_vod_reader import events


def frame(t, talk=(), players=(), labels=(), pos=None):
    return {'t': t, 'talk': [(w, x, y, [(k, .9) for k in L]) for w, x, y, L in talk], 'players': dict(players), 'labels': list(labels), 'pos': pos}


def spells(F, me=None):
    return [(e['t'], e['who'], e['spell']) for e in events.casts(F, me)[0]]


def test_one_cast_is_one_event():
    F = [frame(0), *(frame(t / 2, [('A', 1, 1, ['exori'])], [('A', (1, 1))]) for t in range(1, 6)), frame(3)]
    assert spells(F) == [(.5, 'A', 'exori')]


def test_a_new_line_is_a_new_cast():
    A = [('A', (1, 1))]
    F = [frame(0), frame(.5, [('A', 1, 1, ['exori'])], A), frame(1., [('A', 1, 1, ['exori', 'exori'])], A), frame(1.5, [('A', 1, 1, ['exori', 'exori'])], A)]
    assert spells(F) == [(.5, 'A', 'exori'), (1., 'A', 'exori')]


def test_text_stays_on_the_floor_when_the_camera_moves():
    F = [frame(0), frame(.5, [('me', 0, 0, ['exura'])]), frame(1., [('me', -1, 0, ['exura'])]), frame(1.5, [('me', -2, 0, ['exura'])])]
    assert spells(F, 'me') == [(.5, 'me', 'exura')]
    assert [round(c[1]) for c in events.casts(F, 'me')[1]] == [0, 0, -1, -1]


def test_a_single_sighting_does_not_count():
    assert spells([frame(0), frame(.5, [('A', 1, 1, ['exori'])], [('A', (1, 1))]), frame(1.), frame(1.5)]) == []


def test_impossible_repeat():
    E = [{'t': t, 'who': 'A', 'spell': 'exori gran'} for t in (0, 1., 7.)]
    assert [e['t'] for e in events.possible(E, {'exori gran': 6.})] == [0, 7.]


def test_a_hidden_creature_keeps_its_number():
    m = lambda x, hp: {'name': 'Hero', 'x': x, 'y': 0, 'hp': hp, 'conf': .9}
    F = [frame(0, labels=[m(2, 100)]), frame(.5, labels=[m(2, 90)]), frame(1.), frame(1.5, labels=[m(2, 70)]), frame(2.), frame(4.)]
    T = events.follow(F, events.casts(F)[1])
    assert [[(q['id'], q['x'], q['hp'], q['seen']) for q in L] for L in T] == [
        [(1, 2, 100, True)], [(1, 2, 90, True)], [(1, 2, 90, False)], [(1, 2, 70, True)], [], []]


def test_the_position_gives_the_camera_movement():
    m = {'name': 'Hero', 'y': 0, 'hp': 100, 'conf': .9}
    F = [frame(0, labels=[{**m, 'x': 4}], pos=(100, 100, 7)), frame(.5, labels=[{**m, 'x': 1}], pos=(103, 100, 7)), frame(1., labels=[{**m, 'x': 1}], pos=(103, 100, 7))]
    assert {q['id'] for L in events.follow(F, events.casts(F)[1]) for q in L} == {1}


def test_a_player_is_at_one_place():
    a, b = {'name': 'Aya', 'x': 2, 'y': 1, 'hp': 90, 'conf': .95}, {'name': 'Aya', 'x': -4, 'y': 3, 'hp': 40, 'conf': .45}
    R = [{'t': i * .5, 'labels': [dict(a)] + ([dict(b)] if i in (3, 4) else [])} for i in range(8)]
    cam = [(r['t'], 0, 0, True) for r in R]
    out = events.follow(R, cam, players=('Aya',))
    assert [[(c['x'], c['y']) for c in L] for L in out[2:7]] == [[(2, 1)]] * 5
    assert max(len(L) for L in events.follow(R, cam)) == 2           # monsters can have the same name
