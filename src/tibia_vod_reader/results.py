"""What each action did: the tiles of a spell, the creatures on them, and who of them lost health or got a number right after it.

Two answers stand side by side.  ``in_area`` comes from places: the creatures on the tiles of the spell.  ``struck`` comes from evidence: those whose bar
fell, over whom a number appeared, or who were gone right after it.  A bar is only some 27 pixels wide, so a weak hit moves it by one pixel or by none, and a bar that fell can be the work
of somebody else: neither answer is a list of hits.  Everything here works on the finished records of one part of a video, not on pictures."""
from __future__ import annotations

import math
from bisect import bisect_left, bisect_right
from importlib import resources
from typing import NamedTuple

from .spells import parts, spell_table

DIRS = 'nesw'
FELL = 2.                                                            # percent: the bar has steps of 3 to 4
OLD = 1.1                                                            # seconds between two pictures that can still be compared
WAIT, WAIT_NUMBERS = 1.1, 1.7                                        # seconds after the words until a result is complete: a number is there for 1.1 s
DYING = 12.                                                          # percent: a creature that disappears with less is dead, not hidden
MORTAL = 50.                                                         # percent: a creature with more that disappears was lost by the reader, as often outside of an area as inside
TOGETHER = .5                                                        # casts of two players that are so close cannot be told apart by the bars
LEAST = .5                                                           # up to this confidence nothing is named
SAME = .8                                                            # one spell takes about the same from all creatures of one kind: the least part of the others' value
VIEW = 7, 5                                                          # tiles that the picture shows on each side of the own character
ELEMENTS = {'flam': 'fire', 'frigo': 'ice', 'vis': 'energy', 'tera': 'earth', 'san': 'holy'}
EARLY = .125                                                         # a number was born so many seconds before its first picture, when nothing else is known
Tile = tuple[int, int]


class Area(NamedTuple):
    place: str                                                       # self, target, front, one or chain: see data/areas.txt
    tiles: frozenset[Tile]                                           # from the caster or the target; ``front``: when he looks to the north
    wide: frozenset[Tile] | None                                     # the same with the perk of the Wheel of Destiny
    range: int
    targets: int
    jump: int
    element: str | None


