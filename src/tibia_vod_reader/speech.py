"""Text over the game picture: spells ("Name casts:" and the words under it) and the item messages in the middle.

The spell text is yellow, so it is read in the channel ``min(red, green) - blue / 2``: few other things are bright there.
The words come from ``data/spells.txt``; other words are read letter by letter."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import get_close_matches
from importlib import resources

import cv2
import numpy as np

from .creatures import KEEP, Names, Pad
from .font import ASCENT, DESCENT
from .text import RARE, Glyphs, Word, _soften, join, read_words

HEAD_END = 240                                                       # column of the end of the text in the header pictures
PITCH = 13                                                           # client pixels between two lines
WORD_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz '-.\":"
START = ('ex', 'ut', 'ad', 'al')                                    # the first letters of all spell words
WITH_NAME = ('exura sio', 'exura gran sio', 'exura tio sio', 'exiva', 'utura sio')


def spell_book(path: str | None = None) -> dict[str, float]:
    """Spell words -> cooldown in seconds."""
    t = open(path, encoding='utf-8').read() if path else resources.files(__package__).joinpath('data/spells.txt').read_text('utf-8')
    out = {}
    for l in t.splitlines():
        if l.strip() and not l.startswith('#'):
            w, _, c = l.partition('\t')
            out[w.strip()] = float(c or 2)
    return out


@dataclass
class Talk:
    who: str                      # '?' when the name could not be read
    x: float                      # centre of the text
    y: float                      # baseline of the header line
    base: float                   # baseline of the last line: this point does not move on the floor
    conf: float
    lines: list = field(default_factory=list)                        # [(words, confidence)], '?' = not readable


def yellow(G: np.ndarray) -> np.ndarray:
    """Bright where the picture is yellow.  White is only half removed: a weak video keeps little of the colour."""
    b, g, r = cv2.split(G)
    return np.maximum(cv2.min(g, r).astype(np.float32) - b.astype(np.float32) * .5, 0).astype(np.float32)


def _pack(gl: Glyphs, text: str, few: int | None = None):
    """Outlined text as a pack for :class:`creatures.Pad`, positions relative to (centre x, baseline row)."""
    f = gl.font
    m, d = f.outlined(text)
    m, d = m.astype(np.float32), d.astype(np.float32)
    m, d = _soften(np.pad(m, 1), gl.scale), _soften(np.pad(np.maximum(m, d), 1), gl.scale)
    y, x = np.nonzero(d > .15)
    if few:
        k = max(1, len(y) // few)
        y, x = y[::k], x[::k]
    return Names._pack(m, d, y, x, -(3 + int(np.ceil(f.width(text) / 2))), -(2 + ASCENT))


class Speech:
    def __init__(self, gl: Glyphs, spells: dict[str, float] | None = None, names=(), thr: float = .55):
        self.gl, self.thr = gl, thr
        self.soft = float(np.clip(((gl.scale.blur or 0) - .3) / .45, 0, 1))
        self.spells = spells if spells is not None else spell_book()
        self.full = {w: _pack(gl, w) for w in self.spells}
        self.few = {w: _pack(gl, w, 90) for w in self.spells}
        self.head: dict[str, tuple] = {}
        self.recent: list[str] = []
        self.unknown: dict[str, int] = {}                            # names read letter by letter -> how often
        for n in names:
            self.add(n)
        m, d = gl.font.outlined('casts:')
        m, d = _soften(np.pad(m.astype(np.float32), 1), gl.scale), _soften(np.pad(np.maximum(m, d).astype(np.float32), 1), gl.scale)
        k = float(d.sum())
        self.end = ((m - float((m * d).sum()) / k) * d, d, k)
        self.ink = m > .6
        self.end_w = gl.font.width('casts:')
        self.find_msg = _message_finder(gl)
        self.msg_x: float | None = None

    def add(self, name: str) -> None:
        if name not in self.head:
            self.head[name] = _pack(self.gl, name + ' casts:')
            for w in WITH_NAME:
                t = f'{w} "{name}"'
                self.full[t], self.few[t] = _pack(self.gl, t), _pack(self.gl, t, 90)

    # -- spells -----------------------------------------------------------------------------------------------------
    def _ends(self, G: np.ndarray, Y: np.ndarray):
        """Places of " casts:" in yellow: (pen after it, baseline, score)."""
        if (Y > 110).sum() < 50:
            return
        z, w, k = self.end
        h, W = z.shape
        a = cv2.matchTemplate(Y, z, cv2.TM_CCORR)
        mu = cv2.matchTemplate(Y, w, cv2.TM_CCORR) / k
        v = cv2.matchTemplate(Y * Y, w, cv2.TM_CCORR) - k * mu * mu
        r = a / np.sqrt(np.maximum(v, 300 * k) * float((z * z / np.maximum(w, .15)).sum()))
        pk = (r >= self.thr) & (r >= cv2.dilate(r, np.ones((7, 9), np.uint8)))
        b, g_, r_ = (G[..., i].astype(np.float32) for i in range(3))
        M = np.minimum(g_, r_)
        for y, x in np.argwhere(pk):
            m, c = M[y:y + h, x:x + W][self.ink], b[y:y + h, x:x + W][self.ink]
            if (m - c).sum() >= .1 * m.sum():                        # white or grey text is something else
                yield int(x + 3 + self.end_w), int(y + 2 + ASCENT), float(r[y, x])

    def read(self, G: np.ndarray) -> list[Talk]:
        Y = yellow(G)
        P = None
        out = []
        for end, base, s in self._ends(G, Y):
            P = P or Pad(Y)
            t = self._header(P, Y, end, base, s)
            if t:
                self._lines(P, Y, t)
                out.append(t)
        return out

    def covers(self, G: np.ndarray) -> list[tuple[int, int, int, int]]:
        """Rectangles (x0, y0, x1, y1) with spell text, also of unknown names; the last lines may be free."""
        return [(e - 150, b - 14, e + 60, b + 3 * PITCH) for e, b, _ in self._ends(G, yellow(G))]

    def headers(self, G: np.ndarray, most: int = 8) -> list[tuple[np.ndarray, str, float]]:
        """Pictures of headers whose name is not known yet: (picture, reading, confidence), for :class:`names.Book`.  The
        text ends at column ``HEAD_END`` and its baseline is row 16."""
        Y = yellow(G)
        P, out = None, []
        for end, base, s in self._ends(G, Y):
            P = P or Pad(Y)
            t = self._header(P, Y, end, base, s)
            if (t is None and s < .6) or (t and t.who in self.head) or len(out) >= most:
                continue
            a = np.zeros((26, HEAD_END + 15), np.float32)
            y0, x0 = base - 16, end - HEAD_END
            H, W = Y.shape
            ya, yb, xa, xb = max(0, y0), min(H, y0 + 26), max(0, x0), min(W, x0 + a.shape[1])
            if yb - ya < 20 or xb <= xa:
                continue
            a[ya - y0:yb - y0, xa - x0:xb - x0] = Y[ya:yb, xa:xb]
            out.append((a, '' if t is None or t.who == '?' else t.who, t.conf if t else 0.))
        return out

    def _header(self, P: Pad, Y: np.ndarray, end: int, base: int, s: float) -> Talk | None:
        best, second, at = (0., None), 0., (0, 0)
        for n, p in self.head.items():
            w = self.gl.font.width(n + ' casts:')
            cx = end - w + int(np.ceil(w / 2))
            q = float(P.score(p, np.array([base]), np.array([cx]), 1)[0])
            if q > best[0]:
                best, second, at = (q, n), best[0], (cx, base)
            elif q > second:
                second = q
        q, n = best
        if n and (q >= self.thr + .05 or (q >= .48 and q - second >= .08)):
            return Talk(n, at[0], base, base, round(q, 2))
        # an unknown name: read the letters on the left
        x1 = end - self.end_w
        x0 = max(0, x1 - 230)
        S = self._strip(Y, base, x0, x1 + 2)
        W = self._ocr(S)
        W = [o for o in W if 0 <= x1 - x0 - o.x1 <= 8 and len(o.text) > 2]
        if s < .68 or (W and ('"' in W[-1].text or not W[-1].text[0].isupper())):
            return None
        if W and W[-1].conf > .5:
            o = W[-1]
            self.unknown[o.text] = self.unknown.get(o.text, 0) + 1
            return Talk(o.text, (x0 + o.x0 + end) / 2, base, base, round(o.conf, 2))
        # the name is not readable, but the first spell line shows where the centre of the text is
        xs = np.arange(end - 135, end - 28)
        ys = np.full(len(xs), base + PITCH)
        z = [(P.score(p, ys, xs, 0), w) for w, p in self.few.items() if len(w) > 6]
        q, cx = max((float(v.max()), int(xs[v.argmax()])) for v, _ in z)
        return Talk('?', cx, base, base, round(s, 2)) if q > .66 else None

    def _ocr(self, S: np.ndarray | None, chars: str | None = None) -> list[Word]:
        if S is None:
            return []
        if self.soft:                                                # the contour is not black any more
            lo = .22 * self.soft
            S = np.clip((S - lo) / (1 - lo), 0, 1.1)
        return join(read_words(S, self.gl, chars or WORD_CHARS, prior=RARE, keep=.2 - KEEP * self.soft), self.gl)

    def _strip(self, Y: np.ndarray, base: int, x0: int, x1: int) -> np.ndarray | None:
        a, b = base - ASCENT - 1, base + DESCENT + 1
        x0, x1 = max(0, x0), min(Y.shape[1], x1)
        if a < 0 or b > Y.shape[0] or x1 - x0 < 12:
            return None
        S = Y[a:b, x0:x1]
        return np.clip(S / max(120., float(np.percentile(S, 97))), 0, 1.1)

    def _lines(self, P: Pad, Y: np.ndarray, t: Talk) -> None:
        cx = int(round(t.x))
        for i in range(1, 11):
            b = int(t.y) + i * PITCH
            c = Y[max(0, b - 9):max(0, b + 1), max(0, cx - 22):cx + 23]
            if b - 9 >= Y.shape[0] - 4 or (c > 100).sum() < 12:
                break
            o = self._words(P, Y, cx, b)
            if o is None:
                break
            t.lines.append(o)
        while t.lines and t.lines[-1][0] == '?':
            t.lines.pop()
        t.base = t.y + len(t.lines) * PITCH

    def _words(self, P: Pad, Y: np.ndarray, cx: int, b: int) -> tuple[str, float] | None:
        ys, xs = np.array([b]), np.array([cx])
        for i, w in enumerate(self.recent):                          # text stays for seconds: try the last words first
            s = float(P.score(self.few[w], ys, xs, 1)[0])
            if s >= .8 - .1 * self.soft and (s := float(P.score(self.full[w], ys, xs, 1)[0])) >= .86 - .08 * self.soft:
                self.recent.insert(0, self.recent.pop(i))
                return w, round(s, 2)
        q = sorted(((float(P.score(p, ys, xs, 1)[0]), w) for w, p in self.few.items()), reverse=True)[:6]
        z = sorted(((float(P.score(self.full[w], ys, xs, 1)[0]), w) for _, w in q), reverse=True)
        s, w = z[0]
        if s >= .8 - .08 * self.soft:
            self.recent = [w] + [k for k in self.recent if k != w][:15]
        if s >= .88:
            return w, round(s, 2)
        S = self._strip(Y, b, cx - 110, cx + 110)
        off = min(110, cx)
        o = None
        if S is not None:
            W = [k for k in self._ocr(S) if abs((k.x0 + k.x1) / 2 - off) <= 5]
            o = max(W, key=lambda k: k.full, default=None)
        if o and o.conf > .5 and '"' in o.text:                      # a spell with the name of another player
            a, _, n = o.text.partition('"')
            m = get_close_matches(a.strip(), WITH_NAME, 1, .75)
            n = n.strip('" ')
            if m and len(n) > 2 and s < o.conf:
                return f'{m[0]} "{n}"', round(o.conf, 2)
        if o and o.conf > .8 and s < .8 and o.text not in self.full and o.text.startswith(START):
            return o.text, round(o.conf - .1, 2)                     # words that are not in the list
        if s >= .72:
            return w, round(s, 2)
        if o and o.conf > .55 and len(o.text) > 4:
            m = get_close_matches(o.text, list(self.full), 1, .84)
            if m:
                return m[0], round(max(s, o.conf), 2)
        if s >= self.thr:
            return w, round(s, 2)
        return ('?', round(s, 2)) if s >= self.thr - .1 else None

    # -- "Using one of 95 great mana potions..." --------------------------------------------------------------------
    def used_item(self, G: np.ndarray) -> tuple[int, str, float] | None:
        """-> (items left before this use, name, confidence)."""
        H, W = G.shape[:2]
        a, b = int(.40 * H), int(.53 * H)
        c = G[a:b]
        g = cv2.subtract(c[..., 1], cv2.max(c[..., 0], c[..., 2])).astype(np.float32)
        if (g > 80).sum() < 60:
            return None
        s, x, base = self.find_msg(g)
        if s < .5:
            return None
        S = self._strip(g, base, x - 6, W)
        if S is None:
            return None
        o = join(read_words(S, self.gl, WORD_CHARS + '0123456789', pen=1.0), self.gl, 3)
        for k in o:                                                  # number and name in one piece: with a hole a digit may be hidden
            r = item_message(k.text)
            if r:
                return *r, round(k.conf, 2)
        return None


USING = re.compile(r's[il]n[gqo] one [oac]f ([\dIl]+(?: \d+)?) ([a-zA-Z\' -]{4,})')
LAST = re.compile(r's[il]n[gqo] the [il]ast ([a-zA-Z\' -]{4,})')
ITEM_WORDS = """rune runes potion potions arrow arrows bolt bolts mana health spirit small strong great ultimate supreme berserk
 mastermind bullseye antidote transcendence avalanche sudden death fireball icicle thunderstorm stone shower explosion heavy magic
 missile holy fire energy poison field wall bomb wild growth cure intense healing paralyse disintegrate destroy animate dead
 convince creature chameleon diamond spectral crystalline sanguine burst flaming shiver earth flash onyx sniper tarsal vortex
 envenomed drill prismatic power infernal piercing simple""".split()


def item_message(t: str) -> tuple[int, str] | None:
    """"Using one of 95 ..." -> (95, name).  Letters that look alike are corrected in words that are common in item names."""
    m, one = USING.search(t), LAST.search(t)
    if not m and not one or m and re.match(r'.( |$)', m[2]):         # a single letter after the number is a digit that was not read
        return None
    n = int(re.sub('[Il]', '1', m[1]).replace(' ', '')) if m else 1
    words = [get_close_matches(w.lower(), ITEM_WORDS, 1, .75) or [w] for w in (m[2] if m else one[1]).split()]
    return (n, ' '.join(w[0] for w in words)) if words else None


def _message_finder(gl: Glyphs):
    m, d = gl.font.outlined('Using ')
    m, d = _soften(np.pad(m.astype(np.float32), 1), gl.scale), _soften(np.pad(np.maximum(m, d).astype(np.float32), 1), gl.scale)
    k = float(d.sum())
    z = (m - float((m * d).sum()) / k) * d
    den = float((z * z / np.maximum(d, .15)).sum())

    def find(g: np.ndarray) -> tuple[float, int, int]:
        if g.shape[0] < z.shape[0] or g.shape[1] < z.shape[1]:
            return 0., 0, 0
        a = cv2.matchTemplate(g, z, cv2.TM_CCORR)
        mu = cv2.matchTemplate(g, d, cv2.TM_CCORR) / k
        v = cv2.matchTemplate(g * g, d, cv2.TM_CCORR) - k * mu * mu
        r = a / np.sqrt(np.maximum(v, 300 * k) * den)
        _, s, _, (x, y) = cv2.minMaxLoc(r)
        return float(s), x + 3, y + 2 + ASCENT
    return find
