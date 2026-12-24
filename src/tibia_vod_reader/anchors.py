"""Interface scale and panel positions, from the panel titles that every client shows (``Battle List``, ``Skills``, ...)."""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from .font import Font
from .text import Scale, native

TITLES = ('Battle List', 'Party List', 'Hunt Analyser', 'XP Analyser', 'Skills', 'Input Analyser', 'Impact Analyser',
          'Supply Analyser', 'Loot Analyser', 'Party Hunt', 'Quest Tracker', 'Kill Tracker', 'Drop Tracker', 'Bestiary Tra',
          'Bosstiary Tr', 'Boss Cooldowns', 'Imbuements', 'VIP', 'Unjustified', 'Spell List', 'Players', 'Monsters',
          'Weekly Tasks', 'Prey')
TABS = ('Local Chat', 'Server Log', 'Loot', 'World Chat', 'Advertising')
LONG = ('Battle List', 'Party List', 'Hunt Analyser', 'XP Analyser', 'Skills', 'Server Log', 'Local Chat', 'Input Analyser',
        'Party Hunt', 'Imbuements')


@dataclass(frozen=True)
class Anchor:
    text: str
    x: float            # pen start, video pixels
    y: float            # baseline (first row under the letters), video pixels
    score: float


def template(font: Font, text: str, scale: Scale) -> tuple[np.ndarray, float, float]:
    """Text template at video scale -> (image, x of the pen, y of the baseline inside the template)."""
    m = np.pad(font.mask(text).astype(np.float32), 1)
    ys, xs = np.nonzero(m)
    y0, y1, x0, x1 = max(0, ys.min() - 1), ys.max() + 2, max(0, xs.min() - 1), xs.max() + 2
    m = m[y0:y1, x0:x1]
    h, w = m.shape
    W, H = max(3, round(w * scale.x)), max(3, round(h * scale.y))
    t = cv2.resize(m, (W, H), interpolation=cv2.INTER_AREA if scale.mean < 1 else cv2.INTER_LINEAR)
    return t, (2 - x0) * W / w, (11 - y0) * H / h


def match(img: np.ndarray, t: np.ndarray) -> np.ndarray | None:
    if img.shape[0] < t.shape[0] or img.shape[1] < t.shape[1]:
        return None
    return cv2.matchTemplate(img, t, cv2.TM_CCOEFF_NORMED)


def regions(shape: tuple[int, int], game: tuple[int, int, int, int] | None) -> list[tuple[int, int, int, int]]:
    """Parts of the picture outside the game window: (x0, y0, x1, y1), exclusive ends."""
    H, W = shape
    if game is None:
        return [(0, 0, W, H)]
    gx0, gy0, gx1, gy1 = game
    r = [(0, 0, gx0, H), (gx1 + 1, 0, W, H), (gx0, gy1 + 1, gx1 + 1, H), (gx0, 0, gx1 + 1, gy0)]
    return [b for b in r if b[2] - b[0] >= 40 and b[3] - b[1] >= 12]


def _strength(parts, font, sc, texts) -> float:
    v = []
    for t in texts:
        im, _, _ = template(font, t, sc)
        b = 0.
        for p in parts:
            r = match(p, im)
            if r is not None:
                b = max(b, float(r.max()))
        v.append(b)
    return float(np.mean(sorted(v, reverse=True)[:3]))


def find_scale(still: np.ndarray, font: Font, ratio: float = 1.0, game=None, lo: float = .45, hi: float = 2.4
               ) -> tuple[Scale | None, float, dict]:
    """Interface scale from the still picture (temporal median). ``ratio`` = vertical / horizontal stretch of the video."""
    v = still.max(axis=2).astype(np.float32)
    parts = [v[b:d, a:c] for a, b, c, d in regions(v.shape, game)]
    note: dict[float, float] = {}

    def f(e):
        e = round(float(e), 4)
        if e not in note:
            note[e] = _strength(parts, font, Scale(e, e * ratio), LONG[:7])
        return note[e]
    if f(1.0) < .86:                                               # the usual case is an unscaled video
        for e in np.exp(np.arange(np.log(lo), np.log(hi), .024)):
            f(e)
    b = max(note, key=note.get)
    for st in (.01, .004):
        for k in (-2, -1, 1, 2):
            f(b + k * st)
        b = max(note, key=note.get)
    if abs(b - 1) < .006 and f(1.0) > note[b] - .02:
        b = 1.0
    others = [n for e, n in note.items() if abs(e / b - 1) > .06]
    ok = note[b] >= .62 and (not others or note[b] - max(others) > .05)
    return (Scale(b, b * ratio) if ok else None), note[b], note


