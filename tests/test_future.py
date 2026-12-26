"""Nothing that is known at one moment may change later: the same video, cut at a random time, must give the same records up to there."""
import copy
import json
import random

import numpy as np
import pytest

from tibia_vod_reader import pipeline, slots
from tibia_vod_reader.reader import Known
from tibia_vod_reader.view import Pair

ME, PLAYERS, MONSTERS = 'Some Druid', ('Some Knight', 'Some Monk'), ('Stone Golem', 'Cave Rat', 'Druid Familiar')
WORDS = 'exori', 'exori gran', 'exura', 'exura sio "Some Knight"', 'exevo mas san'
MARKS = 'single', 'fill', 'known'                                    # fields of a creature that need later pictures
NAME = 'name', 'name_from', 'kind', 'cast_visible'                   # and these, in a row with ``known`` whose name comes from another picture


def video(seed: int, n: int = 160) -> list[dict]:
    """Raw frames with everything that can go wrong: hidden labels, wrong words, unread names, single sightings, holes, frozen pictures."""
    r, q = random.Random(seed), random.Random(seed + 1000)
    said, points, sentence = [], {p: [0, 0] for p in (ME, *PLAYERS)}, None
    at = {p: [r.randint(-3, 3), r.randint(-3, 3)] for p in PLAYERS}
    new = lambda: [r.choice(MONSTERS), r.randint(-6, 6), r.randint(-4, 4), 100]
    beasts, text, lines, out, x0, hole, clock, amount, ring = [new() for _ in range(6)], [], [], [], 0, 0, 61200, 500, 1
    for i in range(n):
        t = i / 2
        clock += .5 if r.random() > .01 else r.choice([-900, 700])   # an edited video
        dx, jump = r.choice((1, -1, 0)) if r.random() < .5 else 0, r.random() < .02
        x0 += dx + 60 * jump
        if jump:
            beasts[:] = [new() for _ in beasts]
        for b in beasts:
            b[1] += r.choice((0, 0, 0, 1, -1)) - dx
            b[3] -= r.choice((0, 0, 5, 10))
            b[:] = b if b[3] > 0 and abs(b[1]) <= 8 else new()
        for p in at.values():
            p[0] = min(6, max(-6, p[0] - dx + r.choice((0, 0, 0, 1, -1))))
        for k in text:
            k[1] -= dx
        for who in (ME, *PLAYERS):
            if r.random() < .3:
                x, y = at.get(who, (0, 0))
                old = next((k for k in text if k[0] == who and (k[1], k[2]) == (x, y)), None)
                text += [] if old else [[who, x, y, [], t]]
                (old or text[-1])[3].append(r.choice(WORDS))
                (old or text[-1])[4] = t
                if r.random() < .5:
                    lines.append((f'{int(clock) // 3600 % 24:02}:{int(clock) // 60 % 60:02} {who} [500]: exori', .9))
        text = [k for k in text if t - k[4] < 3]
        hole = hole - 1 if hole else r.choice((1, 4, 9)) if r.random() < .02 else 0
        sure = r.choice((.1, .3)) if jump or r.random() < .05 else .9
        f = {'t': t, 'ok': 1., 'pair': Pair(r.random() < .02, .5, .02, float(dx), 0., sure), 'skip': r.choice((.2, .9))}
        out.append(f)
        if hole:
            continue
        seen = {k: tuple(v) for k, v in at.items() if r.random() < .85}
        f['vitals'] = {**dict.fromkeys(pipeline.SELF), 'hp_pct': 90., 'conf': .9} if r.random() < .9 else None
        f['labels'] = [{'name': b[0] if r.random() < .93 else '?', 'x': b[1], 'y': b[2], 'hp': b[3] if r.random() < .8 else None, 'conf': .9} for b in beasts
                       if r.random() < .75] + [{'name': k, 'x': v[0], 'y': v[1], 'hp': 90, 'conf': .8} for k, v in seen.items()]
        f['players'], f['clear'] = seen, {ME: r.random() < .9, **{k: r.random() < .8 for k in seen}}
        f['talk'] = [(k[0] if r.random() < .9 else '?', k[1] + r.uniform(-.1, .1), k[2], [(w if r.random() < .9 else r.choice(('?', *WORDS)), r.uniform(.5, 1)) for w in k[3]])
                     for k in text if r.random() < .85]
        f['pos'] = (32000 + x0 + 90 * (r.random() < .01), 31000, r.choice((6, 7)) if r.random() < .03 else 7, .9, 1.) if r.random() < .9 else None
        if q.random() < .5:                                          # the Server Log in the second window
            who, golem = q.choice(PLAYERS), f'{q.randint(1, 900)} hitpoints'
            said.append((f'{int(clock) // 3600 % 24:02}:{int(clock) // 60 % 60:02} ' + q.choice((
                f'{who} loses {golem} due to an attack by a stone golem.', f'{who} was healed by {ME} for {golem}.', 'some words without a meaning')), .9))
        f['chat'] = [lines[-8:], said[-8:]]
        sentence = q.choice((sentence, sentence, None, ('You are exhausted.', .8)))
        f['message'] = sentence
        if i % 4 == 0:
            for k in points.values():
                k[0], k[1] = k[0] + q.randint(0, 900), k[1] + q.randint(0, 900)
            wrong = lambda v: v * 10 if q.random() < .05 else v // 10 if q.random() < .05 else v
            f['members'] = [{'name': k, 'damage': wrong(v[0]), 'healing': wrong(v[1]), 'balance': None, 'c': {'damage': .9, 'healing': .9}} for k, v in points.items()]
        f['amounts'] = [{'t': t - .5, 'bar': 1, 'slot': 2, 'from': amount, 'to': amount - 1, 'known': t}] if r.random() < .3 else []
        amount -= len(f['amounts'])
        f['equipment'] = [{'t': t - .5, 'slot': 'ring', 'from': ring, 'to': 3 - ring, 'known': t}] if r.random() < .3 else []
        ring = 3 - ring if f['equipment'] else ring
        f['icons'] = [{'t': t, 'icon': r.randint(1, 3), 'left': 1.}] if r.random() < .3 else []
    return out


