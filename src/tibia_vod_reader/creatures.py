"""Creatures and players on the game window: health bar, name, tile and hit points.

Every label of the client is the same drawing: the name (outlined client font) centred on a black frame of 31 x 4 pixels
with a coloured fill of 29 x 2.  The reader finds the bars first and then compares the text above each bar with the names
that it already knows.  Unknown names are read letter by letter (:mod:`names`) and become known after some sightings.

All images here are at client scale and hold only the game window."""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from .font import ASCENT, DESCENT
from .text import RARE, Glyphs, Word, _soften, read_words

BAR_W, HALF = 31, 15
NAME_UP = 4                       # rows between the baseline row of the name and the first row of the bar
AT = (7.52, 4.92)                 # place of the bar (centre x, first row) of the creature in the middle tile, in tiles


@dataclass
class Label:
    name: str
    cx: float                     # centre of the bar
    y: float                      # first row of the bar
    hp: int | None                # percent
    conf: float
    bar: float = 0.0              # quality of the bar
    colour: tuple | None = None
    partial: bool = False


def colour_band(c) -> tuple[int, int] | None:
    """Bar colour -> possible hit points (the client changes the colour at 95, 60, 30 and 8 %)."""
    r, g, b = (float(v) for v in c)
    if g > 1.15 * r and g > 1.15 * b:
        k = max(r, b) / max(g, 1)
        return (88, 101) if k < .35 else (52, 98) if k < .72 else None
    if b < .55 * min(r, g) and abs(r - g) < .25 * max(r, g):
        return 22, 65
    if r > 1.9 * g and r > 1.9 * b:
        return 0, 36
    return None


def short(name: str) -> float:
    """A short name fits many pictures by chance: it needs a better score."""
    return .05 * max(0, 7 - len(name))


def _template(gl: Glyphs, name: str) -> tuple[np.ndarray, np.ndarray, int, int]:
    """(ink, weight, dx, dy): position of the template corner from the bar corner."""
    f = gl.font
    m, d = f.outlined(name)
    m, d = m.astype(np.float32), d.astype(np.float32)
    w = f.width(name)
    m, d = _soften(np.pad(m, 1), gl.scale), _soften(np.pad(np.maximum(m, d), 1), gl.scale)
    # columns: pen start is at 1 (pad) + 1 (outline pad) + font PAD; the bar centre is pen + ceil(width / 2)
    pen = 1 + 1 + 1
    dx = HALF - (pen + int(np.ceil(w / 2)))
    dy = -(1 + 1 + ASCENT) - NAME_UP
    return m, d, dx, dy


