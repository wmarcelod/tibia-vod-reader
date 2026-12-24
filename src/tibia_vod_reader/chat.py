"""Lines of the chat window: time, speaker, level, text.  The chat uses the same font as the panels."""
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
        best = ('', 0.)
        for b in (base, base - 1, base + 1):
            if b - ASCENT < 0 or b + DESCENT > g.shape[0]:
                continue
            r = read_plain(g[b - ASCENT:b + DESCENT, max(0, z[0][0] - 4):x1], self.gl, CHARSET)
            if r and r.text and r.conf > best[1]:
                best = (_time(r.text.strip()), min(1., r.conf))
            if best[1] > .9:
                break
        return best

    def read(self, area: np.ndarray) -> list[tuple[str, float]]:
        """Whole lines that are visible now, from top to bottom.  ``area``: the chat at client scale."""
        g = area.max(axis=2)
        out: list[tuple[str, float]] = []
        last = -99
        for b in find_lines(g):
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
