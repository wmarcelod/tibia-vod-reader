"""Creatures keep their numbers: through crossings, behind effects, and while the own character walks."""
import random
from itertools import permutations

import numpy as np
import pytest

from tibia_vod_reader import events, tracks


def m(name, x, y, hp, **k):
    return {'name': name, 'x': x, 'y': y, 'hp': hp, 'conf': .9 if name != '?' else .3, **k}


def run(F, **k):
    F = [{'t': i / 2, 'labels': L, 'talk': [], 'players': {}, 'pos': None} if isinstance(L, list) else L for i, L in enumerate(F)]
    return tracks.follow(F, events.casts(F)[1], **k)


def test_cheapest_pairs_together():
    r = np.random.default_rng(4)
    for _ in range(40):
        n, k = map(int, r.integers(1, 6, 2))
        c = r.random((n, k)) * -5
        best = min(sum(c[i, j] for i, j in (zip(range(n), p) if n <= k else zip(p, range(k)))) for p in permutations(range(max(n, k)), min(n, k)))
        assert abs(sum(c[i, j] for i, j in tracks.assign(c)) - best) < 1e-9
    assert tracks.assign(np.zeros((0, 3))) == []


def test_two_monsters_of_one_kind_cross():
    F = [[m('Cave Rat', x, 0, 90), m('Cave Rat', 4 - x, 0, 40)] for x in range(5)]
    T, _, _ = run(F, need=1)
    ids = [{q['hp']: q['id'] for q in L} for L in T]
    assert all(i == ids[0] for i in ids)


def test_a_bar_without_a_name_gets_it_from_another_picture():
    F = [[m('?', 2, 0, 80)], [m('Cave Rat', 2, 0, 70)], [m('?', 2, 0, 60)]]
    T, _, _ = run(F)
    assert [(L[0]['name'], L[0]['name_from'], L[0].get('known')) for L in T] == [('Cave Rat', 'track', .5), ('Cave Rat', 'read', None), ('Cave Rat', 'track', None)]
    assert len({L[0]['id'] for L in T}) == 1


def test_a_creature_without_any_name_stays_unknown():
    T, _, _ = run([[m('?', 2, 0, 80, player=True)], [m('?', 2, 0, 80, player=None)], [], [], [], [], []])
    q = T[1][0]
    assert q['name'] is None and 'name_from' not in q and tracks.row(q, {})['kind'] == 'player' and q['known'] > 2
    assert tracks.row({**q, 'player': False}, {})['kind'] == 'unknown'


def test_the_place_of_a_player_is_not_a_monster():
    F = [[m('Cave Rat', 2, 0, 80)], [m('Cave Rat', 2, 0, 80)], [m('?', 2, 0, 80, player=True)]]
    T, _, _ = run(F)
    assert len({q['id'] for q in T[2]}) == 2


def test_hidden_creatures_say_so():
    T, _, _ = run([[m('Cave Rat', 2, 0, 80)], [m('Cave Rat', 2, 0, 80)], [], [m('Cave Rat', 2, 0, 60)], [], [], [], [], []])
    a, b = tracks.row(T[2][0], {'Cave Rat': 'monster'}), T[4][0]
    assert (a['seen'], a['since'], a['fill'], a['hp'], a['known']) == (False, .5, 'both', None, 1.5)
    assert (b['fill'], b['since']) == ('past', .5) and [len(L) for L in T] == [1, 1, 1, 1, 1, 1, 1, 0, 0]


def test_one_sighting_is_marked():
    T, _, _ = run([[m('Cave Rat', 2, 0, 80)], [], [], [], [], []])
    assert T[0][0]['single'] and T[0][0]['known'] > 1.5


def test_walking_of_the_screen_and_of_the_creature_are_apart():
    """The own character goes right; one monster stands still and one goes down."""
    F = [[m('Cave Rat', 5 - i, 0, 90), m('Stone Golem', 3 - i, i, 50), m('Cave Rat', 4 - i, -3, 70)] for i in range(4)]
    T, way, sure = run(F, need=1)
    assert way == [(0, 0), (1, 0), (2, 0), (3, 0)] and min(sure[1:]) > .5
    golem = [next(q for q in L if q['name'] == 'Stone Golem') for L in T]
    assert [q.get('moved') for q in golem[1:]] == [{'from': [3, i], 'to': [3, i + 1], 't': i / 2} for i in range(3)]
    assert not any('moved' in q for L in T for q in L if q['name'] == 'Cave Rat')


