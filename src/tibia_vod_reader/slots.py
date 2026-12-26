"""Slots with pictures: equipment, action bars and cooldown icons.

Items and spells have no name here, because no picture of the game is in this package.  Every different picture gets a
number (``look``), so a change of ring or amulet is an event, and the same picture always has the same number in one run.
The spell of a cooldown icon is learned from the spell text that appears at the same moment (:func:`name_icons`)."""
from __future__ import annotations

from collections import Counter, defaultdict

import cv2
import numpy as np

from .boxes import EQUIPMENT
from .font import ASCENT, DESCENT
from .text import Glyphs, join, native, read_words

WORN = ('necklace', 'left_hand', 'ring', 'helmet', 'armor', 'legs', 'boots', 'backpack', 'right_hand', 'ammo')
GROUPS = ('attack', 'healing', 'support') + tuple(f'group {i}' for i in range(4, 11))      # only the first three are verified


class Looks:
    """Numbers for pictures: the same picture gets the same number again."""

    def __init__(self, same: float = 14., corr: float = .86, limit: int = 60):
        self.seen: list[np.ndarray] = []
        self.same, self.corr, self.limit = same, corr, limit

    def id(self, p: np.ndarray, soften: bool = True) -> int:
        p = (cv2.blur(p, (2, 2)) if soften else p).astype(np.float32)
        a = p - p.mean((0, 1))
        best = None
        for i, s in enumerate(self.seen):
            d = float(np.abs(p - s).mean())
            b = s - s.mean((0, 1))
            c = float((a * b).sum() / (np.sqrt((a * a).sum() * (b * b).sum()) + 1e-3))
            if d < self.same * .5 or (d < self.same and c > self.corr):
                if best is None or d < best[0]:
                    best = d, i
        if best:
            i = best[1]
            self.seen[i] = .9 * self.seen[i] + .1 * p
            return i + 1
        if len(self.seen) >= self.limit:
            return 0
        self.seen.append(p)
        return len(self.seen)

    def merge(self, other: 'Looks') -> dict[int, int]:
        """Take the pictures of another part of the video: number there -> number here."""
        return {0: 0, **{i + 1: self.id(np.clip(p, 0, 255).astype(np.uint8), False) for i, p in enumerate(other.seen)}}


class Equipment:
    """Changes of the worn items.  ``read`` gets the picture of the group (108 x 142 client pixels)."""

    def __init__(self, hold: int = 2):
        self.looks = {k: Looks() for k in WORN}
        self.now: dict[str, int | None] = dict.fromkeys(WORN)
        self.wait: dict[str, tuple[int, int, float]] = {}
        self.hold = hold

    def read(self, t: float, c: np.ndarray) -> list[dict]:
        out = []
        for k in WORN:
            x, y, w, h = EQUIPMENT[k]
            p = c[y + 3:y + 23, x + 3:x + w - 3]                     # without the row of the number (charges, amount)
            if p.shape[:2] != (20, w - 6):
                continue
            i = self.looks[k].id(p)
            if i == self.now[k]:
                self.wait.pop(k, None)
                continue
            j, n, t0 = self.wait.get(k, (0, 0, t))
            j, n, t0 = (i, n + 1, t0) if i == j else (i, 1, t)
            self.wait[k] = (j, n, t0)
            if n >= self.hold:
                if self.now[k] is not None:
                    out.append({'t': round(t0, 2), 'slot': k, 'from': self.now[k], 'to': i, 'known': round(t, 2)})
                self.now[k] = i
                self.wait.pop(k)
        return out


def is_empty(s: np.ndarray) -> bool:
    """Is the picture of a worn item probably an empty slot?  (a dim grey shape without black or white)"""
    return bool((s.max(2) - s.min(2)).mean() < 9 and np.percentile(s, 3) > 20 and np.percentile(s, 97) < 140)


