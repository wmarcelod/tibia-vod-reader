"""Learns the creature and player names of a video: letters are read above many bars, and the spellings that explain the
pictures best are kept.  No list of creatures is needed."""
from __future__ import annotations

from collections import Counter
from difflib import SequenceMatcher

import cv2
import numpy as np

from .creatures import BAR_W, HALF, KEEP, NAME_CHARS, STRIP_X, Label, Names, Pad, Reader, _template, short
from .font import ASCENT, DESCENT, PAD
from .gamedata import spellings
from .lists import LETTERS as LIST_LETTERS, clean, read_piece, segments
from .text import RARE, Glyphs, _soften, join, read_words


class Book:
    """``suffix``: text after every name in the pictures (" casts:").  ``x``: column of the bar corner in the pictures.
    ``end``: column where the text ends, for pictures that are aligned at the end and not at the centre.
    ``creatures``: names of creatures in small letters, when the person has the game (:mod:`gamedata`)."""

    def __init__(self, gl: Glyphs, known=(), limit: int = 400, suffix: str = '', x: int = STRIP_X, end: int | None = None, creatures=()):
        self.gl, self.limit, self.suffix, self.x, self.end = gl, limit, suffix, x, end
        self.soft = float(np.clip(((gl.scale.blur or 0) - .3) / .45, 0, 1))
        self.dull: list[np.ndarray] = []                             # averages that are no text
        self.names: list[str] = list(known)
        self.seen: list[tuple[str, float, np.ndarray]] = []           # (reading, confidence, picture)
        self.hints: dict[str, float] = {}                            # names seen in a list of the client, maybe with errors
        self.creatures = [(n, spellings(n)[0]) for n in creatures if len(n) > 2]
        self._packs = None

    def note(self, text: str, conf: float, picture: np.ndarray) -> None:
        if len(self.seen) < self.limit:
            self.seen.append((text, conf, picture))

    def hint(self, text: str, conf: float) -> None:
        if self._readable(text) and '..' not in text:
            self.hints[text] = self.hints.get(text, 0) + conf

    def look(self, reader: Reader, labels: list[Label], most: int = 12) -> int:
        """Read some labels of a frame (after ``reader.read``) and remember them."""
        n = 0
        for o in sorted(labels, key=lambda o: -o.bar)[:most]:
            if len(self.seen) >= self.limit:
                break
            r = reader.spell(o) if self.soft <= .5 else None         # one picture of a very soft video is not readable
            if r and len(r.text) >= 3 and r.conf > .45:
                self.note(r.text, r.conf, reader.strip(o))
                n += 1
            elif self.soft > .5 or reader.soft and o.bar > 1.2:
                self.note('', 0., reader.strip(o))
        return n

    def _at(self, name: str) -> int:
        """Column of the bar corner under this name."""
        if self.end is None:
            return self.x
        w = self.gl.font.width(name + self.suffix)
        return self.end - w + int(np.ceil(w / 2)) - HALF

    # -- soft videos: one picture is not readable, but the average of many pictures of the same name is -------------------
    def _read_average(self, A: np.ndarray) -> list[str]:
        S = A[16 - ASCENT - 1:16 + DESCENT + 1]
        a, b = (self.end - 90, self.end) if self.end else (self.x - 12, self.x + BAR_W + 12)
        lo, hi = np.percentile(S[:, a:b], 50), np.percentile(S[2:ASCENT + 1, a:b], 93)
        W = join(read_words(np.clip((S - lo) / (hi - lo + 1e-3), 0, 1.1), self.gl, NAME_CHARS + ':', prior=RARE, keep=.2 - KEEP * self.soft), self.gl)
        out = []
        for w in W:
            t = w.text
            if self.suffix:
                t = t[:-len(self.suffix) + 1] if t.endswith(self.suffix[1:]) else ''
            out.append(t.replace(':', ' ').strip(" -.'"))
        return [t for t in out if self._readable(t)]

    def _from_averages(self, need: int = 3) -> list[str]:
        """New names from the averages of groups of equal pictures."""
        a, b = (self.end - self.gl.font.width(self.suffix) - 43, self.end - self.gl.font.width(self.suffix)) if self.end else (self.x - 16, self.x + BAR_W + 16)
        new = []
        for A, n in groups([p for _, _, p in self.seen], a, b, .5 if self.end else .42, need):
            z = _shape(A, a, b)
            if any(float(z @ d) > .8 for d in self.dull):
                continue
            P = [Pad(np.clip(A, 0, 255).astype(np.float32))]
            one = lambda t: float(self._scores(t, P)[0])
            if any(one(t) > .56 + short(t) for t in self.names):
                continue
            best = (0., '')
            if self.creatures and not self.suffix:
                for t in self._from_client(P):
                    t = max(spellings(t.lower()), key=one)
                    best = max(best, (one(t) + .03, t))
            free = not self.creatures or bool(self.suffix)           # else only names of the client: a soft picture allows no guess
            T = sorted(((one(t), t) for t in set(self.hints) | set(self._read_average(A))), reverse=True)[:3] if free else []
            if T and T[0][0] > .4:
                w = self._width(A)
                s, t = self._search([t for _, t in T] + (self._spell(A, w) if w else []), P[0], w)
                best = max(best, (s, t) if s > .74 else (0., ''))     # so many texts are tried that a poor fit means nothing
            if best[0] > .6 + short(best[1]) and self._plausible(best[1]):
                self.names.append(best[1])
                new.append(best[1])
            else:
                self.dull.append(z)
        return new

    def _from_client(self, P: list[Pad]) -> dict[str, int]:
        """Creature names that explain some pictures much better than all the other creatures."""
        if not self.creatures:
            return {}
        if self._packs is None:
            self._packs = [(t, _template_few(self.gl, t + self.suffix)) for _, t in self.creatures]
        S = np.stack([[float(p.score(k, np.array([20]), np.array([self._at(n)]), 0)[0]) for p in P] for n, k in self._packs])
        out: dict[str, int] = {}
        for i in range(len(P)):
            best = 0., ''
            for j in np.argsort(-S[:, i])[:6]:                       # the few best again, now with small moves
                if S[j, i] > .3:
                    s = float(P[i].score(self._packs[j][1], np.array([20]), np.array([self._at(self._packs[j][0])]), 1)[0])
                    best = max(best, (s, self._packs[j][0]))
            if best[0] > .55 + short(best[1]):
                out[best[1]] = out.get(best[1], 0) + 1
        return out

    def learn(self, need: int = 3, good: float = .62, tries: int = 40, trust: float = .012) -> list[str]:
        """Choose the names.  A new name needs ``need`` pictures that it explains clearly better than every other name."""
        if len(self.seen) < need:
            return []
        if self.soft > .5:
            return self._from_averages(need)
        P = [Pad(s.astype(np.float32)) for _, _, s in self.seen]
        cand: dict[str, float] = dict(self.hints)
        votes: dict[str, int] = {t: 1 for t in cand}
        for t, c, _ in self.seen:
            if self._readable(t):
                cand[t] = cand.get(t, 0) + c
                votes[t] = votes.get(t, 0) + 1
        sure = {t: n for t, n in self._from_client(P).items() if n >= need}
        have = list(self.names)
        S = {n: self._scores(n, P) for n in have}
        cover = np.max(np.stack([S[n] for n in have]), 0) if have else np.zeros(len(P))
        new = []
        order = list(sure) + sorted((t for t in cand if t not in sure), key=lambda t: -cand[t] * len(t) ** .5)[:160]
        C = {t: self._scores(t, P) for t in order}
        for _ in range(tries):
            gain = {t: (s > cover + .06) & (s > good + (short(t) if t in sure else -.14)) for t, s in C.items()}
            gain = {t: g for t, g in gain.items() if g.sum() >= need}
            if not gain:
                break
            b = max(gain, key=lambda t: float((C[t] - cover)[gain[t]].sum()) * (1 + .25 * min(votes.get(t, 5) - 1, 4)) * (1.5 if t in sure else 1))
            k = np.argsort(-C[b] * gain[b])[:min(8, int(gain[b].sum()))]
            Q = [P[i] for i in k]
            if b in sure:
                name = max(spellings(b.lower()), key=lambda t: float(self._scores(t, Q).mean()))
            else:
                name = self._polish(b, Q, .001 + trust * min(votes.get(b, 1) - 1, 4))      # often read: trust it
            s = self._scores(name, P)
            g = (s > cover + .06) & (s > good + (short(name) if b in sure else 0))
            if g.sum() >= need and self._plausible(name) and name not in have:
                have.append(name)
                new.append(name)
                cover = np.maximum(cover, s)
            C.pop(b)
        self.names = have
        self.seen = [o for o, c in zip(self.seen, cover) if c < good]      # what is still unexplained
        return new

    def _scores(self, name: str, P: list[Pad], r: int = 1) -> np.ndarray:
        k = _pack_of(self.gl, name + self.suffix)
        y, x = np.array([20]), np.array([self._at(name)])
        return np.array([float(p.score(k, y, x, r)[0]) for p in P])

    def _polish(self, name: str, P: list[Pad], gain: float = .001, rounds: int = 8) -> str:
        """Change single letters while the text fits the pictures better."""
        full, few = lambda t: _pack_of(self.gl, t + self.suffix), lambda t: _template_few(self.gl, t + self.suffix)
        at = []                                                      # the best place in each picture, found once
        k = full(name)
        x0 = self._at(name)
        for p in P:
            at.append(max((float(p.score(k, np.array([20 + a]), np.array([x0 + b]), 0)[0]), 20 + a, b)
                          for a in (-1, 0, 1) for b in (-1, 0, 1)))
        gap = lambda t: .008 * t.count(' ')                          # a space explains nothing: a letter there is better
        best, top = name, float(np.mean([a[0] for a in at])) - gap(name)
        mean = lambda t, k, n: float(np.mean([p.score(k, np.array([y]), np.array([self._at(t) + b]), 0)[0] for p, (_, y, b) in zip(P[:n], at)]))
        w0 = self.gl.font.width(name)
        for _ in range(rounds):
            T = _edits(best)
            T = [t for t in T if t and t != best and '  ' not in t and abs(self.gl.font.width(t) - w0) <= 7 and t[-1] != ' ' and t[0] != ' ']
            z = [(mean(t, few(t), 4) - gap(t), t) for t in T]              # a quick look first, then all the pixels
            r = [(mean(t, full(t), len(P)) - gap(t), t) for _, t in sorted(z, reverse=True)[:25]]
            v, t = max(r) if r else (0., best)
            if v <= top + gain:
                break
            best, top = t, v
        return best

    def _width(self, A: np.ndarray) -> int | None:
        """Width of the name in an average, without the suffix.  Only for pictures that are aligned at the end."""
        if self.end is None:
            return None
        e = self.end - self.gl.font.width(self.suffix)
        S = A[16 - ASCENT:16 + DESCENT, :e].astype(np.float32)
        p = S.max(0) - np.median(S)
        ink = p > .3 * np.percentile(p[-40:], 80)
        x, hole = e - 1, 0
        while x >= 0 and hole < 8:                                   # a space between two words is smaller
            hole = 0 if ink[x] else hole + 1
            x -= 1
        return e - 1 - x - hole

    def _spell(self, A: np.ndarray, width: int, most: int = 4) -> list[str]:
        """The rows of letters with this width that are nearest to the average, over all texts (dynamic programming)."""
        f, h = self.gl.font, ASCENT + DESCENT
        e = self.end - f.width(self.suffix)
        S = A[16 - ASCENT:16 + DESCENT, max(0, e - width - 1):e + 1].astype(np.float32)
        lo, hi = np.median(A[16 - ASCENT:16 + DESCENT, :e]), np.percentile(S, 97)
        S = np.clip((S - lo) / (hi - lo + 1e-3), 0, 1.1)
        G = {c: _soften(np.pad(f.mask(c), ((2, 2), (4, 4))), self.gl.scale)[2:2 + h, 4 + PAD:4 + PAD + f.width(c)] for c in LETTERS}
        out: list[tuple[float, str]] = []
        for d in range(max(0, S.shape[1] - width) + 1):              # the measured width can be wrong by one column
            n = S.shape[1] - d
            best: list[list[tuple[float, str]]] = [[] for _ in range(n + 1)]
            best[0] = [(0., '')]
            for x in range(n):
                for v, t in best[x]:
                    for c, g in G.items():
                        k = x + g.shape[1]
                        if k <= n and (c.isupper() if not t else c.isupper() <= (t[-1] in " -'")) and not (c in " -'" and (not t or t[-1] in " -'")):
                            best[k].append((v + float(((S[:g.shape[0], d + x:d + k] - g) ** 2).sum()), t + c))
                for k in range(x + 1, min(n, x + 14) + 1):
                    best[k] = sorted(best[k])[:most]
            out += best[n]
        return [t for _, t in sorted(out)[:most] if t[-1] not in " -'"]

    def _search(self, start: list[str], p: Pad, width: int | None = None, wide: int = 6, rounds: int = 9) -> tuple[float, str]:
        """Best text for one average.  Several texts are kept in every round: when the first reading is far from the name, a
        search that follows only one text stops at a wrong one."""
        gap = lambda t: .008 * t.count(' ')
        full = lambda t: float(self._scores(t, [p])[0]) - gap(t)
        w = self.gl.font.width
        off = lambda t: abs(w(t) - (w(start[0]) if width is None else width))
        front = sorted(((full(t) if off(t) <= 5 else 0., t) for t in set(start)), key=lambda o: (o[0], -off(o[1])), reverse=True)[:wide]
        done, still = {t for _, t in front}, 0
        while rounds and still < 2 and front:
            rounds -= 1
            k = _pack_of(self.gl, front[0][1] + self.suffix)
            x0 = self._at(front[0][1])
            _, y, b = max((float(p.score(k, np.array([20 + a]), np.array([x0 + b]), 0)[0]), 20 + a, b) for a in (-1, 0, 1) for b in (-1, 0, 1))
            T = {t for _, f in front for t in _edits(f)} - done
            T = [t for t in T if t and '  ' not in t and t[-1] != ' ' and t[0] != ' ' and off(t) <= max(5, off(front[0][1]) - 1)]
            z = [(float(p.score(_template_few(self.gl, t + self.suffix), np.array([y]), np.array([self._at(t) + b]), 0)[0]) - gap(t), t) for t in T]
            new = [(full(t), t) for _, t in sorted(z, reverse=True)[:40]]
            done |= {t for _, t in new}
            top = front[0][0]
            front = sorted(front + new, reverse=True)[:wide]
            still = 0 if front[0][0] > top + .001 else still + 1
        good = [o for o in front if self._plausible(o[1])] or front
        return (good[0][0] + gap(good[0][1]), good[0][1]) if good else (0., '')

    @staticmethod
    def _readable(t: str) -> bool:
        return len(t) >= 3 and sum(c.isalpha() for c in t) >= .7 * len(t) and t.lower() != 'casts'

    @staticmethod
    def _plausible(t: str) -> bool:
        w = t.replace('-', ' ').replace("'", ' ').split()
        if not w or not t[0].isupper() or not t[-1].isalpha() or not any(c.islower() for c in t):
            return False
        if any(not x[0].isalpha() for x in t.split()) or (len(w) > 1 and len(w[-1]) == 1 and w[-1] not in 'IVX'):
            return False
        return all(x[1:].islower() or len(x) == 1 for x in w) and max(len(x) for x in w) >= 3


