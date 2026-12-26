"""What pictures say without reading anything in them: own steps, a frozen picture, and the places where spell words could be read.

Everything here works on small pictures (a tile of the game window is 16 x 16 pixels), so it costs some milliseconds for each picture."""
from __future__ import annotations

from typing import NamedTuple

import cv2
import numpy as np

COLS, ROWS, TILE = 15, 11, 16
GAME = COLS * TILE, ROWS * TILE                                      # width, height
WHOLE = 240, 135
CELL = 8                                                             # half a tile
HALF, LINE, UNDER = 65., 13., 3.                                     # spell text in client pixels: half of its width, one line, below the last baseline


class Small(NamedTuple):
    whole: np.ndarray                                                # the video picture
    game: np.ndarray | None                                          # the game window


class Pair(NamedTuple):
    """Two pictures, one after the other."""
    same: bool                                                       # nothing changed at all: the video is frozen
    inside: float                                                    # part of the game window that changed
    outside: float                                                   # part of the rest that changed
    dx: float | None = None                                          # own way in tiles, from the movement of the floor
    dy: float | None = None
    conf: float = 0.


def shrink(q: np.ndarray, rect: tuple[float, float, float, float] | None) -> Small:
    """``rect``: game window in video pixels."""
    G = None
    if rect:
        x0, y0, x1, y1 = (max(0, round(v)) for v in rect)
        G = q[y0:y1, x0:x1]
    return Small(cv2.resize(q, WHOLE, interpolation=cv2.INTER_AREA), cv2.resize(G, GAME, interpolation=cv2.INTER_AREA) if G is not None and G.size else None)


# -- movement ---------------------------------------------------------------------------------------------------------------

def _weight() -> np.ndarray:
    """Soft borders, and little of the middle: the own character and his bar never move."""
    y, x = np.mgrid[:GAME[1], :GAME[0]] / TILE
    return (cv2.createHanningWindow(GAME, cv2.CV_32F) * (1 - np.exp(-((x - 7.4) ** 2 + (y - 5.1) ** 2) / 1.44))).astype(np.float32)


def _pattern(g: np.ndarray) -> np.ndarray:
    """The pattern of the floor without light, shadow and strong contrasts."""
    a = cv2.cvtColor(g, cv2.COLOR_BGR2GRAY).astype(np.float32)
    a -= cv2.GaussianBlur(a, (0, 0), 6)
    return a / (np.sqrt(cv2.GaussianBlur(a * a, (0, 0), 8)) + 4) * _weight()