class Names:
    """Compact weights of every known name, for fast comparison at many positions.  ``at``: columns and rows between the usual place of the
    letters over the bar and the place in this video, ``own``: columns of single names (:func:`tibia_vod_reader.bars.measure`)."""

    def __init__(self, gl: Glyphs, names=(), at: tuple[int, int] = (0, 0), own: dict[str, int] | None = None):
        self.gl, self.full, self.few, self.parts, self.at, self.own = gl, {}, {}, {}, at, own or {}
        for n in names:
            self.add(n)

    def add(self, name: str) -> None:
        if name in self.full or not name:
            return
        t, m, dx, dy = _template(self.gl, name)
        dx, dy = dx + self.own.get(name, self.at[0]), dy + self.at[1]
        y, x = np.nonzero(m > .15)
        self.full[name] = self._pack(t, m, y, x, dx, dy)
        k = max(1, len(y) // 110)
        self.few[name] = self._pack(t, m, y[::k], x[::k], dx, dy)
        W = t.shape[1]
        self.parts[name] = []
        for i in (0, .275, .55):                                     # a name is often half covered: three windows
            s = (x >= i * W) & (x < (i + .45) * W)
            self.parts[name].append(self._pack(t, m, y[s], x[s], dx, dy))

    @staticmethod
    def _pack(t, m, y, x, dx, dy):
        w, v = m[y, x], t[y, x]
        k = float(w.sum())
        z = (v - float((v * w).sum()) / k) * w
        return (y + dy).astype(np.int64), (x + dx).astype(np.int64), z.astype(np.float32), w.astype(np.float32), \
            float((z * z / np.maximum(w, .15)).sum()), k

    def __len__(self):
        return len(self.full)


class Pad:
    """Brightness with a black margin, so that templates can leave the picture."""
    N = 170

    def __init__(self, v: np.ndarray):
        n = self.N
        self.a = cv2.copyMakeBorder(v, n, n, n, n, cv2.BORDER_CONSTANT, value=0)
        self.flat, self.w = self.a.ravel(), self.a.shape[1]

    def score(self, pack, ys: np.ndarray, xs: np.ndarray, r: int = 1, step: int = 1) -> np.ndarray:
        """Best masked correlation around the bar corners (ys, xs), moving up to ``r`` pixels."""
        my, mx, z, w, den, k = pack
        rel = my * self.w + mx
        b = (ys.astype(np.int64) + self.N) * self.w + xs.astype(np.int64) + self.N
        best = np.zeros(len(ys), np.float32)
        for dy in range(-r, r + 1, step):
            for dx in range(-r, r + 1, step):
                Z = self.flat.take((b + dy * self.w + dx)[:, None] + rel, mode='clip')
                mu = Z @ w / k
                v = (Z * Z) @ w - k * mu * mu
                best = np.maximum(best, (Z @ z) / np.sqrt(np.maximum(v, 300 * k) * den))
        return best


class Reader:
    def __init__(self, gl: Glyphs, names=(), thr: float = .60, at: tuple[int, int] = (0, 0), own: dict[str, int] | None = None):
        self.gl, self.names, self.thr, self.at = gl, Names(gl, names, at, own), thr, at
        self.soft = float(np.clip(((gl.scale.blur or 0) - .3) / .45, 0, 1))      # 0: sharp video, 1: the black lines are grey
        self.extra: dict[str, float] = {}                            # names that need a better score (short monster names)
        self.maybe: list[Label] = []                                 # weaker bars: good enough to learn names

    # -- bars -------------------------------------------------------------------------------------------------------
    def bars(self, G: np.ndarray, V: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Rows (y, x) of the bar corners and their quality."""
        box = lambda Z, k: cv2.boxFilter(Z, -1, (k, 1), anchor=(0, 0), borderType=cv2.BORDER_REPLICATE)
        line = box(V, BAR_W)
        dev = np.sqrt(np.maximum(box(V * V, BAR_W) - line * line, 0))
        start = box(V, 3)
        mn = cv2.min(cv2.min(G[..., 0], G[..., 1]), G[..., 2]).astype(np.float32)
        sat = np.minimum(box(mn, 3) / (start + 1), box(mn, 7) / (box(V, 7) + 1))
        H, W = V.shape
        h, w = H - 4, W - 2
        top, base = line[:h, :w], line[3:3 + h, :w]
        f = np.maximum(start[1:1 + h, 1:1 + w], start[2:2 + h, 1:1 + w])
        sa = np.minimum(sat[1:1 + h, 1:1 + w], sat[2:2 + h, 1:1 + w])
        lo = np.minimum(top, base)
        q = (f - V[1:1 + h, :w] * .5) / (np.minimum(np.maximum(top, base), 1.6 * lo + 8) + 14)
        ok = (f > 60) & (sa < .80) & (np.minimum(dev[:h, :w], dev[3:3 + h, :w]) < 22 + 14 * self.soft) & (lo < (.55 + .17 * self.soft) * f)
        R = np.zeros_like(V)
        R[:h, :w] = np.where(ok, q, 0)
        pk = (R > .7 - .2 * self.soft) & (R >= cv2.dilate(R, np.ones((3, 9), np.uint8)))
        P = np.argwhere(pk)
        q = R[pk]
        o = np.argsort(-q)[:300]
        return P[o], q[o]

    @staticmethod
    def bar_colour(G: np.ndarray, x: int, y: int) -> tuple[tuple, float] | None:
        """Colour of the first pixels of the fill and how vivid it is."""
        P = G[max(0, y + 1):y + 3, max(0, x + 1):x + 9].astype(np.int32)
        if P.shape[0] < 1 or P.shape[1] < 2:
            return None
        P = P[P.max(axis=2).sum(axis=1).argmax()]
        v = P.max(axis=1)
        c = np.median(P[v >= .6 * v.max()], axis=0)
        a, b = c.max(), c.min()
        if a < 60 or a - b < .12 * a or c[0] > .93 * a:
            return None
        return tuple(int(k) for k in c[::-1]), float((a - b) / a)

    @staticmethod
    def fill(V: np.ndarray, x: int, y: int, top: float) -> int | None:
        """Filled part of the bar in percent."""
        W = V.shape[1]
        a, b = max(0, x + 1), min(W, x + 30)
        if b - a < 20:
            return None
        d = V[y + 1:y + 3, a:b].max(axis=0) > max(45, .5 * top)
        n = gap = 0
        for v in d:
            if v:
                n += 1 + gap
                gap = 0
            else:
                gap += 1
                if gap > 1:
                    break
        return round(100 * n / (b - a))

    def is_bar(self, V: np.ndarray, x: int, y: int, hp: int | None, strict: bool = False) -> bool:
        if not hp:
            return False
        H, W = V.shape
        w = max(3, int(29 * min(hp, 100) / 100))
        a, b = max(0, x + 1), min(W, x + 1 + w)
        if b <= a:
            return False
        f = lambda r: float(V[min(H - 1, max(0, r)), a:b].mean())
        mid, k = max(f(y + 1), f(y + 2)), 1.6 - .3 * self.soft if strict else 1.25 - .1 * self.soft
        if not (mid > 60 and mid > k * min(f(y - 1), f(y)) and mid > k * min(f(y + 3), f(y + 4))):
            return False
        if not strict:
            return True
        r = V[min(H - 1, y + 1), min(W - 1, b + 1):max(0, min(W, x + 29))]
        return (len(r) < 4 or r.mean() < (.45 + .2 * self.soft) * mid) and V[min(H - 1, y + 1), max(0, x)] < (.62 + .2 * self.soft) * mid

    # -- frame ------------------------------------------------------------------------------------------------------
    def see(self, G: np.ndarray) -> np.ndarray:
        """Take this picture: brightness for all other steps."""
        self.V = cv2.max(cv2.max(G[..., 0], G[..., 1]), G[..., 2]).astype(np.float32)
        self.pad = Pad(self.V)
        return self.V

    def read(self, G: np.ndarray, me: str | None = None, centre: tuple[float, float] | None = None,
             floor: float = .40) -> tuple[list[Label], list[Label]]:
        """-> (labels with a known name, real bars with an unreadable or unknown name)."""
        V = self.see(G)
        P, q = self.bars(G, V)
        C = []
        for (y, x), b in zip(P, q):
            c = self.bar_colour(G, int(x), int(y))
            if c is None:
                continue
            hp = self.fill(V, int(x), int(y), max(c[0]))
            if not hp:
                continue
            fx = colour_band(c[0])
            C.append((int(x), int(y), float(b), c[0], c[1], hp, bool(fx and fx[0] <= hp <= fx[1])))
        out, loose = [], []
        self.maybe = []
        names = list(self.names.full)
        if C:
            xs, ys = np.array([c[0] for c in C]), np.array([c[1] for c in C])
            N = np.zeros((len(C), max(1, len(names))), np.float32)
            if names:
                F = np.stack([self.pad.score(self.names.few[n], ys, xs) for n in names], 1)
                pos = np.argsort(-F, 1)
                for j, n in enumerate(names):                        # the full score only for the two best names of each bar
                    I = np.nonzero(((pos[:, 0] == j) | (pos[:, min(1, len(names) - 1)] == j)) & (F[:, j] >= floor - .12))[0]
                    if len(I):
                        N[I, j] = self.pad.score(self.names.full[n], ys[I], xs[I])
            for i, (x, y, b, col, vivid, hp, ok) in enumerate(C):
                j = int(N[i].argmax())
                s = float(N[i, j])
                strict = None
                sure = s - (float(np.partition(N[i], -2)[-2]) if len(names) > 1 else 0) >= .05
                s -= self.extra.get(names[j], 0) if names else 0
                if names and (s >= self.thr or (s >= floor + .06 * self.soft and sure and vivid >= .3
                                                and (strict := self.is_bar(V, x, y, hp, True)))):
                    out.append(Label(names[j], x + HALF, y, hp, s, b, col))
                elif ok and vivid >= .4 and b >= 1.5 and (self.is_bar(V, x, y, hp, True) if strict is None else strict):
                    loose.append(Label('?', x + HALF, y, hp, s, b, col))
                elif b >= 1. and (self.is_bar(V, x, y, hp, True) if strict is None else strict):
                    self.maybe.append(Label('?', x + HALF, y, hp, s, b, col))
        if me and centre and me in self.names.full and not any(o.name == me and o.conf >= self.thr for o in out):
            o = self._me(G, me, centre)
            if o:
                out.append(o)
        out.sort(key=lambda o: -o.conf)
        keep: list[Label] = []
        for o in out:
            if not any(abs(o.cx - p.cx) < 12 and abs(o.y - p.y) < 6 for p in keep):
                keep.append(o)
        L: list[Label] = []
        for o in sorted(loose, key=lambda o: -o.bar):
            if not any(abs(o.cx - p.cx) < 20 and abs(o.y - p.y) < 8 for p in keep + L):
                L.append(o)
        return keep, L

    def anywhere(self, G: np.ndarray, names: list[str]) -> list[Label]:
        """Places where two dark lines can be a bar and the text above looks like one of the names, best first.  The bar itself can be covered."""
        P, _ = self.bars(G, self.see(G))
        ys, xs = P[:, 0], P[:, 1]
        out = []
        for n in names if len(P) else ():
            I = np.nonzero(self.pad.score(self.names.few[n], ys, xs) >= self.thr - .12)[0]
            for i, s in zip(I, self.pad.score(self.names.full[n], ys[I], xs[I])):
                if s - self.extra.get(n, 0) >= self.thr:
                    out.append(Label(n, int(xs[i]) + HALF, int(ys[i]), self._health(G, int(xs[i]), int(ys[i])), float(s)))
        return sorted(out, key=lambda o: -o.conf)

    def over(self, places: list[tuple[int, int]]) -> list[tuple[str, float]]:
        """The whole name that looks most like the text over each of these bar corners (x, y), and how much; '?' when none does.  The shape
        alone counts, not the brightness or the colour.  Call after :meth:`see`."""
        names = list(self.names.full)
        if not places or not names:
            return [('?', 0.)] * len(places)
        xs, ys = np.array(places).T
        F = np.stack([self.pad.score(self.names.few[n], ys, xs) for n in names], 1)
        out = []
        for i in range(len(xs)):
            z = sorted(((float(self.pad.score(self.names.full[n], ys[i:i + 1], xs[i:i + 1])[0]) - self.extra.get(n, 0), n)
                        for n in (names[j] for j in np.argsort(-F[i])[:3])), reverse=True)
            out.append((z[0][1], z[0][0]) if z[0][0] >= self.thr and (len(z) < 2 or z[0][0] - z[1][0] >= .05) else ('?', z[0][0]))
        return out

    def _me(self, G, me, centre):
        """The own character is always in the middle: look for the name there also when the bar is covered."""
        gy, gx = np.mgrid[-9:10:2, -9:10:2]
        ys, xs = (centre[1] + gy.ravel()).astype(int), (centre[0] - HALF + gx.ravel()).astype(int)
        z = self.pad.score(self.names.full[me], ys, xs)
        i = int(z.argmax())
        if z[i] < .36:
            return None
        s, y, x = max((float(self.pad.score(self.names.full[me], ys[i:i + 1] + a, xs[i:i + 1] + b, 0)[0]), int(ys[i] + a), int(xs[i] + b))
                      for a in (-1, 0, 1) for b in (-1, 0, 1))
        c = self.bar_colour(G, x, y)
        hp = self.fill(self.V, x, y, max(c[0])) if c else None
        fx = colour_band(c[0]) if c else None
        return Label(me, x + HALF, y, hp if fx and hp and fx[0] <= hp <= fx[1] and self.is_bar(self.V, x, y, hp) else None, s)

    def find_names(self, names: list[str], found: list[Label], G: np.ndarray, blocked=(), least: float = .60, tries: int = 6) -> list[Label]:
        """Names that can be anywhere, also between two tiles, for a soft video where the bars are not clear.  Every name is
        at one place only.  ``blocked``: rectangles (x0, y0, x1, y1) of spell text, which can hold names too.  Call after
        :meth:`read`."""
        out = []
        names = [n for n in names if n in self.names.full and not any(o.name == n for o in found)]
        if not names:
            return out
        a, N = self.pad.a, Pad.N
        S, S2 = cv2.integral2(a, sdepth=cv2.CV_64F, sqdepth=cv2.CV_64F)
        for n in names:
            m, d, dx, dy = _template(self.gl, n)
            w = d.astype(np.float32)
            z = (m - float((m * w).sum() / w.sum())) * w
            dx, dy = dx + self.names.own.get(n, self.at[0]), dy + self.at[1]
            r = cv2.matchTemplate(a, z.astype(np.float32), cv2.TM_CCORR)
            h, b = z.shape
            box = lambda I: I[h:, b:] - I[h:, :-b] - I[:-h, b:] + I[:-h, :-b]
            s = box(S)
            r = r / np.sqrt(np.maximum(box(S2) - s * s / (h * b), 60. * h * b))
            for x0, y0, x1, y1 in blocked:                           # no bar corner in these places
                r[max(0, round(y0) + dy + N):max(0, round(y1) + dy + N), max(0, round(x0) + dx + N):max(0, round(x1) + dx + N)] = -1e9
            best = (0., 0, 0)
            for _ in range(tries):
                _, v, _, (px, py) = cv2.minMaxLoc(r)
                x, y = px - dx - N, py - dy - N
                if -HALF < x < self.V.shape[1] - HALF and 0 < y < self.V.shape[0] and not any(abs(o.cx - HALF - x) < 24 and abs(o.y - y) < 8 for o in found):
                    best = max(best, self._best_place(n, y, x, 1))
                r[max(0, py - 8):py + 9, max(0, px - 12):px + 13] = -1e9
            s, y, x = best
            if s < least - .05:
                continue
            hp = self._health(G, x, y)
            if s >= least + .4 * short(n) - .05 * (hp is not None):
                out.append(Label(n, x + HALF, y, hp, s, partial=True))
        return out

    def _health(self, G: np.ndarray, x: int, y: int) -> int | None:
        """Health of the bar at this place, None when no clear bar is there."""
        c = self.bar_colour(G, x, y) if y > 0 else None
        hp = self.fill(self.V, x, y, max(c[0])) if c else None
        fx = colour_band(c[0]) if c else None
        return hp if fx and hp and fx[0] <= hp <= fx[1] and self.is_bar(self.V, x, y, hp) else None

    # -- tile grid --------------------------------------------------------------------------------------------------
    def phase(self, tile: tuple[float, float], found: list[Label]) -> tuple[float, float] | None:
        """Scroll of the camera inside one tile (-.5 .. .5), from the labels that were found."""
        if not found:
            return None
        z = np.exp(2j * np.pi * np.array([[o.cx / tile[0] - AT[0], o.y / tile[1] - AT[1]] for o in found])).sum(0)
        return tuple(float(v) for v in np.angle(z) / 2 / np.pi)

    def _cells(self, tile, off, found, ring: int = 0):
        """Places (y, x) of the bar corner of every free tile."""
        H, W = self.V.shape
        ys, xs = [], []
        for j in range(-5 - ring, 6 + ring):
            for i in range(-7 - ring, 8 + ring):
                cx, y = (i + AT[0] + off[0]) * tile[0], (j + AT[1] + off[1]) * tile[1]
                if 0 < cx < W and 4 < y < H - 4 and not any(abs(o.cx - cx) < .35 * tile[0] and abs(o.y - y) < .35 * tile[1] for o in found):
                    ys.append(round(y))
                    xs.append(round(cx - HALF))
        return np.array(ys, int), np.array(xs, int)

    def find_phase(self, names: list[str], tile: tuple[float, float]) -> tuple[float, float] | None:
        """The same for a soft video where few bars are found: the shift where most names appear on the grid."""
        names = [n for n in names if n in self.names.few]
        if not names:
            return None
        def total(off):
            ys, xs = self._cells(tile, off, ())
            Z = np.max(np.stack([self.pad.score(self.names.few[n], ys, xs, 1) for n in names]), 0)
            return float(np.maximum(np.sort(Z)[-6:] - .38, 0).sum())
        best = (total((0., 0.)), 0., 0.)
        if best[0] < .3:
            for k in range(3, int(tile[0]) - 1, 3):
                best = max(best, (total((k / tile[0], 0.)), k / tile[0], 0.), (total((0., k / tile[1])), 0., k / tile[1]))
        return ((best[1] + .5) % 1 - .5, (best[2] + .5) % 1 - .5) if best[0] > .2 else None

    def grid_phase(self, names: list[str], tile: tuple[float, float], found: list[Label]) -> tuple[float, float] | None:
        """:meth:`phase` when it is sure, else :meth:`find_phase`."""
        p = self.phase(tile, found)
        if self.soft <= .3 or len(found) >= 4:
            return p
        return self.find_phase(names, tile) or p

    def on_grid(self, names: list[str], tile, off, found: list[Label], G: np.ndarray, thr: float | None = None) -> list[Label]:
        """Whole names at the places that the tile grid allows: works also when the bar is not visible."""
        names = [n for n in names if n in self.names.full]
        C = [self._cells(tile, (off[0] + a, off[1] + b), found, 1) for a, b in SHIFTS]
        ys, xs = np.concatenate([c[0] for c in C]), np.concatenate([c[1] for c in C])
        if not names or not len(ys):
            return []
        thr = .54 - .07 * self.soft if thr is None else thr
        F = np.stack([self.pad.score(self.names.few[n], ys, xs, 2, 1 if self.soft < .5 else 2) for n in names], 1)
        out = []
        for i in np.nonzero(F.max(1) >= thr - .1)[0]:
            z = sorted(((*self._best_place(n, int(ys[i]), int(xs[i])), n) for n in [names[j] for j in np.argsort(-F[i])[:3]]), reverse=True)
            s, y, x, n = z[0]
            c = self.bar_colour(G, x, y) if y > 0 else None
            hp = self.fill(self.V, x, y, max(c[0])) if c else None
            fx = colour_band(c[0]) if c else None
            bar = bool(fx and hp and fx[0] <= hp <= fx[1] and self.is_bar(self.V, x, y, hp))
            if s >= thr - .05 * bar and (len(z) < 2 or s - z[1][0] >= .04):
                out.append(Label(n, x + HALF, y, hp if bar else None, s, colour=c[0] if bar else None, partial=True))
        out.sort(key=lambda o: -o.conf)
        return [o for i, o in enumerate(out) if not any(abs(o.cx - p.cx) < .35 * tile[0] and abs(o.y - p.y) < .35 * tile[1] for p in out[:i])]

    def _best_place(self, name: str, y: int, x: int, r: int = 2) -> tuple[float, int, int]:
        k = self.names.full[name]
        best = max((float(self.pad.score(k, np.array([y + a]), np.array([x + b]), 0)[0]), y + a, x + b)
                   for a in range(-r, r + 1, 2) for b in range(-r, r + 1, 2))
        _, y, x = best
        return max((float(self.pad.score(k, np.array([y + a]), np.array([x + b]), 0)[0]), y + a, x + b) for a in (-1, 0, 1) for b in (-1, 0, 1))

    def fill_gaps(self, names: list[str], tile: tuple[float, float], offset: tuple[float, float], found: list[Label],
                  G: np.ndarray, t1: float = .55, t2: float = .48) -> list[Label]:
        """Names that are half covered: looked for only where the tile grid allows a label.  Call after :meth:`read`."""
        names = [n for n in names if n in self.names.parts]
        ys, xs = self._cells(tile, offset, found, 1)
        if not len(ys) or not names:
            return []

        def grade(ys, xs):
            R = np.zeros((len(ys), len(names), 2), np.float32)
            for j, n in enumerate(names):
                z = np.sort(np.stack([self.pad.score(p, ys, xs) for p in self.names.parts[n]], 1), 1)
                R[:, j, 0], R[:, j, 1] = z[:, 2], z[:, 1]
            return R
        R = grade(ys, xs)
        I = np.nonzero(R[:, :, 0].max(1) >= .28)[0]
        ys, xs, R = ys[I], xs[I], R[I]
        if not len(ys):
            return []
        oy, ox = ys.copy(), xs.copy()
        for dy, dx in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
            R2 = grade(oy + dy, ox + dx)
            k = R2[:, :, 0].max(1) > R[:, :, 0].max(1)
            R[k], ys[k], xs[k] = R2[k], oy[k] + dy, ox[k] + dx
        out = []
        for i in range(len(ys)):
            j = int(R[i, :, 0].argmax())
            a = float(R[i, j, 0])
            if a < t2:
                continue
            o = Label(names[j], int(xs[i]) + HALF, int(ys[i]), None, a, partial=True)
            bar = False
            for dy in (0, -1, 1):
                for dx in (0, -1, 1):
                    x, y = int(xs[i]) + dx, int(ys[i]) + dy
                    c = self.bar_colour(G, x, y) if y > 0 else None
                    hp = self.fill(self.V, x, y, max(c[0])) if c else None
                    fx = colour_band(c[0]) if c else None
                    if fx and hp and fx[0] <= hp <= fx[1] and self.is_bar(self.V, x, y, hp, True):
                        bar, o.hp, o.colour = True, hp, c[0]
                        break
                if bar:
                    break
            if a >= t1 or bar:
                out.append(o)
        return out

    # -- unknown names ----------------------------------------------------------------------------------------------
    def spell(self, o: Label) -> Word | None:
        """Read the text above a bar letter by letter.  Call after :meth:`read`."""
        R = [r for r in (middle(self.words(o, dy), self.gl) for dy in (0, -1, 1)) if r]
        return min(R, key=lambda r: r.cost) if R else None

    def words(self, o: Label, dy: int = 0) -> list[Word]:
        """The text in the rows above a bar; column ``SIDE`` is the middle of the name."""
        x, y = int(o.cx) + self.at[0] + Pad.N, int(o.y) - NAME_UP + self.at[1] + dy + Pad.N
        S = self.pad.a[y - ASCENT - 1:y + DESCENT + 1, x - SIDE:x + SIDE + 1]
        c = S[1:ASCENT + 1, SIDE - 20:SIDE + 21]
        hi = max(o.colour) if o.colour else float(np.percentile(c, 90))
        hi = max(70., (.5 + .5 * self.soft) * hi + .5 * (1 - self.soft) * float(np.percentile(c, 90)))
        lo = min(.5 * hi, float(np.percentile(c, 12)))
        lo = (1 - self.soft) * lo + self.soft * .26 * hi             # soft video: the black contour is dark grey
        return read_words(np.clip((S - lo) / (hi - lo), 0, 1.15), self.gl, NAME_CHARS, keep=.2 - KEEP * self.soft, prior=RARE)

    def strip(self, o: Label) -> np.ndarray:
        """Small picture of the label, to compare it again later.  The name is always at the same place in it."""
        x, y = int(o.cx) + self.at[0] - HALF + Pad.N, int(o.y) + self.at[1] + Pad.N
        return self.pad.a[y - 20:y + 6, x - STRIP_X:x + BAR_W + STRIP_X].astype(np.uint8)


def middle(W: list[Word], gl: Glyphs, wide: float = 3) -> Word | None:
    """The words that are centred on the bar, up to ``wide`` columns beside it; the others belong to labels at the sides."""
    W = [w for w in W if w.text.strip("-.'")]
    best = None
    for i in range(len(W)):
        for j in range(i, len(W)):
            if j > i and W[j].x0 - W[j - 1].x1 > gl.font.adv[' '] + 3:
                break
            off = abs((W[i].x0 + W[j].x1) / 2 - SIDE)
            if off <= wide and (best is None or j - i > best[1] - best[0]):
                best = (i, j)
    if best is None:
        return None
    P = W[best[0]:best[1] + 1]
    return Word(' '.join(w.text for w in P).strip('-. '), P[0].x0, P[-1].x1, sum(w.cost for w in P), sum(w.full for w in P))


SHIFTS = ((0., 0.), (.25, .19))    # some creatures and the players are drawn a quarter of a tile up and to the left
SIDE, STRIP_X = 86, 72
KEEP = .09
NAME_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz '-."
