"""Where everybody is: movement and laps of the own character, distance of the party to the leader."""
from __future__ import annotations

import numpy as np

from .data import VIEW_X, VIEW_Y, Reading, near
from .roles import shown
from .stats import share, spread
from .stops import standing, stops

EVERY, LONG, FAR, BACK = 5., 60., 25, 2                              # laps: seconds between starts, shortest lap, tiles away, tiles at the return
FAR_BINS = ('0', '1', '2', '3', '4', '5+')


def movement(r: Reading) -> dict:
    """Tiles walked, time that he stands, and laps of the route."""
    F = r.frames
    if not any(f.place for f in F):
        return {'measured': False, 'notes': [{'code': 'no_place'}]}
    if r.steps_seen < .98:                                           # most of the steps that were not seen are fast ones: the numbers would be too low
        return {'measured': False, 'notes': [{'code': 'steps_unknown', 'value': round(r.steps_seen, 3)}]}
    tiles = time = still = 0.
    since = 0
    for i, (a, b) in enumerate(zip(F, F[1:])):
        if a.run != b.run or a.piece != b.piece or a.place is None or b.place is None:
            since = i + 1
            continue
        dt = b.t - a.t
        d = near(a.place, b.place)
        tiles, time = tiles + d, time + dt
        if d:
            since = i + 1
        elif b.t - F[since].t >= 1:
            still += dt if b.t - F[since].t - dt >= 1 else b.t - F[since].t
    laps = _laps(r)
    out = {'measured': time > 0, 'seconds': round(time, 1), 'tiles_per_minute': None if not time else round(tiles * 60 / time, 1),
           'standing_share': share(still, time),
           'laps': laps, 'on_map': r.on_map, 'notes': [{'code': 'steps_low'}] if r.fps < 5 else []}
    if not r.on_map:
        out['notes'].append({'code': 'no_map'})
    if laps['n'] == 0:
        out['notes'].append({'code': 'no_laps'})
    return out


def _away(P: np.ndarray, i: int, tiles: int) -> int | None:
    """First later place that is so many tiles away.  It is near in most cases, so the search goes over longer and longer parts."""
    a, n = i, 64
    while a < len(P):
        far = np.abs(P[a:a + n] - P[i]).max(1) >= tiles
        if far.any():
            return a + int(far.argmax())
        a, n = a + n, 2 * n
    return None


def _heading(P: np.ndarray, i: int) -> np.ndarray | None:
    """Direction to the first later place that is 8 tiles away."""
    k = _away(P, i, 8)
    return None if k is None else (P[k] - P[i]) / np.hypot(*(P[k] - P[i]))


def _return(t: np.ndarray, P: np.ndarray, i: int) -> int | None:
    """When he is at this place again and walks in the same direction, after he was far away."""
    h, a = _heading(P, i), _away(P, i, FAR)
    if h is None or a is None:
        return None
    a, n = max(a, int(np.searchsorted(t, t[i] + LONG - 1e-9))), 256
    while a < len(P):
        for k in np.nonzero(np.abs(P[a:a + n] - P[i]).max(1) <= BACK)[0]:
            g = _heading(P, a + int(k))
            if g is not None and h @ g > .5:
                return a + int(k)
        a, n = a + n, 2 * n
    return None


def _laps(r: Reading) -> dict:
    """From a place every 5 s: how long until he is there again and walks in the same direction, after he was 25 tiles away.  The starts
    overlap, so ``n`` is the time in which a lap could be measured divided by the median lap, not the number of starts."""
    found, time = [], 0.
    G: dict = {}
    for f in r.frames:
        if f.place is not None:
            G.setdefault((0 if r.on_map else f.part, f.z), []).append((f.t, *f.place))
    for q in G.values():
        a = np.array(q, float)
        t, P = a[:, 0], a[:, 1:]
        last, starts = -1e9, []
        for i in range(len(t)):
            if t[i] - last < EVERY:
                continue
            last = t[i]
            k = _return(t, P, i)
            if k is None:
                continue
            j = i                                                    # he may stand here since a while: a lap goes from arrival to arrival
            while j and np.abs(P[j - 1] - P[i]).max() <= BACK:
                j -= 1
            starts.append((t[j], t[k] - t[j]))
        if starts:
            found += [d for _, d in starts]
            time += max(s + d for s, d in starts) - min(s for s, _ in starts)
    s = spread(found, digits=1)
    return {'n': int(time / s['median']) if found else 0, 'starts': len(found), 'median_s': s['median'], 'q1_s': s['q1'], 'q3_s': s['q3'],
            'per_hour': None if not found else round(3600 / s['median'], 1)}


def _tiles(D: list[tuple[int, int]]) -> dict:
    """``D``: (dx, dy) to the leader."""
    n = [0] * len(FAR_BINS)
    for d in D:
        n[min(near(d, (0, 0)), len(n) - 1)] += 1
    two = [d for d in D if near(d, (0, 0)) == 2]
    return {'n': len(D), 'share': {k: share(v, len(D)) for k, v in zip(FAR_BINS, n)},
            'straight_at_2': {'n': len(two), 'share': share(sum(0 in d for d in two), len(two))}}


def party(r: Reading) -> dict:
    """Distance of each member to the leader, and monsters beside each member."""
    if r.leader is None or not any(f.view for f in r.frames):
        return {'measured': False, 'notes': [{'code': 'no_leader' if r.leader is None else 'no_view'}]}
    F, me, L = r.frames, r.me, r.leader
    at = lambda f, n: (0, 0) if n == me else None if n not in f.players else (f.players[n].x, f.players[n].y)
    stand = set(standing(r))
    busy = {i for s in stops(r) for i in range(s.first, s.last + 1)}
    dist, walk, beside = {}, [], {}
    for n in shown(r):
        near_n = []
        D = []
        for i, f in enumerate(F):
            p = at(f, n)
            if not f.view or p is None:
                continue
            if abs(p[0]) < VIEW_X and abs(p[1]) < VIEW_Y:            # the tiles around him are inside the view
                near_n.append(sum(near((m.x, m.y), p) <= 1 for m in f.monsters))
            q = at(f, L)
            if n == L or q is None:
                continue
            if i in stand:
                D.append((p[0] - q[0], p[1] - q[1]))
            elif n == me and i not in busy:
                walk.append((p[0] - q[0], p[1] - q[1]))
        if D:
            dist[n] = _tiles(D)
        if near_n:
            beside[n] = {'n': len(near_n), 'mean': round(float(np.mean(near_n)), 2), 'three_or_more': share(sum(k >= 3 for k in near_n), len(near_n))}
    return {'measured': bool(dist or beside), 'distance': dist, 'distance_while_walking': _tiles(walk) if walk else None, 'monsters_beside': beside,
            'notes': [] if dist or L == me else [{'code': 'leader_never_stands'}]}
