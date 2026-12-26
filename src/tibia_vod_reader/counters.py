"""Large numbers of the hunt panels: damage, healing and balance of every member (Party Hunt), and damage by type (Input and Impact Analyser).

All digits of the client have the same width (in some videos the 1 is one pixel narrower) and a comma stands after every three, so the end of
a number gives the place of every digit.  Each digit is compared with ten pictures at its place.  This is faster than reading letter by letter,
and a lost or an extra digit is seen."""
from __future__ import annotations

from bisect import bisect_left
from collections import Counter
from difflib import SequenceMatcher

import cv2
import numpy as np

from .font import ASCENT, PAD, ROWS
from .lists import LETTERS, Memory, clean, coin_at, read_piece, segments, sign_of
from .names import known_name
from .text import Glyphs, Scale, _soften, find_lines

LEFT, RIGHT, TOP = 2, 157, 18                                        # columns of the text of a panel, first row under its title
ICON, HEAD = 16, 62                                                  # columns of the small pictures at the start of a line, and of what does not change
SMALL = .6                                                           # in a smaller video a wrong number can look like a right one
SURE = .7                                                            # below this a number can be wrong (highest wrong one seen: .63)
MEMBER = {'balance': 18, 'damage': 36, 'healing': 54}                # rows under the name

# mean colour of the small picture of a damage type minus the colour of the panel (blue, green, red), measured in videos
TYPES = {'Physical': (36, 35, 36), 'Fire': (-30, 2, 62), 'Earth': (2, 30, -4), 'Energy': (68, 24, 62), 'Ice': (36, 34, 2), 'Holy': (-17, 13, 47),
         'Death': (-12, -12, -12), 'Life Drain': (-20, -19, 43), 'Mana Drain': (29, -22, 47), 'Drowning': (42, 29, -13), 'Agony': (5, 11, 31)}
FAR, APART = 28., 5.                                                 # a colour farther than this is no type; two types nearer than this are not told apart


