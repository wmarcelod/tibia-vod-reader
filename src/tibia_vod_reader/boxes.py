"""Find groups of framed boxes (equipment slots, minimap, buttons, action bars) by the lines of their frames.

Only the geometry is known: every sunken box of the client has a dark line on the left and on the top, and a light line
on the right and at the bottom.  The content of the box is never used."""
from __future__ import annotations

import cv2
import numpy as np

# (x, y, w, h) in client pixels, from the corner of the group
EQUIPMENT = {'necklace': (0, 14, 34, 34), 'left_hand': (0, 50, 34, 34), 'ring': (0, 86, 34, 34),
             'helmet': (37, 0, 34, 34), 'armor': (37, 36, 34, 34), 'legs': (37, 72, 34, 34), 'boots': (37, 108, 34, 34),
             'backpack': (74, 14, 34, 34), 'right_hand': (74, 50, 34, 34), 'ammo': (74, 86, 34, 34),
             'soul': (0, 122, 34, 20), 'capacity': (74, 122, 34, 20)}
MINIMAP = {'map': (0, 0, 108, 111), 'zoom_out': (118, 51, 20, 20), 'zoom_in': (118, 71, 20, 20), 'centre': (118, 91, 20, 20)}


def lines(v: np.ndarray, full: float = 9.0) -> np.ndarray:
    """-1..1: how much each pixel is darker or lighter than its 5 x 5 surroundings."""
    v = v.astype(np.float32)
    return np.clip((v - cv2.blur(v, (5, 5))) / full, -1, 1)


def group_template(boxes: dict[str, tuple[int, int, int, int]], pad: int = 1) -> np.ndarray:
    W = max(b[0] + b[2] for b in boxes.values()) + 2 * pad
    H = max(b[1] + b[3] for b in boxes.values()) + 2 * pad
    t = np.zeros((H, W), np.float32)
    for x, y, w, h in boxes.values():
        x, y = x + pad, y + pad
        t[y:y + h, x] = t[y, x:x + w] = -1
        t[y:y + h, x + w - 1] = t[y + h - 1, x:x + w] = 1
    return t


def find_group(v: np.ndarray, boxes: dict, thr: float = .5, top: int = 1) -> list[tuple[int, int, float]]:
    """``v``: brightness at client scale -> [(x, y, score)] of the group corners."""
    t = group_template(boxes)
    E = lines(v)
    if E.shape[0] < t.shape[0] or E.shape[1] < t.shape[1]:
        return []
    r = cv2.matchTemplate(E, t, cv2.TM_CCORR) / float(np.abs(t).sum())
    out = []
    for _ in range(top):
        _, s, _, (x, y) = cv2.minMaxLoc(r)
        if s < thr:
            break
        out.append((x + 1, y + 1, round(float(s), 3)))
        r[max(0, y - 20):y + 21, max(0, x - 20):x + 21] = -1
    return out


def palette_share(bgr: np.ndarray, tol: int = 13) -> np.ndarray:
    """1 where the pixel has a minimap colour: the client draws the map with channels that are multiples of 51."""
    d = np.abs(bgr.astype(np.int16) - 51 * np.rint(bgr / 51.0).astype(np.int16)).max(2)
    return (d <= tol).astype(np.float32)


def find_minimap(v: np.ndarray, colour: list[np.ndarray], x: int | None = None, below: int | None = None, thr: float = .52, sure: float = .75
                 ) -> tuple[int, int, float] | None:
    """Corner of the minimap picture (106 x 109 client pixels).  ``v``: still brightness, ``colour``: some BGR frames, all
    at client scale.  ``x``: column of the equipment group, when it is known (both are aligned).  ``below``: row of the
    equipment group; the minimap is normally above it."""
    E = lines(v)
    p = 2
    t = np.zeros((111 + 2 * p, 138 + 2 * p), np.float32)
    g = group_template({k: b for k, b in MINIMAP.items() if k != 'map'}, p)
    t[:g.shape[0], :g.shape[1]] = g
    t[p:p + 111, p + 107] = 1                                        # only the light sides: the map itself may be black
    t[p + 110, p:p + 108] = 1
    r = cv2.matchTemplate(E, t, cv2.TM_CCORR) / float(np.abs(t).sum())
    P = np.mean([palette_share(q) for q in colour], axis=0)
    I = cv2.integral(P)
    H, W = r.shape
    y0, x0 = np.arange(H)[:, None] + p + 1, np.arange(W)[None, :] + p + 1
    c = (I[y0 + 109, x0 + 106] - I[y0, x0 + 106] - I[y0 + 109, x0] + I[y0, x0]) / (106 * 109)
    ring = (I[y0 + 112, np.minimum(x0 + 116, I.shape[1] - 1)] - I[y0, np.minimum(x0 + 116, I.shape[1] - 1)]
            - I[y0 + 112, x0 + 108] + I[y0, x0 + 108]) / (112 * 8)    # the strip on the right is plain panel
    s = .5 * r + .8 * c - .3 * ring
    s[c < .36] = -1
    if below is not None:
        s[max(0, below - 104):] -= .1
    if x is not None:
        a = max(0, x - p - 2)
        k = np.full_like(s, -1)
        k[:, a:a + 6] = s[:, a:a + 6]
        s = k
    _, b, _, (px, py) = cv2.minMaxLoc(s)
    if b < thr:
        return None
    px, py = px + p + 1, py + p + 1
    c = np.median(colour, axis=0)
    p = c[py:py + 109, px:px + 106]
    if float((p.min(2) > 215).mean()) > .1:                          # the client map has almost no white: this is a QR code
        return None
    m = floor_stack(c, px, py)
    px, py, b = (m[0], m[1], max(float(b), m[2])) if m else (px, py, float(b))
    if b < sure:                                                     # for example a part of the wide map window
        return None
    return *map_border(c.max(2), px, py), round(b, 3)


