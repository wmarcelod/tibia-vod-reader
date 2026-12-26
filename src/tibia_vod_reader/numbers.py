"""Floating numbers over the game picture: damage, healing, mana and experience.

The client draws each number with the font of the names: digits with a black contour, 8 pixels from digit to digit.  A number lives about one second and
rises about 22 client pixels in this time.  So the digits are read in single pictures (:class:`Numbers`), and then the same number is looked for in the next
pictures (:func:`follow`).  The pictures vote on each digit, and what does not rise is not a floating number: latency, counters beside players, spell text,
panels of the streamer.

Pure red and dark red are left out: a video keeps colour with half of the resolution, and these digits are nearly as dark as their contour."""
from __future__ import annotations

import colorsys

import cv2
import numpy as np

from .text import DIGITS, Glyphs, _soften

STEP = 8                                                             # client pixels from digit to digit
H, W = 10, 10                                                        # size of a digit with its contour
RISE = 21.                                                           # client pixels per second
START = .26                                                          # height of a new number (top of the digits) in its tile, from the top of the tile
RATE = 4.                                                            # pictures per second that are enough to see each number 3 or 4 times
LIFE = 1.1                                                           # seconds that a number is on the screen, with some room
HOLD = .55                                                           # a number that was not seen for this long is over
TWO = DIGITS.index('2')                                             # some clients draw this digit one pixel further right than others
_K3 = np.ones((3, 3), np.uint8)
KINDS = {'light red': 'heal', 'blue': 'mana', 'white': 'xp', 'orange': 'fire', 'purple': 'energy', 'light blue': 'ice', 'green': 'earth', 'yellow': 'holy'}


def colour(rgb) -> str:
    """Name of the text colour.  A compressed video is paler than the client, so the limits are wide."""
    r, g, b = (float(v) / 255 for v in rgb)
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    h *= 360
    if s < .16:
        return 'white' if v > .8 else 'grey'
    if h < 18 or h > 335:
        return 'light red' if min(r, g, b) > .36 * v else 'red'
    for name, a, z in (('orange', 18, 47), ('yellow', 47, 80), ('green', 80, 155), ('light blue', 155, 203), ('blue', 203, 255), ('purple', 255, 320)):
        if a <= h < z:
            return name
    return 'unknown'


