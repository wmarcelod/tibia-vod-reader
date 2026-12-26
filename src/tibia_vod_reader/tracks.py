"""Creatures over time: every bar of every picture belongs to one creature, and the creature keeps its number.

The bars of two pictures are paired all together (the cheapest set of pairs, not the best pair first), so two creatures that cross do not
exchange their numbers when their health or their names differ.  The walking of the own character moves all places at once: that step is
found first, and what is left is the movement of the creature itself.

A player has a name that nobody else has.  So he keeps one number for the whole part, however far he went between two pictures."""
from __future__ import annotations

import numpy as np

FAR = 1e6
ALONE = 2.4                       # price of a bar or a creature without a partner; a pair must be cheaper than two of them
AFTER = .01                       # what is decided by "nothing came until t" is known just after t
HEAL = 12                         # a monster does not gain more health than this between two pictures
UNKNOWN = '?', None
FIRM = .89                        # ``conf`` of a piece of a name that is enough alone (200 points of letters)


def assign(cost: np.ndarray) -> list[tuple[int, int]]:
    """Pairs (row, column) with the lowest total price; a pair of ``FAR`` or more is no pair.  (Hungarian method, rows <= columns inside.)"""
    if not cost.size:
        return []
    turn = cost.shape[0] > cost.shape[1]
    c = cost.T if turn else cost
    n, m = c.shape
    u, v, p, way = np.zeros(n + 1), np.zeros(m + 1), np.zeros(m + 1, int), np.zeros(m + 1, int)
    for i in range(1, n + 1):
        p[0], j0 = i, 0
        low, used = np.full(m + 1, np.inf), np.zeros(m + 1, bool)
        while True:
            used[j0] = True
            i0 = p[j0]
            free = np.flatnonzero(~used[1:]) + 1
            cur = c[i0 - 1, free - 1] - u[i0] - v[free]
            better = cur < low[free]
            low[free[better]], way[free[better]] = cur[better], j0
            j1 = free[low[free].argmin()]
            d = low[j1]
            u[p[used]] += d
            v[used] -= d
            low[~used] -= d
            j0 = j1
            if p[j0] == 0:
                break
        while j0:
            p[j0] = p[way[j0]]
            j0 = way[j0]
    out = [(int(p[j]) - 1, j - 1) for j in range(1, m + 1) if p[j]]
    out = [(i, j) for i, j in out if c[i, j] < FAR]
    return [(j, i) for i, j in out] if turn else out


def _firm(m: dict) -> bool:
    """A whole name was read, or a big piece of it."""
    return m['name'] not in UNKNOWN and (m.get('name_from') != 'part' or m['conf'] >= FIRM)


def _price(k: dict, m: dict, x: int, y: int, t: float, players) -> float:
    """Price of "this bar is that creature"; the own step is already taken out of ``x`` and ``y``."""
    far = max(abs(x - k['x']), abs(y - k['y']))
    if far > 1 + 3 * (t - k['t']):
        return 3. if m['name'] in players and m['name'] == k['name'] else FAR                  # nobody else has this name
    if m['name'] not in UNKNOWN and k['name'] and m['name'] != k['name']:
        if k['firm'] or not _firm(m):
            return FAR
        far += 1                                                     # one small piece was all that spoke for the old name
    if m.get('player') is not None and k['name'] and m['player'] != (k['name'] in players):
        return FAR                                                   # a bar without a name stands at the place of the other kind
    p = float(far)
    if m['hp'] is None:
        p += .3
    else:
        less = k['hp'] - m['hp']
        if less < -HEAL and k['name'] not in players:
            return FAR
        p += less / 40 if less >= 0 else -less / 10
    if m['name'] in UNKNOWN or not k['name']:
        p += .3
        hint = m.get('hint') or {}
        if k['name'] and hint:                                       # a few pixels of letters: too little for a name, enough to prefer one
            p -= .4 * (hint.get(k['name'], 0) - max([v for n, v in hint.items() if n != k['name']], default=0)) / 100
    return p


