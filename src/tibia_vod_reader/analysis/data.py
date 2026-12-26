"""A reading (JSON lines) as plain objects: frames with the own place, creatures, casts, panels and counters."""
from __future__ import annotations

import bisect
import gzip
import json
import os
import re
import zlib
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from ..spells import Spell, parts as words_of, spell_table
from .stats import clock

LEAST = .5                                                           # records with a lower confidence are not used
VIEW_X, VIEW_Y = 7, 5                                                # tiles that are visible on each side of the own character
JUMP = 8                                                             # a longer way between two frames is a teleport or a wrong place
DIP = 40                                                             # a health bar that is this much lower for one picture only was read wrong
AGREE = 10                                                           # percent: number and bar, or two readings of one bar, that say the same


@dataclass(slots=True)
class Creature:
    id: int
    name: str
    x: int                                                           # tiles from the own character
    y: int
    hp: float | None
    seen: bool = True                                                # False: hidden in this frame, but it was there before and after


@dataclass(slots=True)
class Frame:
    t: float
    dt: float                                                        # the time that this frame stands for
    part: int                                                        # number of the layout
    run: int = 0                                                     # changes at every hole: do not measure across it
    piece: int = 0                                                   # changes at every hole in the way (jump, other floor, no place)
    z: int | None = None
    place: tuple[int, int] | None = None                             # own tile, on the map or from the start of the part
    hp: float | None = None                                          # percent
    mana: float | None = None
    points: int | None = None                                        # health points, when the number is readable
    full: int | None = None                                          # points of the full health
    view: bool = False                                               # the game window was read
    players: dict[str, Creature] = field(default_factory=dict)
    monsters: list[Creature] = field(default_factory=list)
    party: dict[str, float] | None = None                            # party list: name -> health


@dataclass(slots=True)
class Cast:
    t: float
    who: str
    words: str
    target: str | None = None
    x: int | None = None                                             # where the text appeared, in tiles from the own character
    y: int | None = None
    before: float | None = None                                      # a picture up to this time does not show the words yet; None: not known


@dataclass
class Reading:
    path: str
    fps: float
    start: float
    end: float
    format: int
    me: str | None
    players: list[str]
    monsters: list[str]
    available: dict[str, bool]                                       # part of the screen -> it was found in at least one layout
    small: bool                                                      # small video: labels are missed more often
    frames: list[Frame]
    casts: list[Cast]
    panels: dict[tuple[str, str], list[tuple[float, float]]]         # (panel, label) -> [(t, number)]
    uses: list[tuple[float, str, int]]                               # (t, item, count)
    amounts: dict[tuple, list[tuple[float, int, int]]]               # slot -> [(t, from, to)]
    on_map: bool                                                     # places are map tiles, so they can be compared between the parts
    spells: dict[str, Spell]
    steps_seen: float = 1.                                           # share of the own steps that could be seen; less than 1 only without map and track
    chat: bool = False                                               # spells were also read in the chat window
    parts: int = 1
    unsure: int = 0                                                  # frames whose health was read, but not surely enough to use it
    members: dict[str, dict[str, list[tuple[float, int]]]] = field(default_factory=dict)    # Party Hunt panel: name -> healing, damage -> [(t, total)]
    cuts: list[float] = field(default_factory=list)                  # moments where the video jumps
    complete: bool = True                                            # False: the reader was stopped before the end of this time
    anonymous: bool = False
    vocations: dict[str, str] = field(default_factory=dict)          # filled by roles.assign
    leader: str | None = None
    leader_how: str | None = None                                    # option, knight, healed, seen or alone
    cache: dict = field(default_factory=dict)

    def __post_init__(self):
        self.step = 1 / self.fps
        self.times = [f.t for f in self.frames]
        self.seconds = sum(f.dt for f in self.frames)                # without the holes

    def at(self, t: float) -> int:
        """Number of the last frame at or before ``t`` (-1: none)."""
        return bisect.bisect_right(self.times, t + 1e-6) - 1

    def run_at(self, t: float) -> int | None:
        i = max(0, self.at(t))
        return self.frames[i].run if self.frames and abs(self.frames[i].t - t) <= 2 * self.step + .1 else None

    def of(self, who: str | None) -> list[Cast]:
        if 'casts' not in self.cache:
            self.cache['casts'] = defaultdict(list)
            for c in self.casts:
                self.cache['casts'][c.who].append(c)
        return self.cache['casts'].get(who, [])

    def tile(self, f: Frame, who: str | None) -> tuple[int, int] | None:
        """World tile of a player in one frame."""
        if f.place is None:
            return None
        if who == self.me and who is not None:
            return f.place
        c = f.players.get(who)
        return None if c is None else (f.place[0] + c.x, f.place[1] + c.y)

    def rename(self, new: dict[str, str]) -> None:
        """Other names, everywhere."""
        n = lambda k: new.get(k, k)
        self.me, self.leader, self.players, self.monsters = n(self.me), n(self.leader), [n(p) for p in self.players], [n(m) for m in self.monsters]
        self.vocations, self.members = {n(k): v for k, v in self.vocations.items()}, {n(k): v for k, v in self.members.items()}
        for c in self.casts:
            c.who, c.target = n(c.who), n(c.target)
        for f in self.frames:
            f.players = {n(k): v for k, v in f.players.items()}
            f.party = None if f.party is None else {n(k): v for k, v in f.party.items()}
            for k, c in f.players.items():
                c.name = k
            for c in f.monsters:
                c.name = n(c.name)
        self.cache.clear()


