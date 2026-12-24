"""From frames to events: spell casts (one per cast, not one per frame) and creatures that are followed over time."""
from __future__ import annotations

EDGE_X, EDGE_TOP, EDGE_BOTTOM = 5.6, -3.7, 5.6                       # beyond this the client pushes the text into the window


def _overlap(old: list[str], new: list[str]) -> tuple[int, float]:
    """The lines that were there before move up: best shift s where old[s:] is the start of new -> (s, equal lines)."""
    best = len(old), 0., -9.
    for s in range(len(old)):
        k = len(old) - s
        if k > len(new):
            continue
        e = sum((x == y) + .5 * (x != y and '?' in (x, y)) for x, y in zip(old[s:], new[:k]))
        if e / k >= .7 and e - .4 * s > best[2]:
            best = s, e, e - .4 * s
    return best[0], best[1]


def _miss(px: float, py: float, n: dict) -> float:
    """Distance between the expected and the seen place, with tolerance at the border of the window."""
    ex, ey = abs(px - n['x']), abs(py - n['y'])
    if abs(n['x']) > EDGE_X and px * n['x'] > 0:
        ex = 0 if abs(px) >= abs(n['x']) - .6 else max(0, ex - 1.2)
    if n['y'] < EDGE_TOP:
        ey = 0 if py < n['y'] + .6 else ey
    if n['y'] > EDGE_BOTTOM:
        ey = 0 if py > n['y'] - .6 else ey
    return max(ex, ey)


def _from_path(x, y, ax, ay, bx, by) -> float:
    dx, dy = bx - ax, by - ay
    q = dx * dx + dy * dy
    u = 0 if q < 1e-9 else min(1, max(0, ((x - ax) * dx + (y - ay) * dy) / q))
    return max(abs(x - ax - u * dx), abs(y - ay - u * dy))


def casts(frames: list[dict], me: str | None = None, keep: float = 1.6, need: int = 2) -> tuple[list[dict], list[tuple]]:
    """``frames``: [{'t', 'talk': [(who, x, y, [(words, conf)])], 'players': {name: (x, y)}}], places in tiles from the middle.

    The text stays on the floor where the spell was cast, and a new cast of the same player there adds a line below.  So the
    blocks of two frames are paired (which also gives the movement of the camera), and only new lines that are born at the
    speaker count.  -> (casts, [(t, dx, dy, sure)])."""
    B, E, cam, pos, before = [], [], [], {}, None
    for r in frames:
        t = r['t']
        N = [{'q': w, 'x': x, 'y': y, 'L': L} for w, x, y, L in r['talk'] if L]
        V = [b for b in B if t - b['t'] <= keep]
        C = []
        for b in V:
            for n in N:
                if b['q'] == n['q'] or '?' in (b['q'], n['q']):
                    k = _overlap([l['w'] for l in b['L']], [w for w, _ in n['L']])[1]
                    if k:
                        C.append((k, b, n))

        def pairs(D, limit):
            ub, un, out = set(), set(), []
            for _, i in sorted((_miss(b['x'] + D[0], b['y'] + D[1], n) - .15 * k, i) for i, (k, b, n) in enumerate(C)):
                k, b, n = C[i]
                e = _miss(b['x'] + D[0], b['y'] + D[1], n)
                if id(b) in ub or id(n) in un or e > limit:
                    continue
                ub.add(id(b)), un.add(id(n)), out.append((k, e, b, n))
            return out

        def vote(D):
            return sum(k * (1 - .5 * e) + .5 for k, e, _, _ in pairs(D, .9)) - .06 * (abs(D[0]) + abs(D[1]))

        D = max([(0., 0.)] + [(n['x'] - b['x'], n['y'] - b['y']) for _, b, n in C], key=vote)
        sure = bool(C) and vote(D) > .5
        now = dict(r['players'])
        if me:
            now[me] = (0., 0.)

        def born(n):                                                 # new text appears at the speaker
            q = n['q']
            if q not in now:
                return q == '?' or q not in pos
            x, y = now[q]
            a = pos.get(q, (x, y))
            d = _from_path(n['x'], n['y'], x, y, a[0] + D[0], a[1] + D[1])
            return d <= .9 or ((abs(n['x']) > EDGE_X or n['y'] < EDGE_TOP or n['y'] > EDGE_BOTTOM) and d <= 2)

        matched = pairs(D, 1.3)
        ub, un = {id(b) for _, _, b, _ in matched}, {id(n) for _, _, _, n in matched}
        for b in V:
            if id(b) not in ub:
                b['x'] += D[0]
                b['y'] += D[1]
        for _, _, b, n in matched:
            s = _overlap([l['w'] for l in b['L']], [w for w, _ in n['L']])[0]
            old = b['L'][s:]
            for l, (w, c) in zip(old, n['L']):
                l['n'] += 1
                if l['w'] == '?' or (w != '?' and c > l['c']):
                    l['w'], l['c'] = w, c
            ok = born(n)
            new = [{'w': w, 'c': c, 't': t, 'n': 1, 'x': n['x'], 'y': n['y'], 'b': b, 'old': before is None or not ok}
                   for w, c in n['L'][len(old):]]
            b['L'] = old + new
            b['x'], b['y'], b['t'] = n['x'], n['y'], t
            if b['q'] == '?':
                b['q'] = n['q']
            E += new
        for n in N:
            if id(n) not in un:
                ok = born(n)
                b = {'q': n['q'], 'x': n['x'], 'y': n['y'], 't': t}
                b['L'] = [{'w': w, 'c': c, 't': t, 'n': 1, 'x': n['x'], 'y': n['y'], 'b': b, 'old': before is None or not ok} for w, c in n['L']]
                B.append(b)
                E += b['L']
        B = [b for b in B if t - b['t'] <= keep]
        before, pos = t, now
        cam.append((t, D[0], D[1], sure))
    out = [{'t': round(e['t'], 2), 'who': e['b']['q'], 'spell': e['w'], 'x': round(e['x']), 'y': round(e['y']), 'seen': e['n'],
            'conf': round(min(1., e['c'] * (.8 + .1 * min(e['n'], 2))), 2)} for e in E if e['n'] >= need and not e['old'] and e['w'] != '?']
    return out, cam


