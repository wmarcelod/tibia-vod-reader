"""Correct one part of a layout by hand: a person draws a box near the part, and the program finds the exact place there."""
from __future__ import annotations

import itertools

import cv2
import numpy as np

from . import boxes as bx
from . import vitals
from .font import default_font
from .gamerect import COLS, ROWS_T, Search
from .layout import PANEL_W, Layout, _cooldown_row, _part, _slot_bars, median, missing
from .lists import BAR_X
from .text import glyphs, native

PARTS = ('game_window', 'minimap', 'equipment', 'hp', 'action_bars', 'cooldowns', 'party_list', 'battle_list', 'chat')       # hp: with the mana
Box = tuple[float, float, float, float]


def correct(lay: Layout, quads: list[np.ndarray], part: str, box: Box | None, exact: bool = False) -> bool:
    """Change ``part`` of ``lay``.  ``box``: (x0, y0, x1, y1) in video pixels, None when the part is not on the screen.
    ``exact``: use the box as it is.  -> True when the border of the part was found near the box."""
    if part not in PARTS:
        raise ValueError(f'{part} cannot be corrected (use one of {", ".join(PARTS)})')
    P = lay.parts
    both = ('hp', 'mana') if part == 'hp' else (part,)
    if box is None:
        for k in both:
            P[k] = {**missing('marked by a person'), 'by_hand': True}
        if part == 'action_bars':
            P[part] |= {'bars': [], 'slot': [round(34 * lay.scale.x, 2), round(34 * lay.scale.y, 2)]}
        return True
    x0, x1 = sorted((float(box[0]), float(box[2])))
    y0, y1 = sorted((float(box[1]), float(box[3])))
    if x1 - x0 < 8 or y1 - y0 < 8:
        raise ValueError('the box is too small')
    if part == 'game_window':
        r, ok = _window((x0, y0, x1, y1), quads, lay.scale.y / lay.scale.x, exact)
        P[part] = _part(r, 1., tiles=[COLS, ROWS_T])
    else:
        new, ok = _Near(lay, quads, (x0, y0, x1, y1)).find(part, exact)
        P.update(new)
    for k in both:
        P[k]['by_hand'] = True
    return ok


def _window(box: Box, quads: list[np.ndarray], ratio: float, exact: bool) -> tuple[Box, bool]:
    """The 15 x 11 rectangle whose sides are near the sides of ``box``."""
    ratio = 1. if abs(ratio - 1) < .012 else ratio
    k = ROWS_T / COLS * ratio                                        # height = k * width
    x0, y0, x1, y1 = box
    if exact:
        return box, False
    if len(quads) > 3:
        S = Search(quads, list(range(len(quads))))
        H, W = S.A.shape
        reach = max(6, round(.02 * W))
        a, b, c, d = (int(round(v)) for v in (max(0, x0), max(0, y0), min(W, x1), min(H, y1)))

        def places(p: np.ndarray, at: int) -> list[tuple[int, float]]:
            """The strongest places of one side near ``at``, and ``at`` itself."""
            lo = max(0, at - reach)
            q = p[lo:at + reach + 1]
            return [(lo + int(i), float(q[i])) for i in np.argsort(-q)[:6] if q[i] > .1] + [(at, 0.)]
        sides = [places(S.L[b:d].mean(0), a), places(S.R[b:d].mean(0), c - 1), places(S.T[:, a:c].mean(1), b), places(S.B[:, a:c].mean(1), d - 1)]
        best = max((sum(v for _, v in s) / 4 - 4 * abs((s[3][0] - s[2][0] + 1) / (k * (s[1][0] - s[0][0] + 1)) - 1), [p for p, _ in s])
                   for s in itertools.product(*sides) if s[1][0] > s[0][0] and s[3][0] > s[2][0])
        if best[0] > .3:
            p = best[1]
            return S.refine((p[0], p[2], p[1], p[3]), ratio), True
    w = (x1 - x0 + (y1 - y0) / k) / 2                                # no clear border: only give the box the right shape
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return (cx - w / 2, cy - w * k / 2, cx + w / 2, cy + w * k / 2), False


