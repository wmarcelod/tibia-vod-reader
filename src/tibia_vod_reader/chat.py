"""Lines of the chat window: time, speaker, level, text.  The chat uses the same font as the panels.

Two chat windows can stand side by side (often the Server Log on the right): :func:`split` finds the border.  What a line of the Server Log means
is in :mod:`serverlog`."""
from __future__ import annotations

import re
from difflib import SequenceMatcher, get_close_matches

import numpy as np

from .font import ASCENT, CHARS, DESCENT, ROWS
from .lists import segments
from .text import Glyphs, find_lines, read_plain

TIME = re.compile(r'^(\d\d:\d\d(?::\d\d)?) ?(.*)$')
SPEAKER = re.compile(r"^([A-Z][A-Za-z' .-]{1,28}?) ?\[(\S{1,4})\]: ?(.*)$")
CHARSET = CHARS.replace('|', '').replace('`', '').replace('~', '').replace('^', '')


CLOCK = re.compile(r'\d\d:\d\d(:\d\d)?')
LOOKALIKE = str.maketrans('ZzOoIl!|iSsB', '220011111558')
ROUND = str.maketrans('oe1l!|', 'aaiiii')          # letters that look the same in a soft video
PITCH = (12, 15)                    # rows between two lines
LONG = 300                          # bright pixels of one row of a long line
HEAD = 120                          # columns of the clock and the first word
UNITS = 'hitpoint', 'hitpoints', 'mana', 'experience'


def split(area: np.ndarray) -> int | None:
    """First column of the second chat window: right of a light line from top to bottom that has a dark line at its right side."""
    if area.shape[1] < 400 or area.shape[0] < 40:
        return None
    g = area[4:44].max(axis=2).astype(np.int16)                      # the box of the chat can reach below the chat, so only its first rows count
    a = g[:, 150:-150]
    line = (a > 85) & (a - np.minimum(g[:, 151:-149], g[:, 152:-148]) > 35)
    k = np.nonzero(line.mean(0) > .9)[0]                             # letters are never this high
    return 152 + int(k[k <= k[0] + 40][-1]) if len(k) else None      # the scroll bar of the first window has light lines too


def _time(t: str) -> str:
    """Repair the clock of a line from a soft video: "1Z:0Z" is "12:02"."""
    for n in (8, 5):
        k = t[:n].translate(LOOKALIKE)
        if CLOCK.fullmatch(k) and (len(t) == n or t[n] == ' '):
            return k + t[n:]
    return t