class Amounts:
    """Number of items on the action bar slots and on some worn items (arrows in the quiver, charges).  A number is read only
    when the picture of the slot changed, and it counts only when it was read two times."""

    def __init__(self, layout, gl_small: Glyphs, worn=('ammo', 'ring', 'necklace')):
        p = layout.parts.get('action_bars', {})
        self.sc = layout.scale
        self.slots = [({'bar': b, 'slot': s}, x, y) for b, r in enumerate(p.get('bars', [])) for s, (x, y) in enumerate(r['slots'])]
        if layout.has('equipment'):
            x0, y0 = layout.rect('equipment')[:2]
            self.slots += [({'worn': k}, x0 + EQUIPMENT[k][0] * self.sc.x, y0 + EQUIPMENT[k][1] * self.sc.y) for k in worn]
        n = len(self.slots)
        self.count: list[int | None] = [None] * n
        self.maybe: list[tuple[int, int, float] | None] = [None] * n
        self.last: list[np.ndarray | None] = [None] * n
        self.fails = [0] * n
        self.at: dict = {}                                           # bar -> (row, column) of the end of the numbers
        self.places: dict = defaultdict(Counter)
        self.digits = self._templates(gl_small)
        if self.sc.mean < .8:                                        # a digit is 5 x 8 client pixels: it is lost in a small video
            self.slots = []
        self.sure = .80 - .12 * min(1., max(0., (self.sc.blur - .3) / .45))

    @staticmethod
    def _templates(gl: Glyphs) -> tuple[np.ndarray, int]:
        step = gl.font.adv['0']
        T = np.stack([gl.plain[d][ASCENT - 8:ASCENT + 1, :step + 2] for d in '0123456789']).astype(np.float32)
        T -= T.mean((1, 2), keepdims=True)
        return T / np.sqrt((T * T).sum((1, 2), keepdims=True)), step

    def read(self, t: float, q: np.ndarray) -> list[dict]:
        out = []
        H, W = q.shape[:2]
        for i, (key, x, y) in enumerate(self.slots):
            if self.fails[i] > 40 and (self.fails[i] + i) % 40:      # a slot without a number: look only sometimes
                self.fails[i] += 1
                continue
            a = q[max(0, int(y + 20 * self.sc.y)):min(H, int(y + 34 * self.sc.y)), max(0, int(x + 4)):min(W, int(x + 34 * self.sc.x)), 1].astype(np.int16)
            b = self.last[i]
            m = self.maybe[i]
            if b is None or a.shape != b.shape or np.abs(a - b).mean() > 2.5:
                self.last[i] = a
                n = self._amount(native(q, self.sc, x, y, 34, 34), key.get('bar'))
                if n is None:
                    self.fails[i] += 1
                    continue
                self.fails[i] = 0
                m = self.maybe[i] = (n, m[1] + 1, m[2]) if m and m[0] == n else (n, 1, t)
            elif m:                                                  # the same picture again confirms the number
                m = self.maybe[i] = (m[0], m[1] + 1, m[2])
            was = self.count[i]
            a, b = str(m[0]) if m else '', str(was)
            hidden = len(a) < len(b) and b.endswith(a)               # 44 after 144: the first digit is dark now
            need = 0 if not m else 2 if was is None else 40 if hidden else 2 if abs(m[0] - was) <= max(10, .02 * was) else 5      # a big jump: often a wrong digit
            if m and m[1] >= need:
                if m[0] != was and not (len(b) < len(a) and a.endswith(b)):
                    out.append({'t': round(m[2], 2), **key, 'from': was, 'to': m[0], 'known': round(t, 2)})
                self.count[i], self.maybe[i] = m[0], None
        return out

    def _amount(self, c: np.ndarray, bar: int | None = None) -> int | None:
        """The number at the lower right corner: from the last digit to the left, one digit every ``step`` pixels."""
        m = c.min(axis=2)[:, :33].astype(np.float32)                 # white digits, the picture under them has colour
        if (m[20:32] > 170).sum() < 5:                               # nothing, or dark because of a cooldown
            return None
        T, step = self.digits
        best = None
        for base, end in (self.at[bar],) if bar in self.at else [(b, e) for b in range(28, 33) for e in range(28, 33)]:
            word, notes = '', []
            for k in range(5):
                x = end - step * (k + 1) - 1
                p = m[base - 8:base + 1, max(0, x):x + step + 2]
                if x < -1 or p.shape != (9, step + 2 + min(0, x)):
                    break
                n, v = self._digit(p if x >= 0 else np.pad(p, ((0, 0), (1, 0))), T)
                if v < self.sure or p.max() < 165:
                    if v > (self.sure - .2 if p.max() > 170 else .6):    # perhaps one more digit, or a dark one: no number is better than a wrong one
                        word = ''
                    break
                word, notes = n + word, notes + [v]
            if word and (best is None or np.mean(notes) + .02 * len(word) > best[0]):
                best = float(np.mean(notes)) + .02 * len(word), word, (base, end)
        if best is None or best[1].startswith('0'):
            return None
        if bar not in self.at:                                       # all numbers of a bar stand at the same place of their slot
            self.places[bar][best[2]] += 1
            k, n = self.places[bar].most_common(1)[0]
            if n >= 8:
                self.at[bar] = k
        return int(best[1])

    @staticmethod
    def _digit(p: np.ndarray, T: np.ndarray) -> tuple[str, float]:
        """Best digit and its correlation (0..1)."""
        a = np.minimum(p, 215.) - np.minimum(p, 215.).mean()
        n = float(np.sqrt((a * a).sum()))
        if n < 60:
            return '', 0.
        r = (T * a).sum((1, 2)) / n
        i = int(np.argmax(r))
        return str(i), float(r[i])