def map_border(g: np.ndarray, x: int, y: int, reach: int = 3) -> tuple[int, int]:
    """Exact corner of the map picture near (x, y): one dark line before it (left, top), one light line after it."""
    H, W = g.shape
    g = g.astype(np.float32)

    def best(line, a: int, n: int, size: int) -> int:
        """``line(i)``: brightness along column or row ``i``."""
        S = {}
        for d in range(-reach, reach + 1):
            i = a + d
            if i < 2 or i + n + 1 >= size:
                continue
            dark = np.clip(line(i - 2) - line(i - 1), -60, 60)
            light = np.clip(line(i + n) - line(i + n + 1), -60, 60)
            S[i] = float(np.median(dark) + np.median(light)) - 4 * abs(d)
        return max(S, key=S.get) if S and max(S.values()) > 12 else a

    x = best(lambda i: g[max(0, y + 6):y + 100, i], x, 106, W)
    y = best(lambda i: g[i, x + 6:x + 98], y, 109, H)
    return x, y


def soft_corner(g: np.ndarray, x: int, y: int, blur: float) -> tuple[float, float]:
    """The same corner with a part of a pixel, for a scaled video: one pixel can be two tiles of the map.  The frame around
    the map is known (light, light, panel, panel, dark | map | light, panel), so it is blurred, moved and compared."""
    g = g.astype(np.float32)
    H, W = g.shape
    if x < 6 or y < 6 or y + 116 > H or x + 113 > W:
        return float(x), float(y)
    fine, m = 20, 6
    t = np.arange(-4 * fine, 4 * fine + 1) / fine
    k = np.exp(-t * t / 2 / max(blur, .2) ** 2)

    def fit(before: list[float], a: np.ndarray, n: int, b: np.ndarray) -> float:
        """``a``: brightness of the pixels -6 .. 1, ``b``: n - 2 .. n + 3."""
        def soft(p, first: int, d: float, at: np.ndarray) -> np.ndarray:
            i = np.floor(at[:, None] - d + t[None, :] + .5).astype(int) - first
            return np.asarray(p, np.float32)[np.clip(i, 0, len(p) - 1)] @ k / k.sum()
        top, end = [*before, a[-1], a[-1]], [b[0], b[0], 116., 70., 70., 70.]
        cost = lambda d: float(np.minimum(np.abs(soft(top, -m, d, np.arange(-m + 1, 1)) - a[1:m + 1]), 40).mean()
                               + np.minimum(np.abs(soft(end, n - 2, d, np.arange(n - 1, n + 3)) - b[1:5]), 40).mean()) + 2 * abs(d)
        return min((i / 20 for i in range(-30, 31)), key=cost)
    r = np.median(g[y - m:y + 115, x + 8:x + 98], axis=1)
    c = np.median(g[y + 8:y + 101, x - m:x + 112], axis=0)
    dy = fit([72., 116., 116., 71., 71., 23.], r[:m + 2], 109, r[m + 107:m + 113])
    dx = fit([72., 72., 72., 71., 71., 23.], c[:m + 2], 106, c[m + 104:m + 110])
    return x + dx, y + dy


STACK = (141, 42, 10, 64)          # column of floors on the right of the map: upper half blue, lower half orange


def floor_stack(c: np.ndarray, x: int, y: int, reach: int = 14) -> tuple[int, int, float] | None:
    """The corner of the map from the column of floors, which has a fixed place beside it: (x, y, score)."""
    sx, sy, w, h = STACK
    p = 4
    t = np.zeros((h + 2 * p, w + 2 * p), np.float32)
    t[p:p + h // 2 - 1, p:p + w], t[p + h // 2 + 1:p + h, p:p + w] = 1, -1
    x0, y0 = x + sx - p - 5, y + sy - p - reach
    a = c[max(0, y0):y0 + t.shape[0] + 2 * reach, max(0, x0):x0 + t.shape[1] + 10].astype(np.float32)
    if a.shape[0] < t.shape[0] or a.shape[1] < t.shape[1]:
        return None
    r = cv2.matchTemplate(np.clip(a[..., 0] - a[..., 2], -70, 70), t, cv2.TM_CCOEFF_NORMED)
    _, s, _, (dx, dy) = cv2.minMaxLoc(r)
    return (max(0, x0) + dx + p - sx, max(0, y0) + dy + p - sy, round(float(s), 3)) if s > .55 else None