def _edits(best: str) -> set[str]:
    """All texts with one letter more, less or changed, and two letters that look like one."""
    T: set[str] = set()
    n = len(best)
    for i in range(n + 1):
        for c in LETTERS if i else CAPITALS:
            if i < n:
                T.add(best[:i] + c + best[i + 1:])
            if i:
                T.add(best[:i] + c + best[i:])
        if i < n:
            T.add(best[:i] + best[i + 1:])
            if i + 1 < n:                                    # two letters read as one, and the opposite
                for c in 'mwMWnuhdkbo ':
                    T.add(best[:i] + c + best[i + 2:])
                for c in PAIRS:
                    T.add(best[:i] + c + best[i + 1:])
    return T


def vote(readings: dict[str, float], need: float, near: float = .6) -> list[str]:
    """Names from many readings of the same list: equal lines are put together and every letter is decided by the majority."""
    left = dict(sorted(readings.items(), key=lambda o: -o[1]))
    out: list[str] = []
    size: dict[str, float] = {}
    while left:
        top = next(iter(left))
        G = {t: v for t, v in left.items() if t == top or SequenceMatcher(None, t, top).ratio() >= near}
        for t in G:
            left.pop(t)
        if sum(G.values()) < need:
            continue
        best = (0., '')
        for n in {len(t) for t in G}:                                # two letters are often read as one: try every length
            name = ''
            for i in range(n):
                c: Counter = Counter()
                for t, v in G.items():
                    if len(t) == n:
                        c[t[i]] += v
                name += c.most_common(1)[0][0]
            if Book._plausible(name):
                best = max(best, (sum(v * SequenceMatcher(None, t, name).ratio() for t, v in G.items()), name))
        n = best[1]                                                  # a rare name that is almost another one is a bad reading
        if n and not any(SequenceMatcher(None, n, o).ratio() >= .75 and sum(G.values()) < .35 * size[o] for o in out) and n not in out:
            out.append(n)
            size[n] = sum(G.values())
    return out


