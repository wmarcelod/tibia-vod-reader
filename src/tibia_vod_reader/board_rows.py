"""The rows of the board: what every source of the page has in common, and the rows of one reading.  ``board_hunt`` makes the same from a hunt folder.

``build`` gives a dict.  Its long lists have no keys, to keep the page small; ``data/board.js`` names their places at its top.

* ``frames``: [time, seconds, run, piece, x, y, floor, own bars, cooldown groups, party, creatures, screens].  ``run`` changes at every hole and ``piece`` where
  places can no longer be compared.  Creatures are five values each: number in ``who``, x and y from the own character, health, flags; ``None`` when the game
  window was not read, which is not the same as nobody there.  ``screens``: one bit for each other screen whose creatures are in this picture.
* ``who``: [identity or None, number to show, kind, name].  ``names``: [name, vocation].
* ``acts``: [time, kind, ...], see ``_acts``."""
from __future__ import annotations

import json
from bisect import bisect_right
from collections import Counter, defaultdict

from .analysis import data, roles
from .analysis.report import Words
from .board_text import TEXT, refuse
from .spells import parts

LEAST = data.LEAST
PLAYER, MONSTER, SUMMON, UNKNOWN = 1, 2, 3, 4                        # 0 is the own character
KIND = {'player': PLAYER, 'monster': MONSTER, 'summon': SUMMON}
FILLED, UNSURE, SINGLE, PART, TRACK, LOST, OTHER = 1, 2, 4, 8, 16, 32, 64      # flags of a creature in one picture; the number of the other screen is above them
SCREEN = 8                                                           # bits below that number
GROUPS = 'attack', 'healing', 'support'
FROM_LIST = 4                                                        # flag of the own bars: health from a party list (8: mana); 1 and 2: read with a low confidence
CHAT, ELSEWHERE, LOGGED = 2, 3, 4                                    # where a spell was read, when not in the picture of the own screen (0: there, but unsure)
NEAR, CROWD, CALM = 3, 3, 3.                                         # a group: so many monsters within so many tiles; it ends after so many seconds with fewer
HUES = 6                                                             # species with a colour of their own
LOW, WELL = 30, 50                                                   # percent: health that is a moment to look at, and where the next one can begin


def rows(path: str) -> list[dict]:
    """All records.  ``data.load`` has checked the file: only its last line can be cut."""
    out = []
    for l in data.text(path):
        try:
            r = json.loads(l)
            out.append({**r, 'type': r['type'], 't': float(r['t'])})
        except (ValueError, KeyError, TypeError):
            continue
    return out


def short(v):
    """A number with as few digits as it needs."""
    if not isinstance(v, (int, float)) or isinstance(v, bool) or v != v:
        return None
    return int(v) if v == int(v) else round(v, 2)


# -- made from the rows: these are not read, and the page says so --------------------------------------------------------------

def marks(d: dict, leader: int | None) -> list[list]:
    """Moments to look at: ``g`` a group of monsters around the leader (or the own character): [time, 'g', seconds, most monsters]; ``h`` low health:
    [time, 'h', name, percent]; ``c`` a cut of the video; ``x`` a hole: [time, 'x', seconds]."""
    who, F = d['who'], d['frames']
    out = [[t, 'c'] for t in d['cuts']]
    begin = last = most = None
    low: set[int] = set()

    def close() -> None:
        if begin is not None and last - begin >= CALM:
            out.append([short(begin), 'g', short(last - begin), most])
    for a, f in zip([None, *F], F):
        t, H = f[0], f[10]
        if a and a[2] != f[2]:
            if t - a[0] - a[1] > .01:                                # a cut without a hole has its own mark
                out.append([short(a[0] + a[1]), 'x', short(t - a[0] - a[1])])
            close()
            begin = None
        if H is not None:
            C = [(who[H[k]], *H[k + 1:k + 5]) for k in range(0, len(H), 5)]
            x, y = next(((x, y) for w, x, y, _, g in C if leader is not None and w[2] == PLAYER and w[3] == leader), (0, 0))
            n = sum(w[2] == MONSTER and max(abs(p - x), abs(q - y)) <= NEAR and not g & (UNSURE | SINGLE | LOST) for w, p, q, _, g in C)
            if n >= CROWD:
                begin, most = (t, n) if begin is None else (begin, max(most, n))
                last = t
            elif begin is not None and t - last > CALM:
                close()
                begin = None
        health = {n: v for n, v, *_ in f[9] or ()}
        if f[7] and not f[7][6] & 1 and d['me'] is not None:
            health[d['me']] = f[7][0]
        for n, v in health.items():
            if v is not None and v < LOW and n not in low:
                low.add(n)
                out.append([t, 'h', n, short(v)])
            elif v is not None and v >= WELL:
                low.discard(n)
    close()
    return sorted(out, key=lambda m: m[0])