def near(a, b) -> int:
    """Distance in tiles, diagonal steps count as one."""
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


# -- own place --------------------------------------------------------------------------------------------------------------

def _way(rows: list[dict], fixes: list) -> tuple[list[tuple[int, int]], float]:
    """Movement of the own character from the creatures that were followed, for files of format 1, which have no ``track``.
    -> (tiles from the first frame, share of the steps that could be seen).  Without a monster and without the map a step can not be seen:
    the players of a party walk together, so they do not move on the screen."""
    X = Y = known = 0
    out, before, fix = [], {}, None
    for r, p in zip(rows, fixes):
        now = {c['id']: (c['x'], c['y'], c['kind']) for c in r.get('creatures') or []
               if c.get('seen', True) and (c['kind'] != 'player' or c['x'] or c['y'])}
        vote: Counter = Counter({(0, 0): .4})
        for k, (x, y, kind) in now.items():
            if k in before and max(abs(before[k][0] - x), abs(before[k][1] - y)) <= JUMP:
                vote[before[k][0] - x, before[k][1] - y] += .5 if kind == 'player' else 1
        if p and fix and p[2] == fix[2] and near(p, fix) <= JUMP:
            e = p[3] - 1                                             # a map pixel of 2 tiles leaves the last tile open
            for dx in range(-e, e + 1):
                for dy in range(-e, e + 1):
                    vote[p[0] - fix[0] + dx, p[1] - fix[1] + dy] += 3 if not e else 1.5
        known += any(k in before and kind != 'player' for k, (*_, kind) in now.items()) or bool(p and fix)
        dx, dy = max(vote, key=lambda d: vote[d] - .05 * (abs(d[0]) + abs(d[1])))
        X, Y = X + dx, Y + dy
        out.append((X, Y))
        before, fix = now or before, p
    return out, known / max(1, len(rows) - 1)


def _sure(fixes: list) -> list:
    """Without single wrong places: a fix far from the last good one counts only when the next ones do not go back."""
    out, good = [], None
    for i, p in enumerate(fixes):
        if p and good and near(p, good) > JUMP and any(q and near(q, good) <= JUMP for q in fixes[i + 1:i + 4]):
            p = None
        out.append(p)
        good = p or good
    return out