def known_name(t: str, names, least: float = .74) -> str:
    """The known name that a line of a list means ("Rotten Man-m...", "FatkHty"), or the text itself."""
    if t in names:
        return t
    cut = '..' in t
    k = t.split('..')[0].rstrip('. ') if cut else t
    if len(k) < 4:
        return t
    z = sorted(((SequenceMatcher(None, k, n[:len(k)] if cut else n).ratio(), n) for n in names), reverse=True)[:2]
    return z[0][1] if z and z[0][0] >= least and (len(z) < 2 or z[0][0] - z[1][0] > .06) else t


def from_list(readings: dict[str, float], creatures, need: float = 3.) -> list[str]:
    """Creatures of the client that were read in the battle list.  The client cuts long names ("Rotten Man-m...")."""
    full = {n: spellings(n)[0] for n in creatures if len(n) > 2}
    c: Counter = Counter()
    for t, v in readings.items():
        cut = '..' in t
        k = t.lower().split('..')[0].rstrip('. ') if cut else t.lower()
        if len(k) < 4:
            continue
        z = sorted(((SequenceMatcher(None, k, n[:len(k)] if cut else n).ratio(), n) for n in full if cut or abs(len(n) - len(k)) <= 2), reverse=True)[:2]
        if z and z[0][0] >= .78 and (len(z) < 2 or z[0][0] - z[1][0] > .04):
            c[full[z[0][1]]] += v
    return [n for n, v in c.items() if v >= need]