def finish(d: dict) -> dict:
    """What both kinds of page work out from their rows."""
    d['marks'] = marks(d, d['leader'])
    n = Counter(d['who'][f[10][k]][3] for f in d['frames'] for k in range(0, len(f[10] or ()), 5) if d['who'][f[10][k]][2] == MONSTER)
    d['species'] = [k for k, _ in n.most_common() if k is not None][:HUES]           # the species that were read most have a colour, always in the same order
    casts = [a for a in d['acts'] if a[1] == 'c']
    if casts and not any(a[9] for a in casts):
        d['sentences'].append(TEXT[d['lang']]['no_areas'])
    return d


# -- a reading ----------------------------------------------------------------------------------------------------------------

class Names:
    """Names as numbers.  ``anonymous``: a player is a role, a monster keeps its name when ``roles.labels`` is sure that it is one, and every other
    name becomes ``None``, so none can slip through."""

    def __init__(self, r: data.Reading, anonymous: bool, w: Words):
        self.r, self.anonymous, self.w = r, anonymous, w
        self.roles = roles.labels(r) if anonymous else {}
        self.monsters = {*r.monsters, *(m.name for f in r.frames for m in f.monsters)}
        self.known = list(dict.fromkeys([*r.players, *([r.me] if r.me else [])]))
        self.number: dict[str, int] = {}
        self.out: list[list] = []                                    # [shown name, vocation in the language of the page, vocation]
        self.near: dict[str, str] = {}

    def __call__(self, name: str | None, player: bool = False) -> int | None:
        """``player``: a wrong letter, or a name that the client cut, is repaired."""
        if not name or name == '?':
            return None
        if player:
            if name not in self.near:
                self.near[name] = data.nearest(name, self.known)
            name = self.near[name]
        if self.anonymous and name not in self.roles and name not in self.monsters:
            return None
        if name not in self.number:
            self.number[name] = len(self.out)
            job = self.r.vocations.get(name)
            self.out.append([self._role(self.roles[name]) if name in self.roles else name, *([self.w(job), job] if job else [None, None])])
        return self.number[name]

    def _role(self, role: str) -> str:
        k, _, n = role.partition(' ')
        return ' '.join([self.w('role_' + k) if k in ('leader', 'player') else self.w(k), *([n] if n else [])])


def _own(s: dict | None, f: data.Frame | None) -> list | None:
    """[health in percent, mana in percent, points, full, mana points, full mana, 1: health unsure + 2: mana unsure]"""
    if not s:
        return None

    def percent(k: str, other: float | None) -> float | None:
        p, n, full = s.get(k + '_pct'), s.get(k), s.get(k + '_max')
        return short(p if p is not None else 100 * n / full if n is not None and full else other)
    low = lambda k: s.get(k + '_conf', s.get('conf', 1)) < LEAST
    return [percent('hp', f and f.hp), percent('mana', f and f.mana), *(short(s.get(k)) for k in ('hp', 'hp_max', 'mana', 'mana_max')),
            low('hp') + 2 * low('mana')]


def _flags(c: dict) -> int:
    there = c.get('seen', True) is not False
    return ((0 if there else LOST if c.get('fill') == 'past' else FILLED) + UNSURE * (there and c.get('conf', 1) < LEAST) + SINGLE * bool(c.get('single'))
            + {'part': PART, 'track': TRACK}.get(c.get('name_from'), 0))


def _result(q: dict, who, names) -> list:
    """What an action did: [direction, conf, in the area, with a sign of a hit, damage, shared, tiles, [[creature, x, y, health before, after, points, sign,
    name]], creature in the middle].  Sign: 1 a number over it, 2 its bar, 0 none (it only stood in the area)."""
    target = q.get('target')
    return [q.get('dir'), short(q.get('conf')), short(q.get('in_area')), short(q.get('struck')), short(q.get('damage')), int(bool(q.get('shared'))),
            [int(v) for p in (q['tiles'] if isinstance(q.get('tiles'), list) else ()) for v in p[:2]],
            [[who(c.get('id')), c.get('x'), c.get('y'), short(c.get('hp0')), short(c.get('hp1')), short(c.get('value')),
              {'number': 1, 'bar': 2}.get(c.get('by'), 0),
              names(c.get('name'), True)] for c in q.get('on') or []], who(target) if isinstance(target, int) else None]