def _places(rows: list[dict]) -> tuple[list[tuple[int, int] | None], list[bool], bool, float]:
    """Own tile in each frame of one part -> (places, which are sure, they are places on the map, share of the steps that were seen).

    The place is the way from the picture plus an offset, and the offset changes only when the result does not fit the map.  So the
    map repairs lost steps at once, and the way fills lost fixes and finds the tile inside a map pixel of 2 tiles."""
    fixes = []
    for r in rows:
        p = r.get('position') or {}
        fixes.append((p['x'], p['y'], p['z'], p.get('error', 1)) if 'x' in p and p.get('conf', 1) >= LEAST else None)
    fixes = _sure(fixes)
    known = 1.
    if any('track' in r for r in rows):
        way, last = [], (0, 0)
        for r in rows:
            last = (r['track']['x'], r['track']['y']) if r.get('track') else last
            way.append(last)
    elif any(r.get('creatures') for r in rows):
        way, known = _way(rows, fixes)
    elif any(fixes):
        return [f[:2] if f else None for f in fixes], [True] * len(rows), True, 1.
    else:
        return [None] * len(rows), [False] * len(rows), False, 0.
    if sum(f is not None for f in fixes) < max(3, .05 * len(rows)):
        return way, [True] * len(rows), False, known
    first = next(i for i, f in enumerate(fixes) if f)
    x, y = fixes[first][0] - way[first][0], fixes[first][1] - way[first][1]
    out = []
    for f, w in zip(fixes, way):
        if f:
            x = min(max(x, f[0] - w[0]), f[0] - w[0] + f[3] - 1)
            y = min(max(y, f[1] - w[1]), f[1] - w[1] + f[3] - 1)
        out.append((w[0] + x, w[1] + y))
    return out, [f is not None for f in fixes], True, 1.


# -- casts ------------------------------------------------------------------------------------------------------------------

def nearest(name: str, known: list[str], least: float = .8) -> str:
    """A name with a wrong letter, or one that the client cut ("Some Kni..."), -> the known player."""
    if name in known:
        return name
    if name.endswith('...'):
        z = [n for n in known if n.startswith(name[:-3].rstrip())]
        return z[0] if len(z) == 1 else name
    z = sorted(((SequenceMatcher(None, name.lower(), n.lower()).ratio(), n) for n in known), reverse=True)[:2]
    return z[0][1] if z and z[0][0] >= least and (len(z) < 2 or z[0][0] - z[1][0] > .06) else name


def _minutes(clock: str | None) -> int | None:
    m = re.match(r'(\d\d):(\d\d)', clock or '')
    return int(m[1]) * 60 + int(m[2]) if m else None


def _casts(rows: list[dict], players: list[str], spells: dict[str, Spell], within: float = 1.5) -> tuple[list[Cast], bool]:
    """Spell texts and chat lines together: the same words of the same player within 1.5 s are one cast.  The chat is later than the cast by an
    unknown time, so a spell that was read only there has no ``before``.  -> (casts, the chat gave some of them)."""
    seen: dict[tuple, list[Cast]] = defaultdict(list)
    out, who = [], {}
    call = lambda n: who.setdefault(n, nearest(n, players))
    for r in rows:
        if r['type'] == 'cast' and r.get('conf', 1) >= LEAST and r['who'] != '?':
            w, n = words_of(r['spell'])
            c = Cast(r['t'], call(r['who']), w, n and call(n), r.get('x'), r.get('y'), r.get('t_before', r['t'] - .01))
            seen[c.who, c.words].append(c)
            out.append(c)
    when = lambda c: c.t
    for L in seen.values():
        L.sort(key=when)
    used: set[int] = set()
    newest, heard = None, False
    for r in rows:
        if r['type'] != 'chat' or not r.get('who') or r.get('conf', 1) < LEAST:
            continue
        w, n = words_of(r['text'].lower() if '"' not in r['text'] else r['text'])
        if w not in spells:
            continue
        m = _minutes(r.get('time'))
        if m is not None:
            if newest is not None and 1 < (newest - m) % 1440 < 720:
                continue                                             # an old line: the chat was scrolled back
            newest = m
        heard = True
        c = Cast(r['t'], call(r['who']), w, n and call(n))
        L = seen[c.who, w]
        a, b = bisect.bisect_left(L, c.t - within - 1e-6, key=when), bisect.bisect_right(L, c.t + within + 1e-6, key=when)
        near_ = [k for k in L[a:b] if id(k) not in used]
        if near_:
            used.add(id(min(near_, key=lambda k: (k.t > c.t, abs(k.t - c.t)))))      # the chat is a little later than the text
        else:
            out.append(c)
    return sorted(out, key=lambda c: c.t), heard


