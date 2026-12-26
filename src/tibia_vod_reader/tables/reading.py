"""One reading (JSON lines of ``tibia-vod run``) -> rows of the tables.

A row is made only from records with the same or a smaller time.  Where the reader itself used later pictures, ``known_ms`` says when a program
without the future could have had the row.  Files of older readers do not say it, so it is found here from the second sighting."""
from __future__ import annotations

import bisect
import json
import re
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field

from ..analysis.data import nearest, text
from ..results import Area, areas, rune_name, shape
from ..spells import Spell, parts as words_of
from . import coverage
from .schema import NEVER, T

LEAST = .5                                                           # a place or a minute with a lower confidence is not used
JUMP = 8                                                             # a longer way between two pictures is a teleport or a wrong place
HOLE = 2.2                                                           # steps: a longer time between two pictures is a hole
WORDS = 3000                                                         # ms that spell words can stay on the screen: with no earlier look, that long ago
TWICE = 1500                                                         # ms: the same words in the game window and in the chat are one cast
USED = 3000                                                          # ms: the same use in the centre message and in the log
OFTEN = 3                                                            # casts that make a name a person, when the reader did not list it
FUTURE = 'known', 'since', 'single'                                  # fields that only files with an own ``known`` have


def millis(t: float) -> int:
    return round(1000 * t)


@dataclass
class Reading:
    path: str
    rows: list[dict]                                                 # sorted by time, without meta, layout and summary
    meta: dict
    layouts: list[dict]
    start: float
    end: float
    complete: bool                                                   # False: the reader was stopped before the end
    me: str | None
    new: bool                                                        # the reader wrote ``known`` itself

    def __post_init__(self):
        self.fps = float(self.meta.get('fps') or 2.)
        self.step = millis(1 / self.fps)
        self.begins = [r['t'] for r in self.layouts]
        self.monsters = list(dict.fromkeys(m for r in self.layouts for m in r.get('monsters') or []))

    def part(self, t: float) -> int:
        """Number of the layout: creature ids and the track begin again in each one."""
        return max(0, bisect.bisect_right(self.begins, t + 1e-6) - 1)


def load(path: str) -> Reading:
    rows = []
    lines = [(i, k) for i, k in enumerate(text(path), 1) if k.strip()]
    for i, k in lines:
        try:
            r = json.loads(k)
            rows.append({**r, 'type': r['type'], 't': float(r['t'])})
        except (ValueError, KeyError, TypeError):
            if i < lines[-1][0] or len(rows) < 2:                    # the last line can be cut when the reader was stopped
                raise ValueError(f'{path}: line {i} is not a record of tibia-vod') from None
    meta = next((r for r in rows if r['type'] == 'meta'), None)
    layouts = sorted((r for r in rows if r['type'] == 'layout'), key=lambda r: r['t'])
    pictures = [r['t'] for r in rows if r['type'] == 'frame']
    last = max([r['t'] for r in rows if r['type'] == 'frame'] + [float(r.get('end') or 0.) for r in rows if r['type'] == 'gap'], default=0.)
    if meta is None or not layouts or not pictures:
        raise ValueError(f'{path}: this is not a finished reading of tibia-vod (no {"pictures" if meta and layouts else "meta and layout record"})')
    complete = rows[-1]['type'] == 'summary'
    end = float(meta.get('end') or 0.)
    names = Counter(r['me'] for r in layouts if r.get('me'))
    body = sorted((r for r in rows if r['type'] not in ('meta', 'layout', 'summary')), key=lambda r: r['t'])
    new = any(k in r for r in body for k in FUTURE) or any(k in c for r in body if r['type'] == 'frame' for c in r.get('creatures') or [] for k in FUTURE)
    return Reading(path, body, meta, layouts, min(float(meta.get('start') or 0.), pictures[0]), max(end if complete else 0., last),
                   complete, names.most_common(1)[0][0] if names else None, new)