class Chat:
    def __init__(self, gl: Glyphs):
        self.gl = gl
        self.known: list[tuple[np.ndarray, tuple[str, float]]] = []

    def _remember(self, p: np.ndarray, read) -> tuple[str, float]:
        """Lines that did not change are not read again.  One other digit is another line: compare small blocks."""
        k = np.nonzero((p.astype(np.int16) - int(np.median(p))).max(0) > 40)[0]
        k = k[:next((i + 1 for i, d in enumerate(np.diff(k)) if d > 50), len(k))]
        p = p[:, :int(k[-1]) + 4 if len(k) else 8].astype(np.int16)
        for i, (q, r) in enumerate(self.known):
            if abs(q.shape[1] - p.shape[1]) < 3:
                w = min(q.shape[1], p.shape[1]) // 6 * 6
                if (np.abs(q[:, :w] - p[:, :w]) > 45).reshape(ROWS, -1, 6).sum((0, 2)).max(initial=0) < 2:
                    self.known.insert(0, self.known.pop(i))
                    return r
        r = read()
        self.known.insert(0, (p, r))
        del self.known[40:]
        return r

    def _line(self, g: np.ndarray, base: int) -> tuple[str, float]:
        z = segments(g, base, 14)
        if not z or z[0][0] > 40:
            return '', 0.
        n = next((i for i in range(1, len(z)) if z[i][0] - z[i - 1][1] > 50), len(z))      # the scroll bar is not text
        x1 = min(g.shape[1], z[n - 1][1] + 5)
        x0 = max(0, z[0][0] - 4)
        rows = [b for b in (base, base - 1, base + 1) if b - ASCENT >= 0 and b + DESCENT <= g.shape[0]]
        ways = []
        for b in rows:                                               # the first letters show the exact row and column
            r = read_plain(g[b - ASCENT:b + DESCENT, x0:min(x1, x0 + HEAD)], self.gl, CHARSET)
            if r and r.text:
                ways.append((r.conf, b, r.x0))
            if r and r.conf > .97:
                break
        if not ways:
            return '', 0.
        _, b, at = max(ways, key=lambda w: w[0])
        r = read_plain(g[b - ASCENT:b + DESCENT, x0:x1], self.gl, CHARSET, at)
        if not r or not r.text:
            return '', 0.
        text = r.text if r.conf > .97 or SPEAKER.match(_time(r.text.strip())[9:]) else self._amounts(g, b, x0 + r.x0, r.text)
        return _time(text.strip()), min(1., r.conf)

    def _amounts(self, g: np.ndarray, base: int, x: int, text: str) -> str:
        """Read the number before "hitpoints", "mana" and "experience" again with digits only: in a soft video "2T3" is 213."""
        W = list(re.finditer(r'-[LJl]\S*|\S+?(?=-[LJl]|\s|$)', text))                      # "loses-L611" is "loses 1611"
        for w, unit in reversed(list(zip(W, W[1:]))):
            if len(w[0]) > 9 or w[0].lower() in ('your', 'more', 'of', 'the') or not get_close_matches(unit[0].lower().strip('.,'), UNITS, 1, .7):
                continue
            a, b = (x + self.gl.font.width(text[:i]) for i in (w.start(), w.end()))
            r = read_plain(g[base - ASCENT:base + DESCENT, max(0, a + 2 if w[0][0] == '-' else a - 3):b + 3], self.gl, '0123456789,')
            if r and r.conf > .6 and re.fullmatch(r'\d{1,3}(,?\d{3})*|\d+', r.text.strip()):
                text = f'{text[:w.start()].rstrip()} {r.text.strip()}{text[w.end():]}'
        return text

    def read(self, area: np.ndarray) -> list[tuple[str, float]]:
        """Whole lines that are visible now, from top to bottom.  ``area``: the chat at client scale."""
        g = area.max(axis=2)
        out: list[tuple[str, float]] = []
        last = -99
        for b in find_lines(g, most=LONG):
            if b - ASCENT < 0 or b + DESCENT > g.shape[0]:
                continue
            t, c = self._remember(g[b - ASCENT:b + DESCENT], lambda: self._line(g, b))
            if c < .5 or len(t) < 3:
                continue
            if TIME.match(t):
                out.append((t, round(c, 2)))
                last = b
            elif out and PITCH[0] <= b - last <= PITCH[1] and 'Type here' not in t:      # the rest of a long line
                out[-1] = (f'{out[-1][0]} {t}', min(out[-1][1], round(c, 2)))
                last = b
        return out


class Windows:
    """The chat, or two chats side by side."""

    def __init__(self, gl: Glyphs):
        self.left, self.right = Chat(gl), Chat(gl)
        self.border: int | None = None

    def read(self, area: np.ndarray) -> list[list[tuple[str, float]]]:
        """-> lines of every window.  A picture of the stream can look like a border: only a window with clock lines is a window."""
        k = split(area)
        two = self.right.read(area[:, k:]) if k else []
        if two or (k and self.border and abs(k - self.border) < 4):
            self.border = k
            return [self.left.read(area[:, :k - 2]), two]
        return [self.left.read(area)]


def _same(a: str, b: str) -> bool:
    return a == b or (a[:5] == b[:5] and SequenceMatcher(None, a, b, autojunk=False).ratio() > .9)


def new_lines(before: list[tuple[str, float]], now: list[tuple[str, float]]) -> list[tuple[str, float]]:
    """The chat moves up: the lines after the part that was already visible."""
    for k in range(min(len(before), len(now)), 0, -1):
        if all(_same(a[0], b[0]) for a, b in zip(before[-k:], now)):
            return now[k:]
    for i in range(len(before)):                                     # scrolled back, or the last line was hidden
        k = min(len(before) - i, len(now))
        if k > 1 and all(_same(a[0], b[0]) for a, b in zip(before[i:i + k], now)):
            return now[k:]
    return now


def parse(line: str, conf: float, spells=()) -> dict:
    m = TIME.match(line)
    o = {'time': m.group(1), 'who': None, 'level': None, 'text': m.group(2), 'conf': conf}
    s = SPEAKER.match(o['text'])
    if s:
        n = s.group(2).translate(LOOKALIKE)
        o.update(who=s.group(1), level=int(n) if n.isdigit() else None, text=s.group(3))
        w = o['text'].split(' "')                                    # known spell words correct a soft video
        F = {k.translate(ROUND): k for k in spells} if conf < .99 else {}
        k = get_close_matches(w[0].lower().translate(ROUND), F, 1, .85)
        if k:
            o['text'] = ' "'.join([F[k[0]]] + w[1:])
    return o