def _shape(rows: str, front: bool) -> frozenset[Tile]:
    a, b = ([int(k) for k in part.split()] for part in (rows + '-').split('-')[:2])
    block = lambda W, top: {(x, y + top) for y, n in enumerate(W) for x in range(-(n // 2), n // 2 + 1) if n}
    return frozenset((x, -y) for x, y in block(a, 0)) if front else frozenset(block(a, -(len(a) // 2)) - block(b, -(len(b) // 2)))


def areas(path: str | None = None) -> dict[str, Area]:
    """Words of a spell or name of a rune -> area."""
    t = open(path, encoding='utf-8').read() if path else resources.files(__package__).joinpath('data/areas.txt').read_text('utf-8')
    out = {}
    for l in t.splitlines():
        if l.strip() and not l.startswith('#'):
            w, place, rows, more = ([p.strip() for p in l.split('\t')] + [''] * 4)[:4]
            m = dict(p.split('=', 1) for p in more.split())
            wide = _shape(m['wide'].replace(',', ' '), place == 'front') if 'wide' in m else None
            element = m.get('element') or next((e for k, e in ELEMENTS.items() if k in w.split()), None)
            out[w] = Area(place, _shape(rows, place == 'front'), wide, int(m.get('range', 7)), int(m.get('targets', 1)), int(m.get('jump', 0)), element)
    return out


def rune_name(item: str | None, table: dict[str, Area]) -> str | None:
    """The item of a "Using one of ..." message -> name of the rune as the table writes it, or None when it is no rune."""
    n = str(item).lower().strip()
    n = n if n in table else n.removesuffix('s')
    return n if n in table or n.endswith(' rune') else None


def turned(tiles: frozenset[Tile], d: str) -> frozenset[Tile]:
    """Tiles of somebody who looks to the north -> to ``d``."""
    for _ in range(DIRS.index(d)):
        tiles = frozenset((-y, x) for x, y in tiles)
    return tiles


def shape(name: str, d: str | None = None, wide: bool = False, table: dict[str, Area] | None = None) -> list[Tile]:
    """The tiles of a spell or rune counted from the middle of its area (the caster or the target), in the order of ``tiles`` in a ``result``.  Empty when
    they are not known, for spells that jump, and for a spell to the front without its side ``d``."""
    a = (areas() if table is None else table).get(name)
    if a is None or a.place == 'chain' or a.place == 'front' and not d:
        return []
    T = frozenset({(0, 0)}) if a.place == 'one' else a.wide if wide and a.wide else a.tiles
    own = a.place in ('self', 'front') and not name.startswith('exura')              # an attack does not hit the tile of the caster
    return sorted(q for q in (turned(T, d) if a.place == 'front' else T) if q != (0, 0) or not own)


def _far(a: Tile, b: Tile) -> int:
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def _born(n: dict) -> float:
    return n['t'] - (EARLY if n.get('age') is None else n['age'])


def _over(n: dict, x: int, y: int) -> float | None:
    """How far a number is from the place where the numbers of a creature on this tile begin, or None when it is too far.  They begin in the upper part of
    the tile, and a second number of the same tile stands right of the first."""
    if n.get('x') is not None:                                       # the reader found the tile itself
        d = _far((n['x'], n['y']), (x, y))
        return d + abs(n['x'] - x) / 10 if d <= 1 else None
    dx, dy = n['at'][0] - x, n['at'][1] - (y - .15)
    return math.hypot(max(0., dx - .3) if dx > 0 else dx, dy) if -.7 <= dx <= 1.3 and abs(dy) <= .7 else None


class _Seen(NamedTuple):
    """A creature around a cast.  The place is counted from the own character in the picture with the words."""
    id: int
    x: int
    y: int
    hp0: float | None
    hp1: float | None
    name: str | None = None
    gone: bool = False                                               # weak right before the words, and in no picture from then on
    value: int | None = None                                         # points of the number over it

    @property
    def fell(self) -> bool | None:
        return None if self.hp0 is None or self.hp1 is None else self.hp0 - self.hp1 >= FELL

    @property
    def by(self) -> str | None:
        """What shows that it was hit."""
        return 'number' if self.value is not None else 'bar' if self.fell else 'gone' if self.gone else None

    @property
    def hit(self) -> bool | None:
        return True if self.by else self.fell

    def row(self) -> dict:
        return {'id': self.id, 'x': self.x, 'y': self.y, 'hp0': self.hp0, 'hp1': self.hp1, 'value': self.value, 'by': self.by}


class _Hunt:
    """The records of one part, by time.  A result is made at one moment, ``end``: what the reader only knows later (``known`` of a record) is not used, so
    no result changes when the video goes on."""

    def __init__(self, rows: list[dict], me: str | None = None):
        self.F = [r for r in rows if r['type'] == 'frame' and 'creatures' in r]
        self.T = [r['t'] for r in self.F]
        self.me = me or next((r.get('me') for r in rows if r['type'] == 'layout'), None)
        self.party = [r for r in rows if r['type'] == 'frame' and r.get('party_list')]
        self.party_t = [r['t'] for r in self.party]
        self.numbers = sorted((r for r in rows if r['type'] == 'number' and r.get('value') is not None and (r.get('at') or r.get('x') is not None)), key=_born)
        self.born = [_born(r) for r in self.numbers]
        self.wait = WAIT_NUMBERS if self.numbers else WAIT
        self.target = [r for r in rows if r['type'] == 'target' and r.get('conf', 1.) >= LEAST]
        self.target_t = [r['t'] for r in self.target]
        self.cuts = [r for r in rows if r['type'] == 'cut']
        self.times: dict[int, list[float]] = {}                      # creature -> pictures that show it
        for f in self.F:
            for c in f['creatures']:
                if c.get('seen', True):
                    self.times.setdefault(c['id'], []).append(f['t'])

    def end(self, r: dict) -> float:
        """When the result of the action ``r`` is complete."""
        return round(max(r.get('known') or 0., r['t'] + self.wait), 2)

    def same(self, i: int, j: int, end: float) -> bool:
        """No cut between two pictures."""
        a, b = sorted((self.T[i], self.T[j]))
        return not any(a < c['t'] - .01 <= b and c.get('known', 0) <= end for c in self.cuts)

    def around(self, t: float, before: float | None, end: float) -> tuple[int | None, int | None]:
        """Pictures (last one before the cast, first one after it)."""
        i = bisect_left(self.T, t - .01)
        j = bisect_right(self.T, before + .01) - 1 if before is not None else i - 1
        i = i if i < len(self.T) and self.T[i] - t <= .3 else None
        return (j if i is not None and 0 <= j and t - self.T[j] <= OLD and self.same(j, i, end) else None), i

    def rows(self, i: int, j: int, end: float) -> dict[int, dict]:
        """Creatures of picture ``j``, places counted as in picture ``i``.  Without labels that only one picture had, and without rows of a creature that
        did not come back: ``seen`` looks for its last sighting itself.  A bar whose name nobody has read yet waits for it (``known``), but its place and
        its health are certain: it counts when two pictures up to ``end`` show it."""
        (X, Y), out = self.shift(i, j), {}
        for c in self.F[j]['creatures']:
            if c.get('known', 0) > end:
                if not c.get('seen', True) or bisect_right(self.times[c['id']], end) < 2:
                    continue
                if c.get('name_from') == 'track':                    # the name came later
                    c = {**c, 'name': None, 'kind': 'unknown'}
            elif c.get('single') or c.get('fill') == 'past':
                continue
            out[c['id']] = {**c, 'x': c['x'] + X, 'y': c['y'] + Y}
        return out

    def shift(self, i: int, j: int) -> Tile:
        """What to add to a place of picture ``j`` to count it as in picture ``i``."""
        a, b = self.F[i].get('track') or {'x': 0, 'y': 0}, self.F[j].get('track') or {'x': 0, 'y': 0}
        return b['x'] - a['x'], b['y'] - a['y']

    def seen(self, b: int | None, i: int, end: float) -> list[_Seen]:
        """Creatures around the cast: those of the picture with the words, and those that are hidden there but were seen in the second before, if they were
        not about to die."""
        after = [j for j in (i, i + 1) if j < len(self.T) and self.T[j] - self.T[i] <= OLD / 2 + .1 and self.same(i, j, end)]
        earlier = [j for j in range(i - 1, bisect_left(self.T, self.T[i] - OLD) - 1, -1) if self.same(j, i, end)]
        later = [j for j in range(i, bisect_right(self.T, end + .001)) if self.same(i, j, end)]
        R = {j: self.rows(i, j, end) for j in {*after, *earlier, *later}}
        read = lambda c: c is not None and c.get('seen', True) and c.get('hp') is not None
        found: dict[int, dict] = {}
        for j in (i, *earlier):
            for k, c in R[j].items():
                if k not in found and c.get('kind') not in ('player', 'summon') and (j == i or j == b or c['hp'] is None or c['hp'] > DYING):
                    found[k] = c
        out = []
        for k, c in found.items():
            j = next((j for j in after if read(R[j].get(k))), None)
            hp0 = R[b][k]['hp'] if b is not None and read(R[b].get(k)) else None
            open_ = [m for m in later if all(abs(p - s) <= v for p, s, v in zip((c['x'], c['y']), self.shift(i, m), VIEW))]
            gone = hp0 is not None and hp0 <= MORTAL and len(open_) >= 2 and not any(k in R[m] and R[m][k].get('seen', True) for m in later)
            out.append(_Seen(k, c['x'], c['y'], hp0, R[j][k]['hp'] if j is not None else None, c.get('name'), gone))
        return out

    def place(self, who: str, j: int, i: int) -> Tile | None:
        """Where a player stood in picture ``j``, counted as in picture ``i``."""
        X, Y = self.shift(i, j)
        c = {'x': 0, 'y': 0} if who == self.me else next((c for c in self.F[j]['creatures'] if c['name'] == who and c.get('kind') == 'player'), None)
        return c and (c['x'] + X, c['y'] + Y)

    def stood(self, r: dict, who: str, i: int) -> Tile | None:
        """Where the caster was: his label, else the words on the floor."""
        return self.place(who, i, i) or (None if r.get('x') is None else (r['x'], r['y']))

    def aimed(self, t: float, end: float) -> int | None:
        """The creature in the frame of the own target at this time, when the records say it."""
        k = bisect_right(self.target_t, t + .01) - 1
        while k >= 0 and self.target[k].get('known', 0) > end:
            k -= 1
        return self.target[k].get('id') if k >= 0 else None

    def health(self, who: str, j: int | None, late: bool, end: float) -> float | None:
        """Health of a player in percent in picture ``j``: party list of this picture, health bar, party list of the second before (or after)."""
        if j is None:
            return None
        f, t = self.F[j], self.T[j]
        if who == self.me:
            v = f.get('self') or {}
            return round(100 * v['hp'] / v['hp_max'], 1) if v.get('hp') is not None and v.get('hp_max') else v.get('hp_pct')
        k = bisect_left(self.party_t, t - .01) if late else bisect_right(self.party_t, t + .01) - 1
        listed = None
        if 0 <= k < len(self.party) and abs(self.party_t[k] - t) <= OLD and self.party_t[k] <= end:
            listed = next((m.get('hp') for m in self.party[k]['party_list'] if m.get('name') == who), None)
            if listed is not None and abs(self.party_t[k] - t) < .01:
                return listed
        bar = next((c.get('hp') for c in f['creatures'] if c['name'] == who and c.get('kind') == 'player' and c.get('seen', True)), None)
        return listed if bar is None else bar

    def values(self, S: list[_Seen], kind: str | None, i: int, b: int | None, end: float) -> list[_Seen]:
        """Gives each creature the number of this kind that began over it between the two pictures, all in the same moment."""
        t, pairs = self.T[i], []
        for k in range(bisect_left(self.born, (self.T[b] if b is not None else t - .5) - .05), bisect_right(self.born, t + .05)) if kind else ():
            n = self.numbers[k]
            j = bisect_right(self.T, n['t'] + .01) - 1
            if n.get('kind') != kind or j < 0 or n.get('known', 0) > end:
                continue
            a, q, z = (self.F[m].get('track') or {'x': 0, 'y': 0} for m in (i, j, j if n['t'] - self.T[j] < .02 else min(j + 1, len(self.T) - 1)))
            if (q['x'], q['y']) != (z['x'], z['y']):
                continue                                             # the picture moved between two frames: the place is not sure
            for m, c in enumerate(S):
                d = None if c.x is None else _over(n, c.x + a['x'] - q['x'], c.y + a['y'] - q['y'])
                if d is not None:
                    pairs.append((d, not c.fell, k, m))
        begun = lambda k: self.numbers[k]['t']
        over = {u: len({m for *_, k, m in pairs if begun(k) == u}) for u in {begun(k) for *_, k, _ in pairs}}
        moment = max(over, key=lambda u: (over[u], u), default=None)     # the numbers of one action begin in the same picture
        S, used, given = list(S), set(), set()
        for *_, k, m in sorted(pairs):
            if begun(k) == moment and k not in used and m not in given:
                used.add(k)
                given.add(m)
                S[m] = S[m]._replace(value=self.numbers[k]['value'])
        return S if kind == 'heal' else [c._replace(value=None) if _strange(c, S) else c for c in S]


def _strange(c: _Seen, S: list[_Seen]) -> bool:
    """The number over ``c`` does not fit those over the other creatures of its kind: it is of somebody else or was read wrong.  A creature that died may
    have less, because the game shows only the health that it still had."""
    others = sorted(e.value for e in S if e.value is not None and e.name == c.name and e.id != c.id) if c.name and c.value is not None else []
    if not others:
        return False
    middle = others[len(others) // 2]
    return c.value > middle / SAME or c.value < middle * SAME and not (c.gone or c.hp0 is not None and c.hp1 is None)


COUNT = .4                                                           # points of a creature in the area: that it is there
SIGN = {'number': 1., 'bar': 1., 'gone': .5}                         # ... and how it was hit
STILL = -.4                                                          # ... or that its bar did not move: this side is then as good as one with nobody, not worse


def _score(S: list[_Seen]) -> float:
    """How well it fits that exactly these creatures were hit.  Bars inside of an area fall in the picture of the words much more often than those outside,
    and people aim at many."""
    return sum(COUNT + (SIGN[c.by] if c.by else 0 if c.hit is None else STILL) for c in S)


def _choose(C: dict) -> tuple[object, float, float]:
    """``C``: key -> creatures that it covers -> (best key, its probability, expected overlap of its creatures with the right ones)."""
    if not C:
        return None, 0., 0.
    s = {k: _score(S) for k, S in C.items()}
    best = max(s, key=s.get)
    w = {k: math.exp(v - s[best]) for k, v in s.items()}
    ids = {k: {c.id for c in S} for k, S in C.items()}
    both = lambda A, B: len(A & B) / len(A | B) if A | B else 1.
    return best, w[best] / sum(w.values()), sum(v * both(ids[k], ids[best]) for k, v in w.items()) / sum(w.values())


class _Wide:
    """Has this player the larger area of a spell?  Bars that fell and bars that were read: on the usual tiles, on the additional ones, and on no tile."""

    def __init__(self):
        self.bars: list[tuple[float, int, bool]] = []                # when it was known, where, did it fall

    def add(self, S: list[_Seen], usual: list[_Seen], more: list[_Seen], end: float) -> None:
        self.bars += [(end, 0 if c in usual else 1 if c in more else 2, c.hit) for c in S if c.hit is not None]

    def sure(self, end: float) -> bool:
        """The bars on the additional tiles fall more like those on the usual tiles than like those outside.  Without a difference nobody can tell."""
        usual, more, no = ([hit for t, k, hit in self.bars if k == place and t <= end] for place in range(3))
        if min(len(usual), len(more)) < 4:
            return False
        a, b, c = sum(usual) / len(usual), sum(more) / len(more), sum(no) / len(no) if len(no) >= 4 else .4          # .4: a usual value in a fight
        return a - c >= .2 and b > (a + c) / 2


def _record(r: dict, who: str, spell: str, target: str | None, end: float) -> dict:
    """The result of the action ``r`` before anything is known about it."""
    return {'type': 'result', 't': r['t'], 'who': who, 'spell': spell, 'target': target, 'dir': None, 'tiles': None, 'in_area': None, 'struck': None,
            'damage': None, 'on': None, 'conf': r.get('conf', 1.), 'known': end}


class _Attack:
    """One attack spell or rune -> its record.  ``ids``: the creatures that it can have hit, ``None`` when nobody can say."""

    def __init__(self, h: _Hunt, r: dict, who: str, words: str, a: Area | None, wide: dict):
        self.t, self.who, self.element = r['t'], who, a and a.element
        self.ids: set[int] | None = None
        self.heard, self.end = r.get('known') or r['t'], h.end(r)        # when the action was sure, and when its result is complete
        end = self.end
        q = self.r = _record(r, who, r.get('spell', words), None, end)
        b, i = h.around(r['t'], r.get('t_before'), end)
        o = None if i is None else h.stood(r, who, i)
        if a is None or o is None:
            return
        S = h.values(h.seen(b, i, end), a.element, i, b, end)
        on = lambda T: [c for c in S if (c.x - o[0], c.y - o[1]) in T]
        T, extra, sure, key, open_ = a.tiles, frozenset(), 1., None, False
        if a.place in ('self', 'front'):
            w = wide.setdefault((who, words), _Wide())
            if a.wide and w.sure(end):
                T, q['wide'] = a.wide, True
            if a.place == 'front':
                sides = {d: on(turned(T, d)) for d in DIRS}
                key, own, sure = _choose(sides)
                if own <= LEAST and (not sides[key] or len({frozenset(c.id for c in side) for side in sides.values()}) > 1):
                    open_, sure = True, min(own, sure)               # it could have been another side with other creatures, or the reader found nobody
                T, extra = turned(T, key), turned(a.wide or a.tiles, key) - turned(a.tiles, key)
                q.update(dir=key if own > LEAST else None, dir_conf=round(own, 2))
            hit = on(T)
            if a.wide and not open_:
                w.add(S, on(turned(a.tiles, key) if key else a.tiles), on(extra), end)
        else:
            near = lambda c, d: [e for e in S if _far((c.x, c.y), (e.x, e.y)) <= d]
            aim = h.aimed(r['t'], end) if who == h.me else None
            start = [c for c in S if (c.id == aim if aim is not None else _far((c.x, c.y), o) <= a.range)]
            C = {c.id: [c] if a.place == 'one' else near(c, a.jump) if a.place == 'chain' else [e for e in S if (e.x - c.x, e.y - c.y) in T] for c in start}
            key, own, sure = _choose(C)
            if key is None:
                return
            hit = C[key]
            c = next(c for c in start if c.id == key)
            q['target'] = key if aim is not None or a.place != 'chain' and own > LEAST else None
            T = {'target': T, 'one': {(0, 0)}}.get(a.place, ())
            T = frozenset((x + c.x - o[0], y + c.y - o[1]) for x, y in T)
        q['conf'] = round(q['conf'] * sure, 2)
        if open_ or sure <= LEAST:
            q.update(target=None, dir=None)
            q.pop('wide', None)
            return
        if T and (a.place != 'front' or q['dir']):
            q['tiles'] = sorted([x + o[0], y + o[1]] for x, y in T if (x, y) != (0, 0) or a.place not in ('self', 'front'))
            out = sum(abs(x) > 7 or abs(y) > 5 for x, y in q['tiles'])
            if out:
                q['outside'] = out                                   # tiles that the picture does not show
        most = a.targets if a.place in ('one', 'chain') else len(hit)
        q['on'] = [c.row() for c in sorted(hit, key=lambda c: (('number', 'bar', 'gone', None).index(c.by), c.id))]
        q['in_area'] = len(hit)
        if a.place == 'chain':
            q['most'] = most
        if not hit or any(c.hit is not None for c in hit):
            q['struck'] = min(most, sum(c.hit is True for c in hit))
        if hit and len(hit) <= most and all(c.value is not None for c in hit):
            q['damage'] = sum(c.value for c in hit)                  # with more creatures in reach than the spell can hit, nobody knows whose numbers are its own
        self.ids = {c.id for c in hit}


class _Heal:
    """One healing spell -> its record: the health of the healed players before and after the words.  ``ids``: names of those whom it healed."""

    def __init__(self, h: _Hunt, r: dict, name: str | None, a: Area | None):
        who, me = r['who'], h.me
        self.t, self.who, self.element = r['t'], who, 'heal'
        self.heard, self.end = r.get('known') or r['t'], h.end(r)
        end = self.end
        q = self.r = _record(r, who, r['spell'], None if a else name or who, end)
        self.ids: set[str] | None = None if a else {q['target']}
        b, i = h.around(r['t'], r.get('t_before'), end)
        o = None if i is None else h.stood(r, who, i)
        if i is None or a and o is None:
            return
        P = {c['name']: (c['id'], c['x'], c['y']) for c in h.F[i]['creatures'] if c.get('kind') == 'player' and c['name']} | ({me: (None, 0, 0)} if me else {})
        if a:
            q['tiles'] = sorted([x + o[0], y + o[1]] for x, y in a.tiles)
            P = {n: p for n, p in P.items() if [p[1], p[2]] in q['tiles']}
        else:
            n = q['target']
            P = {n: P.get(n) or ((None, *o) if n == who and o else (None, None, None))}
        S = h.values([_Seen(*p, h.health(n, b, False, end), h.health(n, i, True, end), n) for n, p in P.items()], 'heal', i, b, end)
        q['on'] = []
        for c in S:
            rose = c.hp0 is not None and c.hp1 is not None and c.hp1 - c.hp0 >= FELL
            q['on'].append({**c.row(), 'by': 'number' if c.value is not None else 'bar' if rose else None, 'name': c.name})
        q['in_area'], self.ids = len(S), set(P)
        if any(c.hit is not None for c in S):
            q['struck'] = sum(c['by'] is not None for c in q['on'])


def _share(actions: list[_Attack] | list[_Heal]) -> None:
    """Mark what another action of the same moment can have done, and do not say more than that: the points are not divided up."""
    t = [a.t for a in actions]
    for k, a in enumerate(actions):
        end = a.end
        near = actions[bisect_left(t, a.t - TOGETHER - .01):bisect_right(t, a.t + TOGETHER + .01)]
        others = [o for o in near if o is not a and (o.who != a.who or o.t != a.t) and o.heard <= end]
        a.r['known'] = max([end, *(o.end for o in others)])
        for c in a.r['on'] or ():
            key = c.get('name', c['id'])
            if c['by'] and any((o.ids is None or key in o.ids) and (c['by'] != 'number' or o.element == a.element) for o in others):
                c['shared'] = a.r['shared'] = True


def results(rows: list[dict], me: str | None = None, table: dict[str, Area] | None = None) -> list[dict]:
    """Records of one part of a video, sorted by time -> one ``result`` for each attack or healing spell and for each rune that was read.
    ``me``: own character, else from the ``layout`` record."""
    h, A, spells = _Hunt(rows, me), areas() if table is None else table, spell_table()
    attacks: list[_Attack] = []
    heals: list[_Heal] = []
    wide: dict = {}
    for r in rows:
        if r['type'] == 'cast':
            words, name = parts(r['spell'])
            group = spells[words].group if words in spells else None
            if group == 'attack':
                attacks.append(_Attack(h, r, r['who'], words, A.get(words), wide))
            elif group == 'healing' and words.startswith(('exura', 'utura')):
                heals.append(_Heal(h, r, name, A.get(words)))
        elif r['type'] == 'use' and h.me:
            item = rune_name(r.get('item'), A)
            if item in A:
                attacks.append(_Attack(h, r, h.me, item, A[item], wide))
    _share(attacks)
    _share(heals)
    return sorted([a.r for a in heals + attacks], key=lambda r: r['t'])