def rows(frames: list[dict]) -> list[tuple[float, dict]]:
    """(known, record) of everything; each creature of a picture is a row of its own."""
    look = [np.full((20, 28, 3), 60, np.uint8), np.full((20, 28, 3), 62, np.uint8)]
    k = Known(players=[*PLAYERS, ME], me=ME, creatures=list(MONSTERS))
    out = []
    own = {'bars': True, 'numbers': True}
    for r in pipeline.records(copy.deepcopy(frames), k, {'empty': {}, 'looks': dict.fromkeys(slots.WORN, look), 'own': own}, pipeline.Options()):
        for q in r.pop('creatures', ()):
            out.append((q.get('known', r['t']), {'type': 'creature', 't': r['t'], **q}))
        if r['type'] == 'cast':
            del r['seen']                                            # counts the pictures after ``known`` too (docs/FORMAT.md)
        out.append((r.get('known', r['t']), r))
    return out


def until(R: list[tuple[float, dict]], t: float) -> list[str]:
    return sorted(json.dumps(r, sort_keys=True) for k, r in R if k <= t)


@pytest.mark.parametrize('seed', range(6))
def test_what_is_known_does_not_change(seed):
    F = video(seed)
    whole = rows(F)
    for n in random.Random(seed).sample(range(8, len(F)), 8):
        part = rows(F[:n])
        assert until(part, F[n - 1]['t']) == until(whole, F[n - 1]['t'])
        late = lambda r: MARKS + NAME if 'known' in r and (r['name'] is None or r.get('name_from') == 'track') else MARKS
        plain = lambda R: [{k: v for k, v in r.items() if k not in late(r)} for _, r in R if r['type'] == 'creature' and r['t'] <= F[n - 1]['t']]
        assert plain(part) == plain(whole)                           # and without these marks all rows of a picture depend on the past only


def test_the_videos_have_everything():
    R = [r for s in range(6) for _, r in rows(video(s))]
    assert {'frame', 'creature', 'cast', 'chat', 'log', 'message', 'member', 'gap', 'amount', 'equip', 'cooldown', 'clock', 'cut'} <= {r['type'] for r in R}
    assert {w for r in R if r['type'] == 'cut' for w in r['why']} == {'clock', 'place', 'picture', 'creatures'}
    assert {r.get('fill') for r in R if r['type'] == 'creature'} == {None, 'past', 'both'} and any(r.get('single') for r in R)
    assert {r.get('name_from') for r in R if r['type'] == 'creature'} == {None, 'track'} and any(r['type'] == 'creature' and r['name'] is None for r in R)
    assert any(r.get('floor') for r in R) and any(r.get('repeated') for r in R) and any(r.get('t_before', 0) is None for r in R)


def test_a_member_never_goes_down():
    for s in range(6):
        for n in (ME, *PLAYERS):
            for k in ('damage', 'healing'):
                V = [r[k] for _, r in rows(video(s)) if r['type'] == 'member' and r['name'] == n and r[k] is not None]
                assert len(V) > 20 and V == sorted(V)


def test_the_test_can_fail():
    """The same rows without ``known``: a filled row tells that the creature comes back."""
    F = video(1)
    bare = lambda R: [(r['t'], {k: v for k, v in r.items() if k != 'known'}) for _, r in R]
    whole = bare(rows(F))
    assert any(until(bare(rows(F[:n])), F[n - 1]['t']) != until(whole, F[n - 1]['t']) for n in range(20, 60, 5))