def _step(T: list[dict], M: list[dict], X: int, Y: int, t: float, players, hints: list[tuple[float, float, float, float]]) -> tuple[tuple[int, int], float]:
    """The step of the picture in tiles (the own step, turned round) that explains most bars -> (step, how sure).
    ``hints``: what else says something about it, as (dx, dy, points, tolerance in tiles)."""
    vote: dict[tuple[int, int], float] = {}
    for k in T:
        for m in M:
            same = bool(k['name']) and k['name'] == m['name']
            if not same and k['name'] and m['name'] not in UNKNOWN:
                continue
            less = 0 if m['hp'] is None else k['hp'] - m['hp']
            if -8 <= less <= 45:
                d = m['x'] - (k['x'] - X), m['y'] - (k['y'] - Y)
                if max(map(abs, d)) <= 6:
                    vote[d] = vote.get(d, 0) + (.5 if k['name'] in players else 1. if same else .35) * (1 - abs(less) / 60)
    for x, y, points, free in hints:
        for dx in range(round(x - free), round(x + free) + 1):
            for dy in range(round(y - free), round(y + free) + 1):
                vote[dx, dy] = vote.get((dx, dy), 0) + points * (1 - .4 * max(abs(dx - x), abs(dy - y)) / (free + 1))
    total = sum(vote.values()) or 1.
    vote[0, 0] = vote.get((0, 0), 0) + .4
    D = max(vote, key=lambda d: vote[d] - .05 * (abs(d[0]) + abs(d[1])))
    return D, (vote[D] - .4 * (D == (0, 0))) / total


class _Map:
    """The place on the map says where the own way must be.  A map pixel of two tiles leaves the last tile open, so it is a hint and no answer."""

    def __init__(self):
        self.z, self.apart = None, []

    def hint(self, p: tuple | None, X: int, Y: int) -> list[tuple[float, float, float, float]]:
        if not p or p[2] != self.z or not self.apart:
            return []
        x, y = np.median(self.apart, 0)
        dx, dy = X - (p[0] - x), Y - (p[1] - y)
        e = p[3] if len(p) > 3 else 1
        return [(dx, dy, 6. if e <= 1 else 4., e - 1)] if max(abs(dx), abs(dy)) <= 8 else []

    def add(self, p: tuple | None, X: int, Y: int) -> None:
        if not p:
            return
        if p[2] != self.z or self.apart and max(np.abs(np.median(self.apart, 0) - (p[0] - X, p[1] - Y))) > 8:
            self.z, self.apart = p[2], []                            # another floor, or a jump
        self.apart = self.apart[-14:] + [(p[0] - X, p[1] - Y)]


