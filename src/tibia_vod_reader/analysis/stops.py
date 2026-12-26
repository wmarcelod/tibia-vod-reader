"""Stops of the leader: where he stands and fights, what is alive when he leaves, and how the own character follows.  And kills."""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import Counter
from dataclasses import dataclass

import numpy as np

from .data import VIEW_X, VIEW_Y, Creature, Frame, Reading, near
from .roles import species
from .stats import rate, share, spread

STAND, UNSEEN, JOIN = 4., 3.5, 4.                                    # seconds
BOX_TILES, BOX_MONSTERS = 3, 3
EDGE = 1                                                             # tiles from the border of the view


@dataclass(slots=True)
class Stop:
    first: int                                                       # frame in which the leader is seen at this place
    last: int                                                        # last frame in which he is seen there
    place: tuple[int, int]
    came: bool = False                                               # he was seen somewhere else just before: the start is real
    left: bool = False                                               # he was seen somewhere else just after: the end is real


def stops(r: Reading) -> list[Stop]:
    """The leader stays within 1 tile of a place for 4 s or more.  He may be hidden for up to 3.5 s.  Two stops at the same place
    with less than 4 s between them are one stop."""
    if 'stops' in r.cache:
        return r.cache['stops']
    F, L = r.frames, [r.tile(f, r.leader) for f in r.frames]
    seen = [i for i, p in enumerate(L) if p is not None]
    same = lambda i, j: F[i].piece == F[j].piece and F[i].run == F[j].run
    out: list[Stop] = []
    k = 0
    while k < len(seen):
        a = b = k
        while b + 1 < len(seen) and F[seen[b + 1]].t - F[seen[b]].t <= UNSEEN and same(seen[a], seen[b + 1]) and near(L[seen[b + 1]], L[seen[a]]) <= 1:
            b += 1
        if F[seen[b]].t - F[seen[a]].t >= STAND:
            s = Stop(seen[a], seen[b], L[seen[a]])
            if out and same(out[-1].last, s.first) and near(out[-1].place, s.place) <= 2 and F[s.first].t - F[out[-1].last].t < JOIN:
                out[-1].last = s.last
            else:
                out.append(s)
            k = b + 1
        else:
            k += 1
    where = {i: n for n, i in enumerate(seen)}
    for s in out:
        n = where[s.first]
        s.came = n > 0 and same(seen[n - 1], s.first) and F[s.first].t - F[seen[n - 1]].t <= UNSEEN
        n = where[s.last]
        s.left = n + 1 < len(seen) and same(seen[n + 1], s.last) and F[seen[n + 1]].t - F[s.last].t <= UNSEEN
    r.cache['stops'] = out
    return out


def standing(r: Reading, after: float = 3.) -> list[int]:
    """Frames in which the leader stands and is seen, from ``after`` seconds after the start of the stop: everybody has arrived."""
    return [i for s in stops(r) for i in range(s.first, s.last + 1) if r.frames[i].t - r.frames[s.first].t >= after and r.tile(r.frames[i], r.leader)]


def around(f: Frame, place: tuple[int, int], tiles: int) -> list[Creature]:
    return [m for m in f.monsters if near((f.place[0] + m.x, f.place[1] + m.y), place) <= tiles]


def health(M: list[Creature]) -> float | None:
    """Sum of the health in percent.  A monster whose bar was not read counts as the mean of the others."""
    k = [m.hp for m in M if m.hp is not None]
    return 0. if not M else None if not k else sum(k) * len(M) / len(k)


def usual_distance(r: Reading) -> int:
    """How far from the leader the own character stands: a druid that heals from 4 tiles has arrived when he is at 4 tiles."""
    if 'usual' not in r.cache:
        d = [near(r.tile(r.frames[i], r.leader), r.frames[i].place) for i in standing(r)]
        r.cache['usual'] = max(3, round(float(np.median(d))) + 1) if len(d) >= 20 else 3
    return r.cache['usual']


def boxes(r: Reading) -> list[dict]:
    """The stops with three or more monsters within 3 tiles."""
    if 'boxes' in r.cache:
        return r.cache['boxes']
    F, out, own = r.frames, [], r.leader != r.me
    usual = usual_distance(r) if own else 0
    for s in stops(r):
        G = [f for f in F[s.first:s.last + 1] if f.place is not None and f.view]
        n = [len(around(f, s.place, BOX_TILES)) for f in G]
        if max(n, default=0) < BOX_MONSTERS:
            continue
        a, b = F[s.first], F[s.last]
        end = around(b, s.place, BOX_TILES)
        q = {'t': round(a.t, 2), 'end': round(b.t, 2), 'seconds': round(b.t - a.t, 2), 'start_seen': s.came, 'end_seen': s.left,
             'monsters_start': next((k for f, k in zip(G, n) if f.t - a.t >= 1), n[-1]), 'monsters_most': max(n), 'monsters_end': len(end),
             'health_left': (lambda v: None if v is None else round(v))(health(end)), 'stop': s}
        if own:
            q.update(_follow(r, s, usual))
        out.append(q)
    r.cache['boxes'] = out
    return out


