"""Calibration: where every part of the client is in one video.

``calibrate`` needs a few dozen frames.  The result is a :class:`Layout`, saved as JSON that a person can correct by hand:
positions are video pixels, a part that was not found has ``"found": false``."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

import cv2
import numpy as np

from . import anchors as an
from . import boxes as bx
from . import lists, vitals
from .font import Font, default_font
from .gamerect import COLS, ROWS_T, Search
from .names import read_pictures
from .text import Scale, glyphs, native, read_line

VERSION = 1
PANEL_LEFT, PANEL_W, CLOSE_X = 19, 175, 146                          # client pixels from the pen start of the title
PARTS = ('game_window', 'minimap', 'equipment', 'hp', 'mana', 'action_bars', 'cooldowns', 'party_list', 'battle_list',
         'chat', 'panels')


@dataclass
class Layout:
    width: int
    height: int
    scale: Scale
    parts: dict = field(default_factory=dict)
    start: float = 0.0
    end: float | None = None
    anchors: list = field(default_factory=list)
    notes: list = field(default_factory=list)

    # -- access ---------------------------------------------------------------------------------------------------
    def has(self, part: str) -> bool:
        return bool(self.parts.get(part, {}).get('found'))

    def rect(self, part: str) -> tuple[float, float, float, float] | None:
        """(x0, y0, x1, y1) in video pixels, x1 and y1 exclusive."""
        p = self.parts.get(part, {})
        return tuple(p['rect']) if p.get('found') else None

    @property
    def tile(self) -> tuple[float, float]:
        x0, y0, x1, y1 = self.rect('game_window')
        return (x1 - x0) / COLS, (y1 - y0) / ROWS_T

    def client(self, x: float, y: float) -> tuple[int, int]:
        """Video pixel -> client pixel of the resampled frame."""
        return round((x + .5) / self.scale.x - .5), round((y + .5) / self.scale.y - .5)

    # -- file -----------------------------------------------------------------------------------------------------
    def as_dict(self) -> dict:
        return {'version': VERSION, 'video': {'width': self.width, 'height': self.height}, 'start': self.start, 'end': self.end,
                'scale': {'x': self.scale.x, 'y': self.scale.y, 'blur': self.scale.blur}, 'parts': self.parts,
                'anchors': self.anchors, 'notes': self.notes}

    @classmethod
    def from_dict(cls, d: dict) -> 'Layout':
        if d.get('version') != VERSION:
            raise ValueError(f"layout version {d.get('version')} is not supported (expected {VERSION})")
        return cls(d['video']['width'], d['video']['height'], Scale(**d['scale']), d['parts'], d.get('start', 0.0), d.get('end'),
                   d.get('anchors', []), d.get('notes', []))


def save(layouts: list[Layout], path: str) -> None:
    with open(path, 'w', encoding='utf-8') as f:
        json.dump({'layouts': [o.as_dict() for o in layouts]}, f, ensure_ascii=False, indent=1)


def load(path: str) -> list[Layout]:
    with open(path, encoding='utf-8') as f:
        d = json.load(f)
    return [Layout.from_dict(o) for o in d['layouts']]


# -- detection ----------------------------------------------------------------------------------------------------------

def median(quads: list[np.ndarray]) -> np.ndarray:
    H = quads[0].shape[0]
    return np.concatenate([np.median(np.stack([q[y:y + 90] for q in quads]), axis=0).astype(np.uint8) for y in range(0, H, 90)])


def _slots_score(still: np.ndarray, sc: Scale) -> float:
    """How well the equipment slots fit at this scale: they are 142 pixels high, so they show a stretch better than text."""
    v = native(still, sc, 0, 0, int(still.shape[1] / sc.x), int(still.shape[0] / sc.y)).max(axis=2)
    g = bx.find_group(v, bx.EQUIPMENT, .3)
    return g[0][2] if g else .3


def _scale(still: np.ndarray, font: Font, ratio: float, rect) -> tuple[Scale | None, float, float]:
    """(scale, score, ratio).  When the game window looks stretched, the unstretched scale is tried too."""
    sc, n, note = an.find_scale(still, font, ratio, rect)
    if sc is None and note:                                          # few titles, many overlays: ask the equipment slots too
        E = {round(e + d, 4) for e in sorted(note, key=note.get)[-8:] for d in (-.008, -.004, 0., .004, .008)}
        s, e = max((_slots_score(still, Scale(e, e * ratio)), e) for e in E)
        if s > .75:
            sc = Scale(e, e * ratio)
    if ratio != 1.0:
        s1, n1, _ = an.find_scale(still, font, 1.0, rect)
        if s1 is not None and (sc is None or n1 + _slots_score(still, s1) >= n + _slots_score(still, sc) - .01):
            return s1, n1, 1.0
    return sc, n, ratio


def _part(rect, conf, **more) -> dict:
    return {'found': True, 'rect': [round(float(v), 2) for v in rect], 'confidence': round(float(conf), 3), **more}


def missing(why: str) -> dict:
    return {'found': False, 'reason': why}


def _panels(gray: np.ndarray, gl, found: list[tuple[str, int, int, float]], blocked) -> list[dict]:
    """Every panel with a close button, also the ones with unknown titles (containers).  Client pixels."""
    P = [gray[y - 13:y + 4, x + CLOSE_X - 9:x + CLOSE_X + 8] for _, x, y, _ in found if y >= 13]
    P = [p for p in P if p.shape == (17, 17)]
    out = {(x, y): (t, s) for t, x, y, s in found}
    if len(P) >= 2:
        t = np.median(np.stack(P), axis=0).astype(np.uint8)
        # the template must be shared by the known titles, or the guess of its place is wrong
        ok = [float(cv2.matchTemplate(p, t[2:-2, 2:-2], cv2.TM_CCOEFF_NORMED).max()) for p in P]
        if np.median(ok) > .75:
            r = cv2.matchTemplate(gray, t[2:-2, 2:-2], cv2.TM_CCOEFF_NORMED)
            for x, y in list(out):                                  # the same words can also be inside a panel
                c = r[max(0, y - 13):y - 8, max(0, x + CLOSE_X - 9):x + CLOSE_X - 4]
                if c.size and c.max() < .6:
                    del out[(x, y)]
            pk = (r > .78) & (r >= cv2.dilate(r, np.ones((13, 13))))
            for y, x in sorted(np.argwhere(pk).tolist(), key=lambda p: -r[p[0], p[1]]):       # the other buttons look alike
                x, y = int(x) - 2 + 9 - CLOSE_X, int(y) - 2 + 13
                bx0, by0, bx1, by1 = blocked
                if x < 0 or (bx0 - 20 < x + 60 < bx1 and by0 < y < by1):
                    continue
                if any(abs(x - a) < 60 and abs(y - b) < 7 for a, b in out):
                    continue
                top = max(0, y - 12)                                 # a panel can touch the upper side of the video
                o = read_line(gray[top:y + 5, max(0, x - 3):x + 105], y - top, gl)
                out[(x, y)] = (o.text.strip() if o and o.conf > .6 else '', round(float(r[max(0, y - 11)][min(r.shape[1] - 1, x + CLOSE_X - 7)]), 3))
    H, W = gray.shape
    L = [{'title': t, 'x': x, 'y': y, 'score': s} for (x, y), (t, s) in out.items()]
    for p in L:
        below = [q['y'] - 13 for q in L if abs(q['x'] - p['x']) < 60 and q['y'] > p['y'] + 8]
        p['box'] = (max(0, p['x'] - PANEL_LEFT), max(0, p['y'] - 13), min(W, p['x'] - PANEL_LEFT + PANEL_W), min(below + [H]))
    return sorted(L, key=lambda p: (p['x'] // 40, p['y']))


def _health_rows(frames: list[np.ndarray], box) -> tuple[float, float]:
    """Mean number of health bars and of mana bars in a list panel (bars start 26 pixels from the left side)."""
    x0, y0, x1, y1 = box
    a = b = 0
    for q in frames:
        c = q[y0 + 20:y1, x0 + 26:x0 + 40]
        if c.shape[0] < 20 or c.shape[1] < 14:
            return 0., 0.
        h, m = (k.mean(1) > .4 for k in vitals.masks(c))
        d = np.diff(np.concatenate([[0], h.astype(int), [0]]))
        a += sum(1 <= e - s <= 4 for s, e in zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]))
        d = np.diff(np.concatenate([[0], m.astype(int), [0]]))
        b += sum(2 <= e - s <= 5 for s, e in zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]))
    return a / len(frames), b / len(frames)


def _has_names(frames: list[np.ndarray], box, gl) -> bool:
    """Is there a name over most of the bars?  Pictures of items in a container have lines that look like health bars."""
    x0, y0, x1, y1 = box
    C = [q[y0:y1, x0:x1] for q in frames]
    P = [p for c in C for p in lists.name_pictures(c)]
    if gl.scale.blur > .5:                                           # a single line is not readable: use averages
        T = read_pictures(P, gl).items()
    else:
        T = [(r['name'], 1) for c in C for r in lists.rows(c, gl)]
    word = lambda t: re.fullmatch(r"[A-Za-z][a-z]{2,}([ '-][A-Za-z]?[a-z]*)*[-. ]*", t) and len(set(t.lower())) >= 4 and set(t.lower()) & set('aeiouy')
    return sum(n for t, n in T if word(t)) >= max(3, .6 * len(P))


def _chain(r: np.ndarray, start: tuple[int, int], axis: int, weak: float = .2, misses: int = 3) -> list[tuple[int, int]]:
    """Follow a bar from a sure slot in both directions.  The slots are 36 pixels apart, but the client puts a few more
    pixels at some places to fill the width of the bar.  ``r``: score of a slot corner at (y - 2, x - 2)."""
    H, W = r.shape

    def step(p: tuple[int, int], sign: int):
        out, n = [], 0
        while n <= misses:
            best = None
            for d in (36, 37, 38, 39, 40, 35):
                for e in (0, -1, 1):
                    q = (p[0] + sign * d, p[1] + e) if axis == 1 else (p[0] + e, p[1] + sign * d)
                    x, y = q[0] - 2, q[1] - 2
                    if 0 <= x < W and 0 <= y < H:
                        v = float(r[y, x]) - .012 * abs(d - 36) - .02 * abs(e)
                        if best is None or v > best[0]:
                            best = v, q
            if best is None:
                break
            hit = best[0] > weak
            p = best[1] if hit else ((p[0] + sign * 36, p[1]) if axis == 1 else (p[0], p[1] + sign * 36))
            n = 0 if hit else n + 1
            out.append(p)
        return out[:len(out) - n]

    S = step(start, -1)[::-1] + [start] + step(start, 1)
    good = [i for i, (x, y) in enumerate(S) if 2 <= x < W and 2 <= y < H and r[y - 2, x - 2] > 1.7 * weak]      # the ends must be sure
    return S[good[0]:good[-1] + 1] if good else []


def _slot_bars(E: np.ndarray, blocked, columns: list[tuple[int, int]], thr: float = .42) -> list[dict]:
    """Rows and columns of action bar slots (34 x 34, every 36 pixels). ``E``: line image, ``columns``: x ranges of the panels."""
    t = np.zeros((38, 38), np.float32)
    t[2, 2:36] = t[35, 2:36] = t[2:36, 2] = t[2:36, 35] = 1
    t[1, 1:37] = t[36, 1:37] = t[1:37, 1] = t[1:37, 36] = -1
    if min(E.shape) < 38:
        return []
    r = cv2.matchTemplate(E, t, cv2.TM_CCORR) / float(np.abs(t).sum())
    if blocked:
        x0, y0, x1, y1 = blocked
        r[max(0, y0 - 30):y1 - 4, max(0, x0 - 30):x1 - 4] = 0
    for a, b in columns:
        r[:, max(0, a - 6):b - 24] = 0
    pk = np.argwhere((r > thr) & (r >= cv2.dilate(r, np.ones((21, 21))))) + 2          # (y, x) of the slot corner
    out = []
    for axis in (1, 0):                                             # 1: horizontal bars, 0: vertical bars
        left = {tuple(int(v) for v in p) for p in pk}
        while left:
            best, most = None, 0
            for p in left:
                g = [q for q in left if abs(q[1 - axis] - p[1 - axis]) <= 1 and abs((q[axis] - p[axis] + 18) % 36 - 18) <= 1]
                n = len({round((q[axis] - p[axis]) / 36) for q in g})   # slots, not points: equal neighbours on a smooth picture are one slot
                if n > most:
                    best, most = g, n
            if most < 6:
                break
            left -= set(best)
            s = sorted(q[axis] for q in best)
            cut = [0] + [i + 1 for i in range(len(s) - 1) if s[i + 1] - s[i] > 5 * 36 + 4] + [len(s)]       # a long gap ends the bar
            i = max(range(len(cut) - 1), key=lambda i: cut[i + 1] - cut[i])
            s = s[cut[i]:cut[i + 1]]
            if len(s) < 6:
                continue
            n = round((s[-1] - s[0]) / 36) + 1
            if len(s) < .3 * n:
                continue
            S = _chain(r, max(((q[1], q[0]) for q in best), key=lambda c: r[c[1] - 2, c[0] - 2]), axis)
            left -= {(y + j, x + i) for x, y in S for i in range(-3, 4) for j in range(-3, 4)}
            if len(S) < 6:
                continue
            conf = float(np.mean([r[max(0, y - 3):y, max(0, x - 3):x].max(initial=0) for x, y in S]))
            out.append({'horizontal': axis == 1, 'slots': S, 'score': conf, 'n': most})
    # bars come in groups: a neighbour with weak frames (empty slots) is accepted when most of its slots show something
    at = lambda x, y: float(r[max(0, y - 3):max(0, y), max(0, x - 3):max(0, x)].max(initial=0))
    for b in list(out):
        for k in (-72, -36, 36, 72):
            S = [(x, y + k) if b['horizontal'] else (x + k, y) for x, y in b['slots']]
            v = [at(x, y) for x, y in S]
            if min(min(p) for p in S) >= 0 and np.mean(np.array(v) > .22) > .6:
                out.append({'horizontal': b['horizontal'], 'slots': S, 'score': float(np.mean(v)), 'n': 0})
    # a slot belongs to one bar only: the bar with more slots wins
    out.sort(key=lambda b: (-b['n'], -b['score']))
    used, keep = [], []
    for b in out:
        S = [(x, y) for x, y in b['slots'] if not any(abs(x - a) < 30 and abs(y - c) < 30 for a, c in used)]
        if len(S) >= 4 and len(S) >= .5 * len(b['slots']):
            used += S
            keep.append(dict(b, slots=S))
    return keep


def _cooldown_row(E: np.ndarray, gray: np.ndarray, blocked: list, bars: list[dict], sides: list[int]) -> dict | None:
    """Ten group icons, 22 pixels wide every 25, and then the icons of the spells that are cooling down.  ``blocked``:
    places of other parts, where the row cannot be."""
    H, W = E.shape
    E = E.copy()
    for x0, y0, x1, y1 in blocked:
        E[max(0, y0):max(0, y1), max(0, x0):max(0, x1)] = 0

    def pictures(x: int, y: int) -> float:
        """Part of the ten places that hold a picture (0..1): an icon has much texture, a panel or a bar has little."""
        c = [gray[y + 4:y + 19, x + 25 * i + 3:x + 25 * i + 20] for i in range(-6, 16)]
        c = np.array([min(1., float(p.std(0).mean()) / 9.) if p.shape == (15, 17) else 0. for p in c])
        return float(max(c[k:k + 10].mean() for k in range(0, 13)))
    best = None
    for h in (23, 24):
        one = np.zeros((h + 4, 26), np.float32)
        one[2:2 + h, 2] = one[2:2 + h, 23] = 1
        one[2, 2:24] = one[1 + h, 2:24] = 1
        one[2:2 + h, 1] = one[2:2 + h, 24] = -1
        r = cv2.matchTemplate(E, one, cv2.TM_CCORR) / float(np.abs(one).sum())
        if r.shape[1] < 260:
            continue
        for b in bars:                                               # the slots look the same: do not count them
            for x, y in b['slots']:
                r[max(0, y - 8):y + 30, max(0, x - 8):x + 30] = np.minimum(r[max(0, y - 8):y + 30, max(0, x - 8):x + 30], 0)
        s = np.stack([r[:, 25 * i:r.shape[1] - 225 + 25 * i] for i in range(10)])
        m = np.clip(s, -.1, .7).mean(0)
        for _ in range(8):
            _, v, _, (px, py) = cv2.minMaxLoc(m)
            if v < .3:
                break
            k = v * (.3 + .7 * pictures(px + 2, py + 2))
            if best is None or k > best[0]:
                best = (k, px, py, h, r, v)
            m[max(0, py - 6):py + 7, max(0, px - 130):px + 130] = -1
    if best is None or best[5] < .34:                                # weaker rows were other things in the calibration videos
        return None
    _, px, py, h, r, v = best
    row = r[max(0, py - 1):py + 2].max(0)
    # the comb also fits when it is moved by whole icons: the right place starts at the first icon, and the dynamic icons
    # start 255 pixels after it
    g = lambda x: float(np.clip(row[max(0, x - 1):x + 2].max(initial=0), 0, .7)) if 0 <= x < len(row) else 0.
    c = []
    for k in range(-12, 5):
        x = px + 25 * k
        for d in (0, 5, -5):
            z = x + d
            if z < 0:
                continue
            c.append((sum(g(z + 25 * i) for i in range(10)) + .5 * g(z + 255) - 1.2 * g(z - 25) - .8 * g(z + 250) * (g(z + 255) < g(z + 250))
                     + .8 * any(1 <= z + 2 - a <= 12 for a in sides), z))
    s, x = max(c)
    # exact column: between two icons are five columns without texture, and the picture (20 columns) starts after them
    p = gray[py + 5:py + 20]
    rough = np.array([float(np.median([p[:, j].std() for j in range(x + 2 + d, min(W, x + 252 + d), 25) if j >= 0] or [99.])) for d in range(-13, 13)])
    d = min(range(-7, 8), key=lambda d: float(rough[d + 8:d + 13].sum()) + .01 * abs(d))
    x += d - 1                                                       # one column of the frame belongs to the cell
    # exact row: plain rows, 20 rows of pictures, plain rows
    rows = np.array([float(np.median([p.std() for i in range(10) if len(p := gray[j, x + 25 * i + 5:x + 25 * i + 22]) == 17] or [0.])) if 0 <= j < H else 0.
                  for j in range(py - 8, py + 38)])
    rows = np.minimum(rows, 9.)
    c = {e: float(rows[8 + e:10 + e].mean() + rows[34 + e:36 + e].mean() - rows[13 + e:29 + e].mean()) for e in range(-8, 3)}
    low = [e for e in c if c[e] < min(c.values()) + .8]
    py += 0 if c[0] < min(c.values()) + 1.5 else int(np.median(low))
    return {'x': x + 2, 'y': py + 2, 'h': h, 'score': min(1., v / .45), 'groups': 10, 'dynamic_x': x + 257}


def calibrate(quads: list[np.ndarray], font: Font | None = None) -> Layout:
    """Find every part from frames spread over the video.  Frames with another screen (menus, scenes) are ignored."""
    font = font or default_font()
    H, W = quads[0].shape[:2]
    S = Search(quads)
    use = [quads[i] for i in S.keep]
    still = median(use)
    lay = Layout(W, H, Scale(1.0, 1.0))
    P = lay.parts
    g = S.find()
    rect = g['rect'] if g and g['score'] > .45 else None
    ratio = 1.0
    if rect:
        ratio = (rect[3] - rect[1] + 1) / (rect[2] - rect[0] + 1) * COLS / ROWS_T
        ratio = 1.0 if abs(ratio - 1) < .012 else ratio
    sc, n, ratio = _scale(still, font, ratio, rect)
    if sc is None:
        lay.notes.append('no client panel title was found: the interface scale is unknown')
        for k in PARTS:
            P[k] = missing('interface scale unknown')
        if rect:
            P['game_window'] = _part((rect[0], rect[1], rect[2] + 1, rect[3] + 1), g['score'])
        return lay
    g = S.find(ratio) or g
    rect = g['rect'] if g and g['score'] > .45 else None
    T = an.find_titles(still, font, sc, rect)
    sc, _ = an.refine_scale(still, font, sc, T)
    T = an.find_titles(still, font, sc, rect)
    sc = Scale(round(sc.x, 5), round(sc.y, 5), round(an.measure_blur(still, font, sc, T), 3))
    lay.scale = sc
    gl = glyphs(sc, font.path)
    if rect:
        P['game_window'] = _part(S.refine(rect, ratio), g['score'], tiles=[COLS, ROWS_T])
    else:
        P['game_window'] = missing('no moving 15 x 11 rectangle with a still border')

    # from here everything is measured on frames at client scale
    cw, ch = int(W / sc.x), int(H / sc.y)
    step = max(1, len(use) // 10)
    N = [native(q, sc, 0, 0, cw, ch) for q in use[::step][:10]]
    col = native(still, sc, 0, 0, cw, ch)
    gray = col.max(axis=2)
    blocked = (0, 0, 0, 0)
    if rect:
        a, b, c, d = P['game_window']['rect']
        blocked = (int(a / sc.x), int(b / sc.y), int(np.ceil(c / sc.x)), int(np.ceil(d / sc.y)))
    vid = lambda x0, y0, x1, y1: (x0 * sc.x, y0 * sc.y, x1 * sc.x, y1 * sc.y)

    known = [(o.text, round((o.x + .5) / sc.x - .5), round((o.y + .5) / sc.y - .5), o.score) for o in T]
    lay.anchors = [{'text': t, 'x': x, 'y': y, 'score': s} for t, x, y, s in known]
    panels = _panels(gray, gl, [k for k in known if k[0] not in an.TABS], blocked)
    P['panels'] = {'found': bool(panels), 'items': [{'title': p['title'], 'rect': [round(v, 1) for v in vid(*p['box'])],
                                                     'confidence': p['score']} for p in panels]}
    if not panels:
        P['panels']['reason'] = 'no panel title was found'
    q = [p for p in panels if p['title'] == 'Party List' and p['box'][3] - p['box'][1] > 40]
    P['party_list'] = _part(vid(*q[0]['box']), q[0]['score']) if q else missing('no open panel with this title')
    # the battle list can have any name: it is the panel with health bars and without mana bars
    q = []
    for p in panels:
        if p['box'][3] - p['box'][1] > 40 and p['title'] not in set(an.TITLES) - {'Battle List', 'Monsters', 'Players'}:
            h, m = _health_rows(N, p['box'])
            named = p['title'] == 'Battle List'
            if named or (h > .8 and (p['title'] in ('Monsters', 'Players') or m < .3 * h) and _has_names(N, p['box'], gl)):
                q.append((min(h, 6) + 2 * named, p))
    q.sort(key=lambda o: -o[0])
    P['battle_list'] = _part(vid(*q[0][1]['box']), q[0][1]['score'], title=q[0][1]['title'],
                             more=[[round(v, 1) for v in vid(*p['box'])] for _, p in q[1:]]) if q else missing('no list with health bars was found')

    # equipment, minimap
    E = bx.find_group(gray, bx.EQUIPMENT, .5, 3)
    E = [e for e in E if not (blocked[0] < e[0] + 50 < blocked[2] and blocked[1] < e[1] + 60 < blocked[3])]
    eq = E[0] if E else None
    P['equipment'] = _part(vid(eq[0], eq[1], eq[0] + 108, eq[1] + 142), eq[2]) if eq else missing('the slot group was not found')
    mm = bx.find_minimap(gray, N, eq[0] if eq else None, below=eq[1] if eq else None)
    if mm and sc.blur > .3:
        mm = *bx.soft_corner(np.median(N, axis=0).max(2), mm[0], mm[1], sc.blur), mm[2]
    P['minimap'] = _part(vid(mm[0], mm[1], mm[0] + 106, mm[1] + 109), mm[2]) if mm else missing('the map picture was not found')

    # own hit points and mana
    pairs = vitals.find(N, [blocked])
    v = vitals.choose(N, pairs, gl)
    if v and v['conf'] >= .4:
        same = {k: v[k] for k in ('style', 'mirror', 'numbers')}
        for k in ('hp', 'mana'):
            x, y, w, h = v[k]
            P[k] = _part(vid(x, y, x + w, y + h), v['conf'], base=v.get(k + '_base'), **same)
    else:
        for k in ('hp', 'mana'):
            P[k] = missing('no pair of hit point and mana bars outside the game window')
    if any(p['title'] == 'Skills' for p in panels):
        P['skills'] = _part(vid(*[p for p in panels if p['title'] == 'Skills'][0]['box']), 1.0)
    else:
        P['skills'] = missing('no open panel with this title')

    # action bars and cooldown icons
    L = bx.lines(gray, 12)
    cols = sorted({(p['box'][0], p['box'][2]) for p in panels}) + ([(eq[0] - 8, eq[0] + 150)] if eq else [])
    bars = _slot_bars(L, blocked, cols, .42 - .17 * min(1., max(0., (sc.blur - .3) / .45)))            # soft video: weak frames
    B = [blocked] + [p['box'] for p in panels]
    B += [tuple(int(round(v / k)) for v, k in zip(P[n]['rect'], (sc.x, sc.y) * 2)) for n in ('hp', 'mana', 'equipment', 'minimap') if P[n]['found']]
    B += [(k[1] - 20, k[2] - 9, k[1] + 90, k[2] + 5) for k in known if k[0] in an.TABS]
    B += [(o[k][0] - 4, o[k][1] - 4, o[k][0] + o[k][2] + 4, o[k][1] + o[k][3] + 4) for o in pairs for k in ('hp', 'mana')]
    cd = _cooldown_row(L, gray, B, [b for b in bars if b['score'] > .36], [0] + sorted({p['box'][2] for p in panels}))
    P['cooldowns'] = _part(vid(cd['x'], cd['y'], cd['x'] + 247, cd['y'] + cd['h']), cd['score'], pitch=round(25 * sc.x, 3),
                           groups=10, dynamic_x=round(cd['dynamic_x'] * sc.x, 1)) if cd else missing('no row of cooldown icons was found')
    if cd:                                                           # icons are not slots
        bars = [b for b in bars if not any(cd['x'] - 30 < x < cd['x'] + 260 and cd['y'] - 24 < y < cd['y'] + 20 for x, y in b['slots'])]
    P['action_bars'] = {'found': bool(bars), 'slot': [round(34 * sc.x, 2), round(34 * sc.y, 2)], 'bars': [
        {'horizontal': b['horizontal'], 'confidence': round(min(1., b['score'] / .6), 3),
         'slots': [[round(x * sc.x, 1), round(y * sc.y, 1)] for x, y in b['slots']]} for b in bars]}
    if not bars:
        P['action_bars']['reason'] = 'no row of slots was found'

    # chat: under the tabs
    tabs = [k for k in known if k[0] in an.TABS and k[1] < cw - 200]
    rows = sorted({k[2] for k in tabs})
    y = 0
    if tabs:
        y = max(rows, key=lambda r: sum(k[3] * len(k[0]) for k in tabs if abs(k[2] - r) < 4))
    tabs = [k for k in tabs if abs(k[2] - y) < 4]
    if len(tabs) > 1 or any(k[0] != 'Loot' for k in tabs):
        xs = [k[1] for k in tabs]
        x0 = max([p['box'][2] for p in panels if p['box'][2] <= min(xs) and p['box'][3] > y] + [0])
        x1 = min([p['box'][0] for p in panels if p['box'][0] > max(xs) and p['box'][3] > y] + ([eq[0] - 8] if eq and eq[0] > max(xs) else []) + [cw])
        P['chat'] = _part(vid(x0 + 4, y + 11, x1 - 14, ch - 1), min(1., .5 + .17 * len(xs)), tabs=[k[0] for k in tabs]) \
            if ch - y > 40 and x1 - x0 > 200 else missing('the chat is closed')
    else:
        P['chat'] = missing('no chat tab was found')
    return lay


def check(q: np.ndarray, lay: Layout, font: Font | None = None) -> float:
    """0..1: part of the panel titles that are still in their place in this frame."""
    font = font or default_font()
    A = [a for a in lay.anchors if len(a['text']) > 4]
    if not A:
        return 1.0
    ok = 0
    for a in A:
        m = np.pad(font.mask(a['text']), 1)
        c = native(q, lay.scale, a['x'] * lay.scale.x - 3 * lay.scale.x, (a['y'] - 13) * lay.scale.y, m.shape[1] + 4, m.shape[0] + 4)
        c = c.max(axis=2).astype(np.float32)
        ok += float(cv2.matchTemplate(c, m, cv2.TM_CCOEFF_NORMED).max()) > .55
    return ok / len(A)


COLOURS = {'game_window': (0, 255, 255), 'minimap': (255, 0, 255), 'equipment': (0, 165, 255), 'hp': (0, 0, 255), 'mana': (255, 80, 0),
           'cooldowns': (255, 255, 0), 'party_list': (0, 255, 0), 'battle_list': (0, 200, 120), 'chat': (200, 200, 200)}


def preview(q: np.ndarray, lay: Layout) -> np.ndarray:
    """The frame with every part drawn on it, to check the calibration with one look."""
    q = q.copy()
    for p in lay.parts.get('panels', {}).get('items', []):
        x0, y0, x1, y1 = (int(round(v)) for v in p['rect'])
        cv2.rectangle(q, (x0, y0), (x1 - 1, y1 - 1), (120, 120, 255), 1)
    for b in lay.parts.get('action_bars', {}).get('bars', []):
        w, h = lay.parts['action_bars']['slot']
        for x, y in b['slots']:
            cv2.rectangle(q, (int(round(x)), int(round(y))), (int(round(x + w)) - 1, int(round(y + h)) - 1), (255, 255, 255), 1)
    for k, c in COLOURS.items():
        r = lay.rect(k)
        if r is None:
            continue
        x0, y0, x1, y1 = (int(round(v)) for v in r)
        cv2.rectangle(q, (x0, y0), (x1 - 1, y1 - 1), c, 2)
        cv2.putText(q, k, (x0 + 3, y0 + 14), cv2.FONT_HERSHEY_SIMPLEX, .45, (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(q, k, (x0 + 3, y0 + 14), cv2.FONT_HERSHEY_SIMPLEX, .45, c, 1, cv2.LINE_AA)
        if k == 'game_window':
            tw, th = lay.tile
            for i in range(1, COLS):
                cv2.line(q, (int(r[0] + i * tw), y0), (int(r[0] + i * tw), y1), (0, 90, 90), 1)
            for i in range(1, ROWS_T):
                cv2.line(q, (x0, int(r[1] + i * th)), (x1, int(r[1] + i * th)), (0, 90, 90), 1)
    return q