def possible(E: list[dict], cooldown: dict[str, float], part: float = .65, most: float = 4.) -> list[dict]:
    """Remove repeats that the game does not allow: the same spell of the same player before its cooldown can be over."""
    last, out = {}, []
    for e in sorted(E, key=lambda e: e['t']):
        k = e['who'], e['spell']
        gap = max(.9, min(most, part * cooldown.get(e['spell'].split(' "')[0], 1.)))
        if k in last and e['t'] - last[k] < gap:
            continue
        last[k] = e['t']
        out.append(e)
    return out


def follow(frames: list[dict], cam: list[tuple], me: str | None = None, players=(), keep: float = 1.6, need: int = 2) -> list[list[dict]]:
    """Creatures over time.  ``frames``: [{'t', 'labels': [{'name','x','y','hp','conf'}], 'pos': (x, y) or None}].

    -> for each frame the creatures with an ``id``; ``seen`` is False when an effect hid the label for a moment and it came
    back later.  A bar without a readable name continues a creature that was there, but never starts a new one."""
    T, X, Y, before, last, out, ids = [], 0, 0, None, {}, [], 0
    lastpos = None
    for r, (t, dx, dy, sure) in zip(frames, cam):
        M = [m for m in r['labels'] if m['name'] != me]
        live = [k for k in T if t - k['t'] <= keep]
        vote: dict[tuple[int, int], float] = {}
        for k in live:
            for m in M:
                hp = m['hp'] if m['hp'] is not None else k['hp']
                if k['name'] == m['name'] and -8 <= k['hp'] - hp <= 45:
                    d = m['x'] - (k['x'] - X), m['y'] - (k['y'] - Y)
                    if max(map(abs, d)) <= 6:
                        vote[d] = vote.get(d, 0) + (.5 if k['name'] in players else 1) * (1 - abs(k['hp'] - hp) / 60)
        if sure:
            d = round(dx), round(dy)
            vote[d] = vote.get(d, 0) + 2.5
        p = r.get('pos')
        if p and lastpos and p[2] == lastpos[2] and max(abs(p[0] - lastpos[0]), abs(p[1] - lastpos[1])) <= 8:
            d = lastpos[0] - p[0], lastpos[1] - p[1]
            vote[d] = vote.get(d, 0) + 3.
        lastpos = p or lastpos
        vote[0, 0] = vote.get((0, 0), 0) + .4
        D = max(vote, key=lambda d: vote[d] - .05 * (abs(d[0]) + abs(d[1])))
        X, Y = X - D[0], Y - D[1]
        P = []
        for i, k in enumerate(live):
            for j, m in enumerate(M):
                e = max(abs(m['x'] + X - k['x']), abs(m['y'] + Y - k['y']))
                dh = 0 if m['hp'] is None else k['hp'] - m['hp']
                if e > 1 + 3 * (t - k['t']) or (dh < -12 and k['name'] not in players) or (m['name'] != k['name'] and '?' not in (m['name'], k['name'])):
                    continue
                P.append((e + max(0, dh) / 40 + max(0, -dh) / 10 + .3 * (m['name'] == '?'), i, j))
        ui, uj = set(), set()
        for _, i, j in sorted(P):
            if i in ui or j in uj:
                continue
            ui.add(i), uj.add(j)
            k, m = live[i], M[j]
            k.update(x=m['x'] + X, y=m['y'] + Y, t=t, n=k['n'] + 1, conf=m['conf'])
            if m['hp'] is not None:
                k['hp'] = m['hp']
            for q in k['wait']:
                q['ok'] = True                                       # hidden between two sightings: it was there
            k['wait'] = []
        for j, m in enumerate(M):
            if j not in uj and m['name'] != '?':
                ids += 1
                T.append({'name': m['name'], 'x': m['x'] + X, 'y': m['y'] + Y, 'hp': 100 if m['hp'] is None else m['hp'], 't': t,
                          'n': 1, 'conf': m['conf'], 'wait': [], 'id': ids})
        best: dict[str, dict] = {}                                   # a player is at one place only
        sure_of = lambda k: (k['t'], k['conf'] + .02 * min(20, k['n']))
        for k in T:
            if k['name'] in players and (k['name'] not in best or sure_of(k) > sure_of(best[k['name']])):
                best[k['name']] = k
        L = []
        for k in T:
            if k['name'] in best and k is not best[k['name']]:
                continue
            seen = k['t'] == t
            if seen or (t - k['t'] <= keep and k['hp'] > 6):
                q = {'id': k['id'], 'name': k['name'], 'x': k['x'] - X, 'y': k['y'] - Y, 'hp': k['hp'], 'conf': round(k['conf'], 2) if seen else .4,
                     'seen': seen, 'ok': seen, 'track': k}
                if not seen:
                    k['wait'].append(q)
                L.append(q)
        T = [k for k in T if t - k['t'] <= keep]
        out.append(L)
    for i, L in enumerate(out):
        out[i] = [{k: v for k, v in q.items() if k not in ('ok', 'track')} for q in L
                  if q['ok'] and q['track']['n'] >= need and abs(q['x']) <= 8 and abs(q['y']) <= 6]
    return out