class Cooldowns:
    """The row of cooldown icons: ten groups at fixed places, then the spells that are cooling down."""

    def __init__(self, layout):
        self.p = layout.parts.get('cooldowns', {})
        self.on = bool(self.p.get('found'))
        self.looks = Looks(16., .80, 90)
        self.icon: dict[int, tuple[float, float]] = {}                # last length of the line and when it was seen

    @staticmethod
    def left(c: np.ndarray) -> float | None:
        """Part of the time that is left (white line at the bottom), None when the icon is not active."""
        lo, hi = c.min(axis=2), c.max(axis=2)
        best = None
        for y in range(18, min(24, c.shape[0])):
            k = (lo[y, 1:21] > 165)
            n = int(np.argmin(k)) if not k.all() else 20
            rest = hi[y, 1 + n:21]
            if n and (n == 20 or (rest[1:] < 70).mean() > .85 or len(rest) < 3):
                best = max(best or 0, n / 20)
        return best

    def read(self, t: float, cut) -> tuple[list[int], list[dict]]:
        """-> (active groups, new spells [{'t', 'icon', 'left'}])."""
        x0, y0, x1, y1 = self.p['rect']
        sx = self.p['pitch'] / 25
        c = cut(x0, y0, 247 + 8 + 12 * 25, 24)
        act, new = [], []
        for i in range(self.p['groups']):
            f = self.left(c[:, 25 * i:25 * i + 22])
            if f is not None:
                act.append(i)
        dx = round((self.p['dynamic_x'] - x0) / sx)
        now = {}
        for i in range(12):
            q = c[:, dx + 25 * i:dx + 25 * i + 22]
            if q.shape[1] < 22:
                break
            f = self.left(q)
            if f is None:
                if q.max(axis=2).std() < 14:                         # plain panel: the list ends here
                    break
                continue
            k = self.looks.id(q[2:18, 2:20])
            if k:
                now[k] = max(f, now.get(k, 0))
        for k, f in now.items():
            before, when = self.icon.get(k, (0., -9.))
            if f > .4 and f > (before if t - when < 3 else 0.) + .2:  # the line starts full; a short line is an old cooldown
                new.append({'t': round(t, 2), 'icon': k, 'left': round(f, 2)})
            self.icon[k] = f, t
        return act, new


def moving_pictures(events: list[dict], looks: dict[str, list[np.ndarray]], quick: float = 4., times: int = 4) -> list[dict]:
    """Remove "changes" to an unknown picture and those of one animated item: two similar pictures that come back again and again after a
    short time.  Nobody changes the backpack like that, so its pictures can be different.  Only earlier changes are asked, so the first few of an
    animated item stay."""
    out = []
    for k in WORN:
        back, total, before = Counter(), Counter(), None
        same: dict[frozenset, bool] = {}
        for e in sorted((e for e in events if e['slot'] == k and e['from'] and e['to'] and e['from'] != e['to']), key=lambda e: e.get('known', e['t'])):
            p = frozenset((e['from'], e['to']))
            total[p] += 1
            if before and before['from'] == e['to'] and e['t'] - before['t'] < quick:
                back[frozenset((before['from'], before['to']))] += 1
            before = e
            if back[p] >= times and back[p] >= .6 * total[p] and max(p) <= len(looks[k]):
                if p not in same:
                    i, j = p
                    x, y = (looks[k][n - 1].astype(np.float32) for n in (i, j))
                    same[p] = k == 'backpack' or bool((np.abs(x - y).max(axis=2) > 40).mean() < .3)
                if same[p]:
                    continue
            out.append(e)
    return sorted(out, key=lambda e: e['t'])


def name_icons(new: list[dict], casts: list[tuple[float, str]], window: float = .8) -> dict[int, tuple[str, int, int]]:
    """Icon number -> (spell words, times together, times of the icon): the spell text that appears together with the icon."""
    seen = defaultdict(list)
    for o in new:
        seen[o['icon']].append(o['t'])
    total = Counter(w for _, w in casts)
    out = {}
    for k, T in seen.items():
        c = Counter()
        for t in T:
            for w in {w for a, w in casts if -window <= a - t <= window}:
                c[w] += 1
        if c:
            w, n = max(c.items(), key=lambda o: o[1] ** 2 / (len(T) * total[o[0]]))
            if n >= 2 and n >= .5 * len(T):
                out[k] = (w, n, len(T))
    return out