class _Line:
    """The average picture of one line of a list, to compare it with texts."""

    def __init__(self, A: np.ndarray, gl: Glyphs):
        self.gl, self.n = gl, A.shape[1] + 8
        A = A.astype(np.float32)
        A = np.maximum(A - np.percentile(A, 25, axis=1, keepdims=True), 0)  # without the lines over and under the text
        half = (A[:-1] + A[1:]) / 2                                   # the line can stand between two rows
        at = [np.roll(a, (ASCENT - y, 6 - x), (0, 1))[:13] for a in (A, half) for y in (11, 12, 13) for x in range(1, 5)]
        self.P = _unit(np.stack([np.pad(a, ((0, 0), (0, 8))) for a in at]).reshape(len(at), -1))

    def score(self, t: str) -> float:
        m = np.pad(self.gl.font.mask(t), ((2, 2), (6 - PAD, self.n)))[:, :self.n]
        odd = sum(c.isupper() and d != ' ' for c, d in zip(t[1:], t))        # a name has capitals only at the start of a word
        return float((self.P @ _unit(_soften(m, self.gl.scale)[2:15].reshape(1, -1))[0]).max()) - .004 * t.count(' ') - .03 * odd

    def polish(self, t: str, rounds: int = 6) -> str:
        """Change single letters while the text looks more like the picture."""
        best = self.score(t), t
        for _ in range(rounds):
            w = self.gl.font.width(best[1])
            new = max(((self.score(k), k) for k in _edits(best[1]) if k == k.strip() and len(k) > 2 and '  ' not in k and abs(self.gl.font.width(k) - w) < 8),
                      default=best)
            if new[0] < best[0] + .003:
                break
            best = new
        return best[1]