# -- the file ---------------------------------------------------------------------------------------------------------------

def text(path: str) -> list[str]:
    """The lines of a reading.  A name that ends in ``.gz`` is a packed file."""
    try:
        with (gzip.open if path.lower().endswith('.gz') else open)(path, 'rt', encoding='utf-8-sig', errors='replace') as f:
            return list(f)
    except (EOFError, gzip.BadGzipFile, zlib.error) as e:
        raise ValueError(f'{path}: the packed file is not complete or damaged ({e})') from None


def _percent(v: dict, k: str, most: dict[str, float]) -> tuple[float | None, bool]:
    """-> (percent, it comes from the number).  The number says more than the rounded percent.  Without its maximum the highest number of the file
    is 100 %, but only when the bar says the same: the number can have lost its digits."""
    p, n, full = v.get(k + '_pct'), v.get(k), v.get(k + '_max') or most.get(k)
    exact = n is not None and bool(full) and (bool(v.get(k + '_max')) or p is None or abs(100 * n / full - p) <= AGREE)
    p = 100 * n / full if exact else p
    return (p, exact) if p is not None and 0 <= p <= 101 else (None, False)


def _party(L: list[dict], names: list[str]) -> dict[str, float]:
    """Party list of one picture.  A name that stands there twice with two different healths was read wrong in one of the lines: no value."""
    out: dict[str, list[float]] = {}
    for m in L:
        if m.get('hp') is not None and m.get('conf', 1) >= LEAST:
            out.setdefault(nearest(m['name'], names), []).append(m['hp'])
    return {k: v[-1] for k, v in out.items() if max(v) - min(v) <= AGREE}


def load(path: str, start: float | None = None, end: float | None = None, spells: str | None = None) -> Reading:
    """Read a JSON-lines file of ``tibia-vod run``.  ``start`` and ``end`` are times of the video.  When the reader was stopped in the middle
    of a line, that line is left out."""
    if start is not None and end is not None and start >= end:
        raise ValueError(f'the end of the time range ({clock(end)}) is not after its start ({clock(start)})')
    lines = [(i, _record(l)) for i, l in enumerate(text(path), 1) if l.strip()]
    if not lines:
        raise ValueError(f'{path}: the file is empty')
    wrong = [i for i, r in lines if r is None]
    if wrong and (wrong[0] < lines[-1][0] or len(lines) < 3):
        raise ValueError(f'{path}: line {wrong[0]} is not a record of tibia-vod')
    rows = [r for _, r in lines if r]
    try:
        return _reading(path, rows, start, end, spells)
    except (KeyError, TypeError, AttributeError, IndexError) as e:
        raise ValueError(f'{path}: a record has a missing or a wrong field ({type(e).__name__}: {e})') from None


def _record(line: str) -> dict | None:
    try:
        r = json.loads(line)
        return {**r, 'type': r['type'], 't': float(r['t'])}
    except (ValueError, KeyError, TypeError):
        return None


