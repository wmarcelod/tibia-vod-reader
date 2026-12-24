"""The bitmap font of the game client, rendered at run time.

The client draws names, panel titles and most numbers with Verdana Bold, 11 px, without antialiasing.  The font file is
not part of this project: it is loaded from the computer (Windows and macOS ship it; on Linux the package
``ttf-mscorefonts-installer`` or ``--font`` gives it).  FreeType with full hinting in 1-bit mode draws the same pixels as
the client for nearly every letter.
"""
from __future__ import annotations

import os
import sys
from functools import lru_cache

import cv2
import numpy as np

SIZE = 11                 # px, at client scale 1
ASCENT, DESCENT = 10, 3   # rows kept above and below the baseline (row 0 of a glyph is ASCENT rows above it)
ROWS = ASCENT + DESCENT
PAD = 1                   # columns kept on the left of the pen for small overhangs
CHARS = ''.join(chr(c) for c in range(32, 127))
_K3 = np.ones((3, 3), np.uint8)

_CANDIDATES = (
    r'C:\Windows\Fonts\verdanab.ttf',
    '/System/Library/Fonts/Supplemental/Verdana Bold.ttf',
    '/Library/Fonts/Verdana Bold.ttf',
    '/usr/share/fonts/truetype/msttcorefonts/Verdana_Bold.ttf',
    '/usr/share/fonts/truetype/msttcorefonts/verdanab.ttf',
    '/usr/share/fonts/TTF/verdanab.ttf',
    '/usr/share/fonts/TTF/Verdana-Bold.ttf',
    '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',      # same family of shapes, lower accuracy
    '/usr/share/fonts/TTF/DejaVuSans-Bold.ttf',
)


def find_font(path: str | None = None) -> str:
    """Path of the font file: argument, then the environment variable TIBIA_VOD_FONT, then the usual places."""
    for p in (path, os.environ.get('TIBIA_VOD_FONT')):
        if p:
            if not os.path.exists(p):
                raise FileNotFoundError(f'font not found: {p}')
            return p
    win = os.environ.get('WINDIR')
    extra = (os.path.join(win, 'Fonts', 'verdanab.ttf'),) if win else ()
    for p in extra + _CANDIDATES:
        if os.path.exists(p):
            return p
    raise FileNotFoundError(
        'Verdana Bold was not found. Install it (Linux: ttf-mscorefonts-installer) or set TIBIA_VOD_FONT to the file. '
        f'Platform: {sys.platform}')


class Font:
    """Glyph masks and advances. ``glyph(c)`` -> 0..1 array (ROWS, PAD + advance + PAD).

    The client uses 11 px without smoothing nearly everywhere, and 8 px with smoothing for the small numbers of the slots."""

    def __init__(self, path: str | None = None, size: int = SIZE, chars: str = CHARS, smooth: bool = False):
        from PIL import Image, ImageDraw, ImageFont
        self.path = find_font(path)
        self.size = size
        f = ImageFont.truetype(self.path, size)
        self.adv: dict[str, int] = {}
        self._g: dict[str, np.ndarray] = {}
        for c in chars:
            a = int(round(f.getlength(c, mode='1')))
            im = Image.new('L' if smooth else '1', (a + 2 * PAD, ROWS))
            d = ImageDraw.Draw(im)
            d.fontmode = 'L' if smooth else '1'
            d.text((PAD, ASCENT), c, fill=255 if smooth else 1, font=f, anchor='ls')
            self.adv[c] = a
            self._g[c] = np.array(im, np.float32) / 255 if smooth else np.array(im, np.float32)
        self.chars = chars
        if not smooth:
            self._round_letters()

    def _round_letters(self) -> None:
        """FreeType draws O and Q one row higher than Windows does at this size: move them to the baseline."""
        base = lambda c: int(np.nonzero(self._g[c].any(1))[0].max()) if c in self._g and self._g[c].any() else -1
        if not 0 <= base('O') == base('D') - 1:
            return
        self._g['O'] = np.roll(self._g['O'], 1, axis=0)
        if 'Q' in self._g:
            q = self._g['Q']
            self._g['Q'] = np.concatenate([q[-1:], q[:5], q[4:-2]])            # its body is also one row longer

    def glyph(self, c: str) -> np.ndarray:
        return self._g.get(c, self._g['?'])

    def width(self, text: str) -> int:
        return sum(self.adv.get(c, self.adv['?']) for c in text)

    def mask(self, text: str) -> np.ndarray:
        """0..1 mask (ROWS, PAD + width + PAD); the pen starts at column PAD, the baseline is below row ASCENT - 1."""
        w = self.width(text)
        out = np.zeros((ROWS, w + 2 * PAD), np.float32)
        x = 0
        for c in text:
            g = self.glyph(c)
            out[:, x:x + g.shape[1]] = np.maximum(out[:, x:x + g.shape[1]], g)
            x += self.adv.get(c, self.adv['?'])
        return out

    def outlined(self, text: str) -> tuple[np.ndarray, np.ndarray]:
        """(letter mask, black outline mask), bool, both padded by one pixel on every side."""
        m = np.pad(self.mask(text) > .4, 1)
        return m, (cv2.dilate(m.astype(np.uint8), _K3) > 0) & ~m


@lru_cache(maxsize=8)
def default_font(path: str | None = None, size: int = SIZE) -> Font:
    return Font(path, size, smooth=size < SIZE)