def read_pictures(pictures: list[np.ndarray], gl: Glyphs, need: int = 3) -> dict[str, float]:
    """Lines of a list in a soft video, read from the averages of equal pictures: reading -> number of pictures."""
    L, texts = [], []
    for A, n in groups(pictures, 0, 100, .78, need):
        A = np.clip(A, 0, 255).astype(np.uint8)
        z = segments(A, 12)
        t, c = read_piece(A, 12, *z[0], gl, LIST_LETTERS) if z else ('', 0.)
        if len(t) < 3 or c <= .6:
            continue
        k = _Line(A, gl)
        L.append((k, n))
        t = k.polish(clean(t))
        if not any(k.score(o) > max(.5, k.score(t) - .02) for o in texts):      # else the same name again, half a pixel lower
            texts.append(t)
    out: dict[str, float] = {}
    for k, n in L:
        s, t = max((k.score(t), t) for t in texts)
        if s > .5:
            out[t] = out.get(t, 0.) + n
    return out


def from_pictures(pictures: list[np.ndarray], gl: Glyphs, creatures, need: int = 3, least: float = .84) -> list[str]:
    """Creatures of the client in the battle list of a soft video: averages of equal lines against the picture of every name.
    The client cuts long names, so only the first ``w`` columns count."""
    w = 74
    T, names = [], [spellings(n)[0] for n in creatures if len(n) > 2]
    for n in names:
        m = _soften(np.pad(gl.font.mask(n), ((2, 6), (4, w))), gl.scale)
        t = m[2:18, 1 + PAD:1 + PAD + w + 6].copy()                  # pen at column 3, baseline above row ASCENT
        if gl.font.width(n) > w:
            t[:, w:] = 0
        T.append(t)
    if not T:
        return []
    T = np.stack(T)
    F = _unit(T.reshape(len(T), -1))
    wide = np.array([gl.font.width(n) > w for n in names])
    out: list[str] = []
    for A, _ in groups(pictures, 0, w, .78, need):
        best = np.zeros(len(names))
        at = np.zeros(len(names), int)
        P = []
        for y in (11 - ASCENT, 12 - ASCENT, 13 - ASCENT):
            for x in (-1, 0, 1):
                a = np.zeros((16, w + 6), np.float32)
                p = np.roll(A, (-y, -x), (0, 1))[:13, :w + 6]
                a[:p.shape[0], :p.shape[1]] = p - np.median(p)
                cut = a.copy()
                cut[:, w:] = 0
                for k, z in ((wide, cut), (~wide, a)):
                    r = np.where(k, F @ _unit(z.reshape(1, -1))[0], 0)
                    at[r > best] = len(P)
                    best = np.maximum(best, r)
                P.append(a)
        i = int(best.argmax())
        if best[i] < least or names[i] in out:
            continue
        sure = True
        for j in np.argsort(-best)[1:8]:                             # nearly the same name: only the columns that differ decide
            c = np.abs(T[i] - T[j]).sum(0) > .8
            if best[j] > least - .15:
                r = [float((_unit(T[k][:, c].reshape(1, -1)) @ _unit(P[at[k]][:, c].reshape(1, -1)).T)[0, 0]) for k in (i, j)] if c.any() else [0., 0.]
                sure &= r[0] > r[1] + .08
        if sure:
            out.append(names[i])
    return out


