"""What each action did, on invented records with a known answer."""
import random

import numpy as np
import pytest

from tibia_vod_reader import pipeline
from tibia_vod_reader import results as rs
from tibia_vod_reader.reader import Known
from tibia_vod_reader.results import areas, results, turned
from tibia_vod_reader.spells import spell_table
from tibia_vod_reader.tables.turns import turns

ME, KNIGHT = 'Some Druid', 'Some Knight'
A = areas()
ROW = rs.Area('self', frozenset((x, 0) for x in range(-7, 8)), None, 7, 1, 0, 'earth')


def mob(i, x, y, hp, **k):
    return {'id': i, 'name': 'Stone Golem', 'kind': 'monster', 'x': x, 'y': y, 'hp': hp, 'conf': .9, **k}


def ant(i, x, y, hp, **k):
    return {**mob(i, x, y, hp, **k), 'name': 'Fire Ant'}


def man(x, y, hp, i=99, name=KNIGHT):
    return {'id': i, 'name': name, 'kind': 'player', 'x': x, 'y': y, 'hp': hp, 'conf': .9}


def frame(t, *creatures, at=(0, 0), hp=100., party=None):
    r = {'type': 'frame', 't': t, 'self': {'hp': None, 'hp_max': None, 'hp_pct': hp}, 'track': {'x': at[0], 'y': at[1]}, 'creatures': list(creatures)}
    return {**r, 'party_list': party} if party else r


def cast(t, spell, who=ME, **k):
    return {'type': 'cast', 't': t, 'who': who, 'spell': spell, 'x': 0, 'y': 0, 'seen': 4, 'conf': .9, **k}


def number(t, x, y, value, kind='earth', age=.1):
    return {'type': 'number', 't': t, 'x': x, 'y': y, 'value': value, 'color': None, 'kind': kind, 'conf': .9, 'age': age}


def one(*rows, me=ME, **k):
    R = results(sorted(rows, key=lambda r: r['t']), me, **k)
    assert len(R) == 1
    return R[0]


# -- the table ----------------------------------------------------------------------------------------------------------------

def test_the_areas_have_the_size_that_the_descriptions_say():
    size = {'exevo tera hur': 11, 'exevo gran flam hur': 17, 'exevo frigo hur': 12, 'exevo gran frigo hur': 7, 'exevo ulus tera': 48, 'exevo gran mas tera': 85, 'exevo gran mas flam': 61,
            'exura mas nia': 57, 'exura gran mas res': 37, 'exori gran': 9, 'exori mas': 37, 'exevo vis lux': 5, 'exevo mort ora': 25}
    assert {w: len(A[w].tiles) for w in size} == size
    known = spell_table()
    assert all(w in known or w.endswith(' rune') for w in A)
    assert all((a.place in ('one', 'chain')) == (not a.tiles) for a in A.values())
    assert A['exevo gran frigo hur'].wide > A['exevo gran frigo hur'].tiles
    assert (A['exevo fur tera'].element, A['exevo mas san'].element, A['avalanche rune'].element, A['exori gran'].element) == ('earth', 'holy', 'ice', None)


def test_a_wave_turns_with_its_caster():
    w = A['exevo tera hur'].tiles
    assert (0, -5) in w and all(y < 0 for _, y in w)
    assert (5, 0) in turned(w, 'e') and (0, 5) in turned(w, 's') and (-5, 0) in turned(w, 'w')
    assert len({turned(w, d) for d in 'nesw'}) == 4


# -- attack spells --------------------------------------------------------------------------------------------------------------

def test_a_spell_around_the_caster_counts_places_and_bars_apart():
    """Four golems: one bar falls, one stays, one could not be read, one stands outside."""
    r = one(frame(1., mob(1, 1, 0, 80), mob(2, 0, 1, 60), mob(3, -1, 0, None), mob(4, 3, 0, 90)), frame(1.5, mob(1, 1, 0, 70), mob(2, 0, 1, 60), mob(3, -1, 0, None), mob(4, 3, 0, 80)),
            cast(1.5, 'exori gran'))
    assert (r['t'], r['who'], r['in_area'], r['struck'], r['damage'], r['dir']) == (1.5, ME, 3, 1, None, None)
    assert [(c['id'], c['hp0'], c['hp1'], c['by']) for c in r['on']] == [(1, 80, 70, 'bar'), (2, 60, 60, None), (3, None, None, None)]
    assert len(r['tiles']) == 8 and 'shared' not in r and 'outside' not in r and r['conf'] == .9