def build(path: str, start: float | None = None, end: float | None = None, anonymous: bool = False, lang: str = 'en') -> dict:
    """Read a file of ``tibia-vod run`` -> everything that the page needs."""
    r = data.load(path, start, end)
    if not r.frames:
        raise refuse('no_pictures', f'{path}: there are no pictures in this reading')
    try:
        return finish(_build(path, r, anonymous, lang))
    except (KeyError, TypeError, AttributeError, IndexError) as e:
        raise ValueError(f'{path}: a record has a missing or a wrong field ({type(e).__name__}: {e})') from None


def _build(path: str, r: data.Reading, anonymous: bool, lang: str) -> dict:
    roles.assign(r)
    w = Words(lang)
    names = Names(r, anonymous, w)
    every = rows(path)
    R = [q for q in every if r.start <= q['t'] <= r.end and q['type'] not in ('meta', 'layout', 'summary')]
    begin = [q['t'] for q in every if q['type'] == 'layout']
    part = lambda t: max(0, bisect_right(begin, t + 1e-6) - 1)       # the numbers of the creatures begin again in each part
    where = {f.t: f for f in r.frames}
    uids: dict[tuple[int, int], int] = {}
    uid = lambda t, k: None if k is None else uids.setdefault((part(t), k), len(uids))
    who: dict[tuple, int] = {}
    me = names(r.me, True)

    def creature(t: float, c: dict) -> int:
        kind, n = KIND.get(c.get('kind'), UNKNOWN), c.get('name')
        if kind == SUMMON and anonymous:
            n = None                                                 # a summon can have the name of its owner in it
        k = uid(t, c['id']), c['id'], kind, names(n, kind == PLAYER)
        return who.setdefault(k, len(who))

    frames, party_of = [], {}
    for q in R:
        if q['type'] != 'frame':
            continue
        t, f = q['t'], where.get(q['t'])
        x, y = f.place if f and f.place else (None, None)
        here = None if 'creatures' not in q else [
            v for c in q['creatures'] or [] if not (r.me and c.get('kind') == 'player' and c.get('name') == r.me)
            for v in (creature(t, c), int(c['x']), int(c['y']), short(c.get('hp')), _flags(c))]
        mask = None if q.get('groups') is None else sum(1 << i for i, g in enumerate(GROUPS) if g in q['groups'])
        party = None if q.get('party_list') is None else [[n, short(m.get('hp')), short(m.get('mana'))] for m in q['party_list']
                                                          if m.get('conf', 1) >= LEAST and (n := names(m.get('name'), True)) is not None]
        for n, *_ in party or ():
            party_of[n] = party_of.get(n, 0) + 1
        own = _own(q.get('self'), f)
        if 'self' not in q and frames and t - frames[-1][0] <= 1:    # a picture in which only the game window was read: the bars are those of the one before
            own, mask = frames[-1][7:9]
        frames.append([short(t), short(f.dt if f else r.step), f.run if f else 0, f.piece if f else 0, x, y, f.z if f else None, own, mask, party, here, 0])
    acts = _acts(r, R, names, uid, anonymous)
    totals = _totals(R, names)
    lists = sum(q[9] is not None for q in frames)
    listed = [n for n, k in party_of.items() if k >= .1 * lists or k == 1 == lists]      # a name with a wrong letter is in a few lists only
    seen = [names(n, True) for n in r.players]
    # states that are written when they change
    change = lambda kind: [[short(q['t']), uid(q['t'], q.get('id'))] for q in R if q['type'] == kind]
    meta = next((q for q in every if q['type'] == 'meta'), {})
    video = meta.get('video') or {}
    source = video.get('source') or {}
    return {'lang': lang, 'file': w('reading') + ' 1' if anonymous else r.path, 'start': short(r.start), 'end': short(r.end), 'fps': short(r.fps),
            'step': short(r.step),
            'seconds': short(r.seconds), 'map': r.on_map, 'me': me, 'leader': names(r.leader, True) if r.leader_how in ('option', 'knight', 'healed') else None,
            'names': names.out, 'members': [n for n in dict.fromkeys([me, *listed, *totals, *([] if listed else seen)]) if n is not None],
            'who': [list(k) for k in who], 'frames': frames, 'acts': acts, 'target': change('target'),
            'attacker': [q for q in change('attacker') if q[1] is not None],
            'cuts': [short(q['t']) for q in R if q['type'] == 'cut'], 'numbers': any(q['type'] == 'number' for q in R),
            'totals': [[n, 0, None, None, v] for n, v in totals.items()], 'cover': None, 'absent': {}, 'screens': [],
            'sentences': [], 'logged': any(q[1] == 'l' for q in acts),
            'film': 0, 'hunt': False, 'video': {k: short(video.get(k)) for k in ('width', 'height', 'duration')},
            'source': short(source.get('start')) if isinstance(source, dict) else None}