def names(r: Reading) -> tuple[list[str], list[str]]:
    """-> (names of people that the reader had, names of party members).  In a small video one member has many spellings in the list, so a name counts
    when it is in a tenth of the lists.  A caster that the reader did not list needs three casts."""
    listed = list(dict.fromkeys(p for k in r.layouts for p in k.get('players') or []))
    seen = dict.fromkeys(c['name'] for k in r.rows if k['type'] == 'frame' for c in k.get('creatures') or [] if c['kind'] == 'player' and c['name'])
    known = list(dict.fromkeys([*([r.me] if r.me else []), *listed, *seen]))
    cast: Counter = Counter()
    for k in r.rows:
        if k['type'] == 'cast' and k.get('conf', 1) >= LEAST:
            cast.update(n for n in (k['who'], words_of(k['spell'])[1]) if n and n != '?')
    lists = [[m['name'] for m in k['party_list']] for k in r.rows if k['type'] == 'frame' and k.get('party_list')]
    panel: dict[float, list[str]] = defaultdict(list)
    for k in r.rows:
        if k['type'] == 'member' and k.get('name'):
            panel[k['t']].append(k['name'])
    member: dict[str, None] = {}
    for L in (lists, list(panel.values())):
        n = Counter(nearest(q, known) for p in L for q in dict.fromkeys(p))      # not a set: the same order in every run
        member |= dict.fromkeys(q for q, c in n.items() if q in known or c >= max(OFTEN, .1 * len(L)))
    return [*dict.fromkeys([*listed, *seen, *(n for n, c in cast.items() if c >= OFTEN)])], list(member)


# -- rows -------------------------------------------------------------------------------------------------------------------

@dataclass
class Rows:
    """The tables while they are made.  The numbers go on from one source to the next, so none is used twice in the hunt."""
    t: dict[str, list[dict]] = field(default_factory=lambda: {n: [] for n in T})
    frame: int = 0
    segment: int = -1
    creature: int = 999
    left_out: Counter = field(default_factory=Counter)               # records that have no place in the tables, so that nothing is lost in silence