def test_creatures_are_found_while_the_caster_walks_and_when_the_hit_killed_them():
    """The druid steps one tile to the east.  Golem 1 stands still in the world, golem 2 is gone in the picture with the words."""
    r = one(frame(1., mob(1, 2, 0, 80), mob(2, 1, 1, 4)), frame(1.5, mob(1, 1, 0, 70), at=(1, 0)), cast(1.5, 'exori'))
    assert [(c['id'], c['x'], c['y'], c['hp1']) for c in r['on']] == [(1, 1, 0, 70), (2, 0, 1, None)]
    assert (r['in_area'], r['struck']) == (2, 1)


@pytest.mark.parametrize('d,x,y', [('n', 0, -1), ('e', 1, 0), ('s', 0, 1), ('w', -1, 0)])
def test_the_direction_of_a_wave_is_where_the_bars_fall(d, x, y):
    """Three golems in the wave lose health.  Three on the other side do not, although the last step went there."""
    hit = [mob(i, x * i, y * i, 80) for i in (1, 2, 3)]
    not_hit = [mob(10 + i, -x * i, -y * i, 80) for i in (1, 2, 3)]
    move = lambda L, dx, dy: [{**c, 'x': c['x'] + dx, 'y': c['y'] + dy} for c in L]
    rows = frame(.5, *move(hit + not_hit, -x, -y)), frame(1., *hit, *not_hit, at=(-x, -y)), frame(1.5, *[{**c, 'hp': 70} for c in hit], *not_hit, at=(-x, -y))
    r = one(*rows, cast(1.5, 'exevo tera hur'))
    assert (r['dir'], r['in_area'], r['struck']) == (d, 3, 3) and r['dir_conf'] > .9 and len(r['tiles']) == 11


def test_a_direction_that_nobody_can_tell_is_null():
    """The same golems on all four sides: the number is known, the side and the creatures are not."""
    rows = [mob(1, 0, -2, 80), mob(2, 2, 0, 80), mob(3, 0, 2, 80), mob(4, -2, 0, 80)]
    r = one(frame(1., *rows), frame(1.5, *rows), cast(1.5, 'exevo tera hur'))
    assert (r['dir'], r['tiles'], r['in_area'], r['struck'], r['on']) == (None,) * 5 and r['conf'] < rs.LEAST


def test_a_wave_without_a_side_never_says_that_nobody_was_hit():
    """People do not cast a wave at nobody: the reader missed the creatures, or the bar did not move."""
    nobody = one(frame(1.), frame(1.5), cast(1.5, 'exevo tera hur'))
    golem = one(frame(1., mob(1, 4, 0, 80)), frame(1.5, mob(1, 4, 0, 80)), cast(1.5, 'exevo tera hur'))                 # 4 tiles to the east, the bar stays
    two = one(frame(1., mob(1, 4, 0, 80), mob(2, 0, 3, 80)), frame(1.5, mob(1, 4, 0, 80), mob(2, 0, 3, 80)), cast(1.5, 'exevo tera hur'))
    for r in (nobody, golem, two):
        assert (r['dir'], r['tiles'], r['in_area'], r['struck'], r['damage'], r['on']) == (None,) * 6 and r['conf'] < rs.LEAST
    assert one(frame(1.), frame(1.5), cast(1.5, 'exori gran'))['in_area'] == 0                                         # here the tiles are certain


def test_the_larger_wave_is_learned_from_the_bars():
    """Golem 2 stands on a tile that only the larger wave has.  His bar falls every time, so from the fifth cast on he belongs to the area."""
    rows = []
    for k in range(8):
        hp = 90 - 5 * k
        rows += [frame(10. * k + 1, mob(1, 0, -1, hp), mob(2, 0, -4, hp)), frame(10. * k + 1.5, mob(1, 0, -1, hp - 5), mob(2, 0, -4, hp - 5)), cast(10. * k + 1.5, 'exevo gran frigo hur')]
    R = results(rows, ME)
    assert [r['in_area'] for r in R] == [1] * 4 + [2] * 4 and [r.get('wide') for r in R] == [None] * 4 + [True] * 4


