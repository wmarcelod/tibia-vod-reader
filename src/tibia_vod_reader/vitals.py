"""Own hit points and mana: find the two bars (any place, any style) and read the numbers, or the fill when there are none.

All coordinates here are client pixels of the resampled frame."""
from __future__ import annotations

import re

import cv2
import numpy as np

from .font import ASCENT, DESCENT
from .text import Glyphs, read_plain

NUM = re.compile(r'^(\d{1,6})(?:/(\d{1,6}))?(?:\s*\((\d+)/(\d+).*)?$')


def masks(bgr: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(hit point colours, mana colours) as bool images."""
    b, g, r = (bgr[..., i].astype(np.int16) for i in range(3))
    blue = (b > 100) & (b - np.maximum(r, g) > 42)
    red = (r > 125) & (r - np.maximum(g, b) > 55)
    green = (g > 100) & (g - np.maximum(r, b) > 40)
    yellow = (np.minimum(r, g) > 120) & (np.minimum(r, g) - b > 70)
    return red | green | yellow, blue


def _bars(m: np.ndarray, min_w: int = 50, min_h: int = 4) -> list[tuple[int, int, int, int]]:
    """Filled bars of the mask.  The text in the middle may cut a bar in two pieces."""
    m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, np.ones((1, 12), np.uint8))      # drops the small icons
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((3, 13), np.uint8))
    n, _, st, _ = cv2.connectedComponentsWithStats(m, connectivity=4)
    c = sorted(tuple(int(v) for v in s[:4]) for s in st[1:]
               if s[2] >= 12 and min_h <= s[3] <= 17 and s[4] > .45 * s[2] * s[3])
    out: list[tuple[int, int, int, int]] = []
    for x, y, w, h in c:
        for i, (X, Y, W, H) in enumerate(out):
            if abs(y - Y) <= 3 and abs(h - H) <= 4 and 0 < x - X - W <= 175:
                out[i] = (X, min(y, Y), x + w - X, max(h, H))
                break
        else:
            out.append((x, y, w, h))
    return [o for o in dict.fromkeys(out + c) if o[2] >= min_w and o[2] > 4 * o[3]]            # joined and not joined


def find(frames: list[np.ndarray], blocked: list[tuple[int, int, int, int]]) -> list[dict]:
    """Candidates [{'hp': box, 'mana': box, 'style'}], the largest first. ``blocked``: boxes to ignore (game window)."""
    H, W = frames[0].shape[:2]
    a = np.zeros((H, W), np.float32)
    b = np.zeros((H, W), np.float32)
    for q in frames:
        h, m = masks(q)
        a += h
        b += m
    a, b = a >= max(1, .15 * len(frames)), b >= max(1, .15 * len(frames))
    for x0, y0, x1, y1 in blocked:
        a[y0:y1, x0:x1] = b[y0:y1, x0:x1] = False
    A, B = _bars(a), _bars(b)
    out = []
    for h in A:
        for m in B:
            w = max(h[2], m[2])
            if abs(h[0] - m[0]) <= 3 and 9 <= m[1] - h[1] <= 24 and min(h[3], m[3]) >= 6 and min(h[2], m[2]) > .3 * w:
                out.append({'hp': (h[0], h[1], w, h[3]), 'mana': (h[0], m[1], w, m[3]), 'style': 'stacked', 'mirror': False})
            elif abs(h[1] - m[1]) <= 3 and h[0] < m[0] and h[3] >= 7:        # side by side; the mana side is mirrored
                left, right = h[0], m[0] + m[2]
                if m[0] - h[0] - h[2] > .8 * w or right - left > 3 * w or m[0] - h[0] < 60:
                    continue
                # the two bars have the same size; the mana bar may be thin (a shield bar is under it)
                w = min(max(w, (right - left) // 2 - 10), m[0] + m[2] - h[0] - h[2])
                out.append({'hp': (left, h[1], w, h[3]), 'mana': (right - w, h[1], w, h[3]), 'style': 'side by side', 'mirror': True})
    out.sort(key=lambda o: -(o['hp'][2] * o['hp'][3]))
    return out


def fill(q: np.ndarray, box, mana: bool, mirror: bool = False) -> float | None:
    """Filled part of the bar, 0..1.  Wide bars: the mana uses the top half (a shield bar may be under it).  Small side
    bars: the bottom half, because the top half of the empty part is also blue."""
    x, y, w, h = box
    a, b = (y + 1, y + max(3, h // 2 if mana else h - 1)) if mirror else (y + h // 2 + 1, y + h - 1)
    m = masks(q[a:b, x:x + w])[int(mana)]
    if not m.size:
        return None
    col = m.mean(0) > .3
    if mirror and mana:
        col = col[::-1]
    k = np.nonzero(col)[0]
    return 0. if not len(k) else float(min(1., (k[-1] + 1) / w))


def number_on_bar(q: np.ndarray, box, gl: Glyphs, bases: list[int] | None = None):
    """Text like ``6521/6631`` in the middle of the bar -> (value, maximum or None, confidence, baseline) or None."""
    x, y, w, h = box
    a = x + w // 2 - 75
    v = np.zeros((q.shape[0], 150), np.float32)                     # only the inside of the bar: the panel is grey
    c = q[y:y + h, max(0, a):a + 150].min(axis=2)                   # the text is white: the bar colour disappears here
    hi = max(150., float(np.percentile(c, 98.5))) if c.size else 225.
    v[y:y + h, :c.shape[1]] = np.clip((c.astype(np.float32) - 20) / (hi - 20), 0, 1.1)
    best = None
    for base in bases or range(y + h // 2 + 2, y + h // 2 + 7):
        if base - ASCENT < 0 or base + DESCENT > v.shape[0]:
            continue
        r = read_plain(v[base - ASCENT:base + DESCENT] * 200, gl, '0123456789/()')      # nothing but text is left
        if r is None:
            continue
        t = NUM.match(r.text.strip())
        if t and (best is None or r.conf > best[2]) and r.conf > .55:
            best = (int(t[1]), int(t[2]) if t[2] else None, r.conf, base)
    return best


def number_beside(q: np.ndarray, box, gl: Glyphs, bases: list[int] | None = None):
    """Number on the right of the bar -> (value, None, confidence, baseline) or None."""
    x, y, w, h = box
    v = q.max(axis=2)
    best = None
    for base in bases or range(y + h // 2 + 1, y + h // 2 + 7):
        y0 = base - ASCENT
        if y0 < 0 or base + DESCENT > v.shape[0]:
            continue
        s = v[y0:base + DESCENT, x + w + 5:x + w + 62]
        if s.shape[1] < 20:
            continue
        r = read_plain(s, gl, '0123456789')
        if r and r.conf > .6 and re.fullmatch(r'\d{1,6}', r.text.strip()) and (best is None or r.conf > best[2]):
            best = (int(r.text), None, r.conf, base)
    return best


READERS = {'on bar': number_on_bar, 'beside': number_beside}


def choose(frames: list[np.ndarray], cands: list[dict], gl: Glyphs) -> dict | None:
    """Pick the pair of bars that reads best and how to read it."""
    best = None
    for c in cands[:6]:
        for how, f in READERS.items():
            z = [(f(q, c['hp'], gl), f(q, c['mana'], gl)) for q in frames]
            ok = [a and b for a, b in z]
            if sum(bool(o) for o in ok) < max(2, .5 * len(z)):
                continue
            conf = float(np.mean([min(a[2], b[2]) for a, b in z if a and b])) * np.mean([bool(o) for o in ok])
            if len({(a[0], b[0]) for a, b in z if a and b}) == 1 and len(z) > 4:
                conf -= .1                                          # a number that never changes is suspicious
            bh = [a[3] for a, b in z if a and b]
            bm = [b[3] for a, b in z if a and b]
            o = dict(c, numbers=how, conf=round(conf, 3), hp_base=int(np.median(bh)), mana_base=int(np.median(bm)))
            if best is None or conf > best['conf']:
                best = o
    if best is None and cands:
        best = dict(cands[0], numbers=None, conf=.4)
    return best


def read(q: np.ndarray, v: dict, gl: Glyphs) -> dict:
    """-> {'hp', 'hp_max', 'hp_pct', 'hp_conf', 'mana', 'mana_max', 'mana_pct', 'mana_conf', 'conf'} (missing values are None).  ``conf`` is
    the smaller one of the two."""
    out = {}
    for k in ('hp', 'mana'):
        f = fill(q, v[k], k == 'mana', v.get('mirror', False))
        r = None
        if v.get('numbers'):
            b = v[k + '_base']
            r = READERS[v['numbers']](q, v[k], gl, [b, b - 1, b + 1])
        out[k] = r[0] if r else None
        out[k + '_max'] = r[1] if r else None
        out[k + '_pct'] = round(100 * r[0] / r[1], 1) if r and r[1] else None if f is None else round(100 * f, 1)
        c = r[2] if r else .35
        if r and r[1] and f is not None and abs(r[0] / r[1] - f) > .08:
            c *= .5                                                 # number and bar do not agree
        if r and r[1] and r[0] > r[1]:
            c *= .3
        out[k + '_conf'] = round(c, 2)
    out['conf'] = min(out['hp_conf'], out['mana_conf'])
    return out


def check(V: list[dict | None]) -> list[dict | None]:
    """``V``: what ``read`` gave for the pictures of one part, in their order.  A number whose maximum was not read could not be compared with the bar there.
    Here it is compared with the last maximum that was read before: a number that lost its digits is not sure.  -> the same list with new confidences."""
    V = [v and dict(v) for v in V]
    for k in ('hp', 'mana'):
        full = None
        for v in V:
            if not v or v.get(k) is None:
                continue
            c = v.get(k + '_conf', 0)
            if v[k + '_max']:
                full = v[k + '_max'] if c >= .5 else full
            elif full and v[k + '_pct'] is not None and abs(100 * v[k] / full - v[k + '_pct']) > 8:
                v[k + '_conf'] = round(.5 * c, 2)
                v['conf'] = min(v['hp_conf'], v['mana_conf'])
    return V