def refine_scale(still: np.ndarray, font: Font, scale: Scale, found: list[Anchor]) -> tuple[Scale, float]:
    """Better scale from every title already found (small windows, so it is fast)."""
    v = still.max(axis=2).astype(np.float32)
    use = sorted(found, key=lambda o: -o.score * len(o.text) ** .5)[:14]

    def f(e):
        z = []
        for o in use:
            t, px, by = template(font, o.text, Scale(e, e * scale.y / scale.x))
            a, b = int(o.x - px) - 3, int(o.y - by) - 3
            r = match(v[max(0, b):b + t.shape[0] + 7, max(0, a):a + t.shape[1] + 7], t)
            z.append(0. if r is None else float(r.max()))
        return float(np.mean(z))
    es = np.unique(np.round(scale.x * (1 + np.arange(-.024, .0241, .002)), 4))
    n = np.array([f(e) for e in es])
    k = n >= n.max() - .006                                          # flat top: take its centre
    e = float(np.average(es[k], weights=n[k]))
    for nice in (1.0, .75, 2 / 3, .5, 1.5, 2.0):                      # usual ratios between monitor and stream
        if abs(e / nice - 1) < .006:
            e = nice
    return Scale(e, e * scale.y / scale.x), float(n.max())


def measure_blur(still: np.ndarray, font: Font, scale: Scale, found: list[Anchor]) -> float:
    """How soft the text is, in client pixels: compares the titles with the same text blurred more and more."""
    v = still.max(axis=2)
    out = []
    for o in sorted(found, key=lambda o: -o.score)[:12]:
        m = np.pad(font.mask(o.text), 1)
        h, w = m.shape
        a = native(v, scale, o.x - 5 * scale.x, o.y - 14 * scale.y, w + 6, h + 6).astype(np.float32)
        best = max((float(cv2.matchTemplate(a, cv2.GaussianBlur(m, (0, 0), s) if s > .15 else m, cv2.TM_CCOEFF_NORMED).max()), s)
                   for s in (.1, .25, .35, .45, .55, .65, .75, .85, .95, 1.1, 1.3))
        out.append(best[1])
    return float(np.median(out)) if out else 1.75 * max(0., 1 / scale.mean - 1)


def find_titles(still: np.ndarray, font: Font, scale: Scale, game=None, texts=TITLES + TABS, thr: float = .72) -> list[Anchor]:
    v = still.max(axis=2).astype(np.float32)
    out: list[Anchor] = []
    for t in texts:
        im, px, by = template(font, t, scale)
        need = thr if len(t) > 6 else thr + .08
        for a, b, c, d in regions(v.shape, game):
            r = match(v[b:d, a:c], im)
            if r is None:
                continue
            for _ in range(4):
                _, s, _, (x, y) = cv2.minMaxLoc(r)
                if s < need:
                    break
                out.append(Anchor(t, a + x + px, b + y + by, round(float(s), 3)))
                r[max(0, y - 5):y + 6, max(0, x - 8):x + 9] = -1
    out.sort(key=lambda o: -o.score)
    keep: list[Anchor] = []
    for o in out:                                                   # one text per place
        if not any(abs(o.y - k.y) < 6 * scale.y and -90 * scale.x < o.x - k.x < 110 * scale.x for k in keep):
            keep.append(o)
    ref = float(np.median([o.score for o in keep[:6]])) if keep else 1.
    keep = [o for o in keep if o.score >= .87 * ref]
    return sorted(keep, key=lambda o: (round(o.x / 20), o.y))