class Numbers:
    """Digits in single pictures of the game window at client scale."""

    def __init__(self, gl: Glyphs, seed: float = .74, grow: float = .5):
        self.seed, self.grow = seed, grow
        self.soft = float(np.clip(((gl.scale.blur or 0) - .3) / .45, 0, 1))
        self.loose = abs(gl.scale.x - 1) > .004 or abs(gl.scale.y - 1) > .004      # a scaled video: a digit can be one pixel off
        Z, D, K, N, self.ink = [], [], [], [], []
        for c in DIGITS:
            m, d = gl.font.outlined(c)
            m, d = _soften(m.astype(np.float32), gl.scale), _soften(np.maximum(m, d).astype(np.float32), gl.scale)
            m, d = m[2:2 + H, 1:1 + W], d[2:2 + H, 1:1 + W]
            k = float(d.sum())
            z = (m - float((m * d).sum()) / k) * d
            Z.append(z.ravel()), D.append(d.ravel()), K.append(k), N.append(float((z * z / np.maximum(d, .15)).sum())), self.ink.append(m > .6)
        self.z, self.d, self.k, self.n = np.stack(Z, 1), np.stack(D, 1), np.array(K, np.float32), np.array(N, np.float32)
        self.v, self.dv, self.lo = 60, 35, 24
        self.before: np.ndarray | None = None

    def places(self, V: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Corners (y, x) where a digit can be: enough strokes next to something dark, strong contrast, and a second digit beside it."""
        s = self.soft
        ink = ((V > self.v) & (cv2.subtract(V, cv2.erode(V, _K3)) > self.dv)).astype(np.uint8)
        box = lambda A, k: cv2.boxFilter(A, cv2.CV_32F, (k, k), anchor=(0, 0), normalize=False, borderType=cv2.BORDER_CONSTANT)
        n, b, f = box(ink, 8), box(V, 10), V.astype(np.float32)
        A = box(f * f, 10) * 100 - b * b > (4200 - 2600 * s) ** 2
        A[:, -W:] = A[-H:] = False
        A[:-1, :-1] &= (n[1:, 1:] > self.lo - 8 * s) & (n[1:, 1:] < 55 + 3 * s)
        B = cv2.dilate(A.astype(np.uint8), _K3 if self.loose else _K3[:1]) > 0
        near = np.zeros_like(A)
        near[:, STEP:] |= B[:, :-STEP]
        near[:, :-STEP] |= B[:, STEP:]
        return np.nonzero(A & near)

    def scores(self, V: np.ndarray, ys: np.ndarray, xs: np.ndarray) -> np.ndarray:
        """How well each digit fits at each corner (rows: places, columns: digits)."""
        w, flat, out = V.shape[1], V.ravel(), []
        rel = (np.arange(H)[:, None] * w + np.arange(W)).ravel()
        at = ys * w + xs
        for i in range(0, len(at), 2000):                            # small blocks stay in the cache of the processor
            P = flat.take(at[i:i + 2000, None] + rel).astype(np.float32)
            mu = P @ self.d / self.k
            v = (P * P) @ self.d - self.k * mu * mu
            out.append((P @ self.z) / np.sqrt(np.maximum(v, 250 * self.k) * self.n))
        return np.concatenate(out)

    def read(self, G: np.ndarray) -> list[dict]:
        """Rows of digits: ``x``, ``y`` (corner of the first digit), ``S`` (score of each digit value at each place), ``rgb``, ``side``."""
        V = cv2.max(cv2.max(G[..., 0], G[..., 1]), G[..., 2])
        h, w = V.shape
        ys, xs = self.places(V)
        if not len(ys):
            return []
        R = self.scores(V, ys, xs)
        b = R.max(1)
        B, at = np.zeros((h, w), np.float32), np.full((h, w), -1, np.int32)
        B[ys, xs], at[ys, xs] = b, np.arange(len(ys))
        top = np.nonzero((b >= self.seed) & (b >= cv2.dilate(B, np.ones((3, 5), np.uint8))[ys, xs]))[0]
        fits = b >= np.maximum(self.grow, cv2.dilate(B, np.ones((3, 7), np.uint8))[ys, xs] - .1)     # not a part of a digit that stands 2 pixels away
        near, tol = (0, -1, 1) if self.loose else (0,), 60 + 40 * self.soft

        def ink(i):
            return np.median(G[ys[i]:ys[i] + H, xs[i]:xs[i] + W][self.ink[int(R[i].argmax())]], 0)[::-1]

        def side(c, y, x):                                           # strokes of the same colour right beside: a letter or a digit that was not read
            p = G[y + 1:y + H - 1, max(0, x):max(0, x + 4), ::-1]
            return float((np.abs(p - c).max(2) < 45 + 30 * self.soft).mean()) if p.size else 0.

        used, out = np.zeros((h, w), bool), []
        for i in top[np.argsort(-b[top])]:
            y0, x0 = int(ys[i]), int(xs[i])
            if used[y0, x0]:
                continue
            c, row, two = ink(i), [int(i)], int(R[i].argmax() == TWO)
            for d in (1, -1):
                for n in range(1, 7):
                    z = [(b[j] - .05 * (abs(ex) + abs(ey)), j) for ex in (0, -1, 1) for ey in near
                         if 0 <= y0 + ey < h and 0 <= x0 + d * n * STEP + ex < w and (j := int(at[y0 + ey, x0 + d * n * STEP + ex])) >= 0 and fits[j]
                         and (self.loose or ex == (R[j].argmax() == TWO) - two or not ex)]
                    if not z or np.abs(ink(j := max(z)[1]) - c).max() > tol:
                        break
                    row.insert(len(row) if d == 1 else 0, j)
            for j in row:
                used[max(0, ys[j] - 3):ys[j] + 4, max(0, xs[j] - 4):xs[j] + 5] = True
            q = b[row]
            if len(row) < 2 or q.mean() < .7 or (q >= self.seed).sum() < len(q) / 2:
                continue
            c = np.median([ink(j) for j in row], 0)
            x0 -= row.index(int(i)) * STEP
            out.append({'x': x0, 'y': y0, 'S': R[row], 'rgb': c, 'side': max(side(c, y0, x0 - 3), side(c, y0, x0 + len(row) * STEP + 1))})
        return out

    def moved(self, G: np.ndarray) -> tuple[float, float] | None:
        """How far the picture went since the last call (client pixels).  None for the first picture."""
        a = cv2.resize(cv2.cvtColor(G, cv2.COLOR_BGR2GRAY), None, fx=.25, fy=.25, interpolation=cv2.INTER_AREA).astype(np.float32)
        b, self.before = self.before, a
        if b is None or b.shape != a.shape:
            return None
        (x, y), _ = cv2.phaseCorrelate(b, a, cv2.createHanningWindow(a.shape[::-1], cv2.CV_32F))
        return (4 * x, 4 * y) if max(abs(x), abs(y)) > .3 else (0., 0.)

    def picture(self, t: float, G: np.ndarray, off: tuple[float, float] | None = None) -> dict:
        """What :func:`follow` needs of one picture.  ``off``: scroll of the camera inside one tile, when it is known."""
        return {'t': round(t, 3), 'found': self.read(G), 'move': self.moved(G), 'off': off, 'tile': (G.shape[1] / 15, G.shape[0] / 11), 'soft': self.soft}


# -- several pictures -------------------------------------------------------------------------------------------------------

def text(S: np.ndarray) -> str:
    return ''.join(DIGITS[i] for i in S.argmax(1))


def _pairs(live: list[dict], F: list[dict], t: float, D: tuple[float, float], soft: float) -> list[tuple[float, int, int, int]]:
    """Numbers of the pictures before and rows of this one that are the same: (cost, number, row, columns that the row is further right)."""
    C = []
    for i, k in enumerate(live):
        up = RISE * (t - k['t'][-1])
        for j, r in enumerate(F):
            ex, ey = r['x'] - k['x'][-1] - k['go'][0] - D[0], r['y'] - k['y'][-1] - k['go'][1] - D[1] + up
            c = round(ex / STEP)
            if abs(c) > 3 or abs(ex - c * STEP) > 2.5 or not -5 < ey < 5 + up or np.abs(k['rgb'] - r['rgb']).max() > 70 + 40 * soft:
                continue
            same = [S.argmax() == k['cols'][a + c][0].argmax() for a, S in enumerate(r['S']) if a + c in k['cols']]
            if len(same) >= 2 and sum(same) >= .5 * len(same):
                C.append((abs(ey) / 4 + abs(ex - c * STEP) / 2 + 2 * (1 - sum(same) / len(same)) + .5 * abs(c), i, j, c))
    a, b, out = set(), set(), []
    for q in sorted(C):
        if q[1] not in a and q[2] not in b:
            a.add(q[1]), b.add(q[2]), out.append(q)
    return out


def follow(P: list[dict]) -> list[dict]:
    """Join the rows of all pictures (:meth:`Numbers.picture`, sorted by time) that are the same number.

    -> tracks: ``t``, ``x``, ``y``, ``off``, ``tile`` for each picture, ``cols`` {column: (sum of the scores, pictures)}, ``rise`` in pixels per second."""
    live, done = [], []
    for p in P:
        t, F, soft = p['t'], p['found'], p['soft']
        done += [k for k in live if t - k['t'][-1] > HOLD]
        live = [k for k in live if t - k['t'][-1] <= HOLD]
        D = p['move']
        if D is None:                                                # no picture before: the numbers themselves show the movement
            word = lambda k: text(np.stack([s for _, (s, _) in sorted(k['cols'].items())]))
            Q = [(0., 0.)] + [(r['x'] - k['x'][-1], r['y'] - k['y'][-1] + RISE * (t - k['t'][-1])) for k in live for r in F if word(k) == text(r['S'])]
            D = max(Q, key=lambda d: sum(2 - .2 * q[0] for q in _pairs(live, F, t, d, soft)) - .002 * (abs(d[0]) + abs(d[1])))
        for k in live:
            k['go'] = k['go'][0] + D[0], k['go'][1] + D[1]
        used = set()
        for _, i, j, c in _pairs(live, F, t, (0., 0.), soft):
            k, r = live[i], F[j]
            used.add(j)
            for a, S in enumerate(r['S']):
                s, n = k['cols'].get(a + c, (0., 0))
                k['cols'][a + c] = s + S, n + 1
            k['way'] += k['go'][1]
            k['rgb'] = k['rgb'] + (r['rgb'] - k['rgb']) / (len(k['t']) + 1)
            for a, v in (('t', t), ('x', r['x'] - c * STEP), ('y', r['y']), ('side', r['side']), ('off', p['off']), ('tile', p['tile'])):
                k[a].append(v)
            k['go'] = 0., 0.
        live += [{'t': [t], 'x': [r['x']], 'y': [r['y']], 'side': [r['side']], 'off': [p['off']], 'tile': [p['tile']], 'way': 0., 'go': (0., 0.),
                  'cols': {a: (S.copy(), 1) for a, S in enumerate(r['S'])}, 'rgb': np.array(r['rgb'], float)} for j, r in enumerate(F) if j not in used]
    done += live
    for k in done:
        d = k['t'][-1] - k['t'][0]
        k['rise'] = (k['way'] - k['y'][-1] + k['y'][0]) / d if d else 0.
    return done


def value(k: dict) -> tuple[int, float, int, int] | None:
    """(number, confidence, first column, digits) of a track, or None when it does not behave like a floating number."""
    n = len(k['t'])
    if n < 2 or not .5 * RISE < k['rise'] < 1.6 * RISE + 4 / (k['t'][-1] - k['t'][0]) or np.median(k['side']) > .3:
        return None
    C = [c for c in sorted(k['cols']) if k['cols'][c][1] >= .5 * n]
    if len(C) < 2 or C[-1] - C[0] != len(C) - 1:
        return None
    M = np.stack([k['cols'][c][0] / k['cols'][c][1] for c in C])
    q = np.sort(M, 1)
    if text(M)[0] == '0':
        return None
    fit, clear, whole = q[:, -1].min(), (q[:, -1] - q[:, -2]).min(), min(k['cols'][c][1] for c in C) / n     # weakest digit, distance to the next best
    conf = min(1., fit / .9) * min(1., .5 + 4 * clear) * (.8 + .2 * whole) * (.9 + .05 * min(2, n - 1))
    return int(text(M)), float(conf), C[0], len(C)


def records(P: list[dict], least: float = .5, tile: bool = False) -> list[dict]:
    """Records ``number`` from the pictures of one part of the video.

    ``tile``: also the tile of the creature (``x``, ``y``) and the ``age`` of the number at its first picture.  This is right on drawn pictures, but it was
    not confirmed on real ones, so the reader does not write it."""
    off = None
    for p in P:                                                      # the scroll is read in every second picture; between them the movement tells it
        if p['off'] is None and off is not None and p['move'] is not None:
            p['off'] = tuple((o + m / s + .5) % 1 - .5 for o, m, s in zip(off, p['move'], p['tile']))
        off = p['off']
    K = []
    for k in sorted(follow(P), key=lambda k: k['t'][0]):
        v, c = value(k), colour(k['rgb'])
        if not v or v[1] < least or c == 'red':
            continue
        a = next((q for q in K if (q[1], q[5]) == (v[0], c) and 0 < k['t'][0] - q[6][-1] <= HOLD and k['t'][-1] - q[6][0] <= LIFE), None)
        if a:                                                        # the movement of the camera was read wrong: the second half of the same number
            a[6].extend(k['t'])
        else:
            K.append((k, *v, c, list(k['t'])))
    col = {}
    for i, (k, _, _, a, n, *_) in sorted(enumerate(K), key=lambda o: o[1][0]['x'][0]):
        x, y, t = k['x'][0] + a * STEP, k['y'][0], k['t'][0]
        o, (w, h) = next((o for o in k['off'] if o), (0., 0.)), k['tile'][0]
        cx = x + 1 + n * STEP / 2
        left = next((j for j, (q, _, _, b, m, *_) in enumerate(K) if j in col and t in q['t'] and -2 <= x - q['x'][(z := q['t'].index(t))] - (b + m) * STEP <= 6
                     and abs(q['y'][z] - y) <= 1.1 * RISE), None)
        col[i] = col[left] if left is not None else int(np.floor(cx / w - o[0])) - 7          # a second number of the same tile stands right of the first
    out = []
    for i, (k, v, conf, a, n, c, seen) in enumerate(K):
        o, (w, h) = next((o for o in k['off'] if o), (0., 0.)), k['tile'][0]
        y = k['y'][0] / h - o[1] - START
        row = int(np.ceil(y - .35))
        at = [round((k['x'][0] + a * STEP + 1 + n * STEP / 2) / w - 7.5, 2), round((k['y'][0] + H / 2) / h - 5.5, 2)]
        more = {'x': col[i], 'y': row - 5, 'age': round(min(1., max(0., (row - y) * h / RISE)), 2)} if tile else {}
        out.append({'type': 'number', 't': round(k['t'][0], 2), 'at': at, **more, 'value': v, 'color': c, 'kind': KINDS.get(c, 'unknown'),
                    'seen': len(seen), 'conf': round(conf, 2), 'known': round(max(seen[-1] + HOLD, seen[0] + LIFE) + .01, 2)})     # until then more pictures can belong to it
    return sorted(out, key=lambda r: r['t'])