def test_the_target_of_a_strike_is_only_named_when_it_can_be_told():
    a, b = [mob(1, 2, 0, 80), mob(2, -2, 0, 80)], [mob(1, 2, 0, 70), mob(2, -2, 0, 80)]
    r = one(frame(1., *a), frame(1.5, *b), cast(1.5, 'exori frigo'))
    assert (r['target'], r['in_area'], r['struck'], r['tiles']) == (1, 1, 1, [[2, 0]])
    r = one(frame(1., *a), frame(1.5, *a), cast(1.5, 'exori frigo'))
    assert (r['target'], r['in_area'], r['struck']) == (None, None, None)
    r = one(frame(1., *a), frame(1.5, *a), cast(1.5, 'exori frigo'), {'type': 'target', 't': .5, 'id': 2, 'via': 'frame', 'conf': .9})
    assert (r['target'], r['in_area'], r['struck']) == (2, 1, 0)     # the red frame says who, the bar did not move
    far = [mob(1, 6, 0, 80)], [mob(1, 6, 0, 70)]
    assert one(frame(1., *far[0]), frame(1.5, *far[1]), cast(1.5, 'exori frigo'))['in_area'] is None                     # out of reach


def test_a_spell_around_a_target_of_another_player():
    a = [mob(1, 4, 0, 80), mob(2, 5, 1, 80), mob(3, -3, 0, 80), man(0, 3, 90)]
    b = [mob(1, 4, 0, 74), mob(2, 5, 1, 75), mob(3, -3, 0, 80), man(0, 3, 90)]
    r = one(frame(1., *a), frame(1.5, *b), cast(1.5, 'exori dir moe', KNIGHT))
    assert (r['who'], r['in_area'], r['struck']) == (KNIGHT, 2, 2) and [4, 0] in r['tiles']


