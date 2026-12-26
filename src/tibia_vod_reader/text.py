"""Text recognition with the known client font.

A line of client text is a row of letter cells with known widths, so the best reading is found exactly with dynamic
programming: every letter is compared with every pen position and the cheapest sequence wins.  No training, no OCR engine.

Two kinds of text:
* plain: light text on the dark panels (titles, numbers, lists);
* outlined: text over the game picture with a black contour (names, spells, messages).
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import cv2
import numpy as np

from .font import ASCENT, DESCENT, PAD, ROWS, SIZE, Font, default_font

DIGITS = '0123456789'
_K3 = np.ones((3, 3), np.uint8)


@dataclass(frozen=True)
class Scale:
    """Size of one client pixel in video pixels. ``x`` and ``y`` differ when the video is stretched."""
    x: float
    y: float
    blur: float | None = None        # blur of the picture in client pixels (standard deviation), measured on the titles

    @property
    def mean(self) -> float:
        return (self.x * self.y) ** .5


def native(img: np.ndarray, scale: Scale, x0: float, y0: float, w: int, h: int) -> np.ndarray:
    """Cut the box that starts at (x0, y0) and is ``w`` x ``h`` client pixels, resampled to client scale."""
    M = np.array([[scale.x, 0, x0 + (scale.x - 1) / 2], [0, scale.y, y0 + (scale.y - 1) / 2]], np.float32)
    if abs(scale.x - 1) < .004 and abs(scale.y - 1) < .004:
        x, y = int(round(x0)), int(round(y0))
        H, W = img.shape[:2]
        out = np.zeros((h, w) + img.shape[2:], img.dtype)
        a, b, c, d = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
        if c > a and d > b:
            out[b - y:d - y, a - x:c - x] = img[b:d, a:c]
        return out
    flag = cv2.INTER_LINEAR if scale.mean < 1.3 else cv2.INTER_AREA
    if scale.mean >= 1.6:                                       # large text: average first to avoid aliasing
        img = cv2.blur(img[max(0, int(y0) - 2):int(y0 + h * scale.y) + 3, max(0, int(x0) - 2):int(x0 + w * scale.x) + 3],
                       (int(scale.x), int(scale.y)))
        M[0, 2] -= max(0, int(x0) - 2)
        M[1, 2] -= max(0, int(y0) - 2)
    return cv2.warpAffine(img, M, (w, h), flags=flag | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_CONSTANT)


def _soften(m: np.ndarray, scale: Scale) -> np.ndarray:
    """The blur that recording and scaling leave on a client pixel."""
    s = scale.blur if scale.blur is not None else 1.75 * max(0., 1 / scale.mean - 1)
    return cv2.GaussianBlur(m, (0, 0), s) if s > .15 else m


class Glyphs:
    """Letter templates for one scale. ``plain[c]`` and ``(ink, weight)`` of ``outlined[c]``."""

    def __init__(self, font: Font, scale: Scale):
        self.font, self.scale = font, scale
        self.plain, self.outl = {}, {}
        for c in font.chars:
            g = font.glyph(c)                                    # ROWS x (PAD + adv + PAD)
            self.plain[c] = _soften(np.pad(g, 1), scale)[1:-1, 1:-1]
            q = np.pad(g, ((1, 1), (0, 0)))                      # one more row above and below for the contour
            d = (cv2.dilate((q > .4).astype(np.uint8), _K3) > 0).astype(np.float32)
            self.outl[c] = (_soften(q, scale), _soften(d, scale))


@lru_cache(maxsize=16)
def glyphs(scale: Scale, font_path: str | None = None, size: int = SIZE) -> Glyphs:
    return Glyphs(default_font(font_path, size), scale)


@dataclass
class Reading:
    text: str
    conf: float          # 0..1: how much of the ink is explained by the letters
    x0: int              # pen start (client pixels, relative to the strip)
    x1: int              # pen end
    cost: float


def _dp(cell: dict, adv: dict, W: int, start: int, charset: str, pen: float):
    """cell[c][x] = cost of the letter c with the pen at x. -> best cost per end position and back pointers.
    Letters of the same width end at the same place, so only the best one of each width is followed."""
    INF = 1e9
    best, back = [INF] * (W + 1), [None] * (W + 1)
    best[start] = 0.
    width: dict[int, list[str]] = {}
    for c in charset:
        if c in cell:
            width.setdefault(adv[c], []).append(c)
    ways = []
    for a, cs in width.items():
        C = np.stack([cell[c][:W + 1].astype(np.float64) + (pen * .5 if c == ' ' else pen) for c in cs])
        ways.append((a, C.min(0).tolist(), C.argmin(0).tolist(), cs))
    for x in range(start, W):
        b = best[x]
        if b >= INF:
            continue
        for a, cost, which, cs in ways:
            e = x + a
            if e <= W and x < len(cost) and b + cost[x] < best[e]:
                best[e] = b + cost[x]
                back[e] = (x, cs[which[x]])
    return np.array(best), back


def _trace(back, x):
    s = []
    while back[x] is not None:
        x, c = back[x]
        s.append(c)
    return ''.join(s[::-1]), x


def read_plain(strip: np.ndarray, gl: Glyphs, charset: str | None = None, start: int | None = None, pen: float = .6,
               fg: float | None = None) -> Reading | None:
    """Read one line. ``strip``: brightness at client scale, ROWS high, baseline below row ASCENT - 1."""
    f = gl.font
    cs = charset if charset is not None else f.chars
    if ' ' not in cs:
        cs += ' '
    v = strip.astype(np.float32)
    bg = float(np.median(v))
    hi = float(np.percentile(v, 99.2)) if fg is None else fg
    if hi - bg < 28:
        return None
    s = np.clip((v - bg) / (hi - bg), 0, 1.15)
    s[s < .12] = 0
    ink = np.nonzero(s[1:-1].max(0) > .45)[0]
    if not len(ink):
        return None
    W = strip.shape[1]
    a, b = int(ink[0]), int(ink[-1]) + 1
    s2 = np.concatenate([[0], np.cumsum((s * s).sum(0))])
    sp = np.pad(s, ((0, 0), (PAD, PAD + 16)))
    cell = {}
    for c in cs:
        g, w = gl.plain[c], f.adv[c]
        r = cv2.matchTemplate(sp, g, cv2.TM_CCORR)[0]             # pen at x -> template column 0 = x - PAD
        n = W - w + 1
        if n <= 0:
            continue
        cell[c] = (s2[w:w + n] - s2[:n]) - 2 * r[:n] + float((g * g).sum())
    best = None
    for st in ([start] if start is not None else [x for x in (a - 1, a, a - 2) if x >= 0] or [0]):
        B, back = _dp(cell, f.adv, W, st, cs, pen)
        ends = np.arange(max(st + 1, b - 1), min(W, b + 2) + 1)
        if not len(ends):
            continue
        e = int(ends[B[ends].argmin()])
        if B[e] >= 1e8:
            continue
        t, x0 = _trace(back, e)
        tot = float(s2[min(W, e)] - s2[st])
        r = Reading(t.rstrip(), max(0., 1 - float(B[e] - pen * len(t)) / max(tot, 1e-3)), st, e, float(B[e]))
        if best is None or r.cost < best.cost:
            best = r
    return best


def find_lines(area: np.ndarray, thr: float = 34, gap: int = 11, most: int = 60) -> list[int]:
    """Baseline rows (first row under the letters) of the text lines in a panel area at client scale.
    ``most``: more bright pixels than this count as this many (long chat lines need a high value: tall and low letters fill 60 pixels)."""
    v = area.astype(np.float32)
    ink = np.minimum((v - np.median(v, axis=1, keepdims=True) > thr).sum(1), most).astype(np.float32)
    p = np.pad(ink, 14)
    m = lambda a, b: np.stack([p[14 + k:14 + k + len(ink)] for k in range(a, b)]).mean(0)       # rows y+a .. y+b-1
    score = m(-6, 0) - 1.2 * np.maximum(m(-11, -9), m(3, 4)) - .8 * m(0, 1)
    out = []
    for y in np.argsort(-score):
        if score[y] < 2.5:
            break
        if all(abs(y - o) >= gap for o in out):
            out.append(int(y))
    return sorted(out)


def read_line(area: np.ndarray, base: int, gl: Glyphs, charset: str | None = None, slack: int = 1) -> Reading | None:
    """Read the line with its baseline near row ``base``: tries the rows around it and keeps the best."""
    best = None
    pad = np.pad(area, ((ROWS, ROWS), (0, 0)), mode='edge')
    for b in range(base - slack, base + slack + 1):
        r = read_plain(pad[ROWS + b - ASCENT:ROWS + b + DESCENT], gl, charset)
        if r and r.text and (best is None or r.conf > best.conf + 1e-6):
            best = Reading(r.text, r.conf, r.x0, r.x1, b)
    return best


def outlined_cells(v: np.ndarray, gl: Glyphs, charset: str, keep: float = .2) -> tuple[dict, dict]:
    """Costs (negative = good) of outlined letters. ``v``: 0..1, ROWS + 2 rows."""
    f, W = gl.font, v.shape[1]
    vp = np.pad(v, ((0, 0), (PAD, PAD + 16)))
    v2 = vp * vp
    cell, full = {}, {}
    for c in charset:
        g, m = gl.outl[c]
        w = f.adv[c]
        n = W - w + 1
        if n <= 0:
            continue
        gm = g * m
        r = cv2.matchTemplate(v2, m, cv2.TM_CCORR)[0][:n] - 2 * cv2.matchTemplate(vp, gm, cv2.TM_CCORR)[0][:n] + float((gm * g).sum())
        cell[c] = r - keep * float(m.sum())
        full[c] = keep * float(m.sum())
    if ' ' in charset:
        n = W - f.adv[' '] + 1
        cell[' '] = np.zeros(max(n, 0), np.float32)
        full[' '] = 0.
    return cell, full


# rare letters cost more, so that noise is not read as "jQNf"
RARE = {**{c: 1.2 for c in 'jqxzQXZJ'}, **{c: .8 for c in "NEBRKHUVWYkvwfyUIOPDFG-.'"}, **{c: .5 for c in 'CLMSATgbpm'}}


@dataclass
class Word:
    text: str
    x0: int
    x1: int
    cost: float
    full: float

    @property
    def conf(self) -> float:
        return float(np.clip(-self.cost / max(self.full, 1e-3), 0, 1))


def read_words(v: np.ndarray, gl: Glyphs, charset: str | None = None, pen: float = 1.2, keep: float = .2,
               prior: dict[str, float] | None = None) -> list[Word]:
    """Outlined text anywhere in a strip, one pass from left to right.  ``v``: brightness 0..1 (1 = colour of the text),
    rows baseline - ASCENT - 1 .. baseline + DESCENT.  Between letters the picture costs nothing, so a letter is only
    placed where it explains the picture.  ``prior``: extra cost of rare letters."""
    cs = [c for c in (charset if charset is not None else gl.font.chars) if c != ' ']
    W = v.shape[1]
    cell, full = outlined_cells(v, gl, ''.join(cs), keep)
    cs = [c for c in cs if c in cell]
    A = np.array([gl.font.adv[c] for c in cs])
    C = np.full((len(cs), W + 1), 1e9)
    for i, c in enumerate(cs):
        C[i, :len(cell[c])] = cell[c]
    C += np.array([pen + (prior.get(c, 0.) if prior else 0.) for c in cs])[:, None]
    B = np.zeros(W + 1)
    K = np.full(W + 1, -1, np.int16)
    start = C.min(0) < -1.0
    for x in range(W):
        if x and (K[x] < 0 or B[x - 1] < B[x]):                      # nothing ends here: go on from the pixel before
            if B[x - 1] <= B[x]:
                B[x], K[x] = B[x - 1], -1
        if not start[x]:
            continue
        e = x + A
        t = B[x] + C[:, x]
        for i in np.nonzero(t < B[np.minimum(e, W)])[0]:
            if e[i] <= W and t[i] < B[e[i]]:
                B[e[i]], K[e[i]] = t[i], i
    if B[W - 1] < B[W]:
        K[W] = -1
    out, x, w = [], W, None
    while x > 0:
        i = K[x]
        if i < 0:
            x -= 1
            if w:
                out.append(w)
                w = None
            continue
        c, x = cs[i], x - int(A[i])
        g = float(C[i, x])
        if w is None:
            w = Word(c, x, x + int(A[i]), g, full[c])
        else:
            w.text, w.x0, w.cost, w.full = c + w.text, x, w.cost + g, w.full + full[c]
    if w:
        out.append(w)
    return out[::-1]


def join(words: list[Word], gl: Glyphs, slack: int = 2) -> list[Word]:
    """Words of one sentence: the gap between them is one space."""
    out: list[Word] = []
    for w in words:
        if out and 1 <= w.x0 - out[-1].x1 <= gl.font.adv[' '] + slack:
            p = out[-1]
            out[-1] = Word(p.text + ' ' + w.text, p.x0, w.x1, p.cost + w.cost, p.full + w.full)
        else:
            out.append(w)
    return out
