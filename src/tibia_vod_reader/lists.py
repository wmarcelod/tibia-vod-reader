"""Party list and battle list: name, hit points and mana of every row, and the text lines of the other panels.

Boxes are client pixels; ``x0`` of a panel is 19 pixels left of its title text."""
from __future__ import annotations

import re
from difflib import get_close_matches

import cv2
import numpy as np

from .font import ASCENT, DESCENT
from .text import Glyphs, find_lines, read_plain

BAR_X, BAR_W = 26, 131
ROW = 12                                                             # two health bars are never as near as this
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz '-./()"
FIGURES = '0123456789,.:%+-hkmind'


def masks(bgr: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(hit point colours, mana colours).  The bars are thin, so their colours are weak in a soft video."""
    b, g, r = (bgr[..., i].astype(np.int16) for i in range(3))
    mx, mn = np.maximum(np.maximum(b, g), r), np.minimum(np.minimum(b, g), r)
    ok = (mx > 62) & (mx - mn > .33 * mx)
    blue = ok & (b >= mx) & (b - np.maximum(r, g) > .25 * mx)
    return ok & (b < .75 * mx) & ~blue, blue


def segments(area: np.ndarray, base: int, gap: int = 8) -> list[tuple[int, int]]:
    """Pieces of a text line that are separated by an empty space: [(x0, x1)]."""
    a = area[max(0, base - 9):base + 2].astype(np.int16)
    if not a.size:
        return []
    k = np.nonzero((a - np.median(a)).max(0) > 34)[0]
    if not len(k):
        return []
    cut = np.nonzero(np.diff(k) > gap)[0]
    return list(zip([int(k[0])] + [int(k[i + 1]) for i in cut], [int(k[i]) + 1 for i in cut] + [int(k[-1]) + 1]))


def read_piece(area: np.ndarray, base: int, x0: int, x1: int, gl: Glyphs, charset: str) -> tuple[str, float]:
    """Text of one piece of a line with its best baseline."""
    best = ('', 0.)
    for b in (base, base - 1, base + 1):
        a, e = max(0, x0 - 4), min(area.shape[1], x1 + 5)
        if b - ASCENT < 0 or b + DESCENT > area.shape[0]:
            continue
        r = read_plain(area[b - ASCENT:b + DESCENT, a:e], gl, charset)
        if r and r.text and r.conf > best[1] + 1e-6:
            best = (r.text.strip(), r.conf)
    return best


def _runs(k: np.ndarray, lo: int, hi: int) -> list[tuple[int, int]]:
    d = np.diff(np.concatenate([[0], k.astype(np.int8), [0]]))
    return [(int(a), int(b)) for a, b in zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]) if lo <= b - a <= hi]


def _filled(m: np.ndarray, a: int, b: int) -> float | None:
    """Filled part (percent) of the bar in rows a .. b-1."""
    c = m[a:b, BAR_X:BAR_X + BAR_W].mean(0) >= .5
    if not c.any():
        return None
    e = np.nonzero(~c[2:])[0]
    n = int(e[0]) + 2 if len(e) else BAR_W
    if n < BAR_W and c[n:].mean() > .5:                              # a hole made by the video, not the end of the bar
        n = int(np.nonzero(c)[0][-1]) + 1
    return round(100 * n / BAR_W, 1)


class Memory:
    """Texts that were read before: the same picture is not read again (the rows of a list move, but look the same)."""

    def __init__(self, size: int = 60, same: float = 7., spot: float | None = None):
        """``same``: mean difference of equal pictures.  ``spot``: no small place may differ more (numbers: one digit counts)."""
        self.items: list[tuple[np.ndarray, str, tuple[str, float]]] = []
        self.size, self.same, self.spot = size, same, spot

    def get(self, p: np.ndarray, read, kind: str = '') -> tuple[str, float]:
        p = p.astype(np.int16)
        for i, (q, k, r) in enumerate(self.items):
            if k == kind and q.shape == p.shape:
                d = np.abs(q - p)
                if d.mean() < self.same and (self.spot is None or cv2.blur(d.astype(np.float32), (3, 3)).max() < self.spot):
                    self.items.insert(0, self.items.pop(i))
                    return r
        r = read()
        self.items.insert(0, (p, kind, r))
        del self.items[self.size:]
        return r


def name_pictures(panel: np.ndarray) -> list[np.ndarray]:
    """The picture of the name over every health bar of a list (16 x 112, baseline above row 12)."""
    if panel.shape[1] < BAR_X + BAR_W or panel.shape[0] < 34:
        return []
    c = panel.max(axis=2)[:, BAR_X - 3:BAR_X + 109]
    return [c[a - 15:a + 1] for a, _ in _runs(masks(panel)[0][:, BAR_X + 1:BAR_X + 5].mean(1) > .5, 1, 7) if a >= 24]


def rows(panel: np.ndarray, gl: Glyphs, mana: bool = False, memory: Memory | None = None) -> list[dict]:
    """``panel``: BGR picture of the panel at client scale (title included)."""
    if panel.shape[1] < BAR_X + BAR_W or panel.shape[0] < 34:
        return []
    h, m = masks(panel)
    s = slice(BAR_X + 1, BAR_X + 5)
    H = _runs(h[:, s].mean(1) > .5, 1, 7)
    M = _runs(m[:, s].mean(1) > .5, 1, 8)
    g = panel.max(axis=2)
    out = []
    ink = [((_filled(h, a, b) or 0) * (b - a), a) for a, b in H]
    for i, (a, b) in enumerate(H):
        if a < 24 or any(abs(a - k[1]) < ROW and k > ink[i] for k in ink[max(0, i - 1):i + 2]):
            continue                                                 # part of the edge of a longer bar: the same name with a health of 3 %
        c = g[:, BAR_X - 3:BAR_X + 109]

        def name_of():
            best = ('', 0.)
            for base in (a - 3, a - 4, a - 2):
                z = segments(c, base)
                if z:
                    best = max(best, read_piece(c, base, *z[0], gl, LETTERS), key=lambda o: o[1])
                if best[1] > .9:
                    break
            return best
        best = memory.get(c[a - 15:a - 1], name_of) if memory else name_of()
        name = clean(best[0])
        if len(name) < 2 or best[1] < .5:
            continue
        o = {'name': name, 'hp': _filled(h, a, b), 'conf': round(min(1., best[1]), 2), 'y': a}
        if mana:
            k = [x for x in M if 2 <= x[0] - b <= 5 or 3 <= x[0] - a <= 8]
            o['mana'] = _filled(m, *k[0]) if k else 0.0
        out.append(o)
    return out


def clean(t: str) -> str:
    return re.sub(r"\s+", ' ', re.sub(r"(^|\s)[-'.](?=\s|$)", ' ', t)).strip()


NUMBER = re.compile(r'^([+-]?\d[\d,]*(?:\.\d+)?)\s?(kk|k|%)?(?![\d:hm])')
CLOCK = re.compile(r'^-?(\d+:\d\d)(h?)')
UNITS = {None: 1, 'k': 10 ** 3, 'kk': 10 ** 6}
SPAN = re.compile(r'^(\d+d ?)?(\d+h ?)?(\d+min)?$')
LABELS = ('Session', 'Raw XP Gain', 'XP Gain', 'Raw XP/h', 'XP/h', 'Loot', 'Supplies', 'Balance', 'Damage', 'Damage/h', 'Healing',
          'Healing/h', 'Next Level', 'Killed Monsters', 'Looted Items', 'Loot Type', 'Level', 'XP', 'Experience', 'XP Gain Rate',
          'Hit Points', 'Mana', 'Soul Points', 'Capacity', 'Speed', 'Food', 'Stamina', 'Offline Training', 'Magic', 'Fist', 'Club',
          'Sword', 'Axe', 'Distance', 'Shielding', 'Fishing', 'Gold Value', 'Per Hour', 'Total', 'DPS', 'Max-DPS', 'HPS', 'Max-HPS',
          'All-Time High', 'Damage Types', 'Damage Sources', 'Received Damage', 'Attack Value', 'Life Leech', 'Mana Leech',
          'Critical Hit', 'Chance', 'Extra Damage', 'Defence Value', 'Armor Value', 'Physical', 'Fire', 'Earth', 'Energy', 'Ice',
          'Holy', 'Death', 'Target-DPS')


LOW = {k.lower(): k for k in LABELS}
LEAST, SAFE = .75, .87               # below LEAST a number is often wrong; below SAFE a second reader must agree (highest wrong one seen: .86)


def value(t: str):
    """Client number -> number (``1,234`` -> 1234, ``30,436 k`` -> 30436000) or clock text; None when it is not a number."""
    t = t.strip()
    m = CLOCK.match(t)
    if m:
        return m[1] + m[2]
    if t and SPAN.match(t):
        return t
    m = NUMBER.match(t)
    if not m:
        return None
    if not m[2] and '.' in m[1] and re.fullmatch(r'[+-]?\d{1,3}([.,]\d{3})+', m[1]):
        return None                                                  # a comma that was read as a point
    n = m[1].replace(',', '')
    if m[2] == '%':
        return float(n)
    if ',' in m[1] and not re.fullmatch(r'[+-]?\d{1,3}(,\d{3})+', m[1].split('.')[0]):
        return None                                                  # the groups of three do not fit: a wrong reading
    return float(n) * UNITS[m[2]] if '.' in n else int(n) * UNITS[m[2]]


def label(t: str) -> str:
    """Known label with nearly the same letters, or the text itself."""
    t = t.rstrip(':. -')
    if t in LABELS:
        return t
    m = get_close_matches(t.lower(), LOW, 1, .75)
    return LOW[m[0]] if m else t


def coin_at(line: np.ndarray) -> int | None:
    """First column of the gold coin at the right end of a line.  ``line``: BGR, the rows of the line up to the right side of the panel."""
    q = line[:, -12:].astype(np.int16)
    k = np.nonzero(((q[..., 2] > 130) & (q[..., 1] > 95) & (q[..., 2] - q[..., 0] > 70) & (q[..., 2] - q[..., 1] < 70)).sum(0) >= 4)[0]
    return line.shape[1] - q.shape[1] + int(k[0]) if len(k) else None


def sign_of(ink: np.ndarray) -> int:
    """A balance is green (1) or orange (-1).  0 when the colour is not clear.  ``ink``: BGR part with the number."""
    p = ink.reshape(-1, 3).astype(np.float32)
    if not len(p):
        return 0
    _, g, r = p[p.max(1) >= np.percentile(p.max(1), 75)].mean(0)
    return 0 if abs(r - g) < 15 else 1 if g > r else -1


def table(panel: np.ndarray, gl: Glyphs, memory: Memory | None = None, skip=(), digits=None) -> list[tuple[str, object, float, int]]:
    """Lines of a text panel -> [(label, value, confidence, baseline row)].  A line with one text has the value None.
    ``skip``: baseline rows that were read by another reader.  ``digits``: second reader for whole numbers, :meth:`counters.Figures.read`."""
    def piece(b, x0, x1, chars):
        read = lambda: read_piece(d, b, x0, x1, gl, chars)
        return memory.get(d[max(0, b - ASCENT):b + DESCENT, max(0, x0 - 4):x1 + 5], read, chars) if memory else read()
    g = panel.max(axis=2)
    a = g[18:, 4:157]
    if a.shape[0] < 14 or a.shape[1] < 60:
        return []
    out = []
    for b in find_lines(a):
        if b < 9 or b + 2 > a.shape[0] or any(abs(b + 18 - y) < 6 for y in skip):
            continue
        row = panel[18 + b - 9:18 + b + 2, 4:157]
        coin = coin_at(row)
        d = a[:, :coin - 1] if coin else a                           # the light coin would spoil the number before it
        z = segments(d, b)
        if not z:
            continue
        tight = False
        if len(z) == 1 and z[0][1] - z[0][0] > 110:                  # a long name, or a long number, reaches the other side
            w = segments(d, b, 4)
            if len(w) > 1 and w[-1][0] > 70 and w[-1][1] - w[-1][0] > 24:
                z, tight = [(w[0][0], w[-2][1]), w[-1]], True
        t, c = piece(b, *z[0], LETTERS + ':')
        v = None
        if len(z) > 1:
            w, k = piece(b, *z[1], FIGURES + ' ')
            v = value(w) if k > LEAST else None
            if tight and not (w.strip().endswith('%') or label(clean(t)) in LABELS):
                v = None                                             # the last word of a long text
            elif v is None:
                u, k2 = piece(b, *z[1], LETTERS)
                v, k = (clean(u), k2) if k2 > max(.8, k + .15) else (None, .5)
            elif digits and isinstance(v, (int, float)) and k < SAFE:
                r = digits(d, b, z[1][1]) if isinstance(v, int) and w.strip()[-1:].isdigit() else None               # not with "k" or "%"
                v, k = (v, k) if r and r[0] == abs(v) else (r[0], r[1]) if r and r[1] >= .7 else (None, .5)
            c = min(c, k)
            if isinstance(v, (int, float)) and v and label(clean(t)) == 'Balance':
                s = sign_of(row[:, z[1][0]:z[1][1]])
                v = s * abs(v) if s else v if v < 0 else None
        elif re.search(r'\d', t) or c < .8:
            w, k = piece(b, *z[0], FIGURES + ' ')                     # only a number (icon rows of the party panel)
            if value(w) is not None and k > .75:
                t, v, c = '', value(w), k
        if c < .55 or not (t or v is not None):
            continue
        out.append((label(clean(t)), v, round(min(1., c), 2), b + 18))
    return out


def number_at(panel: np.ndarray, gl: Glyphs, base: int) -> tuple[int, float] | None:
    """Only the number on the right of one line, for lines that are read in every frame."""
    a = panel.max(axis=2)[max(0, base - 14):base + 6, 4:157]
    b = min(14, base)
    z = segments(a, b)
    if len(z) < 2:
        return None
    w, k = read_piece(a, b, *z[-1], gl, FIGURES + ' ')
    v = value(w)
    return (int(v), round(k, 2)) if isinstance(v, (int, float)) and k > .6 else None