def _reading(path: str, rows: list[dict], start: float | None, end: float | None, spells: str | None) -> Reading:
    meta = next((r for r in rows if r['type'] == 'meta'), {})
    layouts = [r for r in rows if r['type'] == 'layout']
    pictures = [r['t'] for r in rows if r['type'] == 'frame']
    fps = float(meta.get('fps') or 2.)
    first, last = float(meta.get('start') or 0.), rows[-1]['t'] if meta.get('end') is None else float(meta['end'])
    if stopped := rows[-1]['type'] != 'summary' and bool(pictures):
        last = min(last, pictures[-1] + 1 / fps)
    a, b = max(first, start or 0.), min(last, end if end is not None else float('inf'))
    if (start is not None or end is not None) and pictures and not any(a <= t <= b for t in pictures):
        asked = ' '.join(([f'from {clock(start)}'] if start is not None else []) + ([f'to {clock(end)}'] if end is not None else ['on']))
        raise ValueError(f'there are no pictures {asked}; this reading goes from {clock(first)} to {clock(last)}')
    rows = [r for r in rows if a <= r['t'] <= b and r['type'] not in ('meta', 'layout', 'summary')]
    layouts = [l for l in layouts if l['t'] <= b and (l.get('end') or b) >= a] or layouts[:1]
    names = Counter(l['me'] for l in layouts if l.get('me'))
    me = names.most_common(1)[0][0] if names else None
    players = list(dict.fromkeys(p for l in layouts for p in l.get('players') or []))
    table = spell_table(spells)
    raw = _confirmed([r for r in rows if r['type'] == 'frame'])
    begin = [l['t'] for l in layouts]
    part = [max(0, bisect.bisect_right(begin, r['t'] + 1e-6) - 1) for r in raw]
    cuts = [r['t'] for r in rows if r['type'] == 'cut' and r.get('conf', 1) >= LEAST]
    frames, on_map, steps = _frames(raw, part, fps, [(r['t'], r.get('end', r['t'])) for r in rows if r['type'] == 'gap'], cuts, me, players)
    casts, heard = _casts(rows, players, table)
    unsure = sum(_known(r, 'hp') and not _surely(r, 'hp') for r in raw)
    panels: dict[tuple[str, str], list] = defaultdict(list)
    amounts: dict[tuple, list] = defaultdict(list)
    members: dict[str, dict[str, list]] = {}
    known = list(dict.fromkeys([*players, *([me] if me else [])]))
    for r in rows:
        if r['type'] == 'panel':
            for v in r.get('values') or []:
                if isinstance(v.get('value'), (int, float)) and isinstance(v['label'], str) and v.get('conf', 1) >= LEAST:
                    panels[r['panel'], v['label']].append((r['t'], v['value']))
        elif r['type'] == 'member' and r.get('conf', 1) >= LEAST:
            for k in ('healing', 'damage'):
                if r.get(k) is not None:
                    members.setdefault(nearest(r['name'], known), {}).setdefault(k, []).append((r['t'], r[k]))
        elif r['type'] == 'amount' and r.get('from') is not None and r.get('to') is not None:
            amounts[('worn', r['worn']) if r.get('worn') else (r.get('bar'), r.get('slot'))].append((r['t'], r['from'], r['to']))
    unsure += _without_dips(frames, panels.get(('Skills', 'Hit Points'), []))
    size = meta.get('video') or {}
    scale = [s for l in layouts for s in l.get('scale') or []]
    return Reading(path=os.path.basename(path), fps=fps, start=a, end=b, format=int(meta.get('format', 1)), me=me, players=players,
                   monsters=list(dict.fromkeys(m for l in layouts for m in l.get('monsters') or [])),
                   available={k: any((l.get('available') or {}).get(k) for l in layouts) for l in layouts for k in l.get('available') or {}},
                   small=bool(scale and min(scale) < .8 or size.get('height', 1080) < 800), frames=frames, casts=casts, panels=dict(panels),
                   uses=[(r['t'], str(r['item']), int(r.get('count') or 1)) for r in rows if r['type'] == 'use' and r.get('conf', 1) >= LEAST],
                   amounts=dict(amounts), on_map=on_map, steps_seen=steps, spells=table, chat=heard, parts=max(1, len(layouts)), unsure=unsure,
                   members=members, cuts=cuts, complete=not (stopped and b == last))


def _confirmed(raw: list[dict]) -> list[dict]:
    """Frames without the creatures that only one picture showed and without those that did not come back.  A row without a health bar gets
    the last health that was read of the same creature."""
    last: dict[tuple, float] = {}                                    # the numbers start again in each part, so the name belongs to them
    out = []
    for r in raw:
        L = [c for c in r.get('creatures') or [] if not c.get('single') and c.get('fill') != 'past']
        for c in L:
            if c.get('hp') is not None:
                last[c['id'], c['name']] = c['hp']
        out.append({**r, 'creatures': [{**c, 'hp': last.get((c['id'], c['name']))} for c in L]} if 'creatures' in r else r)
    return out