def _unit(z: np.ndarray) -> np.ndarray:
    z = z - z.mean(1, keepdims=True)
    return z / (np.sqrt((z * z).sum(1, keepdims=True)) + 1e-3)


def _shape(s: np.ndarray, a: int, b: int) -> np.ndarray:
    z = s[:, a:b].astype(np.float32)
    z = z - cv2.blur(z, (9, 9))
    z -= z.mean()
    return (z / (np.sqrt((z * z).sum()) + 1e-3)).ravel()


def groups(pictures: list[np.ndarray], a: int, b: int, same: float, need: int, most: int = 30) -> list[tuple[np.ndarray, int]]:
    """Groups of pictures that show the same thing in the columns ``a``..``b`` -> [(average, number of pictures)]."""
    if len(pictures) < need:
        return []
    S = [p.astype(np.float32) for p in pictures]
    moves = [(y, x) for y in (-1, 0, 1) for x in (-1, 0, 1)]
    N = np.stack([np.stack([_shape(np.roll(s, d, (0, 1)), a, b) for s in S]) for d in moves])
    C = np.stack([N[4] @ m.T for m in N])                            # move, picture, picture
    M = C.max(0)
    left = np.ones(len(S), bool)
    out = []
    while left.sum() >= need and len(out) < most:
        n = ((M > same) & left[None]).sum(1) * left
        i = int(n.argmax())
        if n[i] < need:
            break
        c = C[:, i]
        for _ in range(3):                                           # the average is a better model than the first picture
            j = np.nonzero((c.max(0) > same) & left)[0]
            if len(j) < need:
                break
            A = np.mean([np.roll(S[k], moves[int(c[:, k].argmax())], (0, 1)) for k in j], axis=0)
            c = np.stack([m @ _shape(A, a, b) for m in N])
        left[j] = False
        left[i] = False
        out.append((A, len(j)))
    return out


def _pack_of(gl: Glyphs, text: str, points: int | None = None):
    t, m, dx, dy = _template(gl, text)
    y, x = np.nonzero(m > .15)
    if points:
        k = max(1, len(y) // points)
        y, x = y[::k], x[::k]
    return Names._pack(t, m, y, x, dx, dy)


def _template_few(gl: Glyphs, text: str):
    return _pack_of(gl, text, 110)


LETTERS = "abcdefghijklmnopqrstuvwxyz '-ABCDEFGHIJKLMNOPQRSTUVWXYZ"
CAPITALS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
PAIRS = ('in', 'ni', 'rn', 'ri', 'ti', 'it', 'li', 'il', 'll', 'cl', 'ff', 'fi', 'tt', 'rt', 'tr', 'ct', 'i ', ' i')