class _Near:
    """Search for a part inside or beside a box.  Everything here is in client pixels."""

    def __init__(self, lay: Layout, quads: list[np.ndarray], box: Box):
        self.lay, self.sc = lay, lay.scale
        self.W, self.H = int(lay.width / self.sc.x), int(lay.height / self.sc.y)
        self.box = tuple(int(round(v / s)) for v, s in zip(box, (self.sc.x, self.sc.y) * 2))
        cut = lambda q: native(q, self.sc, 0, 0, self.W, self.H)
        self.N = [cut(q) for q in quads[:12]]
        self.gray = cut(median(quads[:12])).max(axis=2)

    def video(self, x0, y0, x1, y1) -> Box:
        return x0 * self.sc.x, y0 * self.sc.y, x1 * self.sc.x, y1 * self.sc.y

    def pad(self, n: int) -> tuple[int, int, int, int]:
        x0, y0, x1, y1 = self.box
        return max(0, x0 - n), max(0, y0 - n), min(self.W, x1 + n), min(self.H, y1 + n)

    def outside(self, n: int) -> list[tuple[int, int, int, int]]:
        x0, y0, x1, y1 = self.pad(n)
        return [(0, 0, self.W, y0), (0, y1, self.W, self.H), (0, 0, x0, self.H), (x1, 0, self.W, self.H)]

    def corner(self, w: int, h: int, exact: bool) -> tuple[int, int]:
        """Corner of a part with a fixed size: in the middle of the box, because a box by hand is a little too large or too small."""
        x0, y0, x1, y1 = self.box
        return (x0, y0) if exact else (round((x0 + x1 - w) / 2), round((y0 + y1 - h) / 2))

    def find(self, part: str, exact: bool) -> tuple[dict, bool]:
        return {'party_list': self.panel, 'battle_list': self.panel}.get(part, getattr(self, part, None))(part, exact)

    def minimap(self, part: str, exact: bool) -> tuple[dict, bool]:
        x, y = self.corner(106, 109, exact)
        ok = False
        if not exact:
            a, b, c, d = self.pad(60)
            if d - b > 120 and c - a > 150:
                m = bx.find_minimap(self.gray[b:d, a:c], [q[b:d, a:c] for q in self.N], thr=.3, sure=.4)
                if m and abs(m[0] + a - x) < 30 and abs(m[1] + b - y) < 30:
                    x, y, ok = m[0] + a, m[1] + b, True
            if not ok:
                p = bx.map_border(self.gray, x, y, 10)
                ok, (x, y) = p != (x, y), p
            if self.sc.blur > .3:
                x, y = bx.soft_corner(np.median(self.N, axis=0).max(2), x, y, self.sc.blur)
        return {part: _part(self.video(x, y, x + 106, y + 109), 1.)}, ok

    def equipment(self, part: str, exact: bool) -> tuple[dict, bool]:
        x, y = self.corner(108, 142, exact)
        ok = False
        if not exact:
            a, b, c, d = self.pad(30)
            E = [e for e in bx.find_group(self.gray[b:d, a:c], bx.EQUIPMENT, .25, 3) if abs(e[0] + a - x) < 30 and abs(e[1] + b - y) < 30]
            if E:
                x, y, ok = E[0][0] + a, E[0][1] + b, True
        return {part: _part(self.video(x, y, x + 108, y + 142), 1.)}, ok

    def hp(self, part: str, exact: bool) -> tuple[dict, bool]:
        v = vitals.choose(self.N, vitals.find(self.N, self.outside(3)), glyphs(self.sc, default_font().path))
        if not v:
            raise ValueError('nothing was found in this box: draw it around the health bar and the mana bar together')
        same = {k: v[k] for k in ('style', 'mirror', 'numbers')}
        return {k: _part(self.video(x, y, x + w, y + h), v['conf'], base=v.get(k + '_base'), **same) for k in ('hp', 'mana') for x, y, w, h in [v[k]]}, True

    def action_bars(self, part: str, exact: bool) -> tuple[dict, bool]:
        """New bars inside the box replace the ones that were there; the other bars stay."""
        E = bx.lines(self.gray, 12)
        for a, b, c, d in self.outside(3):
            E[b:d, a:c] = 0
        a, b, c, d = self.box
        inside = lambda S: np.mean([a - 5 <= x and x + 25 <= c and b - 5 <= y and y + 25 <= d for x, y in S]) >= .5
        new = [o for o in _slot_bars(E, None, [], .3) if inside(o['slots'])]
        if not new:
            raise ValueError('nothing was found in this box: draw it around one or more whole action bars')
        old = self.lay.parts.get(part, {}).get('bars', [])
        keep = [o for o in old if not inside([(x / self.sc.x, y / self.sc.y) for x, y in o['slots']])]
        keep += [{'horizontal': o['horizontal'], 'confidence': round(min(1., o['score'] / .6), 3),
                  'slots': [[round(x * self.sc.x, 1), round(y * self.sc.y, 1)] for x, y in o['slots']]} for o in new]
        return {part: {'found': True, 'slot': [round(34 * self.sc.x, 2), round(34 * self.sc.y, 2)], 'bars': keep}}, True

    def cooldowns(self, part: str, exact: bool) -> tuple[dict, bool]:
        x, y, _, _ = self.box
        c = None if exact else _cooldown_row(bx.lines(self.gray, 12), self.gray, self.outside(4), [], [x - 5])
        o = c or {'x': x, 'y': y, 'h': 24, 'dynamic_x': x + 255}
        return {part: _part(self.video(o['x'], o['y'], o['x'] + 247, o['y'] + o['h']), 1., pitch=round(25 * self.sc.x, 3), groups=10,
                            dynamic_x=round(o['dynamic_x'] * self.sc.x, 1))}, bool(c)

    def panel(self, part: str, exact: bool) -> tuple[dict, bool]:
        """A list: the health bars start at a known column of the panel."""
        x0, y0, _, y1 = self.box
        ok = False
        if not exact:
            a, b, c, d = self.pad(20)
            M = np.mean([vitals.masks(q[b:d, a:c])[0] for q in self.N], axis=0)
            if M.shape[1] > 24:
                run = cv2.blur(M, (12, 1), anchor=(0, 0), borderType=cv2.BORDER_CONSTANT)        # mean of x .. x + 11
                at = (run[:, 1:] > .5) & (M[:, 1:] > .5) & (M[:, :-1] < .25)
                n = at.sum(0)
                if n.max(initial=0) >= 2:
                    x0, ok = a + 1 + int(n.argmax()) - BAR_X, True
                    rows = [int(y) + b for y in np.nonzero(at[:, n.argmax()])[0] if y + b >= y0]
                    rows = [y for y in rows if any(12 < v - y < 36 for v in rows)] or rows      # the lines of a list follow each other
                    y0 = max(0, min([y0] + [y - 28 for y in rows[:1]]))      # room for the title and the first name, when the box starts lower
        return {part: _part(self.video(max(0, x0), y0, min(self.W, max(0, x0) + PANEL_W), y1), 1.)}, ok

    def chat(self, part: str, exact: bool) -> tuple[dict, bool]:
        return {part: _part(self.video(*self.box), 1.)}, False
