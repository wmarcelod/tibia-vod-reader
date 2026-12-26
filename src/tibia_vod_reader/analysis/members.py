"""Each member of the party: healing and damage by the Party Hunt panel, health, monsters beside him, and how far away he is.  Only counted, nothing
is estimated: whom a monster attacks can not be seen."""
from __future__ import annotations

from collections import defaultdict

import numpy as np

from .data import AGREE, VIEW_X, VIEW_Y, Frame, Reading, near
from .roles import people, shown, species
from .stats import blocks, counter, share, spread, total

LINES = .1                                                           # a name that nobody knows needs this part of the lines of the best name
TOGETHER = 60.                                                       # seconds that a share needs, and that a player must be in view
LOW, APART = 20, 3.                                                  # percent; seconds between two readings of one moment
STAY, HOLE = 4., 2.                                                  # seconds


def _real(r: Reading, n: dict[str, int]) -> list[str]:
    """``n``: name -> how often it was read.  Without the names that are only a wrong reading of another one."""
    known, most = {r.me, *r.players}, max(n.values(), default=0)
    return [k for k in people(r) if k in n and (k in known or n[k] >= LINES * most)]


# -- healing and damage -----------------------------------------------------------------------------------------------------

def totals(r: Reading) -> dict:
    """Section ``members``.  The panel shows a total for each member since it was opened or reset, so the growth between two readings is exact, also when
    nobody saw how it came.  ``minutes``: points per second in every whole minute."""
    if not r.members:
        return {'measured': False, 'notes': [{'code': 'no_members'}]}
    names = _real(r, {k: max(map(len, v.values())) for k, v in r.members.items()})
    players: dict[str, dict] = {k: {'healing': None, 'damage': None} for k in names}
    together = {}
    for kind in ('healing', 'damage'):
        P = {}
        for k in names:
            parts, n = counter(*zip(*r.members[k][kind]), r.cuts) if kind in r.members[k] else ([], 0)
            if parts:
                P[k] = parts
                q = total(parts, n)
                players[k][kind] = {**q, 'per_second': round(q['grown'] / q['seconds'], 1), 'share': None, 'minutes': spread(blocks(parts), digits=0, wide=True)}
        seconds, grown = _common(P)
        together[kind] = {'members': len(P), 'seconds': round(seconds, 1)}
        if seconds >= TOGETHER and len(P) > 1:
            for k, v in grown.items():
                players[k][kind]['share'] = share(v, sum(grown.values()))
    players = {k: v for k, v in players.items() if v['healing'] or v['damage']}
    notes = [{'code': 'members_what'}] if players else [{'code': 'no_members'}]
    if players and any(q['seconds'] < .8 * max(v[k]['seconds'] for v in players.values() if v[k]) for k, q in together.items() if q['members']):
        notes.append({'code': 'members_apart'})
    return {'measured': bool(players), 'players': players, 'together': together, 'notes': notes}


def _common(P: dict[str, list]) -> tuple[float, dict[str, float]]:
    """Points of each member in the time in which the lines of all of them were read: a share needs the same time for everybody.  -> (seconds, points)."""
    W = [(-np.inf, np.inf)]
    for parts in P.values():
        W = [(max(a, p[0][0]), min(b, p[-1][0])) for a, b in W for p in parts if max(a, p[0][0]) < min(b, p[-1][0])]
    grown = {k: sum(float(np.diff(np.interp([a, b], *zip(*p)))[0]) for a, b in W for p in parts if p[0][0] <= a and b <= p[-1][0]) for k, parts in P.items()}
    return (float(sum(b - a for a, b in W)), grown) if P else (0., {})


# -- health -----------------------------------------------------------------------------------------------------------------

def health(r: Reading) -> dict:
    """Section ``party_health``: health of every member, from the own bar, from the party list, or else from the bar over him.  ``left_out``: moments
    below 20 % in the list that the bar over him denies."""
    H: dict[str, list[tuple[Frame, float]]] = defaultdict(list)
    bars: dict[str, list[tuple[Frame, float]]] = defaultdict(list)
    for f in r.frames:
        if r.me and f.hp is not None:
            H[r.me].append((f, f.hp))
        for k, v in (f.party or {}).items():
            if k != r.me:
                H[k].append((f, v))
        for k, c in f.players.items():
            if c.seen and c.hp is not None:
                bars[k].append((f, c.hp))
    listed = set(H) - {r.me}
    for k in bars:
        if k not in H:
            H[k] = bars[k]
    players = {}
    for k in _real(r, {k: len(v) for k, v in H.items()}):
        L, wrong = _moments(H[k]), []
        if k in listed:                                              # a wrong line of the list: the bar over him is far from empty in the same picture
            full = [f.t for f, v in bars.get(k, ()) if v > LOW + 2 * AGREE and f.party is not None]
            wrong = [q for q in L if any(q['t'] <= t <= q['end'] for t in full)]
            L = [q for q in L if q not in wrong]
        V = np.array([v for f, v in H[k] if not any(q['t'] - .006 <= f.t <= q['end'] + .006 for q in wrong)], float)
        if not len(V):
            continue
        players[k] = {'source': 'own' if k == r.me else 'party_list' if k in listed else 'bar', 'n': len(V), 'median': round(float(np.median(V)), 1),
                      'below': {str(q): share(int((V < q).sum()), len(V)) for q in (50, 30, 20)},
                      'low': {'n': len(L), 'one_picture': sum(q['pictures'] == 1 for q in L), 'left_out': len(wrong), 'list': L}}
    return {'measured': bool(players), 'players': players, 'notes': [{'code': 'low_moments'}] if players else [{'code': 'no_party_health'}]}