def movement(a: np.ndarray, b: np.ndarray) -> tuple[float, float, float]:
    """Own way in tiles from picture ``a`` to picture ``b`` of the game window -> (dx, dy, conf), with a phase correlation.  What the client or the
    streamer draws at a fixed place says "no movement", so that answer needs more evidence than another one."""
    W, H = GAME
    c = np.fft.rfft2(_pattern(a)) * np.conj(np.fft.rfft2(_pattern(b)))
    m = np.abs(c)
    if m.max() < 1e-6:                                               # an empty picture
        return 0., 0., 0.
    c = np.fft.fftshift(cv2.GaussianBlur(np.fft.irfft2(c / (m + 1e-3 * m.mean() + 1e-9), s=(H, W)).astype(np.float32), (0, 0), 1.))
    y, x = np.unravel_index(int(c.argmax()), c.shape)
    best = float(c[y, x])
    c[max(0, y - 6):y + 7, max(0, x - 6):x + 7] = 0
    sharp = best / max(float(c.max()), 1e-9)                         # 1: another way fits as well
    dx, dy = (x - W // 2) / TILE, (y - H // 2) / TILE
    return dx, dy, float(1 - np.exp(-(sharp - 1) / (1.2 if max(abs(dx), abs(dy)) > .4 else 2.5)))


# -- pairs of pictures ------------------------------------------------------------------------------------------------------

def window(width: int, height: int, *boxes) -> np.ndarray:
    """Which pixels of the small whole picture belong to these boxes (game window and minimap: a teleport changes only them)."""
    m = np.zeros(WHOLE[::-1], bool)
    for x0, y0, x1, y1 in filter(None, boxes):
        sx, sy = WHOLE[0] / width, WHOLE[1] / height
        m[int(y0 * sy):int(np.ceil(y1 * sy)), int(x0 * sx):int(np.ceil(x1 * sx))] = True
    return m


def compare(a: Small, b: Small, inner: np.ndarray) -> Pair:
    d = np.abs(a.whole.astype(np.int16) - b.whole).max(axis=2)
    same = bool(d.max() < 40 and (d > 12).mean() < 5e-4)
    share = lambda m: round(float((d[m] > 25).mean()), 4) if m.any() else 0.
    way = movement(a.game, b.game) if not same and a.game is not None and b.game is not None else (None, None, 0.)
    return Pair(same, share(inner), share(~inner), *way)


# -- covered places ---------------------------------------------------------------------------------------------------------

class Cover:
    """Where the streamer put something on the game window (webcam, logo): these places stay when the floor moves.

    For two pictures with a clear own step every cell of half a tile is compared with the same place before, and with the place from which
    the floor came.  It needs own steps, and it takes the middle of the window as free: there stand the own character and the client's own bars."""

    def __init__(self):
        self.still = np.zeros((GAME[1] // CELL, GAME[0] // CELL))
        self.moved, self.pairs = self.still.copy(), self.still.copy()

    def add(self, a: np.ndarray, b: np.ndarray, p: Pair) -> None:
        if p.dx is None or p.conf < .8 or max(abs(p.dx), abs(p.dy)) < .9:
            return
        M = np.float32([[1, 0, -p.dx * TILE], [0, 1, -p.dy * TILE]])
        c = cv2.warpAffine(a, M, GAME)
        there = cv2.warpAffine(np.ones(GAME[::-1], np.uint8), M, GAME, flags=cv2.INTER_NEAREST)
        mean = lambda q: cv2.resize(np.abs(b.astype(np.float32) - q).max(axis=2), self.still.shape[::-1], interpolation=cv2.INTER_AREA)
        ok = cv2.resize(there.astype(np.float32), self.still.shape[::-1], interpolation=cv2.INTER_AREA) > .99
        self.still += mean(a) * ok
        self.moved += mean(c) * ok
        self.pairs += ok

    def merge(self, k: 'Cover') -> 'Cover':
        self.still, self.moved, self.pairs = self.still + k.still, self.moved + k.moved, self.pairs + k.pairs
        return self

    def mask(self, least: int = 12) -> np.ndarray:
        """Covered cells, True or False."""
        m = (self.pairs >= least) & (self.moved > 8 * self.pairs) & (self.still < .5 * self.moved)
        m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)) > 0                     # single cells are chance
        m[7:15, 10:20] = False
        return m


def follows(before: list[Small], k: Small, inner: np.ndarray, cover: Cover | None = None, unclear: bool = True) -> dict:
    """What a raw frame gets from the comparison with the two pictures before it: ``pair``, and when the step between those two was ``unclear``
    also ``skip``: how sure the step from the first of them is (a big spell hides the floor in one picture only)."""
    if not before:
        return {}
    r = {'pair': compare(before[-1], k, inner)}
    p = r['pair']
    if p.dx is not None and cover is not None:
        cover.add(before[-1].game, k.game, p)
    old = before[-2] if len(before) > 1 else None
    if unclear and p.dx is not None and old is not None and old.game is not None:
        r['skip'] = movement(old.game, k.game)[2]
    return r


def _box(x: float, y: float, rows: int, tile: tuple[float, float]) -> tuple[float, float, float, float]:
    """Place of a spell text with ``rows`` lines in tiles from the corner of the window.  The client pushes it into the window."""
    w, up, down = HALF / tile[0], LINE * rows / tile[1], UNDER / tile[1]
    cx, base = min(max(x + COLS / 2, w), COLS - w), min(max(y + 5, up), ROWS - down)
    return cx - w, base - up, cx + w, base + down


def clear(players: dict[str, tuple[float, float]], talk: list[tuple], me: str | None, covered: np.ndarray | None, tile: tuple[float, float]) -> dict[str, bool]:
    """Player whose label was read in this picture -> spell words over him could be read here.  The own character stands under ``me`` or ''.

    Not when a part of their place is covered, or when words of another one stand there.  Labels of creatures do not count: they hide
    nearly nothing (docs/FORMAT.md has the measurement)."""
    out = {}
    others = [(w, _box(x, y, len(L) + 1, tile)) for w, x, y, L in talk if L]
    for n, (x, y) in {**players, me or '': (0., 0.)}.items():
        x0, y0, x1, y1 = _box(x, y, 2, tile)
        c = covered[int(y0 * TILE / CELL):int(np.ceil(y1 * TILE / CELL)), int(x0 * TILE / CELL):int(np.ceil(x1 * TILE / CELL))] if covered is not None else None
        over = max((max(0., min(x1, d[2]) - max(x0, d[0])) * max(0., min(y1, d[3]) - max(y0, d[1])) for w, d in others if w not in (n, '?')), default=0.)
        out[n] = not (c is not None and c.size and c.mean() > .25) and over < .3 * (x1 - x0) * (y1 - y0)
    return out