def _follow(r: Reading, s: Stop, usual: int, within: float = 12.) -> dict:
    """How the own character comes and goes, in seconds from the start or the end of the stop (negative: before the leader)."""
    F, a, b = r.frames, r.frames[s.first], r.frames[s.last]
    at = lambda f: f.place is not None and near(f.place, s.place) <= usual
    same = lambda f: f.run == a.run and f.piece == a.piece
    out: dict = {'own_arrival': None, 'own_leave': None, 'own_first_step': None}
    if s.came:
        i = s.first
        while i <= s.last and not at(F[i]):
            i += 1
        if i <= s.last:
            while i > 0 and at(F[i - 1]) and same(F[i - 1]) and a.t - F[i - 1].t <= within:
                i -= 1
            out['own_arrival'] = round(F[i].t - a.t, 2)
    if s.left:
        after = [f for f in F[s.last:r.at(b.t + within) + 1] if same(f) and f.place is not None]
        if after and at(after[0]):
            gone = next((f for f in after if not at(f)), None)
            out['own_leave'] = None if gone is None else round(gone.t - b.t, 2)
        step = next((f for f in after if f.place != b.place), None)
        out['own_first_step'] = None if step is None else round(step.t - b.t, 2)
    return out


def measure(r: Reading) -> dict:
    """Section ``boxes``."""
    if r.leader is None or not any(f.place for f in r.frames):
        return {'measured': False, 'notes': [{'code': 'no_leader' if r.leader is None else 'no_place'}]}
    F = r.frames
    seen = sum(f.dt for f in F if r.tile(f, r.leader))
    if not seen:
        return {'measured': False, 'leader_seen': 0., 'notes': [{'code': 'leader_hidden', 'value': 0.}]}
    B = boxes(r)
    time = sum(q['seconds'] for q in B)
    cycle, holes = [], 0
    for p, q in zip(B, B[1:]):
        if _no_hole(r, p['stop'], q['stop']) and p['end_seen'] and q['end_seen']:
            cycle.append(q['end'] - p['end'])
        else:
            holes += 1
    g = lambda k: [q.get(k) for q in B]
    out = {'measured': True, 'n': len(B), 'per_hour': rate(len(B), r.seconds), 'leader_seen': share(seen, r.seconds), 'time_share': share(time, r.seconds),
           'seconds': spread(g('seconds'), r.step), 'seconds_start_seen': spread([q['seconds'] for q in B if q['start_seen']], r.step),
           'start_seen': share(sum(g('start_seen')), len(B)), 'monsters_start': spread(g('monsters_start'), whole=True),
           'monsters_most': spread(g('monsters_most'), whole=True), 'monsters_end': spread(g('monsters_end'), whole=True),
           'health_left': spread(g('health_left'), digits=0),
           'cycle_s': {**spread(cycle, r.step), 'left_out': holes}}
    if r.leader != r.me:
        out['own'] = {'near_tiles': usual_distance(r), 'arrival': spread(g('own_arrival'), digits=2), 'leave': spread(g('own_leave'), digits=2),
                      'first_step': spread(g('own_first_step'), digits=2)}
    out['spells'] = _ages(r, B)
    left = _left_behind(r, B)
    out['left_behind'] = {'n': len(left), 'per_box': share(sum(left), len(left), 2), 'boxes_with_some': share(sum(k > 0 for k in left), len(left))}
    out['list'] = [{k: v for k, v in q.items() if k != 'stop'} for q in B]
    out['notes'] = [{'code': 'boxes_rough'}, *([{'code': 'gone_high'}] if any(left) else [])]
    if out['leader_seen'] is not None and out['leader_seen'] < .6:
        out['notes'].append({'code': 'leader_hidden', 'value': out['leader_seen']})
    return out


def _no_hole(r: Reading, a: Stop, b: Stop) -> bool:
    """The leader was never out of view for more than 3.5 s from the end of one stop to the start of the next."""
    F = r.frames
    last = F[a.last].t
    for f in F[a.last + 1:b.first + 1]:
        if f.run != F[a.last].run or f.piece != F[a.last].piece:
            return False
        if r.tile(f, r.leader):
            if f.t - last > UNSEEN:
                return False
            last = f.t
    return True