def _moments(H: list[tuple[Frame, float]]) -> list[dict]:
    """Times below 20 %: from the first to the last reading that was so low."""
    out: list[dict] = []
    before: Frame | None = None
    for f, v in H:
        if v < LOW:
            if before is not None and before.run == f.run and f.t - before.t <= APART:
                q = out[-1]
                q.update(end=round(f.t, 2), seconds=round(f.t - q['t'], 2), lowest=min(q['lowest'], round(v, 1)), pictures=q['pictures'] + 1)
            else:
                out.append({'t': round(f.t, 2), 'end': round(f.t, 2), 'seconds': 0., 'lowest': round(v, 1), 'pictures': 1})
        before = f if v < LOW else None
    return out


# -- places -----------------------------------------------------------------------------------------------------------------

def _at(r: Reading, f: Frame, who: str | None) -> tuple[int, int] | None:
    """Tiles from the own character."""
    return (0, 0) if who == r.me and who is not None else None if who not in f.players else (f.players[who].x, f.players[who].y)


def places(r: Reading) -> dict:
    """Section ``places``: how much of the time each player was on the screen, and how far from the own character and from the leader."""
    F = [f for f in r.frames if f.view]
    if not F:
        return {'measured': False, 'notes': [{'code': 'no_view'}]}
    all_ = sum(f.dt for f in F)
    players = {}
    for k in shown(r):
        G = [(p, f) for f in F if (p := _at(r, f, k)) is not None]
        s = sum(f.dt for _, f in G)
        far = lambda who: spread([near(p, q) for p, f in G if (q := _at(r, f, who)) is not None], whole=True, wide=True) if who not in (None, k) else None
        players[k] = {'seen': share(s, all_), 'seconds': round(s, 1), 'to_own': far(r.me), 'to_leader': far(r.leader)}
    return {'measured': True, 'players': players, 'notes': [{'code': 'only_in_view'}] if len(players) > 1 else []}


def beside(r: Reading) -> dict:
    """Section ``beside``: monsters on the 8 tiles around each player, by species.  ``longest``: the longest stay of one monster that was followed; its number
    can change when it is lost, and it is not always read, so all times are "at least"."""
    names = species(r)
    if not any(f.monsters for f in r.frames):
        return {'measured': False, 'notes': [{'code': 'no_monsters'}]}
    players = {}
    for who in shown(r):
        time, S, stays = 0., defaultdict(lambda: [0., 0.]), {}       # species -> [seconds with one or more, seconds of all together]; monster -> its stay
        longest: dict[str, tuple[float, float]] = {}
        for f in r.frames:
            p = _at(r, f, who)
            if not f.view or p is None or abs(p[0]) >= VIEW_X or abs(p[1]) >= VIEW_Y:            # not all tiles around him are in view
                continue
            time += f.dt
            here: dict[str, int] = defaultdict(int)
            for m in f.monsters:
                if m.name in names and near((m.x, m.y), p) <= 1:
                    k = names[m.name]
                    here[k] += 1
                    a, b, run = stays.get((f.part, m.id), (f.t, f.t, f.run))
                    if f.t - b > HOLE or run != f.run:
                        a = f.t
                    stays[f.part, m.id] = a, f.t, f.run
                    if f.t - a > longest.get(k, (0., 0.))[0]:
                        longest[k] = f.t - a, a
            for k, n in here.items():
                S[k][0] += f.dt
                S[k][1] += n * f.dt
        q: dict = {'seconds': round(time, 1), 'mean': None, 'species': {}}
        if time >= TOGETHER:
            q['mean'] = round(sum(v for _, v in S.values()) / time, 2)
            q['species'] = {k: {'seconds': round(a, 1), 'share': share(a, time), 'mean': round(b / time, 2),
                                'longest': {'seconds': round(longest[k][0], 1), 't': round(longest[k][1], 2)} if longest.get(k, (0.,))[0] >= STAY else None}
                            for k, (a, b) in sorted(S.items(), key=lambda q: -q[1][1])}
        players[who] = q
    some = any(q['mean'] is not None for q in players.values())
    return {'measured': some, 'players': players, 'notes': [{'code': 'beside_least'}] if some else [{'code': 'too_short'}]}
