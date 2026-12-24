"""Own position: the minimap of the video is compared with the explored minimap of the person's own client."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .gamedata import map_files

W, H = 106, 109                    # size of the map picture in client pixels
CROSS = (53.0, 54.5)               # the player in the picture
ZOOMS = (1, .5, 2, 4, .25)         # client pixels per tile
WIDE = 166                         # map, compass, buttons and the floor slider
SURE = {.25: .85, .5: .80, 1: .75, 2: .84, 4: .93}      # a picture with few tiles needs a better match


FLOOR0 = 44.3                      # row of the handle on floor 0; one floor is 4 rows


def floor_of(pic: np.ndarray) -> tuple[int, float, float] | None:
    """Floor from the slider on the right of the map: (floor, confidence, row of the handle).  ``pic``: WIDE x H client pixels."""
    a = pic[42:112, 155:163].max(axis=2).astype(np.float32)
    if a.shape[1] < 8 or a.shape[0] < 66:
        return None
    r = np.convolve(a[:, 1:6].mean(1), np.ones(7) / 7, 'valid')     # the handle is 7 rows high and lighter than the panel
    i = int(np.argmax(r))
    rest = np.delete(r, range(max(0, i - 8), min(len(r), i + 9)))
    d = float(r[i] - rest.max()) if len(rest) else 0.
    if d <= 4:
        return None
    k = np.maximum(r[max(0, i - 3):i + 4] - r[i] + .5 * d, 0)
    y = 45 + max(0, i - 3) + float((k * np.arange(len(k))).sum() / k.sum())
    z = (y - FLOOR0) / 4
    return min(15, max(0, round(z))), round(min(1., d / 14) * (1 - abs(z - round(z))), 2), round(y, 1)


@dataclass
class Place:
    x: int
    y: int
    z: int
    conf: float
    zoom: float


class WorldMap:
    def __init__(self, folder: Path | None):
        self.files = map_files(folder)
        self.floors = sorted({k[2] for k in self.files})
        self.img: dict[int, tuple[int, int, np.ndarray]] = {}
        self.last: Place | None = None
        self.wait: Place | None = None
        self.small: dict[tuple[int, float], tuple[int, int, np.ndarray]] = {}
        self.misses = 0
        self.next_try = -1e9

    def __bool__(self):
        return bool(self.files)

    def floor(self, z: int) -> tuple[int, int, np.ndarray] | None:
        if z not in self.img:
            F = {k: f for k, f in self.files.items() if k[2] == z}
            if not F:
                return None
            x0, y0 = min(k[0] for k in F), min(k[1] for k in F)
            x1, y1 = max(k[0] for k in F) + 256, max(k[1] for k in F) + 256
            a = np.zeros((y1 - y0, x1 - x0, 3), np.uint8)
            for (x, y, _), f in F.items():
                p = cv2.imdecode(np.fromfile(f, np.uint8), cv2.IMREAD_COLOR)
                if p is not None and p.shape[:2] == (256, 256):
                    a[y - y0:y - y0 + 256, x - x0:x - x0 + 256] = p
            if len(self.img) > 3:
                self.img.pop(next(iter(self.img)))
            self.img[z] = (x0, y0, a)
        return self.img[z]

    @staticmethod
    def _shrink(pic: np.ndarray, zoom: float) -> tuple[np.ndarray, float, float]:
        """One pixel per tile (or the picture itself when a pixel is more than one tile), and the place of the player."""
        if zoom <= 1:
            return pic, CROSS[0], CROSS[1]
        n = int(zoom)
        ox, oy = int(CROSS[0]) % n, int(CROSS[1]) % n                # a tile starts at the middle of the picture
        w, h = (pic.shape[1] - ox) // n, (pic.shape[0] - oy) // n
        s = cv2.resize(pic[oy:oy + h * n, ox:ox + w * n], (w, h), interpolation=cv2.INTER_AREA)
        return s, (CROSS[0] - ox) / n, (CROSS[1] - oy) / n

    def _level(self, z: int, zoom: float):
        if zoom >= 1:
            return self.floor(z)
        if (z, zoom) not in self.small:
            f = self.floor(z)
            if f is None:
                return None
            if len(self.small) > 6:
                self.small.pop(next(iter(self.small)))
            self.small[z, zoom] = f[0], f[1], cv2.resize(f[2], None, fx=zoom, fy=zoom, interpolation=cv2.INTER_AREA)
        return self.small[z, zoom]

    def _match(self, pic: np.ndarray, z: int, zoom: float, near: tuple[int, int] | None = None, reach: int = 14) -> Place | None:
        f = self._level(z, zoom)
        if f is None:
            return None
        x0, y0, a = f
        k = min(1., zoom)
        t, cx, cy = self._shrink(pic, zoom)
        if t.std() < 6:
            return None
        ox = oy = 0
        if near:
            r = int(reach * k) + 2
            ox, oy = max(0, int((near[0] - x0) * k - cx - r)), max(0, int((near[1] - y0) * k - cy - r))
            a = a[oy:oy + t.shape[0] + 2 * r + 1, ox:ox + t.shape[1] + 2 * r + 1]
        if a.shape[0] < t.shape[0] or a.shape[1] < t.shape[1]:
            return None
        r = cv2.matchTemplate(a, t, cv2.TM_CCOEFF_NORMED)
        _, s, _, (x, y) = cv2.minMaxLoc(r)
        return Place(int((x + ox + cx) / k + x0), int((y + oy + cy) / k + y0), z, round(float(s), 3), zoom)

    def locate(self, t: float, pic: np.ndarray, floor: int | None = None, thr: float = .5) -> Place | None:
        """``pic``: W x H picture of the map.  Follows the last place; searches the whole map when it is lost.  A place that
        comes from a search is given only after a second picture confirms it."""
        if not self.files:
            return None
        p = self.last
        if p:
            q = self._match(pic, p.z if floor is None else floor, p.zoom, (p.x, p.y))
            if floor is None and (q is None or q.conf < thr):
                q = max((o for o in (self._match(pic, z, p.zoom, (p.x, p.y)) for z in (p.z - 1, p.z + 1)) if o),
                        key=lambda o: o.conf, default=q)
            if q and q.conf >= max(thr, SURE[q.zoom] - .22):
                self.last, self.misses = q, 0
                return q
            self.misses += 1
        w = self.wait
        if w:
            q = self._match(pic, w.z if floor is None else floor, w.zoom, (w.x, w.y), 20)
            self.wait = None
            if q and q.conf >= SURE[q.zoom] - .08:
                self.last, self.misses = q, 0
                return q
        if t < self.next_try:
            return None
        zs = [floor] if floor in self.floors else self.floors
        self.next_try = t + (4 if len(zs) == 1 else 20)
        C = [q for z in zs for m in ZOOMS if (q := self._match(pic, z, m))]
        C.sort(key=lambda q: q.conf - SURE[q.zoom], reverse=True)
        if C and C[0].conf >= SURE[C[0].zoom] - .05:
            self.wait = C[0]
        elif self.misses > 5:
            self.last = None
        return None
