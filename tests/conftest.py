"""Small synthetic pictures that look like the interface: no picture of the game is in this repository."""
import cv2
import numpy as np
import pytest

from tibia_vod_reader.font import ASCENT, default_font
from tibia_vod_reader.text import Scale, glyphs

LABEL = (0, 190, 0)               # BGR


@pytest.fixture(scope='session')
def font():
    try:
        return default_font()
    except (OSError, FileNotFoundError) as e:
        pytest.skip(f'the client font (Verdana Bold) is not on this computer: {e}')


@pytest.fixture(scope='session')
def verdana(font):
    if 'verdana' not in font.path.lower():
        pytest.skip('needs Verdana Bold, the font of the client: another font gives lower accuracy')


@pytest.fixture(scope='session')
def gl(font):
    return glyphs(Scale(1., 1., .1), font.path)


def noise(h, w, seed=1, lo=30, hi=80):
    r = np.random.default_rng(seed)
    a = r.integers(lo, hi, (h // 8 + 1, w // 8 + 1, 3), np.uint8)
    return cv2.resize(a, (w, h), interpolation=cv2.INTER_NEAREST)


def outlined(img, font, text, cx, base, colour):
    """Text with a black contour, centred at ``cx``, like the names and spells of the client."""
    m, d = font.outlined(text)
    x, y = int(cx) - (2 + int(np.ceil(font.width(text) / 2))), int(base) - 1 - ASCENT
    ink, dark = m > .5, d > .5
    for ty, tx in np.argwhere(ink | dark):
        yy, xx = y + ty, x + tx
        if 0 <= yy < img.shape[0] and 0 <= xx < img.shape[1]:
            img[yy, xx] = colour if ink[ty, tx] else (0, 0, 0)


def label(img, font, name, cx, y, hp, colour=LABEL):
    """Name and health bar; ``(cx, y)``: centre and first row of the bar."""
    x = int(cx) - 15
    img[y:y + 4, x:x + 31] = 0
    img[y + 1:y + 3, x + 1:x + 1 + round(29 * hp / 100)] = colour
    outlined(img, font, name, cx + font.width(name) % 2, y - 3, colour)      # exactly where the client draws it


def plain(img, font, text, x, base, colour=(200, 200, 200)):
    """Panel text without contour; ``x``: pen start."""
    m = font.mask(text) > .5
    y = base - ASCENT
    img[y:y + m.shape[0], x - 1:x - 1 + m.shape[1]][m] = colour
