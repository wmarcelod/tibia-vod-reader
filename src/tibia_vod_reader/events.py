"""From frames to events: spell casts, one per cast and not one per frame.  (Creatures over time are in :mod:`tracks`.)

Some results need later pictures: a cast counts when its text was seen twice.
``known`` is the time from which a program that does not know the future has the same row with the same content.  Nothing that is
known at one moment is changed or removed afterwards (tests/test_future.py)."""
from __future__ import annotations

EDGE_X, EDGE_TOP, EDGE_BOTTOM = 5.6, -3.7, 5.6                       # beyond this the client pushes the text into the window
BEFORE = 3.                                                          # a picture without the words says nothing about a cast that is so much later
AFTER = .01                                                          # what is decided by "nothing came until t" is known just after t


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
    """``frames``: [{'t', 'talk': [(who, x, y, [(words, conf)])], 'players': {name: (x, y)}, 'clear': {name: bool}}], places in tiles from the
    middle.  ``clear``: could words over this player be read (:func:`tibia_vod_reader.view.clear`); it gives ``t_before``.

    The text stays on the floor where the spell was cast, and a new cast of the same player there adds a line below.  So the
    blocks of two frames are paired (which also gives the movement of the camera), and only new lines that are born at the
    speaker count.  The words, the name and ``conf`` are those of the first ``need`` pictures; only ``seen`` counts the later ones too.
    -> (casts, [(t, dx, dy, sure)])."""
    B, E, cam, pos, before = [], [], [], {}, None
    open_: dict[str, float] = {}                                     # player -> last picture in which words over him could be read

    def note(b: dict, t: float) -> None:
        """Lines with enough pictures: from now on they do not change any more."""
        for l in b['L']:
            if 'known' not in l and l['n'] >= need and '?' not in (l['w'], b['q']):
                l.update(known=t, words=l['w'], who=b['q'], conf=l['c'] * (.8 + .1 * min(l['n'], 2)))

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
            if q == '?' or q not in now and q not in pos:
                return True
            x, y = now.get(q) or (pos[q][0] + D[0], pos[q][1] + D[1])          # a new text often hides the label: then he is where he was
            a = pos.get(q, (x, y))
            d = _from_path(n['x'], n['y'], x, y, a[0] + D[0], a[1] + D[1])
            near = .9 if q in now and q in pos else 1.6 if q in now else 3.      # he can have walked since the place that is known
            return d <= near or ((abs(n['x']) > EDGE_X or n['y'] < EDGE_TOP or n['y'] > EDGE_BOTTOM) and d <= 2)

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
            new = [{'w': w, 'c': c, 't': t, 'n': 1, 'x': n['x'], 'y': n['y'], 'b': b, 'old': before is None or not ok, 'open': dict(open_)}
                   for w, c in n['L'][len(old):]]
            b['L'] = old + new
            b['x'], b['y'], b['t'] = n['x'], n['y'], t
            if b['q'] == '?':
                b['q'] = n['q']
            note(b, t)
            E += new
        for n in N:
            if id(n) not in un:
                ok = born(n)
                b = {'q': n['q'], 'x': n['x'], 'y': n['y'], 't': t}
                b['L'] = [{'w': w, 'c': c, 't': t, 'n': 1, 'x': n['x'], 'y': n['y'], 'b': b, 'old': before is None or not ok, 'open': dict(open_)}
                          for w, c in n['L']]
                note(b, t)
                B.append(b)
                E += b['L']
        B = [b for b in B if t - b['t'] <= keep]
        open_.update((q, t) for q, v in r.get('clear', {}).items() if v)
        before, pos = t, now
        cam.append((t, D[0], D[1], sure))
    out = []
    for e in E:
        if e['n'] < need or e['old'] or e['w'] == '?':
            continue
        if 'known' not in e:                                         # the name was never read: sure when the text is gone
            e.update(known=e['b']['t'] + keep + AFTER, words=e['w'], who='?', conf=e['c'])
        last = e['open'].get(e['who'])
        last = round(last, 2) if last is not None and e['t'] - last <= BEFORE else None
        out.append({'t': round(e['t'], 2), 't_before': last, 'who': e['who'], 'spell': e['words'], 'x': round(e['x']), 'y': round(e['y']),
                    'seen': e['n'], 'conf': round(min(1., e['conf']), 2), 'known': round(e['known'], 2)})
    return out, cam


def possible(E: list[dict], cooldown: dict[str, float], part: float = .65, most: float = 4.) -> list[dict]:
    """Remove repeats that the game does not allow: the same spell of the same player before its cooldown can be over.  The one that was
    known first stays."""
    kept: dict[tuple, list[float]] = {}
    out = []
    for e in sorted(E, key=lambda e: (e.get('known', e['t']), e['t'])):
        T = kept.setdefault((e['who'], e['spell']), [])
        gap = max(.9, min(most, part * cooldown.get(e['spell'].split(' "')[0], 1.)))
        if not any(abs(e['t'] - t) < gap for t in T[-9:]):
            T.append(e['t'])
            out.append(e)
    return sorted(out, key=lambda e: e['t'])
