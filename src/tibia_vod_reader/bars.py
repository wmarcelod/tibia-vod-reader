"""Health bars first, then the part of the name that is visible.

In a crowd the names cover each other, but the bar of a creature (a black frame of 31 x 4 pixels with a fill of 29 x 2) is
nearly always free.  The length of the fill also fixes its colour, so a bar can be told from the map without any text.  The
name is found afterwards: every known name has an exact place over the bar, and the longest piece of letters that fits there
in the colour of the bar decides.  Where the letters stand and which colours they have differs from video to video, so
:func:`measure` finds it out while the names are learned.  Sharp pictures only (:data:`SHARP`); all images are at client scale."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field, replace

import cv2
import numpy as np

from .font import ASCENT, Font

BAR_W, FILL, HALF = 31, 29, 15
SHARP = .45                                                          # most blur (client pixels) of a picture that is read this way
BASE_UP = 3                                                          # rows between the last row of the letters and the bar
LENGTHS = ((1, 2), (2, 9), (8, 18), (17, 28), (27, 29))              # filled columns of the five colours: the borders are 8, 30, 60 and 95 %
# these colours as brightness and two colour values (YCrCb): nearly dead, red, yellow, light green, green
COLOURS = np.array([(30, 192, 113), (83, 159, 115), (170, 136, 89), (155, 112, 114), (121, 88, 96)], np.float32)
LETTERS = np.vstack([[(48, 186, 110)], COLOURS[1:]]).astype(np.float32)          # one or two coloured columns between black ones look darker than letters
NEUTRAL = np.array([0, 128, 128], np.float32)
DIM = .4                          # darkest label that is read
DARK, RED = 60, 136               # letters darker than this say nothing by their brightness: they must be red (second colour value)
PAD = 170
FEW = 10
ALONE = 200.                      # least points of a name whose bar can not be seen
CLEAR = 100.                      # a name that is so much better than the next one is right: a clear letter gives about 90
THIRD = .3                        # least mean evidence of the best third of a name, before the exact look
COLUMNS, LINES = range(-4, 3), range(-1, 3)                          # where the letters can stand, in pixels from the usual place
SURE = 150.                       # points of a name that is read without a doubt
TEXT = 45                         # pixels of clear letters that a name does not explain: about three letters
HALF_NAMED = .5                   # with fewer names over the sure bars the old way, name first, reads too


@dataclass
class Look:
    """How one video draws its labels (:func:`measure`)."""
    at: tuple[int, int] = (0, 0)                                     # columns and rows between the usual place of the letters and the real one
    names: dict[str, int] = field(default_factory=dict)              # column of each name that was measured: some clients do not centre all alike
    more: list[int] = field(default_factory=list)                    # columns of other names: tried for a name that was not measured
    colours: list[list[float]] | None = None                         # of the five fills (:func:`fills`)
    bars: int = 0                                                    # sure bars that were compared
    named: float | None = None                                       # share of them with a clear name
    way: str = 'bars'                                                # 'bars', or 'both': the names are looked for first too, because bars give few


@dataclass
class Bar:
    x: int                        # first column and row of the black frame
    y: int
    hp: int | None                # percent; None when the end of the fill is covered
    level: int                    # number of the colour, 0 = nearly dead, 4 = full
    points: float                 # columns that fit minus columns that do not: 31 for a perfect bar
    fill: float                   # the same for the filled columns alone
    light: float = 1.             # brightness: the client makes labels darker where the floor is dark

    @property
    def sure(self) -> bool:
        """Good enough without a name.  A bar with nearly no fill is only a black line, and a dark one looks like letters: complete ones only."""
        return self.points >= (12 if self.fill >= 5 and self.light >= .7 else 20)


def letters(level: int, light: float, table: np.ndarray = LETTERS) -> np.ndarray:
    """Colour of the letters: one of the five, darker."""
    return (table[level] - NEUTRAL) * light + NEUTRAL


def _ink(colours: list[list[float]]) -> np.ndarray:
    """Colours of the letters in a video with these fills."""
    c = np.array(colours, np.float32)
    c = np.column_stack([c[:, 0], (c[:, 1:3] + c[:, 3:5]) / 2])
    return np.vstack([(LETTERS[:1] - NEUTRAL) * (c[1, 0] / COLOURS[1, 0]) + NEUTRAL, c[1:]]).astype(np.float32)


def _table(f) -> np.ndarray:
    """Look-up table of a function of 0 .. 255, in 1/64."""
    return np.round(64 * f(np.arange(256, dtype=np.float32))).astype(np.int8)


class Finder:
    """A bar is a row of 31 columns, and each one looks like one of two things: black, or two coloured pixels between two black
    ones.  Every column gives points for the thing that it should be; a covered column costs little.  So a bar that is half
    covered is found too, and the best sum gives the length of the fill."""

    def __init__(self, colours: list[list[float]] | None = None):
        """``colours``: from :func:`fills`; without them those of a usual video, where a label can be a little brighter."""
        self.top = 1.3 if colours is None else 1.1                   # brightest label, against the table
        c = np.array(colours if colours is not None else [(y, a, b, a, b) for y, a, b in COLOURS], np.float32)
        self.colours = colours = c[:, :3]
        self.tint = np.sort((c[:, [[1, 3], [2, 4]]] - 128) / c[:, :1, None], 2)          # a darker label keeps these: least and most of both values
        self.dark = _table(lambda v: np.clip(1.25 - v / 22, -1, 1))
        self.light = [_table(lambda v: np.clip(1.35 - np.maximum(np.maximum(max(DIM * c[0], 20) - v, v - 1.05 * c[0]), 0) / 20, -1, 1.35)) for c in colours]

    def _maps(self, G: np.ndarray, n: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Points (-.3 .. 1) of every place for an empty column and for a filled column of each colour, with its first row there; the
        points of the frame alone; brightness and colour of the two rows between; and how black each pixel is."""
        P = cv2.cvtColor(cv2.copyMakeBorder(G, 1, 5, n, n + BAR_W, cv2.BORDER_CONSTANT, value=(255, 255, 255)), cv2.COLOR_BGR2YCrCb)
        y = P[..., 0]
        D = cv2.LUT(y, self.dark).astype(np.int16)
        frame = cv2.add(D[1:-5], D[4:-2])
        around = np.maximum(cv2.add(D[:-6], D[5:-1]), 0)              # a black place is no bar: the rows outside must be lighter
        empty = cv2.add(frame, cv2.add(D[2:-4], D[3:-3])).astype(np.float32) / 256 - around.astype(np.float32) * (.5 / 64)
        # the two rows of the fill together: their colour is less noisy, and there is half the work
        two = cv2.add(P[2:-4].astype(np.int16), P[3:-3].astype(np.int16))
        Y, A, B = (two[..., i].astype(np.float32) for i in range(3))
        A -= 256
        B -= 256
        frame = frame.astype(np.float32) / 256
        full = []
        for l, ((a, a2), (b, b2)) in zip(self.light, self.tint.tolist()):
            v = cv2.LUT(y, l).astype(np.int16)
            f = cv2.add(v[2:-4], v[3:-3]).astype(np.float32)
            f *= 1 / 128
            # how far the colour is outside of (a .. a2, b .. b2), which grow with the brightness
            far = cv2.max(cv2.absdiff(A, Y * ((a + a2) / 2)) - Y * ((a2 - a) / 2), cv2.absdiff(B, Y * ((b + b2) / 2)) - Y * ((b2 - b) / 2))
            np.maximum(far, 0, out=far)
            far *= 1 / 72
            f -= far
            np.clip(f, -1, 1, out=f)
            f *= .5
            f += frame
            full.append(np.maximum(f, -.3, out=f))
        return np.maximum(empty, -.3, out=empty), np.stack(full), frame, np.stack([Y, A, B]) / 2, D[1:]

    @staticmethod
    def _goes_on(D: np.ndarray, ys: np.ndarray, xs: np.ndarray) -> np.ndarray:
        """Is there a black line of two or more rows beside the bar, or one that turns a corner near one of its ends?"""
        out = np.zeros(len(ys), bool)
        for c in (np.arange(-8, 6), np.arange(BAR_W - 6, BAR_W + 8)):
            for r in (np.arange(4, 11), np.arange(-7, 0)):
                V = D[np.clip(ys[:, None] + r, 0, len(D) - 1)[..., None], np.clip(xs[:, None] + c, 0, D.shape[1] - 1)[:, None]].mean(1) / 64
                out |= np.minimum(V[:, 1:], V[:, :-1]).max(1) > .7
        for d in (np.arange(-8, 0), np.arange(BAR_W, BAR_W + 8)):
            R = D[(ys[:, None] + np.arange(4))[..., None], np.clip(xs[:, None] + d, 0, D.shape[1] - 1)[:, None]].mean(2) / 64
            out |= (R[:, 1:] + R[:, :-1]).max(1) > .9
        return out

    def _one_light(self, T, S, K, L, C, frame) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """The columns of one bar have the same brightness: count the filled columns again with it -> (points, points of the fill, brightness)."""
        inside = np.arange(FILL)[None] < K[:, None]
        Y = np.sort(np.where(inside, C[0], np.inf), 1)[np.arange(len(K)), (K - 1) // 2]        # median of the filled columns
        nominal = self.colours[L]
        light = np.clip(Y / nominal[:, 0], np.where(L == 0, .7, DIM), self.top)
        y = (nominal[:, 0] * light)[:, None]
        t = self.tint[L][..., None] * y[:, None, None]               # bar, value, least or most
        far = np.maximum(np.maximum(t[:, :, 0] - C[1:].swapaxes(0, 1), C[1:].swapaxes(0, 1) - t[:, :, 1]).max(1), 0) / 36
        f = np.clip(1.35 - np.abs(C[0] - y) / (20 * np.maximum(light, .5)[:, None]) - far, -1, 1)
        s = np.where(inside, np.maximum(frame + f / 2, -.3), 0).sum(1)
        return T - S + s, s, light

    def find(self, G: np.ndarray, least: float = 7.) -> list[Bar]:
        """All bars of a picture, best first."""
        n = 8
        E, F, frame, C, D = self._maps(G, n)
        w = E.shape[1] - BAR_W
        e = np.cumsum(E, 1)
        rest = e[:, BAR_W - 1:-1] - np.where(np.arange(w) > 0, e[:, np.arange(w) - 1], 0)       # all 31 columns empty
        # with k filled columns: rest + the sum of (filled - empty) over them; the best k of a colour is a maximum over a few columns
        gain, sums = np.full((len(LENGTHS), len(E), w), -99., np.float32), []
        for l, (a, b) in enumerate(LENGTHS):
            d = np.cumsum(F[l] - E, 1)
            sums.append(d)
            top = cv2.dilate(d, np.ones((1, b - a + 1), np.uint8), anchor=(0, 0), borderType=cv2.BORDER_REPLICATE)
            gain[l] = top[:, a:a + w] - d[:, :w]
        T = rest + gain.max(0)
        near = cv2.dilate(T, np.ones((5, 15), np.uint8))             # only the best places of a neighbourhood
        ys, xs = np.nonzero((T >= least) & (T >= near - 4))
        if not len(ys):
            return []
        L, j = np.nonzero(rest[ys, xs] + gain[:, ys, xs] >= np.maximum(T[ys, xs] - 3, least))      # colours that are nearly as good
        ys, xs = ys[j], xs[j]
        T, I = (rest[ys, xs] + gain[L, ys, xs]).astype(np.float64), xs[:, None] + np.arange(1, 1 + FILL)[None]
        K = np.array([a + int(sums[l][y, x + a:x + b + 1].argmax()) for l, y, x in zip(L, ys, xs) for a, b in [LENGTHS[l]]])
        full, empty = F[L[:, None], ys[:, None], I], E[ys[:, None], I]
        S = np.where(np.arange(FILL)[None] < K[:, None], full, 0).sum(1)
        T[(S < 3) & self._goes_on(D, ys, xs)] *= .3                  # the black square around a target
        T, S, light = self._one_light(T, S, K, L, C[:, ys[:, None], I], frame[ys[:, None], I])
        out: list[Bar] = []
        for j in np.argsort(-T, kind='stable'):
            if T[j] < least:
                break
            x, y, k = int(xs[j]) - n, int(ys[j]), int(K[j])
            if any(abs(x - o.x) < 20 and abs(y - o.y) < 5 for o in out):
                continue
            seen = T[j] >= 20 or (full[j, max(0, k - 2):k].max() > .3 and (k == FILL or empty[j, k:k + 2].max() > .25))
            out.append(Bar(x, y, max(1, round(100 * k / FILL)) if seen else None, int(L[j]), round(float(T[j]), 1), round(float(S[j]), 1), round(float(light[j]), 2)))
        return out


class Letters:
    """The pixels of a name as the client draws them over a bar: where letters and where their black contour must be."""

    def __init__(self, font: Font, name: str, at: tuple[int, int] = (0, 0)):
        ink, contour = font.outlined(name)
        y, x = np.nonzero(ink | contour)
        o = np.lexsort((y, x))
        y, x = y[o], x[o]
        self.name, self.ink = name, ink[y, x]
        self.y, self.x = y - ASCENT - 1 - BASE_UP + at[1], x - 2 + HALF - font.width(name) // 2 + at[0]
        self.cut = np.unique(x, return_index=True)[1]                # first pixel of every column
        pick = np.concatenate([np.concatenate([i[np.linspace(0, len(i) - 1, FEW).astype(int)] for i in (np.flatnonzero(k & self.ink), np.flatnonzero(k & ~self.ink))])
                               for k in np.array_split(self.cut, 3) for k in [(x >= x[k[0]]) & (x <= x[k[-1]])]])
        self.few = self.y[pick], self.x[pick], self.ink[pick]        # the same number of pixels from every third: letters, then contour
        self.most = float(1.5 * (1.4 * self.ink.sum() + (~self.ink).sum()))
        self.columns = len(self.cut)
        self.left, self.right = int(self.x.min()), int(self.x.max())

    def shift(self, x: np.ndarray, width: int) -> np.ndarray:
        """How far the client moves the name to keep it inside a game window of this width; the bar stays."""
        return np.maximum(1 - x - self.left, 0) + np.minimum(width - 1 - x - self.right, 0)


@dataclass
class Fit:
    name: str
    points: float                 # evidence of the best piece: about 90 for one letter in a clear picture
    part: float                   # share of the evidence that the whole name can give
    wide: float                   # share of the columns that the piece has
    letters: Letters | None = None                                   # where all its pixels are
    x: int = 0                    # column from which they count


class Namer:
    """Finds the name over each bar, also when only a piece of it is visible."""

    def __init__(self, font: Font, names=(), look: Look | None = None):
        self.font, self.look, self.all = font, look or Look(), {}
        self.ink = LETTERS if self.look.colours is None else _ink(self.look.colours)
        for n in names:
            self.add(n)

    def add(self, name: str) -> None:
        """Remember the name at its own place, or at every place where names were seen."""
        if name and name not in self.all:
            x, y = self.look.at
            self.all[name] = [Letters(self.font, name, (d, y)) for d in ([self.look.names[name]] if name in self.look.names else [x, *self.look.more])]

    def _evidence(self, P: np.ndarray, w: int, at: np.ndarray, t: Letters, C: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """The best piece of one name at each place -> (points, first column, last column)."""
        p = P.take(at[:, None] + (t.y * w + t.x)[None], axis=0, mode='clip').astype(np.float32)
        d = np.abs(p - C[:, None])                                   # C: colour of the letters at each place
        ink = 1.5 - d[..., 0] / 11 + .6 * np.clip(1 - np.maximum(d[..., 1], d[..., 2]) / 28, -1, 0)
        ink = np.minimum(ink, np.where(C[:, None, 0] < DARK, (p[..., 1] - RED) / 8, 1.5))
        e = np.clip(np.where(t.ink[None], ink, 1.5 - p[..., 0] / 17), -1.2, 1.5) * np.where(t.ink, 1.4, 1.)[None]
        S = np.cumsum(np.add.reduceat(e, t.cut, 1), 1)
        S = np.concatenate([np.zeros((len(at), 1), np.float32), S], 1)
        D = S - np.minimum.accumulate(S, 1)                          # sum of the best piece that ends at each column
        b = D.argmax(1)
        a = np.where(np.arange(S.shape[1])[None] <= b[:, None], S, np.inf).argmin(1)
        return D[np.arange(len(b)), b], a, b

    @staticmethod
    def _picture(G: np.ndarray) -> tuple[np.ndarray, int]:
        P = cv2.copyMakeBorder(cv2.cvtColor(G, cv2.COLOR_BGR2YCrCb), PAD, PAD, PAD, PAD, cv2.BORDER_CONSTANT, value=(128, 128, 128))
        return P.reshape(-1, 3), P.shape[1]

    def fits(self, G: np.ndarray, bars: list[Bar], names=None, light: float = 1.) -> list[list[Fit]]:
        """For every bar the names, best first.  A short fill between black pixels looks darker than the letters, and one that is nearly
        gone shows no brightness at all: then ``light``, that of the picture, is tried too."""
        dark = [i for i, b in enumerate(bars) if b.level and (b.hp or 99) > 7 and b.light < light - .06]
        out = self._fits(G, [*bars, *(replace(bars[i], light=light) for i in dark)], names, light)
        for i, F in zip(dark, out[len(bars):]):
            if F and F[0].points > out[i][0].points:
                out[i] = F
        return out[:len(bars)]

    def _fits(self, G: np.ndarray, bars: list[Bar], names, light: float) -> list[list[Fit]]:
        L = [t for n in (self.all if names is None else names) for t in self.all.get(n, ())]
        out: list[list[Fit]] = [[] for _ in bars]
        if not bars or not L:
            return out
        P, w = self._picture(G)
        x, y, C = np.array([b.x for b in bars]), np.array([b.y for b in bars]), np.stack([letters(0, light, self.ink) if b.level == 0 or (b.hp or 99) <= 7 else letters(b.level, b.light, self.ink) for b in bars])
        for t in L:
            s, at = t.shift(x, G.shape[1]), (y + PAD) * w + x + PAD
            E, i = self._evidence(P, w, at + s, t, C), np.flatnonzero(s)
            if len(i):                                               # the picture can be cut a pixel beside the true edge of the game window
                near = self._evidence(P, w, at[i] + s[i] - np.sign(s[i]), t, C[i])
                j = near[0] > E[0][i]
                for e, n in zip(E, near):
                    e[i[j]] = n[j]
            for o, u, p, a, b in zip(out, x + s, *E):
                o.append(Fit(t.name, float(p), float(p / t.most), int(b - a) / t.columns, t, int(u)))
        for i, o in enumerate(out):
            o.sort(key=lambda f: -f.points)
            if len(o) > 1 and len(L) > len({t.name for t in L}):     # the best of the places of each name
                out[i] = list({f.name: f for f in reversed(o)}.values())[::-1]
                out[i].sort(key=lambda f: -f.points)
        return out

    def other(self, G: np.ndarray, bars: list[Bar], fits: list[list[Fit]]) -> list[bool]:
        """For every bar: do clear letters stand over it that the best name does not explain?  Then it is another name, one that is not
        known.  Letters of the next label can hide a name too, so only bars without a neighbour in the same rows can say this."""
        out = [False] * len(bars)
        for i, (b, F) in enumerate(zip(bars, fits)):
            f = F[0] if named(F) else None
            if not b.sure or b.fill < 5 or b.light < .7 or f and f.wide >= .8 or not f and F and F[0].points >= 60:
                continue
            if any(o is not b and o.sure and abs(o.x - b.x) < 110 and abs(o.y - b.y) < ASCENT + 4 for o in bars):
                continue
            c, x, y = letters(b.level, b.light, self.ink), b.x + HALF - 40 + self.look.at[0], b.y - ASCENT - BASE_UP + self.look.at[1]
            if y < 1 or x < 1 or x + 80 >= G.shape[1] or b.y >= G.shape[0]:
                continue
            P = cv2.cvtColor(G[y:y + ASCENT, x:x + 80], cv2.COLOR_BGR2YCrCb).astype(np.float32)
            ink = (np.abs(P[..., 0] - c[0]) < 11) & (np.abs(P[..., 1:] - c[1:]).max(2) < 28)
            ink &= cv2.dilate((P[..., 0] < 22).astype(np.uint8), np.ones((1, 3), np.uint8)) > 0                # letters touch their black contour
            if f:
                t = f.letters
                u, v = (b.y + t.y - y)[t.ink], (f.x + t.x - x)[t.ink]
                k = (u >= 0) & (u < ASCENT) & (v >= 0) & (v < 80)
                ink[u[k], v[k]] = False
            out[i] = int(ink.sum()) > TEXT
        return out

    def search(self, G: np.ndarray, places: np.ndarray, names, least: float | None = None, light: float = 1.) -> list[tuple[int, int, int, Fit]]:
        """Names whose bar can not be seen, at the corners ``places`` [(x, y)] where a bar would be -> [(x, y, colour, fit)], best first.
        A few pixels of every third of the name are tested first; one good third is enough for the exact look."""
        L = [t for n in names for t in self.all.get(n, ())]
        if not len(places) or not L:
            return []
        P, w = self._picture(G)
        Y, R = P[:, 0].astype(np.float32), P[:, 1].astype(np.float32)
        out = []
        for t in L:
            at = (places[:, 1] + PAD) * w + places[:, 0] + PAD + t.shift(places[:, 0], G.shape[1])
            y, x, ink = t.few
            v, r = (A.take(at[:, None] + (y * w + x)[None], mode='clip') for A in (Y, R))
            black = np.clip(1.5 - v / 17, -1.2, 1.5)
            for l in range(len(COLOURS)):
                c = letters(l, light, self.ink)
                e = np.where(ink[None], np.clip(np.minimum(1.5 - np.abs(v - c[0]) / 11, (r - RED) / 8 if c[0] < DARK else 1.5), -1.2, 1.5), black)
                good = np.nonzero(e.reshape(len(at), 3, -1).mean(2).max(1) > THIRD)[0]
                if len(good):
                    for i, p, a, b in zip(good, *self._evidence(P, w, at[good], t, np.repeat(c[None], len(good), 0))):
                        if p >= (least or ALONE):
                            out.append((int(places[i, 0]), int(places[i, 1]), l, Fit(t.name, float(p), float(p / t.most), int(b - a) / t.columns)))
        return sorted(out, key=lambda o: -o[3].points)


def named(F: list[Fit], least: float = 60.) -> bool:
    """Is the best name of this bar so much better than the next one that it is right?"""
    return bool(F) and F[0].points >= least and F[0].points - (F[1].points if len(F) > 1 else 0.) >= min(max(35, .3 * F[0].points), CLEAR)


def fills(pictures: list[np.ndarray], bars: list[list[Bar]]) -> list[list[float]] | None:
    """Colours of the five fills in this video: the brightness that one bar in five is above, and the colour values in the usual relation to it.
    A video has one pair of colour values for two rows, so a fill of two rows is vivid or half grey by its place: both pairs are given.
    -> for each fill (brightness, colour values, the other colour values)."""
    V: list[list[np.ndarray]] = [[] for _ in COLOURS]
    for G, B in zip(pictures, bars):
        P = cv2.cvtColor(G, cv2.COLOR_BGR2YCrCb)
        for b in B:
            k = max(1, round(FILL * (b.hp or 0) / 100))
            p = P[max(0, b.y + 1):b.y + 3, max(0, b.x + 1):b.x + 1 + k].reshape(-1, 3)
            if b.hp and len(p) >= 6:
                V[b.level].append(np.median(p, 0))
    M = [np.array(v) if len(v) >= 5 else None for v in V]
    Y = [None if m is None else float(np.percentile(m[:, 0], 80)) for m in M]
    if all(y is None for y in Y):
        return None
    usual = float(np.median([y / c[0] for y, c in zip(Y, COLOURS) if y is not None]))                           # for a colour that was not seen
    out = []
    for m, y, c in zip(M, Y, COLOURS):
        t = np.stack([(c[1:] - 128) / c[0]] * 2) if m is None else np.percentile((m[:, 1:] - 128) / m[:, :1], [15, 85], 0)
        y = usual * c[0] if y is None else y
        out.append([round(float(v), 1) for v in (y, *(128 + t * y).ravel())])
    return out


def words_at(pictures: list[np.ndarray], bars: list[list[Bar]], words, most: int = 40) -> tuple[int, int]:
    """Place of the letters before any name is known.  ``words(G, bar, row)``: [(columns from the middle of the bar, how good)] of the words
    that stand over the bar when the letters are ``row`` rows lower than usual."""
    Z: Counter = Counter()
    for G, b in [(G, b) for G, B in zip(pictures, bars) for b in B[:4]][:most]:
        W = [(good, x, y) for y in LINES for x, good in words(G, b, y)]
        if W:
            Z[max(W)[1:]] += 1
    n = sum(Z.values())
    if n < 4:
        return 0, 0
    y = Counter()
    for (_, b), v in Z.items():
        y[b] += v
    y = y.most_common(1)[0][0]
    x = sorted(a for (a, b), v in Z.items() if b == y for _ in range(v))
    return int(np.clip(x[len(x) // 2], COLUMNS[0], COLUMNS[-1])), y


def measure(pictures: list[np.ndarray], font: Font, names: list[str], at: tuple[int, int] = (0, 0), most: int = 200) -> Look:
    """How this video draws its labels, from the sure bars of some pictures.  The place of the letters is the one where most bars get a
    clear name.  ``at``: the place when that is not known."""
    f = Finder()
    bars = [[b for b in f.find(G) if b.sure and b.fill >= 5 and b.x >= 0 and b.x + BAR_W <= G.shape[1]] for G in pictures]
    look = Look(tuple(at), colours=fills(pictures, bars))
    k = max(1, -(-sum(map(len, bars)) // most))
    bars = [B[::k] for B in bars]
    look.bars = sum(map(len, bars))
    if not look.bars or not names:
        look.way = 'both'
        return look
    N = Namer(font, names, Look(colours=look.colours))
    S = [(x, y) for y in LINES for x in COLUMNS]
    votes: dict[str, Counter] = {}
    for G, B in zip(pictures, bars):
        F = N.fits(G, [replace(b, x=b.x + x, y=b.y + y) for b in B for x, y in S])
        for i in range(len(B)):
            j = max(range(len(S)), key=lambda j: F[i * len(S) + j][0].points)
            if named(F[i * len(S) + j], SURE) and F[i * len(S) + j][0].wide >= .8:
                votes.setdefault(F[i * len(S) + j][0].name, Counter())[S[j]] += 1
    every = sum(votes.values(), Counter())
    if sum(every.values()) >= 4:
        look.at = every.most_common(1)[0][0]
        for n, v in votes.items():
            (x, y), c = v.most_common(1)[0]
            if c >= max(3, .5 * sum(v.values())) and y == look.at[1]:
                look.names[n] = x
        c = Counter(x for x in look.names.values() if x != look.at[0])
        look.more = sorted(x for x, v in c.items() if v >= 2 or sum(votes[n][x, look.at[1]] for n in votes) >= .15 * sum(every.values()))
    N = Namer(font, names, look)
    n = 0
    for G, B in zip(pictures, bars):
        F = N.fits(G, B)
        n += sum(named(f) and not o for f, o in zip(F, N.other(G, B, F)))
    look.named = round(n / look.bars, 2)
    look.way = 'bars' if look.named >= HALF_NAMED else 'both'
    return look


@dataclass
class Seen:
    """One creature of a picture, in pixels.  ``cx`` and ``y`` have the same meaning as in :class:`creatures.Label`."""
    name: str                     # '?' when no name could be read
    cx: float
    y: float
    hp: int | None
    points: float                 # of the name
    bar: float                    # of the bar; 0 when only the name was visible
    part: bool = False            # only a piece of the name was visible
    player: bool | None = None    # by the place inside the tile; None: walking, or not known
    hint: dict[str, float] | None = None
    solid: bool = True            # good enough on a place of the tile grid
    odd: bool = False             # the letters are clear, but they fit no known name


class Sharp:
    """All labels of a sharp picture: bars first, then the letters over each bar, then names whose bar is covered."""

    def __init__(self, font: Font, monster_at: tuple[float, float], player_at: tuple[float, float], look: Look | None = None):
        self.look = look or Look()
        self.finder, self.namer = Finder(self.look.colours), Namer(font, (), self.look)
        self.at = monster_at, player_at                              # place of the bar in the middle tile, in tiles

    def _scroll(self, S: list[Seen], tile: tuple[float, float], players) -> tuple[float, float] | None:
        """How far the picture is moved inside one tile, in pixels: nearly all creatures stand, so most labels agree to the pixel."""
        P = []
        for s in S:
            for i, a in enumerate(self.at):
                if s.name == '?' or (s.name in players) == bool(i):
                    P.append(((s.cx - a[0] * tile[0]) % tile[0], (s.y - a[1] * tile[1]) % tile[1], .4 if s.name == '?' else 1.))
        if not P:
            return None
        P = np.array(P)
        far = lambda a, n: np.abs((a - a[:, None] + n / 2) % n - n / 2)
        near = (far(P[:, 0], tile[0]) <= 1.6) & (far(P[:, 1], tile[1]) <= 1.6)
        w = near @ P[:, 2]
        i = int(w.argmax())
        if w[i] < .8:
            return None
        d = lambda k, n: (P[near[i], k] - P[i, k] + n / 2) % n - n / 2
        x, y = P[i, 0] + np.median(d(0, tile[0])), P[i, 1] + np.median(d(1, tile[1]))
        return float((x + tile[0] / 2) % tile[0] - tile[0] / 2), float((y + tile[1] / 2) % tile[1] - tile[1] / 2)

    def _off(self, s: Seen, a: tuple[float, float], scroll, tile) -> float:
        """Pixels between a label and the nearest place where a standing creature has it."""
        r = lambda v, a, o, n: abs((v - a * n - o + n / 2) % n - n / 2)
        return max(r(s.cx, a[0], scroll[0], tile[0]), r(s.y, a[1], scroll[1], tile[1]))

    def read(self, G: np.ndarray, tile: tuple[float, float], players: list[str], monsters: list[str], me: str | None = None, wrong=lambda s: False
             ) -> tuple[list[Seen], tuple[float, float]]:
        """-> (creatures, scroll of the picture in tiles).  ``wrong`` tells which names belong to a spell text and not to a label."""
        for n in [*players, *monsters]:
            self.namer.add(n)
        names = [n for n in [*players, *monsters] if n != me]
        S, weak = [], []
        B = self.finder.find(G)
        light = float(np.median([b.light for b in B if b.sure and b.fill >= 5] or [1.]))
        fits = self.namer.fits(G, B, names, light)
        more = [(i, d) for i, b in enumerate(B) if fits[i] and fits[i][0].points < SURE for d in (-1, 1)]
        for (i, d), F in zip(more, self.namer.fits(G, [replace(B[i], x=B[i].x + d) for i, d in more], names, light)):
            if F[0].points >= max(90, 1.5 * fits[i][0].points):
                fits[i] = F
                if B[i].points < 26:                                 # one end of the bar is covered: it was found one column beside its place
                    B[i] = replace(B[i], x=B[i].x + d)
        for b, F, odd in zip(B, fits, self.namer.other(G, B, fits)):
            hint = {f.name: round(f.points) for f in F[:3] if f.points >= 25}
            s = Seen('?', b.x + HALF, b.y, b.hp, 0., b.points, hint=hint or None, odd=odd)
            if named(F) and not odd:
                s.name, s.points, s.part = F[0].name, F[0].points, F[0].wide < .8
                if wrong(s):
                    s.name, s.points, s.part = '?', 0., False
            (S if s.points >= 90 or b.sure and (b.fill >= 5 or s.points) else weak).append(s)        # a nearly empty bar without letters may be any black line
            s.solid = b.fill >= 4 and b.points >= 8 and b.light >= .7 or b.points >= 15
        scroll = self._scroll(S, tile, players)
        if scroll:
            for s in S + weak:
                d = [self._off(s, a, scroll, tile) for a in self.at]
                s.player = s.name in players if s.name != '?' else d[1] < d[0] if min(d) <= 1.6 else None
                if s in weak and min(d) <= 1.6 and (s.points or s.solid):
                    S.append(s)
            S += self._covered(G, S, tile, scroll, [n for n in players if n != me], monsters, wrong, light)
        S = [s for s in S if s.points or s.bar]
        if me:                                                       # the own label is always at the same place
            for s in S:
                if s.name == '?' and abs(s.cx - self.at[1][0] * tile[0]) <= 3 and abs(s.y - self.at[1][1] * tile[1]) <= 3:
                    s.name, s.points, s.player = me, 90., True
        return S, (scroll[0] / tile[0], scroll[1] / tile[1]) if scroll else (0., 0.)

    def join(self, S: list[Seen], more: list[Seen], tile, players, scroll) -> tuple[list[Seen], tuple[float, float]]:
        """Put labels that were found by their name to those that were found by their bar.  Two names at one place, or one player at two:
        clear letters win."""
        for o in more:
            twin = next((s for s in S if s.name == o.name), None) if o.player else None
            if twin:
                if twin.points >= o.points or abs(twin.cx - o.cx) < .35 * tile[0] and abs(twin.y - o.y) < .35 * tile[1]:
                    continue
                twin.name, twin.points, twin.part = '?', 0., False
            near = next((s for s in S if abs(s.cx - o.cx) < .35 * tile[0] and abs(s.y - o.y) < .35 * tile[1]), None)
            if near is None:
                S.append(o)
            elif near.name == '?' or near.name != o.name and near.points < max(SURE, o.points):
                near.name, near.points, near.part, near.player, near.hint = o.name, o.points, o.part, o.player, None
        new = self._scroll(S, tile, players)
        return S, (new[0] / tile[0], new[1] / tile[1]) if new else scroll

    def _covered(self, G, S: list[Seen], tile, scroll, players, monsters, wrong, light: float) -> list[Seen]:
        """Names on tiles where no label was found: a text or an effect is over the bar."""
        out: list[Seen] = []
        for names, a in ((monsters, self.at[0]), (players, self.at[1])):
            cells = []
            for j in range(-5, 7):
                for i in range(-7, 8):
                    cx, y = (i + a[0]) * tile[0] + scroll[0], (j + a[1]) * tile[1] + scroll[1]
                    if 0 < cx < G.shape[1] and 4 < y < G.shape[0] + 3 and not any(abs(s.cx - cx) < .35 * tile[0] and abs(s.y - y) < .35 * tile[1] for s in S):
                        cells.append((round(cx) - HALF, round(y)))
            found = self.namer.search(G, np.array(cells, int).reshape(-1, 2), names, light=light)
            for x, y, level, f in found:
                rival = max((g.points for u, v, _, g in found if (u, v) == (x, y) and g.name != f.name), default=0.)
                s = Seen(f.name, x + HALF, y, None, f.points, 0., f.wide < .8, names is players)
                if f.points - rival >= max(40, .3 * f.points) and not wrong(s) and not any(abs(o.cx - s.cx) < 20 and abs(o.y - y) < 20 for o in out):
                    out.append(s)
        return out