class Figures:
    """Reads whole numbers with commas.  In a scaled video the pixels of the text lie between the pixels of the client, so the pictures of the
    digits are moved by parts of a pixel; ``learn`` finds the part that fits this video."""

    def __init__(self, gl: Glyphs):
        self.gl = gl
        self.adv, self.comma = gl.font.adv['0'], gl.font.adv[',']
        self.even = all(gl.font.adv[c] == self.adv for c in '0123456789') and min(gl.scale.x, gl.scale.y) >= SMALL
        self.one = self.adv
        self.move(0., 0., 1.)
        self.last: dict[str, tuple[int, int]] = {}                   # row and column that fitted the number before, for each kind of line
        self.level = 1.                                              # how well the numbers of this video fit
        self.learned = gl.scale.x == gl.scale.y == 1. and (gl.scale.blur or 0) < .3

    def move(self, dx: float, dy: float, soft: float) -> None:
        """Pictures of the digits for text that lies ``dx`` and ``dy`` beside the client pixel; ``soft``: more or less blur than the titles have."""
        q, M = self.gl.scale, np.float32([[1, 0, dx], [0, 1, dy]])
        q = Scale(q.x, q.y, (q.blur or 0.) * soft)

        def at(c: str) -> np.ndarray:
            g = _soften(np.pad(self.gl.font.glyph(c), 1), q)
            return (cv2.warpAffine(g, M, g.shape[::-1]) if dx or dy else g)[1:-1, 1:-1]
        self.shift = dx, dy, soft
        self.K = at(',')
        self.T = np.stack([at(c) for c in '0123456789']) if self.even else None                     # 10 x ROWS x (adv + 2 * PAD)
        if self.even:
            self.flat = self.T.reshape(10, -1)
            self.power, self.k_power = (self.flat ** 2).sum(1), float((self.K ** 2).sum())
            self.apart = np.maximum(((self.T[:, None] - self.T[None]) ** 2).sum((2, 3)), 1e-3)

    def learn(self, samples: list[tuple[np.ndarray, int, int]]) -> None:
        """``samples``: [(area, base, end)] of numbers.  Sets the shift and the blur that explain them best."""
        if not self.even:
            return
        place: list[tuple[np.ndarray, int]] = []

        def fit(way: tuple[float, float, float]) -> float:
            self.move(*way)
            return float(np.mean([r[1] if (r := self._at(p, e, 11)) else 0. for p, e in place])) - .02 * (abs(way[0]) + abs(way[1]))
        best, most = (0., 0., 1.), 0.
        for first in (True, False):                                  # with better pictures the numbers are found at a better place
            self.move(*best)
            self.level, self.last, place = 1., {}, []
            for a, b, e in samples[:5]:
                if self.read(a, b, e):
                    y, x = self.last['']
                    place.append((a[b + y - ASCENT:b + y - ASCENT + ROWS], x))
            if not place:
                break
            if first:
                most, best = max((fit((dx, dy, 1.)), (dx, dy, 1.)) for dx in (0., -.3, .3, -.6, .6) for dy in (0., -.3, .3, -.6, .6))
            else:
                most = fit(best)
            for step in (.4, .15) if first else (.15,):
                for i, d in ((2, 1 + step), (2, 1 - step), (0, step), (0, -step), (1, step), (1, -step)):
                    way = tuple(v * d if i == j == 2 else v + d if i == j else v for j, v in enumerate(best))
                    v = fit(way)
                    if v > most + .004:
                        best, most = way, v
        self.move(*best)
        self.learned, self.level, self.last = bool(place), most, {}

    def read(self, area: np.ndarray, base: int, end: int, kind: str = '', most: int = 11) -> tuple[int, float, int] | None:
        """``area``: brightness at client scale; ``base``: first row under the digits; ``end``: first column after the ink; ``kind``: numbers of
        one kind end at the same column.  -> (number, confidence, column where it starts)."""
        if not self.even:
            return None
        y0, x0 = self.last.get(kind, (0, -99))
        ends = [end + 1, end, end + 2]
        if abs(x0 - end) < 5:
            ends = [x0] + [e for e in ends if e != x0]
        enough = min(.9, self.level - .05)
        best = None
        for i, e in enumerate(ends):
            for b in sorted((-1, 0, 1), key=lambda b: (b != y0, abs(b))):
                y = base + b - ASCENT
                r = self._at(area[y:y + ROWS], e, most) if 0 <= y <= area.shape[0] - ROWS else None
                if r and (best is None or r[1] > best[0][1]):
                    best = r, b, e
                if best and best[0][1] > enough:
                    break
            if best and best[0][1] > (.5 if i == 0 and e == x0 else enough):
                break
        if best is None:
            return None
        r, b, e = best
        self.last[kind] = b, e
        if r[1] < .88:                                               # is the 1 narrower in this video?
            was, self.one = self.one, 2 * self.adv - 1 - self.one
            k = self._at(area[base + b - ASCENT:base + b - ASCENT + ROWS], e, most)
            if k and k[1] > r[1] + .08:
                r = k
            else:
                self.one = was
        return r

    def _steps(self, s: np.ndarray, X: np.ndarray) -> np.ndarray:
        """Pens of the digits when the 1 is narrower: each one depends on the digits after it."""
        end, w, X = int(X[0]) + self.adv, self.T.shape[2], X.copy()
        for i in range(len(X)):
            end -= self.comma if i and i % 3 == 0 else 0
            a, b = end - self.adv - PAD, end - self.one - PAD
            if a < 0:                                                # no more room
                X[i:] = np.maximum(PAD, end - self.adv)
                break
            G = 2 * self.flat @ s[:, a:a + w].ravel() - self.power
            one = 2 * float(self.flat[1] @ s[:, b:b + w].ravel()) - self.power[1]
            X[i] = end - (self.one if one > max(G[0], G[2:].max()) else self.adv)
            end = int(X[i])
        return X

    def _at(self, strip: np.ndarray, end: int, most: int) -> tuple[int, float, int] | None:
        """The number whose pen ends at column ``end``."""
        w = self.T.shape[2]
        k = np.arange(most)
        X = -self.adv * (k + 1) - self.comma * (k // 3)              # pen of every digit, from the end
        size = PAD + 2 - int(X[-1])
        x0 = max(0, end - size + PAD)
        v = strip[:, x0:end + PAD].astype(np.float32)
        v = v - float(np.median(v))
        light = float(np.percentile(v[1:-1, -3 * self.adv:], 97))
        if light < 24:
            return None
        s = np.zeros((ROWS, size + 1), np.float32)
        x0 += size - PAD - end
        s[:, x0:x0 + v.shape[1]] = np.clip(v / light, 0, 1.3)
        s[s < .12] = 0
        X = X + size - PAD
        if self.one != self.adv:
            X = self._steps(s, X)
        cell = lambda q, x, n: q[:, (x - PAD)[:, None] + np.arange(n)].transpose(1, 0, 2).reshape(len(x), -1)       # one row for each digit
        B = cell(s, X, w) @ self.flat.T
        C = cell(s, X[2:-1:3] - self.comma, self.K.shape[1]) @ self.K.ravel()
        out, g = None, 1.
        for _ in range(2):                                           # the second time the brightness of the text is known
            G = 2 * g * B - g * g * self.power                # how much of the picture a digit explains
            D = G.argmax(1)
            n = 0
            while n < most and G[n, D[n]] > .35 * g * g * self.power[D[n]] and (n == 0 or n % 3 or C[n // 3 - 1] > .6 * g * self.k_power):
                n += 1
            if not n:
                return out
            r = np.zeros_like(s)
            for i in range(n):
                r[:, X[i] - PAD:X[i] - PAD + w] += self.T[D[i]]
                if i and i % 3 == 0:
                    x = X[i - 1] - self.comma - PAD
                    r[:, x:x + self.K.shape[1]] += self.K
            g = float((s * r).sum() / max(1e-3, (r * r).sum()))
            r *= g
            # each digit against the nine others, with its neighbours in place: 1 = exactly this one, 0 = in the middle between two
            E = cell(s - r, X[:n], w) @ self.flat.T
            at = np.arange(n), D[:n]
            other = 1 - 2 * (E - E[at][:, None]) / (g * self.apart[D[:n]])
            other[at] = 9.
            a = X[n - 1] - PAD
            fit = 1 - float(((s - r)[:, a:] ** 2).sum()) / max(1e-3, float((s[:, a:] ** 2).sum()))
            before = s[:, max(0, a - 2 * self.adv - self.comma):max(0, a)]                # much ink here (more than a minus): digits are lost or hidden
            bad = n > 1 and D[n - 1] == 0 or float((before ** 2).sum()) > .6 * g * g * float(self.power.min())
            conf = 0. if bad else max(0., min(1., fit, .5 + .5 * float(other.min())))
            if out is None or conf >= out[1]:
                out = int(''.join(str(d) for d in D[:n][::-1])), round(conf, 2), end + int(X[n - 1]) - size + PAD
        return out


class Members:
    """The lines of the members in the Party Hunt panel: a name, and under it balance, damage and healing, each with its own small picture."""

    def __init__(self, gl: Glyphs):
        self.gl, self.fig = gl, Figures(gl)
        self.names = Memory(40, 12., 18.)
        self.seen: dict[tuple, tuple] = {}                           # line -> (its picture, its reading)
        self.left: np.ndarray | None = None                          # names and small pictures: while they stay, the lines stay
        self.lines: list[tuple] = []
        self.again = 3                                               # how often the pictures of the digits may be fitted again

    def read(self, panel: np.ndarray) -> list[dict]:
        """``panel``: BGR at client scale, with the title.  -> [{name, damage, healing, balance, c: {kind: confidence}}] from top to bottom."""
        c = panel[TOP:, LEFT:RIGHT]
        a = c.max(axis=2)
        if a.shape[0] < 40 or a.shape[1] < RIGHT - LEFT:
            return []
        out: list[dict] = []
        now: dict[tuple, tuple] = {}
        left = a[:, :HEAD].astype(np.int16)
        if self.left is None or self.left.shape != left.shape or cv2.blur(np.abs(left - self.left).astype(np.float32), (3, 3)).max() > 25:
            self.left, self.lines = left, self._lines(a, c)
        L = self.lines
        if not self.fig.learned:
            S = [(a, b, e) for b, kind, e in L if kind in ('damage', 'healing') and e]
            self.fig.learn(S[::max(1, len(S) // 5)])
        for b, kind, e in L:
            if kind is None:
                out.append({'name': e, 'damage': None, 'healing': None, 'balance': None, 'c': {}})
                continue
            p = c[max(0, b - ASCENT):b + 3, ICON:].astype(np.int16)
            was = self.seen.get((b, kind))
            same = was is not None and was[0].shape == p.shape and cv2.blur(np.abs(p - was[0]).max(2).astype(np.float32), (3, 3)).max() < 18
            now[b, kind] = was if same else (p, self._money(a, c, b) if kind == 'balance' else self._number(a, b, e) if e else None)
            v = now[b, kind][1]
            if v:
                out[-1][kind] = v[0]
                out[-1]['c'][kind] = v[1]
        self.seen = now
        if self.again and len(now) > 3 and sum(v is None for _, v in now.values()) > .3 * len(now) and (self.gl.scale.blur or 0) >= .3:
            self.again -= 1
            self.fig.learned, self.seen = False, {}
        return [o for o in out if o['c']]

    def _lines(self, a: np.ndarray, c: np.ndarray) -> list[tuple]:
        """[(row, None, name)] and [(row, kind, end of the number)], a name before its numbers."""
        q = c[:, :ICON].astype(np.int16)
        B, G, R = (q[..., i] for i in range(3))
        blue = np.cumsum(np.pad((B - np.maximum(R, G // 2 + R // 2) > 35).sum(1), (1, 0)))
        red = np.cumsum(np.pad((R - np.maximum(B, G) > 35).sum(1), (1, 0)))
        out, name = [], None
        for b in find_lines(a):
            if b < 9 or b + 2 > a.shape[0]:
                continue
            z = segments(a, b)
            if not z:
                continue
            n = red[b + 2] - red[b - 9], blue[b + 2] - blue[b - 9]
            if len(z) > 1 and z[0][0] < 12 and z[0][1] <= ICON + 5 and max(n) >= 4:
                down = b - name[0] if name else 99
                kind = 'healing' if n[1] > n[0] else 'balance' if down < 27 else 'damage'
                if down < 70 and abs(down - MEMBER[kind]) < 9:
                    if name[1]:
                        out.append((name[0], None, name[1]))
                        name = name[0], None
                    if name[1] is None:
                        out.append((b, kind, z[-1][1] if len(z) == 2 or kind == 'balance' else None))        # more pieces: something hides a part of it
            elif z[0][0] < 24 and (len(z) == 1 or z[1][0] - z[0][1] < 14):
                name = b, self._name(a, c, b, z[0][0], z[-1][1])
            else:
                name = None
        return out

    def _name(self, a: np.ndarray, c: np.ndarray, b: int, x0: int, x1: int) -> str:
        """The name of the leader is yellow and has a shield before it.  '' when it is not readable."""
        p = c[max(0, b - 9):b, x0:x0 + 11].astype(np.int16)
        if x1 - x0 > 24 and float((np.minimum(p[..., 1], p[..., 2]) - p[..., 0] > 60).mean()) > .5:
            k = np.nonzero(a[max(0, b - 9):b, x0 + 9:x0 + 18].max(0) < np.median(a[max(0, b - 9):b + 2]) + 40)[0]
            x0 += 9 + (int(k[-1]) + 1 if len(k) else 4)
        t, conf = self.names.get(a[max(0, b - ASCENT):b + 3, max(0, x0 - 4):x1 + 5], lambda: read_piece(a, b, x0, x1, self.gl, LETTERS))
        t = clean(t)
        return t if conf > .5 and len(t) > 1 else ''

    def _number(self, a: np.ndarray, b: int, end: int) -> tuple[int, float] | None:
        r = self.fig.read(a, b, end)
        return r[:2] if r and r[1] >= SURE else None

    def _money(self, a: np.ndarray, c: np.ndarray, b: int) -> tuple[int, float] | None:
        """Balance: a coin stands after the number, and the colour gives the sign (green or orange)."""
        q = c[max(0, b - 9):b + 2]
        coin = coin_at(q)
        if coin is None:
            return None
        a = cv2.cvtColor(c[:, :coin - 1], cv2.COLOR_BGR2GRAY)        # video keeps less of the colour than of the brightness
        z = segments(a, b)
        if len(z) != 2:
            return None
        r = self.fig.read(a, b, z[-1][1], 'coin')
        if not r or r[1] < SURE:
            return None
        s = sign_of(q[:, max(0, r[2]):z[-1][1]])
        return (s * r[0], r[1]) if s else None


def damage_type(c: np.ndarray, base: int, ground: np.ndarray) -> str | None:
    """Damage type of the small picture at the start of a line, by its colour.  ``ground``: colour of the panel.
    None when there is no picture, or when two types are nearly as near."""
    y, x = np.nonzero(np.abs(c[base - 10:base + 1, 2:ICON - 1] - ground).max(axis=2) > 28)
    y, x = (round(float(y.mean())) + base - 10, round(float(x.mean())) + 2) if len(y) > 8 else (base - 5, 7)
    d = c[y - 4:y + 5, max(0, x - 4):x + 5].reshape(-1, 3).mean(0) - ground
    z = sorted([(float(np.linalg.norm(d - v)), k) for k, v in TYPES.items()] + [(float(np.linalg.norm(d)), '')])
    return (z[0][1] or None) if z[0][0] <= FAR and z[1][0] - z[0][0] >= APART else None


def by_type(panel: np.ndarray, fig: Figures) -> list[tuple[str | None, int | None, float, int]]:
    """Lines "picture, number, (percent)" of a panel -> [(damage type, number, confidence, baseline row)].  Type and number are None when one of
    them is not sure: such a line has no other reading."""
    if (fig.gl.scale.blur or 0) > 1 or not fig.even or panel.shape[1] < RIGHT:
        return []
    c = panel[TOP:, LEFT:RIGHT]
    a = c.max(axis=2)
    ground = np.median(c.reshape(-1, 3), axis=0) if a.size else None
    found = []
    for b in find_lines(a) if a.shape[0] >= 14 else ():
        z = segments(a, b, 4) if 10 <= b <= a.shape[0] - 4 else []
        if len(z) > 1 and 28 <= z[-1][1] - z[-1][0] <= 54 and z[-1][1] > 125 and z[-2][1] > 50 and (z[0][1] < ICON + 2 or z[0][0] > ICON - 2):
            found.append((b, damage_type(c.astype(np.float32), b, ground), z[-2][1]))
    g = a.copy()
    g[:, :ICON - 1] = np.median(a) if a.size else 0
    if found and not fig.learned:
        fig.learn([(g, b, e) for b, k, e in found if k][:4])
    out = []
    for b, k, e in found:
        n = fig.read(g, b, e, 'type') if k else None
        good = n and n[1] >= SURE and all(k != o[0] for o in out)
        out.append((k, n[0], n[1], b + TOP) if good else (None, None, 0., b + TOP))
    return out


# -- the same counters in many frames ----------------------------------------------------------------------------------------

def rising(S: list[tuple[float, int, float]]) -> list[bool]:
    """``S``: [(time, value, confidence)] of a counter that only grows.  -> which readings to believe.
    A reset starts again near zero and stays there.  Between resets the best chain of readings that never goes down is kept: a wrong digit
    makes a value too high for the readings after it, or too low for those before it."""
    n = len(S)
    parts, a, top = [], 0, None
    for i, (_, v, _) in enumerate(S):
        if top is not None and v < .5 * top and i + 2 < n and all(w[1] < .5 * top for w in S[i:i + 4]):
            parts.append((a, i))
            a, top = i, None
        top = v if top is None or i == a else sorted((top, v, S[i - 1][1]))[1]                     # one wrong value does not move it
    keep = [False] * n
    parts.append((a, n))
    for a, b in parts:
        for i in _chain(S[a:b]) if b - a > 2 or len(parts) == 1 else ():     # one or two high values before a "reset" are wrong readings
            keep[a + i] = True
    return keep


def _chain(S: list[tuple[float, int, float]]) -> list[int]:
    ranks = sorted({v for _, v, _ in S})
    best = [(0., -1)] * (len(ranks) + 1)                             # Fenwick tree: best sum of confidences that ends at this value or lower
    back = []
    for i, (_, v, c) in enumerate(S):
        k = q = bisect_left(ranks, v) + 1
        top = (0., -1)
        while q:
            top = max(top, best[q])
            q -= q & -q
        back.append(top[1])
        now = top[0] + max(c, .01), i
        while k < len(best):
            best[k] = max(best[k], now)
            k += k & -k
    i, out = max(best)[1] if S else -1, []
    while i >= 0:
        out.append(i)
        i = back[i]
    out.reverse()
    for _ in range(3):                                               # at both ends no other reading tells against a wrong one: look at the speed
        if len(out) < 5:
            break
        x = [(S[j][1] - S[i][1]) / max(.5, S[j][0] - S[i][0]) for i, j in zip(out, out[1:])]
        usual = 20 * (sorted(x)[len(x) // 2] + max(1., (S[out[-2]][1] - S[out[1]][1]) / max(1., S[out[-2]][0] - S[out[1]][0])))
        if x[0] <= usual and x[-1] <= usual:
            break
        out = out[1 if x[0] > usual else 0:len(out) - 1 if x[-1] > usual else len(out)]
    return out


def steady(S: list[tuple[float, int, float]]) -> list[bool]:
    """The same for a value that can go both ways: a single reading far from the readings before and after it, which agree, is wrong."""
    keep = [True] * len(S)
    for i in range(1, len(S) - 1):
        a, v, b = S[i - 1][1], S[i][1], S[i + 1][1]
        keep[i] = min(abs(v - a), abs(v - b)) <= 5 * abs(b - a) + .02 * max(abs(a), abs(b))
    return keep


def spelling(seen: Counter, known) -> dict[str, str]:
    """Name for every way it was read: a known player, or the most frequent way among the ones that look alike."""
    out: dict[str, str] = {}
    for n, _ in seen.most_common():
        k = known_name(n, known)
        if k == n and n not in known:
            k = next((o for o in dict.fromkeys(out.values()) if SequenceMatcher(None, n, o).ratio() > .8), n)
        out[n] = k
    return out


def member_records(frames: list[tuple[float, list[dict]]], known=(), every: float = 10.) -> list[dict]:
    """``frames``: [(time, lines of :meth:`Members.read`)] -> ``member`` records: when a value changed, and at least every ``every`` seconds."""
    names = spelling(Counter(m['name'] for _, L in frames for m in L), list(known))
    rows = []
    for t, L in frames:
        used: set[str] = set()
        for m in L:
            n = names[m['name']]
            if n in used:                                            # two lines cannot be the same member
                continue
            used.add(n)
            rows.append({'t': t, 'name': n, **{k: m[k] for k in MEMBER}, 'c': dict(m['c'])})
    for n in dict.fromkeys(r['name'] for r in rows):
        for k in MEMBER:
            R = [r for r in rows if r['name'] == n and r[k] is not None]
            for r, good in zip(R, (steady if k == 'balance' else rising)([(r['t'], r[k], r['c'][k]) for r in R])):
                if not good:
                    r[k] = None
                    del r['c'][k]
    out: list[dict] = []
    last: dict[str, dict] = {}
    for r in rows:
        if not r['c']:
            continue
        o = last.setdefault(r['name'], {'t': -1e9})
        if r['t'] - o['t'] < every and all(r[k] is None or r[k] == o.get(k) for k in MEMBER):
            continue
        o.update(t=r['t'], **{k: r[k] for k in MEMBER if r[k] is not None})
        out.append({'type': 'member', 't': r['t'], 'name': r['name'], 'damage': r['damage'], 'healing': r['healing'], 'balance': r['balance'],
                    'conf': round(min(r['c'].values()), 2)})
    return out