def _known(r: dict, k: str) -> bool:
    s = r.get('self') or {}
    return s.get(k) is not None or s.get(k + '_pct') is not None


def _surely(r: dict, k: str) -> bool:
    """Health and mana have their own confidence.  Files of older readers have only the smaller one of the two."""
    s = r.get('self') or {}
    return s.get(k + '_conf', s.get('conf', 1)) >= LEAST


def _without_dips(F: list[Frame], shown: list[tuple[float, float]]) -> int:
    """Remove a health that falls by 40 points for one picture only, between two pictures that are alike.  Real hits do that too, so it
    stays when the number was read with the usual maximum, or when the skills window (``shown``) had the same number.  -> how many."""
    full = Counter(f.full for f in F if f.full).most_common(1)
    usual = lambda n: bool(n and full) and abs(n - full[0][0]) <= .02 * full[0][0]
    same = lambda f, v: v == f.points if f.points is not None else bool(full) and abs(100 * v / full[0][0] - f.hp) <= 5
    out = []
    for a, f, b in zip(F, F[1:], F[2:]):
        if None in (a.hp, f.hp, b.hp) or not a.run == f.run == b.run or abs(a.hp - b.hp) > 10 or min(a.hp, b.hp) - f.hp < DIP:
            continue
        if not (f.points is not None and usual(f.full)) and not any(abs(t - f.t) <= .6 and same(f, v) for t, v in shown):
            out.append(f)
    for f in out:
        f.hp = f.points = None
    return len(out)


def _frames(raw: list[dict], part: list[int], fps: float, gaps: list[tuple[float, float]], cuts: list[float], me: str | None,
            players: list[str]) -> tuple[list[Frame], bool, float]:
    step = 1 / fps
    names = list(dict.fromkeys([*players, *([me] if me else [])]))
    places: list = []
    sure: list[bool] = []
    maps, steps = [], 0.
    for k in dict.fromkeys(part):
        p, q, m, known = _places([r for r, n in zip(raw, part) if n == k])
        places += p
        sure += q
        maps.append(m)
        steps += known * len(p)
    on_map = bool(maps) and all(maps)
    selves = [{n: r['self'].get(n) for k in ('hp', 'mana') if _known(r, k) and _surely(r, k) for n in (k, k + '_max', k + '_pct')} for r in raw]
    most = {k: max((s[k] for s in selves if s.get(k) is not None), default=0) for k in ('hp', 'mana')}
    out: list[Frame] = []
    run = piece = 0
    last: Frame | None = None                                        # the last frame with a sure place
    for i, r in enumerate(raw):
        t, s = r['t'], selves[i]
        wait = raw[i + 1]['t'] - t if i + 1 < len(raw) else step
        hole = wait > 2.2 * step + .01 or any(t <= g <= t + wait for g, _ in gaps) or any(t < c <= t + wait for c in cuts)
        hp, exact = _percent(s, 'hp', most)
        f = Frame(t, step if hole else wait, part[i], run, piece, (r.get('position') or {}).get('z'), places[i], hp, _percent(s, 'mana', most)[0],
                  s.get('hp') if exact else None, s.get('hp_max'), 'creatures' in r)
        if last is None or not sure[i] or f.place is None:
            pass
        elif near(f.place, last.place) > JUMP * max(1, round((t - last.t) / step)) or None not in (f.z,
                                                                                                   last.z) and f.z != last.z or (f.part != last.part
                                                                                                                                 and not on_map):
            piece += 1
            f.piece = piece
        last = f if f.place is not None and sure[i] else last
        for c in r.get('creatures') or []:
            there = c.get('seen', True)
            if c['name'] is None or there and c.get('conf', 1) < LEAST:        # single and past rows went out in _confirmed
                continue
            k = Creature(c['id'], c['name'], c['x'], c['y'], c.get('hp'), there)
            if c['kind'] == 'player' and c['name'] != me:
                f.players[k.name] = k
            elif c['kind'] == 'monster':
                f.monsters.append(k)
        if r.get('party_list') is not None:
            f.party = _party(r['party_list'], names)
        out.append(f)
        if hole:
            run += 1
    return out, on_map, steps / max(1, len(raw))