@pytest.mark.parametrize('how', ['map', 'floor'])
def test_a_crowd_that_runs_along_does_not_hide_the_own_way(how):
    """Four monsters run beside the character, so they stand still on the screen.  The map, or the movement of the floor, tells it."""
    F = [{'t': i / 2, 'labels': [m('Cave Rat', x, y, 90) for x, y in ((1, 0), (-1, 0), (0, 1), (2, 2))], 'talk': [], 'players': {},
          'pos': (500 + i // 2 * 2, 700, 7, 2) if how == 'map' else None, 'step': (1, 0, .9) if how == 'floor' and i else None} for i in range(20)]
    _, way, _ = run(F)
    assert abs(way[-1][0] - 19) <= 1 and way[-1][1] == 0


def test_the_position_gives_the_own_way():
    F = [{'t': i / 2, 'labels': [m('Stone Golem', x, 0, 100)], 'talk': [], 'players': {}, 'pos': (100 + p, 100, 7)} for i, (x, p) in enumerate(((4, 0), (1, 3), (1, 3)))]
    T, way, _ = run(F)
    assert {q['id'] for L in T for q in L} == {1} and way == [(0, 0), (3, 0), (3, 0)]


def test_the_way_without_a_map():
    pair = lambda x, y: [m('Stone Golem', x - k, y, 100) for k in (0, 2)]
    assert run([pair(4, 1), pair(3, 1), pair(3, 3)])[1] == [(0, 0), (1, 0), (1, -2)]


def test_health_is_unknown_when_the_bar_was_not_read():
    T, _, _ = run([[m('Stone Golem', 2, 0, h)] for h in (None, None, 60, None)])
    assert [L[0]['hp'] for L in T] == [None, None, 60, None]


def test_a_player_is_at_one_place():
    a, b = {**m('Aya', 2, 1, 90), 'conf': .95}, {**m('Aya', -4, 3, 40), 'conf': .45}
    F = [[dict(a)] + ([dict(b)] if i in (3, 4) else []) for i in range(8)]
    assert [[(c['x'], c['y']) for c in L if c['name']] for L in run(F, players=('Aya',))[0][2:7]] == [[(2, 1)]] * 5
    assert max(len(L) for L in run(F)[0]) == 2                       # monsters can have the same name


def test_the_future_changes_only_rows_that_say_it():
    """Cut the pictures anywhere: every row whose known time is before the cut is the same."""
    r = random.Random(3)
    F = [[m(n if r.random() < .6 else '?', x, y, 90 - 3 * i) for n, x, y in (('Cave Rat', 1, 0), ('Cave Rat', 3, 1), ('Stone Golem', -2, 2)) if r.random() < .8] for i in range(24)]
    F = [{'t': i / 2, 'labels': L, 'talk': [], 'players': {}, 'pos': None} for i, L in enumerate(F)]
    cam = events.casts(F)[1]
    full = tracks.follow(F, cam)[0]
    for n in range(1, 24):
        cut = tracks.follow(F[:n], cam[:n])[0]
        for t, a, b in zip((f['t'] for f in F), full, cut):
            old = lambda L: [q for q in L if q.get('known', t) <= F[n - 1]['t']]
            assert old(a) == old(b)


ALL = {'players': ['Some Knight', 'Some Druid']}


def test_a_player_keeps_one_number_however_far_he_went():
    F = [[m('Some Knight', -6, 0, 90)], [m('Some Knight', -6, 0, 90)], [m('Some Knight', 5, 3, 80)], *[[]] * 6, [m('Some Knight', 0, 4, 70)]]
    T, _, _ = run(F, **ALL)
    Q = [q for L in T for q in L]
    assert {q['id'] for q in Q} == {1} and not any(q.get('single') for q in Q)


def test_a_player_whose_name_was_read_once_is_not_doubtful():
    T, _, _ = run([[m('Some Knight', 2, 0, 90)], *[[]] * 5], **ALL)
    assert 'single' not in T[0][0]
    T, _, _ = run([[m('Some Knight', 2, 0, 90, name_from='part', conf=.7)], *[[]] * 5], **ALL)
    assert T[0][0]['single']                                         # a small piece of a name, once: still a guess


def test_a_player_is_in_a_picture_once():
    """The bar without a name moves to another place while the name is read elsewhere, and later it gets the same name."""
    F = [[m('Some Knight', 0, 1, 90)], [m('Some Knight', 0, 1, 90)], [m('?', 1, 1, 90, player=True), m('?', 5, 1, 80, player=True)],
         [m('Some Knight', 5, 1, 80)], [m('Some Knight', 5, 1, 80)], [m('?', 5, 1, 80, player=True)]]
    T, _, _ = run(F, **ALL)
    for L in T:
        assert sum(q['name'] == 'Some Knight' for q in L) <= 1
        assert len({q['id'] for q in L}) == len(L)
    assert [q['x'] for q in T[3] if q['name'] == 'Some Knight'] == [5]


def test_the_name_of_a_player_at_two_places():
    F = [[m('Some Knight', 0, 1, 90)], [m('Some Knight', 3, 1, 70, name_from='part', conf=.75), m('Some Knight', 0, 1, 90)], [m('Some Knight', 0, 1, 90)]]
    T, _, _ = run(F, **ALL)
    assert [[(q['name'], q['x']) for q in L if q['seen']] for L in T] == [[('Some Knight', 0)], [('Some Knight', 0)], [('Some Knight', 0)]]


def test_the_hidden_place_goes_when_his_bar_was_seen_elsewhere():
    F = [[m('Some Knight', 0, 1, 90)], [m('Some Knight', 0, 1, 90)], [m('?', 4, 1, 90, player=True)], [m('Some Knight', 4, 1, 90)]]
    T, _, _ = run(F, **ALL)
    assert [(q['name'], q['x'], q['seen']) for q in T[2]] == [('Some Knight', 4, True)]


def test_one_small_piece_does_not_name_clear_other_letters():
    odd = lambda: m('?', 2, 0, 80, odd=True)
    part = lambda: m('Cave Rat', 2, 0, 80, name_from='part', conf=.7)
    for F in ([[odd()], [part()], [odd()], [odd()]], [[part()], [odd()], [odd()], [odd()]]):
        T, _, _ = run(F)
        assert [q['name'] for L in T for q in L] == [None] * 4 and len({q['id'] for L in T for q in L}) == 1
    T, _, _ = run([[m('?', 2, 0, 80)], [part()], [m('?', 2, 0, 80)]])
    assert {q['name'] for L in T for q in L} == {'Cave Rat'}         # no clear letters: the piece is all that is known, and it does
    T, _, _ = run([[odd()], [part()], [part()], [part()]])
    assert T[2][0]['name'] == 'Cave Rat'


def test_a_whole_name_is_stronger_than_a_small_piece():
    T, _, _ = run([[m('Stone Golem', 2, 0, 80, name_from='part', conf=.7)], [m('Cave Rat', 2, 0, 80)], [m('Cave Rat', 2, 0, 80)]])
    assert len({q['id'] for L in T for q in L}) == 1 and [L[0]['name'] for L in T][1:] == ['Cave Rat'] * 2 and T[0][0]['name'] != 'Stone Golem'


@pytest.mark.parametrize('seed', range(12))
def test_what_is_known_stays_and_nobody_is_there_twice(seed):
    """Players and monsters walk; names, pieces of names, wrong pieces and clear other letters come by chance."""
    r = random.Random(seed)
    P = {'Some Knight': [2, 1], 'Some Druid': [-3, 2], 'Cave Rat': [1, -1], 'Stone Golem': [-1, -2], 'Bog Lurker': [4, 0]}
    F = []
    for i in range(30):
        L = []
        for n, p in P.items():
            for a in (0, 1):
                p[a] = max(-6, min(6, p[a] + r.choice((-1, 0, 0, 1)) * (4 if r.random() < .05 else 1)))
            z = r.random()
            if z < .2:
                continue
            player = n.startswith('Some')
            if z < .5:
                q = m('?', *p, 90 - i, player=player if r.random() < .8 else None, odd=n == 'Bog Lurker')
            elif z < .6:
                q = m(r.choice([k for k in P if k != 'Bog Lurker']), *p, 90 - i, name_from='part', conf=.7)
            else:
                q = m(n if n != 'Bog Lurker' else '?', *p, 90 - i)
            L.append(q)
        F.append({'t': i / 2, 'labels': L, 'talk': [], 'players': {}, 'pos': None})
    cam = events.casts(F)[1]
    full = tracks.follow(F, cam, **ALL)[0]
    for L in full:
        assert len({q['id'] for q in L}) == len(L)
        assert all(sum(q['name'] == n for q in L) <= 1 for n in ALL['players'])
    for n in range(1, 30, 2):
        cut = tracks.follow(F[:n], cam[:n], **ALL)[0]
        for t, a, b in zip((f['t'] for f in F), full, cut):
            old = lambda L: [q for q in L if q.get('known', t) <= F[n - 1]['t']]
            assert old(a) == old(b)