def follow(frames: list[dict], cam: list[tuple], me: str | None = None, players=(), keep: float = 1.6, need: int = 2
           ) -> tuple[list[list[dict]], list[tuple[int, int]], list[float]]:
    """``frames``: [{'t', 'labels': [{'name','x','y','hp','conf'}], 'pos': (x, y, z, tiles of a map pixel) or None,
    'step': (dx, dy, conf) or None}]; the name '?' is a bar without a readable name, ``step`` the own step from the movement of the floor.

    -> (for each picture the creatures, for each picture the own place in tiles from the first one, how sure each own step is).

    Fields of a creature: ``id``, ``name`` (None when no picture showed it), ``name_from`` ('read', 'part': a piece of the letters, 'track':
    from another picture of the same creature), ``x``, ``y`` (tiles from the own character), ``hp`` (None when no bar was read), ``conf``,
    ``seen``.  A creature whose bar is hidden stays for ``keep`` seconds at its last place: ``seen`` is False, ``since`` is the age of that
    place, ``fill`` says if it came back ('both') or not ('past').  ``single``: only one picture ever showed it.  ``moved``: the last place
    and time where it was seen, when it is on another tile now.  ``player``: a player, or no name but the place inside the tile where players
    stand.  A row that was finished by a later picture has the time of it in ``known``.

    A label can also have ``odd``: its letters are clear and fit no known name.  They count more than one small piece of a name
    in another picture."""
    T: list[dict] = []
    out, way, how_sure = [], [], []
    X = Y = ids = 0
    place = _Map()
    number: dict[str, int] = {}                                      # of each player, for the whole part

    def called(k: dict, m: dict) -> None:
        """This label gives the creature its name, or makes it sure."""
        n = m['name']
        if n in UNKNOWN:
            if m.get('odd') and not k['firm']:                       # clear letters of some other name: one small piece does not count against them
                k['name'], k['odd'] = None, k['odd'] | {k['name']}
            return
        if k['odd'] and n not in k['odd'] and not k['firm'] and not _firm(m):
            k['odd'].add(n)                                          # a second piece of the same name does
            return
        k['firm'] = k['firm'] or _firm(m) or n == k['name']
        k['name'] = n
        k['again'] = n in number
        if n in players and k['firm']:
            k['id'] = number.setdefault(n, k['id'])

    def extra() -> int:
        nonlocal ids
        ids += 1
        return ids

    def close(k: dict, t: float) -> None:
        """No later picture can change the rows of this creature that wait."""
        for q, L in k['wait']:
            q['known'] = round(t, 2)
            if q['name'] is not None and q['name'] != k['name']:     # the small piece was wrong
                q['name'] = None
            twin = next((o for o in L if o is not q and o['name'] == k['name']), None) if q['name'] is None and k['name'] in players else None
            if twin is not None and not q['seen']:
                L[:] = [o for o in L if o is not q]
                continue
            if twin is not None and not twin['seen'] and 'known' not in twin:
                L[:] = [o for o in L if o is not twin]               # he was not hidden there: this bar was his
                twin = None
            if q['name'] is None:
                if k['name'] and twin is None:
                    q['name'], q['name_from'] = k['name'], 'track'
                    q.pop('player', None)
                    if k['name'] in players:
                        q['player'] = True
                else:
                    q.pop('name_from', None)
            taken = {o['id'] for o in L if o is not q}               # by the bar that has the name in this picture
            q['id'] = next((i for i in (k['id'], k['first'], q['id']) if i not in taken), None) or extra()
            if k['n'] < need and not (k['name'] in players and (k['firm'] or k['again'])):
                q['single'] = True
        k['wait'] = []

    for r, (t, dx, dy, sure) in zip(frames, cam):
        M = [m for m in r['labels'] if m['name'] != me]
        best = {}                                                    # the name of a player at two places: the surer label counts
        for m in M:
            if m['name'] in players and m['conf'] > best.get(m['name'], m)['conf'] or m['name'] not in best:
                best[m['name']] = m
        M = [m for m in M if m['name'] not in players or m is best[m['name']]]
        for k in T:
            if t - k['t'] > keep:
                close(k, k['t'] + keep + AFTER)
        T = [k for k in T if t - k['t'] <= keep]
        p, q = r.get('pos'), r.get('step')
        hints = place.hint(p, X, Y) + ([(dx, dy, 2.5, 0)] if sure else []) + ([(-q[0], -q[1], 10 * q[2], 0)] if q and q[2] > .5 else [])
        D, s = _step(T, M, X, Y, t, players, hints)
        how_sure.append(s)
        X, Y = X - D[0], Y - D[1]
        place.add(p, X, Y)
        way.append((X, Y))
        pairs = []
        for m in M:                                                  # a player who was read is that player, however far he went
            K = sorted((k for k in T if k['name'] == m['name']), key=lambda k: (k['t'], k['n'])) if m['name'] in players and _firm(m) else []
            if K:
                for k in K[:-1]:
                    close(k, t)
                T = [k for k in T if not any(k is o for o in K[:-1])]
                pairs.append((K[-1], m))
        A, B = [k for k in T if not any(k is o for o, _ in pairs)], [m for m in M if not any(m is o for _, o in pairs)]
        if A and B:
            C = np.array([[_price(k, m, m['x'] + X, m['y'] + Y, t, players) for m in B] for k in A])
            pairs += [(A[i], B[j]) for i, j in assign(np.minimum(C - 2 * ALONE, 0.)) if C[i, j] < 2 * ALONE]
        for k, m in pairs:
            x, y = m['x'] + X, m['y'] + Y
            k['far'], k['before'] = max(abs(x - k['x']), abs(y - k['y'])), k['t']
            k['moved'] = {'from': [k['x'], k['y']], 'to': [x, y], 't': round(k['t'], 2)} if (x, y) != (k['x'], k['y']) else None
            k.update(x=x, y=y, t=t, n=k['n'] + 1, conf=m['conf'], bar=m['hp'])
            if m['hp'] is not None:
                k['hp'] = m['hp']
            k['name_from'] = 'track' if m['name'] in UNKNOWN else m.get('name_from', 'read')
            called(k, m)
            k['player'] = m['player'] if m.get('player') is not None else k['player']
            for q, _ in k['wait']:
                if not q['seen']:
                    q['fill'] = 'both'                               # hidden between two sightings: it was there
        for k, m in pairs:                                           # a bar without a name that was seen since then, nearer to him, was his
            P = [(max(abs(o['x'] - k['x']), abs(o['y'] - k['y'])), i) for i, o in enumerate(T)
                 if not o['name'] and k['before'] < o['t'] < t and o['player'] is not False] if m['name'] in players and k['firm'] else []
            P = [(d, i) for d, i in P if d < k['far'] and d <= 1 + 3 * (t - T[i]['t'])]
            if P:
                o = T.pop(min(P)[1])
                k['moved'] = {'from': [o['x'], o['y']], 'to': [k['x'], k['y']], 't': round(o['t'], 2)} if (o['x'], o['y']) != (k['x'], k['y']) else None
                o.update(name=k['name'], id=k['id'], firm=True, again=True)
                close(o, t)
        for k, _ in pairs:
            if k['n'] >= need and k['name'] and k['firm']:
                close(k, t)
        done = {id(m) for _, m in pairs}
        for m in M:
            if id(m) in done:
                continue
            ids += 1
            T.append({'id': ids, 'first': ids, 'name': None, 'name_from': m.get('name_from', 'read'), 'x': m['x'] + X, 'y': m['y'] + Y, 't': t, 'n': 1, 'moved': None,
                      'hp': 100 if m['hp'] is None else m['hp'], 'bar': m['hp'], 'conf': m['conf'], 'player': m.get('player'), 'wait': [],
                      'firm': False, 'again': False, 'odd': set()})
            called(T[-1], m)
        best: dict[str, dict] = {}                                   # a player is at one place only
        sure_of = lambda k: (k['t'], k['conf'] + .02 * min(20, k['n']))
        for k in T:
            if k['name'] in players and (k['name'] not in best or sure_of(k) > sure_of(best[k['name']])):
                best[k['name']] = k
        L = []
        for k in T:
            seen = k['t'] == t
            if k['name'] in best and k is not best[k['name']] or not seen and k['hp'] <= 6:
                continue
            q = {'id': k['id'], 'name': k['name'], 'name_from': k['name_from'] if seen else 'track', 'x': k['x'] - X, 'y': k['y'] - Y,
                 'hp': k['bar'] if seen else None, 'conf': round(k['conf'], 2) if seen else .4, 'seen': seen}
            if not k['name']:
                del q['name_from']
            if k['player'] if not k['name'] else k['name'] in players:
                q['player'] = True
            if seen and k['moved']:
                q['moved'] = k['moved']
            if not seen:
                q.update(since=round(t - k['t'], 2), fill='past')
            if not seen or k['n'] < need or not k['name'] or not k['firm']:
                k['wait'].append((q, L))
            if abs(q['x']) <= 8 and abs(q['y']) <= 6:
                L.append(q)
        out.append(L)
    for k in T:                                                      # still open at the end: nobody knows it yet
        close(k, k['t'] + keep + AFTER)
    return out, way, how_sure


def row(q: dict, kind: dict[str, str]) -> dict:
    """One creature of :func:`follow` as it is written in a ``frame`` record."""
    r = {'id': q['id'], 'name': q['name'], 'kind': kind.get(q['name'], 'player' if q.get('player') else 'unknown'), 'x': q['x'], 'y': q['y'], 'hp': q['hp'], 'conf': q['conf']}
    if q.get('name_from', 'read') != 'read':
        r['name_from'] = q['name_from']
    if not q['seen']:
        r.update(seen=False, since=q['since'], fill=q['fill'])
    for k in ('moved', 'single', 'known'):
        if q.get(k):
            r[k] = q[k]
    return r