class Source:
    """Fills ``out`` from one reading.  ``people``: their numbers, ``me``: the one of the screen, ``who``: name -> number, or None."""

    def __init__(self, out: Rows, r: Reading, number: int, offset: int, me: int, people: list[int], who: Callable[[str | None], int | None],
                 spells: dict[str, Spell]):
        self.out, self.r, self.number, self.offset, self.me, self.people, self.who, self.spells = out, r, number, offset, me, people, who, spells
        self.t0, self.t1 = self.at(r.start), self.at(r.end)
        self.species = {m.lower(): m for m in r.monsters}
        frames = [k for k in r.rows if k['type'] == 'frame' and not k.get('repeated')]
        self.pictures = [self.at(k['t']) for k in frames]
        self.views = [self.at(k['t']) for k in frames if 'creatures' in k]
        self.times = {self.at(k['t']) for k in r.rows if k['type'] == 'frame'}
        self.cuts = [self.at(k['t']) for k in r.rows if k['type'] == 'cut']
        self.ids: dict[tuple[int, int], int] = {}                    # (part, id) -> entity
        self.places: dict[int, dict] = {}                            # t_ms -> row of frames
        self.seen: dict[tuple[int, int], list[int]] = defaultdict(list)
        for k in frames:
            for c in k.get('creatures') or []:
                if c.get('seen', True) and not c.get('single'):
                    self.seen[r.part(k['t']), c['id']].append(self.at(k['t']))
        self.look = coverage.Looks(r.step)
        self.areas: dict[str, Area] = areas()
        self.steps: list[dict] = []

    def at(self, t: float) -> int:
        return millis(t) + self.offset

    def fill(self) -> None:
        r, o = self.r, self.out
        o.t['sources'].append({'source': self.number, 'kind': 'video', 'viewer': self.me, 't0_ms': self.t0, 't1_ms': self.t1, 'step_ms': r.step,
                               'offset_ms': self.offset, 'offset_err_ms': 0, 'delay_ms': None,
                               'made_by': f"tibia-vod-reader {r.meta.get('version')} format {r.meta.get('format', 1)}"})
        self._frames()
        self._counters()
        E = self._events()
        o.t['events'] += E
        o.t['coverage'] += self.look.rows(self.number, self.me, self.people, self.t0, E)

    # -- pictures

    def _frames(self) -> None:
        o, r = self.out, self.r
        shift = last = last_t = part = None                          # map tile minus track; (x, y, z, how) of the last known place
        err = None
        cuts = iter([*self.cuts, NEVER])
        cut = next(cuts)
        o.segment += 1
        for k in r.rows:
            if k['type'] == 'gap':
                self._gap(k)
            if k['type'] != 'frame':
                continue
            t, p, w = self.at(k['t']), k.get('position') or {}, k.get('track')
            if k.get('repeated'):                                    # a frozen picture shows the moment before, not this one
                self._row(t)
                self.look.picture(t, {}, False, False, True, {})
                continue
            now = r.part(k['t'])
            new = bool(k.get('floor')) or last_t is not None and t - last_t > HOLE * r.step
            while cut <= t:
                new, shift, cut = True, None, next(cuts)
            if now != part:                                          # the track begins again
                shift, part = None, now
                new |= last is not None and last[3] == 'local'
            fix = (p['x'], p['y']) if p.get('x') is not None and p.get('conf', 1) >= LEAST else None
            z = p.get('z')
            if fix:
                at, how, err = fix, 'map', int(p.get('error', 1)) - 1
                shift = (fix[0] - w['x'], fix[1] - w['y']) if w else None
            elif w and shift:
                at, how = (w['x'] + shift[0], w['y'] + shift[1]), 'carried'
            elif w:
                at, how, err = (w['x'], w['y']), 'local', None
            else:
                at = how = None
            if at and last and (max(abs(at[0] - last[0]), abs(at[1] - last[1])) > JUMP or None not in (z, last[2]) and z != last[2]
                                or (how == 'local') != (last[3] == 'local')):
                new = True
            o.segment += new and bool(last or last_t is not None)
            last, last_t = (*at, z if z is not None or new or not last else last[2], how) if at else None if new else last, t
            f = self._row(t, view='creatures' in k, x=at and at[0], y=at and at[1], z=z, place=how, place_err=err if how in ('map', 'carried') else None)
            self.places[t] = f
            self.look.picture(t, k, f['view'], at is not None, False, r.layouts[part].get('available') or {})
            self._self(t, k.get('self'))
            for m in k.get('party_list') or []:
                if e := self.who(m['name']):
                    self._vital(t, e, 'party_list', m.get('conf'), hp_pct=self._percent(m.get('hp')), mana_pct=self._percent(m.get('mana')))
                    self.look.list_row(t, e)
                else:
                    self.out.left_out['rows of the party list with the name of nobody'] += 1
            if f['view']:
                self._creatures(k, f, now)

    def _row(self, t: int, client: bool = True, view: bool = False, **place) -> dict:
        self.out.frame += 1
        f = {'frame': self.out.frame, 'source': self.number, 't_ms': t, 'client': client, 'view': view, 'segment': self.out.segment, **place}
        self.out.t['frames'].append(f)
        return f

    def _percent(self, v: float | None) -> float | None:
        """A little more than 100 is rounding, much more was read wrong."""
        if v is not None and not 0 <= v <= 101:
            self.out.left_out['percent that can not be'] += 1
            return None
        return v and min(v, 100.)

    def _gap(self, k: dict) -> None:
        """The pictures without the client are rows too: somebody looked, and there was nothing to see."""
        t, end = self.at(k['t']), self.at(k.get('end', k['t']))
        while t <= end:
            if t not in self.times:
                self._row(t, client=False)
                self.look.nothing(t)
            t += self.r.step

    def _vital(self, t: int, e: int, via: str, conf, **values) -> None:
        if any(v is not None for v in values.values()):
            self.out.t['vitals'].append({'t_ms': t, 'source': self.number, 'entity': e, **values, 'via': via, 'conf': conf, 'known_ms': t})

    def _self(self, t: int, s: dict | None) -> None:
        """Health and mana have their own confidence, so they are two rows: an unsure mana does not hide a good health."""
        if not s:
            return
        hp, mana = ({k: s.get(k), k + '_max': s.get(k + '_max'), k + '_pct': self._percent(s.get(k + '_pct'))} for k in ('hp', 'mana'))
        if s.get('hp_conf') is None and s.get('mana_conf') is None:
            self._vital(t, self.me, 'own_bar', s.get('conf'), **hp, **mana)
        else:
            self._vital(t, self.me, 'own_bar', s.get('hp_conf'), **hp)
            self._vital(t, self.me, 'own_bar', s.get('mana_conf'), **mana)

    def _known(self, key: tuple[int, int], t: int, there: bool, given: float | None) -> int:
        """The reader says it.  For an older file: a first sighting counts when the second one confirms it, a filled row when the creature was
        seen again, and what was never confirmed is never known."""
        if given is not None:
            return max(t, self.at(given))
        S = self.seen.get(key, [])
        i = bisect.bisect_right(S, t)
        return t if there and (i > 1 or self.r.new) else S[i] if i < len(S) else NEVER

    def _creatures(self, k: dict, f: dict, part: int) -> None:
        P, t, done = self.out.t['positions'], f['t_ms'], {self.me}
        place = lambda dx, dy: {'x': None if f['x'] is None else f['x'] + dx, 'y': None if f['y'] is None else f['y'] + dy, 'z': f['z'], 'dx': dx, 'dy': dy}
        head = {'frame': f['frame'], 'source': self.number, 't_ms': t}
        s = k.get('self') or {}
        P.append({**head, 'entity': self.me, **place(0, 0), 'hp_pct': self._percent(s.get('hp_pct')) if coverage.sure(s, 'hp') else None,
                  'obs': 'seen', 'known_ms': t})                     # the viewer is always in the middle
        words = {self.me: k['cast_visible']} if k.get('cast_visible') is not None else {}
        for c in sorted(k['creatures'], key=lambda c: (not c.get('seen', True), -(c.get('conf') or 0))):
            there, e = c.get('seen', True), self.who(c['name']) if c['kind'] == 'player' else None
            if e == self.me:
                continue
            if not there and c.get('fill') == 'past':                # nothing was read and nothing is known later: the last row says it all
                self.out.left_out['places kept from the past'] += 1
                continue
            if e in done:
                self.out.left_out['second label of the same person'] += 1
                continue
            e = e or self._entity(part, c)
            done.add(e)
            known = self._known((part, c['id']), t, there, c.get('known'))
            P.append({**head, 'entity': e, **place(c['x'], c['y']), 'hp_pct': self._percent(c.get('hp')) if there else None,
                      'obs': 'seen' if there else 'bridged', 'conf': c.get('conf'), 'known_ms': known})
            if there and c.get('moved'):
                self.steps.append(self._step(k, c, e, P[-1], known))
            if e < 1000 and known != NEVER:
                self.look.person(t, e, there, known)
                if there and c.get('cast_visible') is not None:
                    words[e] = c['cast_visible']
        self.look.words(t, words)

    def _step(self, k: dict, c: dict, e: int, place: dict, known: int) -> dict:
        """The creature walked: the movement of the screen is already taken out.  It happened after the last picture that showed it."""
        m = c['moved']
        return self._event('step', {'t': k['t'], 'conf': c.get('conf')}, self.at(m['t']), known, actor=e, x=place['x'], y=place['y'],
                           detail={'dx': m['to'][0] - m['from'][0], 'dy': m['to'][1] - m['from'][1]})

    def _entity(self, part: int, c: dict) -> int:
        """Number of a creature.  The name of an unknown label stays in the table: it can be a person."""
        if (part, c['id']) not in self.ids:
            self.out.creature += 1
            self.ids[part, c['id']] = self.out.creature
            kind = c['kind'] if c['kind'] in ('monster', 'summon', 'npc') else 'unknown'
            self.out.t['entities'].append({'entity': self.out.creature, 'kind': kind, 'species': None if c['name'] == '?' else c['name'], 'id_scope': 'track'})
        return self.ids[part, c['id']]

    # -- numbers of the panels

    def _counters(self) -> None:
        C = self.out.t['counters']

        def add(t: int, panel: str, name: str, value, conf=None, entity: int | None = None, known: int = 0) -> None:
            number = isinstance(value, (int, float)) and not isinstance(value, bool)
            if value is not None:
                C.append({'t_ms': t, 'source': self.number, 'panel': panel, 'name': name or '?', 'entity': entity, 'value': value if number else None,
                          'text': None if number else str(value), 'conf': conf, 'known_ms': max(t, known)})

        person = lambda n: None if n.lower() in self.species else self.who(n)
        for k in self.r.rows:
            t = self.at(k['t'])
            if k['type'] == 'frame' and not k.get('repeated'):
                if k.get('groups') is not None:
                    add(t, 'cooldowns', 'active groups', ' '.join(sorted(g.replace(' ', '_') for g in k['groups'])), entity=self.me)
                for m in k.get('battle_list') or []:
                    add(t, 'battle list', m['name'], m.get('hp'), m.get('conf'), person(m['name']))
            elif k['type'] == 'panel':
                for v in k.get('values') or []:
                    add(t, k['panel'], str(v['label']), v.get('value'), v.get('conf'), person(str(v['label'])))
            elif k['type'] == 'member':
                if (e := self.who(k.get('name'))) is None:           # a number without its owner is of no use
                    self.out.left_out['lines of Party Hunt with the name of nobody'] += 1
                    continue
                for n in ('damage', 'healing', 'balance'):
                    add(t, 'Party Hunt', n, k.get(n), k.get('conf'), e, self.at(k.get('known', k['t'])))
                self.look.member(t, e)
            elif k['type'] == 'clock':
                add(t, 'clock', 'client', k.get('client'), k.get('conf'))

    # -- events

    def before(self, T_: list[int], t: int) -> int:
        """The picture before: the event happened after it."""
        i = bisect.bisect_left(T_, t)
        return max(T_[i - 1], t - WORDS) if i else t - self.r.step

    def after(self, t: int) -> int:
        i = bisect.bisect_right(self.views, t)
        return self.views[i] if i < len(self.views) and self.views[i] - t <= WORDS else t + self.r.step

    def _event(self, kind: str, k: dict, lo: int | None = None, known: int | None = None, **values) -> dict:
        hi = self.at(k['t'])
        lo = self.before(self.pictures, hi) if lo is None else lo
        known = known if known is not None else self.at(k['known']) if k.get('known') is not None else hi
        detail = {a: b for a, b in (values.pop('detail', None) or {}).items() if b is not None}
        return {'kind': kind, 't_ms': (lo + hi) // 2, 'lo_ms': lo, 'hi_ms': hi, 'known_ms': max(known, hi), 'source': self.number,
                'origin': 'observed', 'conf': k.get('conf'), **values, 'detail': json.dumps(detail, ensure_ascii=False) if detail else None}

    def _place(self, k: dict) -> dict:
        """A place in the window -> tile in the system of the picture, when the own place is known."""
        f = self.places.get(self.at(k['t']))
        if not f or None in (f['x'], k.get('x'), k.get('y')):
            return {}
        return {'x': f['x'] + round(k['x']), 'y': f['y'] + round(k['y'])}

    def _events(self) -> list[dict]:
        E = [*self.steps]
        cast: dict[tuple, dict] = {}                                 # its result has the same time, person and words
        said: dict[tuple, list[dict]] = defaultdict(list)            # (person, words) -> casts from the game window
        items = [(str(k['item']).lower(), self.at(k['t'])) for k in self.r.rows if k['type'] == 'use']
        logged = {(k['t'], k.get('time')) for k in self.r.rows if k['type'] == 'log'}          # these lines are in the chat records too
        last_use: dict[str, int] = {}
        newest = None
        for k in self.r.rows:
            if k['type'] == 'cast':
                E.append(e := self._cast(k))
                said[e['actor'], e['name']].append(e)
                cast[k['t'], k['who'], k['spell']] = e
        for k in self.r.rows:
            t, kind = self.at(k['t']), k['type']
            if kind == 'chat':
                if not k.get('who'):
                    if (k['t'], k.get('time')) not in logged:
                        self.out.left_out['chat lines without a speaker and without a meaning'] += 1
                    continue
                e, newest = self._chat(k, said, newest)
                E += [e] if e else []
            elif kind == 'use':
                name = str(k['item'])
                n = int(k.get('count') or 1)
                lo = last_use.get(name) if n > 1 else None           # several uses since the last message: any time after it
                E.append(self._event('use', k, lo, actor=self.me, name=name, value=n, detail={'left': k.get('left')}))
                last_use[name] = t
            elif kind == 'amount':
                E.append(self._event('amount', k, actor=self.me, name=k.get('worn') or f"{k.get('bar')}/{k.get('slot')}", value=k['from'] - k['to'],
                                     detail={a: k.get(a) for a in ('from', 'to')}))
            elif kind == 'equip':
                E.append(self._event('equip', k, actor=self.me, name=k['slot'], detail={a: k.get(a) for a in ('from', 'to', 'empty_before', 'empty_after')}))
            elif kind == 'cooldown':
                w = k.get('spell')
                E.append(self._event('cooldown', k, actor=self.me, name=w or f"icon {k.get('icon')}", group=self.spells[w].group if w in self.spells else None,
                                     detail={a: k.get(a) for a in ('icon', 'left')}))
            elif kind == 'log':
                if e := self._log(k, items):
                    E.append(e)
            elif kind == 'message':
                E.append(self._event('message', k, actor=self.me, name=k.get('kind'), detail={'text': k.get('text')}))
            elif kind == 'number':
                E.append(self._number(k))
            elif kind == 'result':
                E += self._result(k, cast.get((k['t'], k['who'], k['spell'])))
            elif kind in ('target', 'attacker'):
                e = self.ids.get((self.r.part(k['t']), k['id'])) if k.get('id') is not None else None
                if e is None and k.get('id') is not None:
                    self.out.left_out[f'{kind}: creature that is in no picture'] += 1
                a, b = (self.me, e) if kind == 'target' else (e, self.me)
                E.append(self._event(kind, k, self.before(self.views, t), actor=a, target=b,
                                     detail={'via': k.get('via'), 'none': True if k.get('id') is None else None}))
            elif kind == 'cut':
                E.append(self._event('cut', k, detail={'why': k.get('why')}))
            elif kind not in ('frame', 'gap', 'cast', 'panel', 'member', 'clock'):
                self.out.left_out[f'record {kind}'] += 1
        return sorted((e for e in E if not e.pop('twice', False)), key=lambda e: (e['hi_ms'], e['t_ms']))

    def _cast(self, k: dict) -> dict:
        w, n = words_of(k['spell'])
        t = self.at(k['t'])
        lo = self.before(self.views, t) if 't_before' not in k else t - WORDS if k['t_before'] is None else self.at(k['t_before'])
        known = None if self.r.new else self.after(t)                # the older reader wrote only words that were in two pictures
        g = self.spells[w].group if w in self.spells else None
        return self._event('cast', k, max(lo, self.t0 - self.r.step), known, actor=self.who(k['who']), name=w, group=g, target=self.who(n), **self._place(k),
                           detail={'dx': k.get('x'), 'dy': k.get('y'), 'via': 'words'})

    def _result(self, k: dict, cast: dict | None) -> list[dict]:
        """What an action did: one row for the action, and one for each creature or player on its tiles.  It has the interval of its cast."""
        w, part = words_of(k['spell'])[0], self.r.part(k['t'])
        g = self.spells[w].group if w in self.spells else 'healing' if w.endswith('healing rune') else 'attack' if rune_name(w, self.areas) else None
        person = lambda n: self.me if n == self.r.me else self.who(n)
        creature = lambda q: self.ids.get((part, q))
        lo = cast['lo_ms'] if cast else self.before(self.pictures, self.at(k['t']))

        def row(kind: str, x, y, **values) -> dict:
            values['detail'] = {'dx': x, 'dy': y, **values['detail']}
            return self._event(kind, k, lo, actor=person(k['who']), name=w, group=g, origin='derived', **self._place({'t': k['t'], 'x': x, 'y': y}), **values)

        x = y = None                                                 # middle of the area: the caster or the target
        if k.get('tiles') and (first := shape(w, k.get('dir'), bool(k.get('wide')), self.areas)):
            x, y = k['tiles'][0][0] - first[0][0], k['tiles'][0][1] - first[0][1]
        a = k.get('target')
        out = [row('result', x, y, target=person(a) if isinstance(a, str) else creature(a), value=k.get('in_area'),
                   detail={n: k.get(n) for n in ('dir', 'dir_conf', 'struck', 'damage', 'most', 'outside', 'wide', 'shared')})]
        for c in k.get('on') or []:
            e = person(c['name']) if c.get('name') else creature(c.get('id'))
            if e is None:
                self.out.left_out['result: creature that is in no picture'] += 1
            else:
                out.append(row('in_area', c.get('x'), c.get('y'), target=e, value=c.get('value'), detail={n: c.get(n) for n in ('hp0', 'hp1', 'by', 'shared')}))
        return out

    def _chat(self, k: dict, said: dict, newest: int | None) -> tuple[dict | None, int | None]:
        """The line of a person is a cast that the game window did not show, or a text."""
        w, n = words_of(k['text'].lower() if '"' not in k['text'] else k['text'])
        a, t = self.who(k['who']), self.at(k['t'])
        if w not in self.spells:
            return self._event('say', k, actor=a, detail={'clock': k.get('time'), **{n: k.get(n) for n in ('who', 'level', 'text', 'window')}}), newest
        m = re.match(r'(\d\d):(\d\d)', k.get('time') or '')
        if m and k.get('conf', 1) >= LEAST:
            m = int(m[1]) * 60 + int(m[2])
            if newest is not None and 1 < (newest - m) % 1440 < 720:  # an old line: the chat was scrolled back
                self.out.left_out['old chat lines'] += 1
                return None, newest
            newest = m
        same = min((e for e in said.get((a, w), []) if abs(e['hi_ms'] - t) <= TWICE), key=lambda e: (e['hi_ms'] > t, abs(e['hi_ms'] - t)), default=None)
        if same is not None:                                         # one cast in two places: the row that came first stays
            said[a, w] = [e for e in said[a, w] if e is not same]
            if same['hi_ms'] <= t:
                same['known_ms'] = max(same['hi_ms'], min(same['known_ms'], t))
                return None, newest
            same['twice'] = True
        return self._event('cast', k, actor=a, name=w, group=self.spells[w].group, target=self.who(n), detail={'via': 'chat'}), newest

    def _log(self, k: dict, items: list[tuple[str, int]]) -> dict | None:
        """``who`` loses, is healed or gains, ``by`` did it.  A creature has only the name of its species there, not a number."""
        def side(n: str | None) -> tuple[int | None, str | None]:
            if not n:
                return None, None
            q = re.sub(r'^(an?|the) ', '', n.strip().lower())
            if q in ('you', 'your', 'yourself'):
                return self.me, None
            return (None, self.species[q]) if q in self.species else (e, None) if (e := self.who(n)) else (None, n)

        t, what = self.at(k['t']), k.get('what')
        if k['kind'] == 'use' and any(n == str(what).lower() and abs(u - t) <= USED for n, u in items):
            self.out.left_out['uses that the centre message has too'] += 1
            return None
        (b, bs), (a, as_) = side(k.get('who')), side(k.get('by'))
        if k['kind'] == 'loot' and b is None and bs is None:         # the creature that had it is always the target
            a, as_, b, bs = b, bs, a, as_
        value, left = k.get('value'), None
        if k['kind'] == 'use':                                       # "Using one of 95 ...": the number is what was left
            a, b, value, left = a or b or self.me, None, 1, value
        return self._event(k['kind'], k, actor=a, target=b, name=what, value=value,
                           detail={'actor_species': as_, 'target_species': bs, 'left': left, 'unit': k.get('unit'), 'clock': k.get('time'), 'via': 'log'})

    def _number(self, k: dict) -> dict:
        """The number stands beside the creature, not on its tile, so there is no tile: only the place of the text."""
        right, down = k.get('at') or (None, None)
        return self._event('number', k, self.before(self.views, self.at(k['t'])), name=k.get('kind'), value=k.get('value'),
                           detail={'right': right, 'down': down, 'color': k.get('color'), 'seen': k.get('seen')})