def test_a_chain_has_no_tiles_and_a_most():
    S = [(k, 1 + k % 3, k // 3) for k in range(9)]
    r = one(frame(1., *[mob(k, x, y, 80) for k, x, y in S]), frame(1.5, *[mob(k, x, y, 70) for k, x, y in S]), cast(1.5, 'exevo fur tera'))
    assert (r['tiles'], r['in_area'], r['most'], r['struck'], r['target']) == (None, 9, 6, 6, None)


def test_the_damage_of_a_chain_needs_every_creature_in_reach():
    """Eight golems with a number each: the spell hits six of them, so two numbers are of somebody else."""
    a = [mob(i, 2 + i % 4, i // 4, 80) for i in range(8)]
    points = [number(1.5, 2 + i % 4, i // 4, 1000) for i in range(8)]
    r = one(frame(1., *a), frame(1.5, *a), cast(1.5, 'exevo fur tera'), *points)
    assert (r['in_area'], r['struck'], r['damage']) == (8, 6, None)
    r = one(frame(1., *a[:6]), frame(1.5, *a[:6]), cast(1.5, 'exevo fur tera'), *points[:6])
    assert (r['in_area'], r['struck'], r['damage']) == (6, 6, 6000)
    r = one(frame(1., *a[:6]), frame(1.5, *a[:6]), cast(1.5, 'exevo fur tera'), *points[:5])
    assert (r['in_area'], r['struck'], r['damage']) == (6, 5, None)


def test_a_number_that_does_not_fit_the_other_creatures_of_its_kind_is_left_out():
    """The game rolls an area spell once for all creatures of a kind."""
    a = [mob(1, 0, 2, 80), mob(2, 1, 2, 80), mob(3, 2, 2, 80), ant(4, 3, 2, 80)]
    points = lambda *V: [number(1.5, x, 2, v) for x, v in enumerate(V)]
    rows = frame(1., *a), frame(1.5, *a), cast(1.5, 'exevo ulus tera')
    r = one(*rows, *points(1300, 1300, 252, 700))                    # 252 is of somebody else, 700 is another kind of creature
    assert {c['id']: c['value'] for c in r['on']} == {1: 1300, 2: 1300, 3: None, 4: 700} and r['damage'] is None
    assert one(*rows, *points(1300, 1300, 1250, 700))['damage'] == 4550
    dead = frame(1., *a), frame(1.5, a[0], a[1], a[3]), frame(2., a[0], a[1], a[3]), rows[2]
    r = one(*dead, *points(1300, 1300, 252, 700))                    # golem 3 died of it: the game shows only the health that it still had
    assert {c['id']: (c['value'], c['by']) for c in r['on']}[3] == (252, 'number') and r['damage'] == 3552


def test_creatures_that_the_hit_killed_are_gone():
    """Golems 1 and 2 are in no picture after the words, golem 3 comes back, golem 4 stood where the picture ends one step later."""
    a = [mob(1, 1, 0, 9), mob(2, 0, 1, 30), mob(3, -1, 0, 40)]
    more = frame(2.), frame(2.5, mob(3, -1, 0, 40))
    r = one(frame(1., *a), frame(1.5), *more, cast(1.5, 'exori gran'))
    assert [(c['id'], c['hp0'], c['hp1'], c['by']) for c in r['on']] == [(1, 9, None, 'gone'), (2, 30, None, 'gone'), (3, 40, None, None)]
    assert (r['in_area'], r['struck']) == (3, 2)
    r = one(frame(1., *a[:2]), frame(1.5), *more[:1], cast(1.5, 'exori gran'))
    assert (r['in_area'], r['struck']) == (2, 2)                     # all of them died
    assert one(frame(1., *a[:2]), frame(1.5), cast(1.5, 'exori gran'))['struck'] is None                               # one picture is too little to say it
    walk = [frame(t, at=(-1, 0)) for t in (2., 2.5)]
    r = one(frame(1., mob(4, 6, 0, 50), mob(5, 7, 0, 50)), frame(1.5), *walk, cast(1.5, 'exevo gran mas tera'), table={'exevo gran mas tera': ROW})
    assert {c['id']: c['by'] for c in r['on']} == {4: 'gone', 5: None}


def test_a_bar_without_a_name_counts_when_two_pictures_show_it():
    """The name of golem 1 is read only seconds later, golem 2 stays without one, golem 3 is in one picture only."""
    late, never = {'name_from': 'track', 'known': 9.}, {'name': None, 'kind': 'unknown', 'known': 9.}
    r = one(frame(1., mob(1, 1, 0, 80, **late), mob(2, 0, 1, 80, **never)), frame(1.5, mob(1, 1, 0, 70, **late), mob(2, 0, 1, 80, **never), mob(3, -1, 0, 80, **never)),
            cast(1.5, 'exori gran'))
    assert ([c['id'] for c in r['on']], r['in_area'], r['struck'], r['known']) == ([1, 2], 2, 1, 2.6)


def test_two_casts_of_the_same_moment_share_what_fell():
    """The knight and the druid hit golem 1 in the same picture, only the druid reaches golem 2."""
    a, b = [mob(1, 1, 0, 80), mob(2, -1, 0, 80), man(2, 0, 90)], [mob(1, 1, 0, 60), mob(2, -1, 0, 70), man(2, 0, 90)]
    R = results([frame(1., *a), frame(1.5, *b), cast(1.5, 'exori gran'), cast(1.5, 'exori', KNIGHT)], ME)
    mine = next(r for r in R if r['who'] == ME)
    assert mine['shared'] and [(c['id'], c.get('shared')) for c in mine['on']] == [(1, True), (2, None)]
    alone = results([frame(1., *a), frame(1.5, *b), cast(1.5, 'exori gran'), frame(3., *b), frame(3.5, *b), cast(3.5, 'exori', KNIGHT)], ME)
    assert not any('shared' in r for r in alone)


def test_what_is_not_known_is_null_and_not_zero():
    r = one(frame(1., mob(1, 1, 0, 80)), frame(1.5, mob(1, 1, 0, 70)), cast(1.5, 'utori pox'))                         # no area in the table
    assert (r['tiles'], r['in_area'], r['struck']) == (None, None, None)
    r = one(frame(1., mob(1, 1, 0, 80)), frame(1.5, mob(1, 1, 0, 70)), cast(1.5, 'exori', KNIGHT, x=None, y=None))     # he is not in the picture
    assert (r['in_area'], r['struck']) == (None, None)
    r = one(frame(1.5, mob(1, 1, 0, 70)), cast(1.5, 'exori'))        # no picture before: the place is known, the fall is not
    assert (r['in_area'], r['struck'], r['on'][0]['hp0']) == (1, None, None)
    assert one(cast(1.5, 'exori'))['in_area'] is None
    assert results([cast(1.5, 'utani hur'), cast(2., 'some words')], ME) == []


def test_tiles_outside_of_the_picture_are_counted():
    r = one(frame(1.), frame(1.5), cast(1.5, 'exevo gran mas tera'))
    assert r['outside'] == sum(abs(y) > 5 for _, y in r['tiles']) == 2


def test_t_before_decides_which_picture_is_the_one_before():
    """The words were hidden in the picture before, so the cast can be older than it."""
    rows = frame(.5, mob(1, 1, 0, 90)), frame(1., mob(1, 1, 0, 70)), frame(1.5, mob(1, 1, 0, 70))
    assert one(*rows, cast(1.5, 'exori'))['struck'] == 0
    r = one(*rows, cast(1.5, 'exori', t_before=.5, known=2.))
    assert (r['struck'], r['on'][0]['hp0'], r['known']) == (1, 90, 2.6)


def test_rows_without_a_sighting_do_not_fill_the_area():
    """A label that only one picture had, and a golem that was seen for the last time long before."""
    a = [mob(1, 1, 0, 80), mob(2, 0, 1, 80, single=True), mob(3, 0, -1, None, seen=False, since=1.5, fill='past')]
    assert one(frame(1., *a), frame(1.5, *a), cast(1.5, 'exori'))['in_area'] == 1


def test_a_creature_that_is_hidden_for_a_moment_is_still_there():
    """Golem 2 was seen a second before the words and is under a label since then.  Golem 3 had 5 % then: it is dead."""
    r = one(frame(.5, mob(1, 1, 0, 80), mob(2, 0, 1, 80), mob(3, 0, -1, 5)), frame(1., mob(1, 1, 0, 80)), frame(1.5, mob(1, 1, 0, 70)), cast(1.5, 'exori'))
    assert [(c['id'], c['hp0'], c['hp1'], c['by']) for c in r['on']] == [(1, 80, 70, 'bar'), (2, None, None, None)]


def test_pictures_on_both_sides_of_a_cut_are_not_compared():
    rows = frame(1., mob(1, 1, 0, 80), mob(2, 0, 1, 80)), frame(1.5, mob(1, 1, 0, 70)), cast(1.5, 'exori')
    assert (one(*rows)['in_area'], one(*rows)['struck']) == (2, 1)
    r = one(*rows, {'type': 'cut', 't': 1.5, 'after': 1.})
    assert (r['in_area'], r['struck'], r['on'][0]['hp0']) == (1, None, None)


@pytest.mark.parametrize('seed', range(4))
def test_a_result_does_not_change_when_the_video_goes_on(seed):
    """What is known at a time T is made from the records that are known at T: a creature row that waits says only that it waits."""
    q, rows = random.Random(seed), []
    for k in range(80):
        t, crowd = k / 2, []
        for i in range(8):
            mark = q.choice(({}, {}, {}, {'known': t + q.choice((.5, 1., 3.)), **q.choice(({}, {'single': True}, {'fill': 'past', 'seen': False}, {'fill': 'both', 'seen': False}))}))
            crowd += [mob(i, q.randint(-2, 2), q.randint(-2, 2), q.randint(5, 100), **mark)] if q.random() < .8 else []
        rows += [frame(t, *crowd, party=[{'name': KNIGHT, 'hp': q.randint(1, 100)}] if k % 2 else None)]
        rows += [cast(t, q.choice(('exori', 'exevo tera hur', 'exori gran tera', 'exura sio "Some Knight"')), q.choice((ME, KNIGHT)), known=t + q.choice((.5, 2.)))] if q.random() < .6 else []
        rows += [{'type': 'cut', 't': t, 'after': t - .5, 'known': t + q.choice((.5, 4.))}] if q.random() < .1 else []
        rows += [{'type': 'target', 't': t, 'id': q.randint(0, 7), 'conf': .9, 'known': t + q.choice((0, 4.))}] if q.random() < .6 else []

    def upto(t):
        wait = lambda c: c if c.get('known', 0) <= t else {**{k: v for k, v in c.items() if k not in ('single', 'fill')}, 'known': t + .01}
        R = [{**r, 'creatures': [wait(c) for c in r['creatures']]} if r['type'] == 'frame' else r for r in rows if max(r['t'], r.get('known', 0)) <= t]
        return [r for r in results(R, ME) if r['known'] <= t]
    whole = results(rows, ME)
    assert len(whole) > 20 and all(upto(t) == [r for r in whole if r['known'] <= t] for t in np.arange(4, 40, .5))


def test_the_reader_writes_the_result_beside_the_cast():
    """From raw frames: the words of the druid appear in the third picture, and the golem in front of her loses health there."""
    vitals = dict.fromkeys(pipeline.SELF)
    raw = [{'t': .5 * k, 'ok': 1., 'vitals': vitals, 'pos': None, 'players': {}, 'labels': [{'name': 'Stone Golem', 'x': 2, 'y': 0, 'hp': 80 if k < 3 else 70, 'conf': .9}],
            'talk': [(ME, 0., 0., [('exevo tera hur', .9)])] if k >= 3 else []} for k in range(8)]
    out = pipeline.records(raw, Known(players=[ME], me=ME, creatures=['Stone Golem']), {'empty': {}, 'looks': {}}, pipeline.Options())
    c, r = (next(q for q in out if q['type'] == k) for k in ('cast', 'result'))
    assert (r['t'], r['who'], r['spell']) == (c['t'], c['who'], c['spell']) == (1.5, ME, 'exevo tera hur')
    assert (r['dir'], r['in_area'], r['struck'], r['on'][0]['by']) == ('e', 1, 1, 'bar') and [q['t'] for q in out] == sorted(q['t'] for q in out)


# -- numbers --------------------------------------------------------------------------------------------------------------------

def test_numbers_give_the_points():
    a, b = [mob(1, 1, 0, 80), mob(2, 0, 2, 80)], [mob(1, 1, 0, 80), mob(2, 0, 2, 80)]
    rows = frame(1., *a), frame(1.5, *b), cast(1.5, 'exevo ulus tera'), number(1.5, 0, 1, 812)
    r = one(*rows)                                                   # number 812 is one tile above golem 2; golem 1 is in the hole of the ring
    assert (r['in_area'], r['struck'], r['damage']) == (1, 1, 812) and r['on'][0]['by'] == 'number'
    r = one(frame(1., *a, mob(3, 3, 0, 80)), frame(1.5, *b, mob(3, 3, 0, 80)), *rows[2:])
    assert (r['in_area'], r['struck'], r['damage']) == (2, 1, None)  # one of the two was not read: no sum
    for wrong in (number(1.5, 0, 1, 812, 'fire'), number(1.5, 0, 1, 812, age=1.), number(1.5, 4, 1, 812)):              # other element, too old, too far
        assert one(*rows[:3], wrong)['struck'] == 0


def test_two_numbers_go_to_two_creatures():
    a = [mob(1, 0, 2, 80), ant(2, 1, 2, 80)]
    r = one(frame(1., *a), frame(1.5, *a), cast(1.5, 'exevo ulus tera'), number(1.5, 0, 2, 700), number(1.5, 1, 2, 900))
    assert {c['id']: c['value'] for c in r['on']} == {1: 700, 2: 900} and r['damage'] == 1600


def test_a_number_with_the_place_of_its_text():
    """The reader writes the middle of the text, not the tile: a number begins in the upper part of the tile, and a second one stands right of the first."""
    a = mob(1, 0, 2, 80), ant(2, 1, 2, 80)
    text = lambda t, x, y, value: {'type': 'number', 't': t, 'at': [x, y], 'value': value, 'color': 'green', 'kind': 'earth', 'seen': 3, 'conf': .9, 'known': t + .5}
    rows = frame(1., *a), frame(1.5, *a), cast(1.5, 'exevo ulus tera')
    r = one(*rows, text(1.25, .1, 1.7, 80), text(1.5, .1, 1.8, 700), text(1.5, 1.5, 1.7, 900))      # the first one is alone, so it is not of this spell
    assert {c['id']: c['value'] for c in r['on']} == {1: 700, 2: 900} and r['damage'] == 1600 and r['known'] == 3.2
    alone = frame(1., a[0]), frame(1.5, a[0]), cast(1.5, 'exevo ulus tera')
    assert one(*alone, text(1.25, .1, 1.8, 700))['damage'] == 700
    assert one(*alone, text(1., .1, 1.8, 700))['damage'] is None     # it was there before the words
    assert one(*alone, text(1.25, .1, .6, 700))['damage'] is None    # over another tile
    walk = frame(1., a[0], at=(1, 0)), *alone[1:]
    assert one(*walk, text(1.25, .1, 1.8, 700))['damage'] is None    # the picture moved in this moment: over whom was it?


def test_numbers_of_another_element_do_not_share():
    a = [mob(1, 0, 2, 80), man(1, 2, 90)]
    rows = frame(1., *a), frame(1.5, *a), cast(1.5, 'exevo ulus tera'), number(1.5, 0, 2, 700)
    pair = lambda w: next(r for r in results([*rows, cast(1.5, w, KNIGHT)], ME) if r['who'] == ME)
    assert 'shared' not in pair('exori gran') and pair('exevo tera hur').get('shared') is True


# -- runes and heals --------------------------------------------------------------------------------------------------------------

def test_a_rune_is_an_action_without_words():
    a, b = [mob(1, 4, 0, 80), mob(2, 5, 1, 80)], [mob(1, 4, 0, 70), mob(2, 5, 1, 70)]
    use = {'type': 'use', 't': 1.5, 'item': 'avalanche runes', 'left': 90, 'count': 1, 'conf': .9}
    r = one(frame(1., *a), frame(1.5, *b), use)
    assert (r['who'], r['spell'], r['in_area'], r['struck']) == (ME, 'avalanche rune', 2, 2)
    assert results([frame(1., *a), frame(1.5, *b), {**use, 'item': 'great mana potion'}], ME) == []


def test_a_heal_has_the_health_before_and_after_the_words():
    party = lambda v: [{'name': KNIGHT, 'hp': v, 'conf': .9}]
    rows = frame(1., man(2, 0, 40), party=party(41.5)), frame(1.5, man(2, 0, 70)), cast(1.5, f'exura sio "{KNIGHT}"')
    r = one(*rows, number(1.5, 2, 0, 2100, 'heal'))
    assert (r['target'], r['struck']) == (KNIGHT, 1)
    assert r['on'] == [{'id': 99, 'x': 2, 'y': 0, 'hp0': 41.5, 'hp1': 70, 'value': 2100, 'by': 'number', 'name': KNIGHT}]
    r = one(frame(1., hp=50.), frame(1.5, hp=80.), cast(1.5, 'exura vita'))
    assert (r['target'], r['on'][0]['hp0'], r['on'][0]['hp1'], r['on'][0]['by'], r['on'][0]['x']) == (ME, 50., 80., 'bar', 0)
    r = one(frame(1.), frame(1.5), cast(1.5, f'exura sio "{KNIGHT}"'))
    assert (r['struck'], r['on'][0]['hp0'], r['on'][0]['x']) == (None, None, None)                                     # he is not in the picture


def test_two_heals_of_the_same_moment_share_the_target():
    """One number stands over the knight, and two spells can have made it."""
    both = man(-1, 0, 90, 98, 'Some Paladin')
    rows = frame(1., man(2, 0, 40), both), frame(1.5, man(2, 0, 70), both), number(1.5, 2, 0, 2100, 'heal'), cast(1.5, f'exura sio "{KNIGHT}"')
    for other in (cast(1.5, f'exura sio "{KNIGHT}"', 'Some Paladin', known=2.), cast(1.5, 'exura med ico', KNIGHT, known=2.), cast(1.5, 'exura gran mas res', 'Some Paladin', known=2.)):
        R = results([*rows, other], ME)
        assert len(R) == 2 and all(r['shared'] for r in R) and {r['known'] for r in R} == {3.2}
        assert all(c.get('shared') is (True if c['by'] else None) for r in R for c in r['on'] or ())
    for other in (cast(1.5, 'exura san', 'Some Paladin'), cast(1.5, 'exori', KNIGHT)):                                 # another target, and no heal at all
        assert not any('shared' in r for r in results([*rows, other], ME))


def test_a_mass_heal_counts_the_players_around():
    a, b = [man(2, 0, 40), man(6, 0, 50, 98, 'Some Monk')], [man(2, 0, 60), man(6, 0, 50, 98, 'Some Monk')]
    r = one(frame(1., *a, hp=90.), frame(1.5, *b, hp=90.), cast(1.5, 'exura gran mas res'))
    assert (r['target'], r['in_area'], r['struck'], sorted(c['name'] for c in r['on'])) == (None, 2, 1, [ME, KNIGHT])


# -- turns ----------------------------------------------------------------------------------------------------------------------

class Tables:
    def __init__(self, casts, coverage, cuts=(), uses=()):
        """``uses``: (person, first possible time, time, item, how many)."""
        E = [('cast', *c, c[2], None) for c in casts] + [('cut', None, None, t, None, t, None) for t in cuts] + [('use', p, None, t, item, lo, n) for p, lo, t, item, n in uses]
        self.t = {'events': {k: np.array([e[i] for e in E], dtype=object if k in ('kind', 'group', 'name') else 'f8') for i, k in
                             enumerate(('kind', 'actor', 'group', 't_ms', 'name', 'lo_ms', 'value'))},
                  'coverage': {k: np.array([c[i] for c in coverage], dtype=object if k in ('channel', 'state') else 'f8') for i, k in
                               enumerate(('entity', 'channel', 't0_ms', 't1_ms', 'state'))}}
        self.t['events']['hi_ms'] = self.t['events']['t_ms']


def test_a_turn_is_a_spell_or_none_or_not_known():
    """The knight is in the picture for 14 s, and in the last 4 s his words are hidden."""
    h = Tables([(2, 'attack', 1000, 'exori'), (2, 'attack', 3300, 'exori gran'), (2, 'attack', 9400, 'exori'), (1, 'attack', 5000, 'exevo tera hur')],
               [(2, 'attack', 0, 10_000, 'read'), (2, 'attack', 10_000, 14_000, 'not_read'), (2, 'position', 0, 14_000, 'read'), (3, 'position', 0, 2500, 'read')])
    t = turns(h, 2, ['attack'])
    assert list(zip(t['t0_ms'].tolist(), t['spell'])) == [(1000, 'exori'), (3300, 'exori gran'), (5300, 'none'), (7300, 'none'), (9400, 'exori'), (11_400, 'not known')]
    assert np.isnan(t['late_ms'][[0, 2, 3, 5]]).all() and t['late_ms'][[1, 4]].tolist() == [300, 100] and set(t['group']) == {'attack'}
    assert set(turns(h, 2)['spell'][6:]) == {'not known'}            # nothing says that his heals could be read
    assert turns(h, 3, ['attack'])['spell'].tolist() == ['not known']                                # seen, but never his words
    assert turns(h, 4)['spell'].tolist() == []                       # nobody ever saw him


def test_time_out_of_the_picture_has_no_turns():
    h = Tables([(2, 'attack', 1000, 'exori'), (2, 'attack', 21_000, 'exori')], [(2, c, *t, 'read') for c in ('attack', 'position') for t in ((0, 5000), (19_000, 23_000))])
    t = turns(h, 2, ['attack'])
    assert list(zip(t['t0_ms'].tolist(), t['spell'])) == [(1000, 'exori'), (3000, 'none'), (19_000, 'none'), (21_000, 'exori')]


def test_a_cut_is_not_an_empty_turn():
    h = Tables([(2, 'healing', 500, 'exura')], [(2, 'healing', 0, 3600, 'read')], cuts=[2000])
    t = turns(h, 2)
    assert list(zip(t['t0_ms'].tolist(), t['spell'])) == [(500, 'exura'), (1500, 'not known'), (2500, 'none')]


def test_a_turn_is_as_long_as_the_spell_blocks_its_group():
    """A knight who heals himself every 2 s has no empty turns, and nobody can attack for 4 s after the largest spells."""
    seen = lambda who, g: [(who, g, 1000, 9000, 'read'), (who, 'position', 1000, 9000, 'read')]
    show = lambda t: list(zip(t['t0_ms'].tolist(), t['t1_ms'].tolist(), t['spell']))
    t = turns(Tables([(2, 'healing', k, 'exura ico') for k in range(1000, 8000, 2000)], seen(2, 'healing')), 2, ['healing'])
    assert show(t) == [(k, k + 2000, 'exura ico') for k in range(1000, 8000, 2000)] and t['late_ms'][1:].tolist() == [0, 0, 0]
    for w in ('flam', 'frigo', 'tera', 'vis'):
        t = turns(Tables([(1, 'attack', 1000, f'exevo gran mas {w}'), (1, 'attack', 5100, 'exevo tera hur')], seen(1, 'attack')), 1, ['attack'])
        assert show(t)[:2] == [(1000, 5000, f'exevo gran mas {w}'), (5100, 7100, 'exevo tera hur')] and t['late_ms'][1] == 100


def test_the_own_runes_are_turns():
    show = lambda uses, g='attack': [(a, b) for a, b in zip(*(turns(Tables([(1, g, 1000, 'exevo tera hur' if g == 'attack' else 'exura'), (1, g, 7000, 'exevo tera hur' if g == 'attack' else 'exura')],
                                     [(1, g, 0, 9000, 'read'), (1, 'position', 0, 9000, 'read')], uses=uses), 1, [g])[k].tolist() for k in ('t0_ms', 'spell')))][1:-1]
    assert show([]) == [(3000, 'none'), (5000, 'none')]
    assert show([(1, 2500, 3000, 'avalanche runes', 1)]) == [(3000, 'avalanche rune'), (5000, 'none')]
    assert show([(1, 1000, 5000, 'Avalanche Rune', 2)]) == [(3000, 'not known'), (5000, 'avalanche rune')]             # one more somewhere before it
    assert show([(1, 2500, 3500, 'stalagmite runes', 1)]) == [(3000, 'not known'), (5000, 'none')]                     # a rune that the table does not have
    assert show([(1, 2500, 3000, 'great mana potions', 1), (2, 2500, 3000, 'avalanche runes', 1)]) == [(3000, 'none'), (5000, 'none')]
    assert (3000, 'ultimate healing rune') in show([(1, 2500, 3000, 'ultimate healing runes', 1)], 'healing')