def _totals(R: list[dict], names: Names) -> dict[int, list]:
    """Damage and healing of each member from the party panel, as flat [time, damage, healing, ...].  They are sums since the panel was reset."""
    out: dict[int, list] = {}
    for q in R:
        if q['type'] == 'member' and q.get('conf', 1) >= LEAST and (n := names(q.get('name'), True)) is not None:
            L, v = out.setdefault(n, []), (short(q.get('damage')), short(q.get('healing')))
            if v != (None, None):
                L += [short(q['t']), *v]
    return {n: L for n, L in out.items() if L}


def _acts(r: data.Reading, R: list[dict], names: Names, uid, anonymous: bool) -> list[list]:
    """Everything that somebody did, sorted by time.  The first two values are the time and the kind:

    ``c`` spell: who, words, group, target, x, y, how it was read, result.  ``u`` item: item, left, count, who.
    ``e`` worn item: slot, empty before, empty after, who.
    ``l`` lines of the game log: kind, who, by whom, sum, unit, number of lines, item.  ``n`` number in the game window: x, y, value, kind.  ``m`` message."""
    of = lambda words: (r.spells[words].group if words in r.spells else 'other')
    items = {i for q in R if q['type'] == 'use' for i in (str(q.get('item')).lower(), str(q.get('item')).lower().removesuffix('s'))}
    call = lambda words: words if words in r.spells or words in items or not anonymous else names.w('other')     # words that are no spell can hold a name
    me = names(r.me, True)
    result: dict[tuple, dict] = {}
    for q in R:
        if q['type'] == 'result':
            result[round(q['t'], 2), q.get('who'), parts(str(q.get('spell') or ''))[0]] = q
    out, used = [], set()
    for q in R:
        t, kind = q['t'], q['type']
        if kind == 'cast':
            words, target = parts(q['spell'])
            key = round(t, 2), q['who'], words
            e = result.get(key)
            used.add(key)
            out.append([t, 'c', names(q['who'], True), call(words), of(words), names(target, True), q.get('x'), q.get('y'), int(q.get('conf', 1) >= LEAST),
                        _result(e, lambda k: uid(t, k), names) if e else None])
        elif kind == 'use':
            out.append([t, 'u', str(q.get('item')), short(q.get('left')), short(q.get('count')), me])
        elif kind == 'equip':
            out.append([t, 'e', q.get('slot'), int(bool(q.get('empty_before'))), int(bool(q.get('empty_after'))), me])
        elif kind == 'log' and q.get('kind') == 'loot' and not anonymous:        # the items are words as they were read; the creature is in ``by``
            out.append([t, 'l', 'loot', names(q.get('by'), True), None, None, None, 1, q.get('what')])
        elif kind == 'log' and q.get('kind') in ('hit', 'heal', 'mana', 'xp'):
            out.append([t, 'l', q['kind'], names(q.get('who'), True), names(q.get('by'), True), short(q.get('value')),
                        q.get('unit') if q.get('unit') == 'mana' else None, 1, None])
        elif kind == 'number' and q.get('value') is not None:
            at = q.get('at') or (q['x'], q['y'])                     # the text stands above its creature and moves up
            out.append([t, 'n', short(at[0]), short(at[1]), short(q['value']), q.get('kind')])
        elif kind == 'message' and not anonymous:
            out.append([t, 'm', str(q.get('text')), q.get('kind')])
    for key, q in result.items():                                    # a rune or a basic attack has no words over the character
        if key not in used:
            words, target = parts(str(q.get('spell') or ''))
            out.append([q['t'], 'c', names(q.get('who'), True), call(words), of(words) if words in r.spells else 'attack', names(q.get('target') or target, True)
                        if isinstance(q.get('target') or target, str) else None, None, None, 1, _result(q, lambda k, t=q['t']: uid(t, k), names)])
    said = defaultdict(list)                                         # the spells of players outside of the picture are only in the chat
    for c in r.casts:
        if c.x is None:
            said[c.t].append([c.t, 'c', names(c.who, True), call(c.words), of(c.words), names(c.target, True), None, None, CHAT, None])
    out += [a for L in said.values() for a in L]
    for a in out:
        a[0] = short(a[0])
    return sorted(out, key=lambda a: a[0])