def _ages(r: Reading, B: list[dict]) -> dict:
    """player -> spell -> seconds since the start of the box, only for boxes whose start was seen."""
    A: dict[str, dict[str, list[float]]] = {}
    T = [c.t for c in r.casts]
    for q in B:
        if q['start_seen']:
            for c in r.casts[bisect_left(T, q['t']):bisect_right(T, q['end'])]:
                A.setdefault(c.who, {}).setdefault(c.words, []).append(c.t - q['t'])
    out = {}
    for who, S in A.items():
        out[who] = {w: {'n': len(v), 'within_2s': share(sum(x <= 2 for x in v), len(v)), 'from_2_to_5s': share(sum(2 < x <= 5 for x in v), len(v)),
                        'later': share(sum(x > 5 for x in v), len(v)), 'median': spread(v, r.step)['median']}
                    for w, v in sorted(S.items(), key=lambda k: -len(k[1]))}
    return out


# -- monsters that disappear ------------------------------------------------------------------------------------------------

@dataclass(slots=True)
class Life:
    name: str
    first: int                                                       # frames
    last: int
    start_hp: float | None
    hp: float | None                                                 # last health that was read
    place: tuple[int, int]                                           # last tile
    x: int
    y: int


def lives(r: Reading) -> dict[int, Life]:
    """Every followed monster: when and where it was seen first and last."""
    if 'lives' not in r.cache:
        D: dict[tuple[int, int], Life] = {}
        for i, f in enumerate(r.frames):
            for m in f.monsters if f.place is not None else ():
                k = D.get((f.part, m.id))
                p = f.place[0] + m.x, f.place[1] + m.y
                if k is None:
                    D[f.part, m.id] = Life(m.name, i, i, m.hp, m.hp, p, m.x, m.y)
                else:
                    k.last, k.place, k.x, k.y = i, p, m.x, m.y
                    k.hp = m.hp if m.hp is not None else k.hp
        r.cache['lives'] = D
    return r.cache['lives']


def _again(r: Reading, k: Life, within: float, tiles: int | None, used: set) -> bool:
    """The same monster was lost and followed again under another number."""
    F = r.frames
    if 'births' not in r.cache:
        r.cache['births'] = {}
        for i, n in lives(r).items():
            r.cache['births'].setdefault(n.name, []).append((n.first, i, n))
    N = r.cache['births'][k.name]
    for first, i, n in N[bisect_right(N, k.last, key=lambda q: q[0]):]:
        if F[first].t - F[k.last].t > within:
            break
        if i not in used and (tiles is None or near(_born(r, n, i), k.place) <= tiles) and (None in (n.start_hp, k.hp) or -30 <= n.start_hp - k.hp <= 5):
            used.add(i)
            return True
    return False


def _born(r: Reading, n: Life, i: tuple[int, int]) -> tuple[int, int]:
    f = r.frames[n.first]
    m = next(m for m in f.monsters if m.id == i[1])
    return f.place[0] + m.x, f.place[1] + m.y


def _left_behind(r: Reading, B: list[dict]) -> list[int]:
    """Per box: monsters with more than 20 % health that were last seen near the border of the view while the party left, and that did
    not come back within 15 s.  More than are really left behind: other players kill some of them outside of the view."""
    out, used = [], set()
    L = [k for k in lives(r).values() if k.hp is not None and k.hp > 20 and (abs(k.x) >= VIEW_X - EDGE or abs(k.y) >= VIEW_Y - EDGE)]
    L.sort(key=lambda k: k.last)
    for q, n in zip(B, [*(b['t'] for b in B[1:]), r.end]):
        s = q['stop']
        until = min(n, q['end'] + 15)
        a, b = (bisect_left(L, t - 1e-9, key=lambda k: r.frames[k.last].t) for t in (q['end'] - 1, until))
        out.append(sum(k.first <= s.last and near(k.place, s.place) <= VIEW_X and not _again(r, k, 15., None, used) for k in L[a:b]))
    return out


def kills(r: Reading) -> dict:
    """Section ``kills``: a monster at 35 % or less that disappears while its place can still be seen is dead.  A lower bound:
    monsters that die from more health in one hit, or that were never read, are missing."""
    F, C, n = r.frames, Counter(), 0
    if not any(f.monsters for f in F):
        return {'measured': False, 'notes': [{'code': 'no_monsters'}]}
    if not any(f.place for f in F):
        return {'measured': False, 'notes': [{'code': 'no_place'}]}
    used: set = set()
    names = species(r)                                               # without the players that were read as a monster
    for k in lives(r).values():
        if k.hp is None or k.hp > 35 or k.name not in names:
            continue
        a = F[k.last]
        after = [f for f in F[k.last + 1:k.last + 1 + max(2, round(1 / r.step))] if f.run == a.run and f.piece == a.piece and f.view and f.place is not None]
        inside = [abs(k.place[0] - f.place[0]) <= VIEW_X - EDGE and abs(k.place[1] - f.place[1]) <= VIEW_Y - EDGE for f in after]
        if len(after) >= 2 and all(inside) and not _again(r, k, 2., 2, used):
            C[names[k.name]] += 1
            n += 1
    return {'measured': True, 'n': n, 'per_hour': rate(n, r.seconds), 'monsters': dict(C.most_common()), 'notes': [{'code': 'kills_low'}]}
