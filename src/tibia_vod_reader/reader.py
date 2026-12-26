"""Reads single frames with one layout.  What needs more than one frame (casts, tracks) is in :mod:`events`."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from difflib import get_close_matches

import cv2
import numpy as np

from . import lists, vitals
from .bars import SHARP, Finder, Look, Seen, Sharp, measure, words_at
from .chat import Windows
from .counters import TOP, Figures, Members, by_type
from .creatures import AT, HALF, NAME_UP, SIDE, Label, Reader, middle, short
from .font import default_font
from .gamedata import client_dir, creature_names
from .layout import Layout, check
from .mapmatch import WIDE, H as MAP_H, W as MAP_W, WorldMap, floor_of
from .message import Status
from .names import Book, from_list, from_pictures, read_pictures, vote
from .numbers import Numbers
from .slots import Amounts, Cooldowns, Equipment
from .speech import HEAD_END, PITCH, Speech, yellow
from .text import glyphs, native
from .view import Cover, Small, follows, shrink, window

PLAYER_AT = (7.27, 4.73)          # the label of a player is a quarter of a tile up and to the left
TABLES = ('Skills', 'XP Analyser', 'Hunt Analyser', 'Party Hunt', 'Input Analyser', 'Impact Analyser', 'Supply Analyser', 'Loot Analyser')
KILLED = re.compile(r'.{1,6}x ')         # "35x some monster": the list of killed monsters is no list of labels with values
OTHER_TITLES = 'Misc Analyser', 'Bonus Analyser', 'Boss Cooldowns', 'Party List', 'Battle List'


def panel_title(t: str) -> str | None:
    """Panel that is read here, or None.  The title of a soft video can have a wrong letter ("Suppls Analyser")."""
    m = [t] if t in TABLES else get_close_matches(t, TABLES + OTHER_TITLES, 1, .8)
    return m[0] if m and m[0] in TABLES else None


@dataclass
class Known:
    """Names of one layout segment."""
    creatures: list[str] = field(default_factory=list)
    players: list[str] = field(default_factory=list)
    me: str | None = None
    client: bool = False                                             # the names of the person's own client were used
    look: dict | None = None                                         # how a sharp video draws its labels (:class:`bars.Look`)

    def labels(self) -> dict:
        """How the labels over the creatures are read, for the output."""
        k = self.look
        return {'way': k['way'], 'place': list(k['at']), 'bars': k['bars'], 'named': k['named']} if k else {'way': 'names'}

    @property
    def all(self) -> list[str]:
        return self.players + [n for n in self.creatures if n not in self.players]


class FrameReader:
    def __init__(self, layout: Layout, known: Known | None = None, client: str | None = None, lists_every: float = 1., tables_every: float = 5.,
                 members_every: float = 2., numbers: bool = False):
        self.lay, self.known = layout, known or Known()
        self.sc = layout.scale
        self.font = default_font()
        self.gl = glyphs(self.sc)
        self.look = Look(**self.known.look) if self.known.look else Look()
        self.creatures = Reader(self.gl, self.known.all, at=self.look.at, own=self.look.names)
        self.creatures.extra = {n: short(n) for n in self.known.creatures if short(n)}
        self.sharp = Sharp(self.font, AT, PLAYER_AT, self.look) if (self.sc.blur or 0) <= SHARP else None
        self.people = Reader(self.gl, self.known.players, .57, self.look.at, self.look.names) if self.sharp else None
        if self.people:
            self.people.extra = {n: short(n) for n in self.known.players if short(n)}
        self.speech = Speech(self.gl, names=self.known.players)
        self.numbers = Numbers(self.gl) if numbers and layout.has('game_window') else None
        self.map = WorldMap(client_dir(client)) if layout.has('minimap') else None
        self.amounts = Amounts(layout, glyphs(self.sc, size=8))
        self.equipment = Equipment()
        self.cooldowns = Cooldowns(layout)
        self.chat = Windows(self.gl) if layout.has('chat') else None
        self.chat_picture: np.ndarray | None = None
        self.lists_every, self.tables_every, self.members_every = lists_every, tables_every, members_every
        self.next_list = self.next_table = self.next_member = -1e9
        self.memory = lists.Memory()
        self.panel_memory = lists.Memory(250, 12., 18.)
        self.vit = self._vitals()
        self.skill_rows: dict[str, int] = {}
        self.pictures: dict[str, np.ndarray] = {}
        self.inner = window(layout.width, layout.height, layout.rect('game_window'), layout.rect('minimap'))
        self.first: list[Small] = []                                 # small pictures of the first two and the last two, to compare each one with those before
        self.last: list[Small] = []
        self.unclear = False                                         # the last own step
        self.cover = Cover()
        self.panels: dict[str, tuple] = {}                           # title -> its box; only the first panel with a title
        for p in layout.parts.get('panels', {}).get('items', []):
            if panel_title(p['title']):
                self.panels.setdefault(panel_title(p['title']), p['rect'])
        self.members = Members(self.gl) if 'Party Hunt' in self.panels else None
        self.figures = {k: Figures(self.gl) for k in ('Input Analyser', 'Impact Analyser') if k in self.panels}
        self.digits = Figures(self.gl)
        self.status = Status(self.gl)

    # -- geometry -----------------------------------------------------------------------------------------------------
    def cut(self, q: np.ndarray, part) -> np.ndarray:
        x0, y0, x1, y1 = self.lay.rect(part) if isinstance(part, str) else part
        return native(q, self.sc, x0, y0, round((x1 - x0) / self.sc.x), round((y1 - y0) / self.sc.y))

    def tile(self, G: np.ndarray) -> tuple[float, float]:
        return G.shape[1] / 15, G.shape[0] / 11

    def _vitals(self) -> dict | None:
        if not self.lay.has('hp'):
            return None
        out = {}
        for k in ('hp', 'mana'):
            p = self.lay.parts[k]
            x0, y0, x1, y1 = p['rect']
            out[k] = round(x0 / self.sc.x), round(y0 / self.sc.y), round((x1 - x0) / self.sc.x), round((y1 - y0) / self.sc.y)
            out[k + '_base'] = p.get('base')
        return {**out, **{k: self.lay.parts['hp'].get(k) for k in ('style', 'mirror', 'numbers')}}

    # -- one frame ----------------------------------------------------------------------------------------------------
    def read(self, t: float, q: np.ndarray) -> dict:
        r: dict = {'t': round(t, 3), 'ok': round(check(q, self.lay, self.font), 2)}
        k = shrink(q, self.lay.rect('game_window') if r['ok'] >= .45 else None)
        r.update(follows(self.last, k, self.inner, self.cover, self.unclear))
        self.unclear = 'pair' in r and r['pair'].dx is not None and r['pair'].conf < .5
        self.first, self.last = (self.first + [k])[:2], (self.last + [k])[-2:]
        if r['ok'] < .45:
            return r
        r['vitals'] = self.vitals(q)
        if self.lay.has('game_window'):
            G = self.cut(q, 'game_window')
            talk = self.speech.read(G)
            r['labels'], r['players'], r['phase'] = self.labels(G, talk)
            r['talk'] = self.talk(G, talk)
            r['used'] = self.speech.used_item(G)
            r['message'] = self.status.read(G)
            if self.numbers:
                r['numbers'] = [self.numbers.picture(t, G, r['phase'])]
        if self.map is not None:
            x0, y0 = self.lay.rect('minimap')[:2]
            m = native(q, self.sc, x0, y0, WIDE, MAP_H)
            f = floor_of(m)
            r['floor'] = f[:2] if f else None
            if self.map:
                p = self.map.locate(t, m[:, :MAP_W], f[0] if f and f[1] > .15 else None)
                r['pos'] = (p.x, p.y, p.z, p.conf, p.zoom) if p else None
        r['amounts'] = self.amounts.read(t, q)
        if self.lay.has('equipment'):
            r['equipment'] = self.equipment.read(t, self.cut(q, 'equipment'))
        if self.cooldowns.on:
            r['groups'], r['icons'] = self.cooldowns.read(t, lambda x, y, w, h: native(q, self.sc, x, y, w, h))
        if self.chat:
            c = self.cut(q, 'chat')
            g = c[..., 1].astype(np.int16)
            if self.chat_picture is None or (np.abs(g - self.chat_picture) > 50).sum() > 12:
                self.chat_picture = g
                r['chat'] = self.chat.read(c)
        if t >= self.next_list:
            self.next_list = t + self.lists_every
            for k, mana in (('party_list', True), ('battle_list', False)):
                if self.lay.has(k):
                    r[k] = lists.rows(self.cut(q, k), self.gl, mana, self.memory)
        if self.members and t >= self.next_member:
            self.next_member = t + self.members_every
            r['members'] = self.members.read(self.cut(q, self.panels['Party Hunt']))
        if t >= self.next_table:
            self.next_table = t + self.tables_every
            r['tables'] = self.tables(q)
        return r

    def between(self, t: float, q: np.ndarray) -> dict:
        """Only the floating numbers, for a picture between two full readings."""
        return self.numbers.picture(t, self.cut(q, 'game_window'))

    def labels(self, G: np.ndarray, talk=()) -> tuple[list[dict], dict, tuple | None]:
        """-> (labels with tile positions relative to the own character, players with exact positions, scroll of the camera)."""
        me, tile = self.known.me, self.tile(G)
        if self.sharp:
            return self._sharp_labels(G, tile, talk)
        found, off = self._names_first(G, tile, talk)
        out, players = [], {}
        for o in found:
            player = o.name in self.known.players
            a = PLAYER_AT if player else AT
            x, y = o.cx / tile[0] - a[0], o.y / tile[1] - a[1]
            if player:
                players[o.name] = (round(x, 2), round(y, 2))
            out.append({'name': o.name, 'x': round(x - off[0]), 'y': round(y - off[1]), 'hp': None if o.hp is None else min(100, o.hp),
                        'conf': sureness(o)})
        return out, players, off

    def _names_first(self, G: np.ndarray, tile: tuple[float, float], talk=()) -> tuple[list[Label], tuple[float, float]]:
        """-> (labels, scroll of the camera), for a soft video and for a sharp one where the bars give few names."""
        me = self.known.me
        centre = PLAYER_AT[0] * tile[0], PLAYER_AT[1] * tile[1]
        found, loose = self.creatures.read(G, me, centre)
        if self.creatures.soft > .5:
            found = [o for o in found if not spoken(o, talk)]
            text = [(k.x - 110, k.y - 2, k.x + 80, k.base + 9) for k in talk]
            found += self.creatures.find_names([n for n in self.known.players if n != me], found, G, text)
        found = [o for o in found if not spoken(o, talk)]
        others = [o for o in found if o.name not in self.known.players] or found
        off = self.creatures.grid_phase(self.known.creatures, tile, others)
        if off:
            found = found + self.creatures.on_grid(self.known.creatures, tile, off, found, G)
            found += self.creatures.fill_gaps(self.known.creatures[:12], tile, off, found, G)
        return found + loose, off or (0., 0.)

    def _sharp_labels(self, G: np.ndarray, tile: tuple[float, float], talk=()) -> tuple[list[dict], dict, tuple]:
        """The same for a sharp video (:mod:`bars`).  A label without a readable name has the name '?', and what is known about it:
        ``player`` by its place inside the tile, ``hint`` with the points of names that fit a little."""
        k = self.known
        S, off = self.sharp.read(G, tile, k.players, k.creatures, k.me, lambda s: spoken(s, talk))
        more = [o for o in self._names_first(G, tile, talk)[0] if o.name != '?'] if self.look.way == 'both' else self._people(G, S, talk)
        S = self._shapes(G, S, talk)
        for n in k.players:                                          # nobody is at two places: the clearest letters count
            for s in sorted((s for s in S if s.name == n), key=lambda s: -s.points)[1:]:
                s.name, s.points, s.part = '?', 0., False
        S = [s for s in S if s.name != '?' or s.bar]
        if more:
            S, off = self.sharp.join(S, [Seen(o.name, o.cx, o.y, o.hp, max(0., 700 * (sureness(o) - .6)), o.bar, o.partial, o.name in k.players) for o in more], tile, k.players, off)
        out, players = [], {}
        for s in S:
            a = PLAYER_AT if s.player else AT
            x, y = s.cx / tile[0] - a[0], s.y / tile[1] - a[1]
            if s.name in self.known.players:
                players[s.name] = (round(x, 2), round(y, 2))
            q = {'name': s.name, 'x': round(x - off[0]), 'y': round(y - off[1]), 'hp': s.hp, 'conf': .3 if s.name == '?' else round(min(1., .6 + s.points / 700), 2)}
            if s.part:
                q['name_from'] = 'part'
            if s.name == '?':
                q.update(player=s.player, hint=s.hint)
                if s.odd:
                    q['odd'] = True
            out.append(q)
        return out, players, off

    def _people(self, G: np.ndarray, S: list, talk=()) -> list[Label]:
        """Members of the party that :mod:`bars` did not find, looked for by the whole name: a spell text often covers the bar of a player."""
        gone = [n for n in self.known.players if n != self.known.me and not any(s.name == n for s in S)]
        out: dict[str, Label] = {}
        tile = self.tile(G)
        for o in self.people.anywhere(G, gone) if gone else ():
            if abs(o.cx / tile[0] - PLAYER_AT[0]) < .4 and abs(o.y / tile[1] - PLAYER_AT[1]) < .4:
                continue                                             # the own character stands there
            if any(abs(o.cx - p.cx) < HALF and abs(o.y - p.y) < 6 for p in out.values()):
                continue                                             # a better name is there: "Some Knight" and "Some Druid"
            sure = o.conf - self.people.extra.get(o.name, 0) >= .64
            free = not any(s.name in self.known.players and abs(s.cx - o.cx) < HALF and abs(s.y - o.y) < 6 for s in S)
            if not spoken(o, talk) and (sure or free and not yellow(G, o, self.font.width(o.name))):
                out.setdefault(o.name, o)
        return list(out.values())

    def _shapes(self, G: np.ndarray, S: list, talk=()) -> list:
        """Names for the sure bars that have none: in a noisy picture the colours of the letters are wrong, but the shape is right."""
        k, more = self.known, [s for s in S if s.name == '?' and s.bar >= 12 and not s.odd]
        if more:
            self.creatures.see(G)
        for s, (n, v) in zip(more, self.creatures.over([(int(s.cx) - HALF, int(s.y)) for s in more])):
            if n != '?' and n != k.me and not (n in k.players and any(o.name == n for o in S)):
                s.name, s.points, s.player, s.hint = n, max(1., 700 * (v / .9 - .6)), n in k.players, None
                if spoken(s, talk):
                    s.name, s.points = '?', 0.
        return S

    def talk(self, G: np.ndarray, talk: list) -> list[tuple]:
        tile = self.tile(G)
        return [(k.who, round(k.x / tile[0] - 7.5, 2), round(k.base / tile[1] - 5, 2), k.lines) for k in talk]

    def vitals(self, q: np.ndarray) -> dict | None:
        if self.vit:
            pad = 60                                                 # numbers can stand beside the bars
            (x, y, w, h), (x2, y2, w2, h2) = self.vit['hp'], self.vit['mana']
            a, b = max(0, min(x, x2) - pad), max(0, min(y, y2) - 20)
            c, d = max(x + w, x2 + w2) + pad, max(y + h, y2 + h2) + 20
            p = native(q, self.sc, a * self.sc.x, b * self.sc.y, c - a, d - b)
            v = dict(self.vit)
            for k in ('hp', 'mana'):
                x, y, w, h = v[k]
                v[k] = x - a, y - b, w, h
                v[k + '_base'] = None if v[k + '_base'] is None else v[k + '_base'] - b
            return vitals.read(p, v, self.gl)
        if self.lay.has('skills'):
            p = self.cut(q, 'skills')
            if not self.skill_rows:
                self.skill_rows = {o[0]: o[3] for o in lists.table(p, self.gl) if o[0] in ('Hit Points', 'Mana')}
            a, b = (lists.number_at(p, self.gl, self.skill_rows[k]) if k in self.skill_rows else None for k in ('Hit Points', 'Mana'))
            if a or b:
                return {'hp': a and a[0], 'hp_max': None, 'hp_pct': None, 'mana': b and b[0], 'mana_max': None, 'mana_pct': None,
                        'conf': min(o[1] for o in (a, b) if o)}
            self.skill_rows = {}
        return None

    def tables(self, q: np.ndarray) -> dict:
        out = {}
        for k, box in self.panels.items():
            c = self.cut(q, box)
            old = self.pictures.get(k)
            g = c[..., 1].astype(np.int16)
            if old is not None and old.shape == g.shape and np.abs(g - old).max() < 60:
                continue
            self.pictures[k] = g
            types = by_type(c, self.figures[k]) if k in self.figures else []
            done = [o[3] for o in types] + ([b + TOP for b, *_ in self.members.lines] if k == 'Party Hunt' else [])
            L = lists.table(c, self.gl, self.panel_memory, done, self.digits.read)
            L = sorted(healing(L) + types if k == 'Impact Analyser' else L + types, key=lambda o: o[3])
            out[k] = [(a, v, s) for a, v, s, _ in L if v is not None and len(a) > 1 and not KILLED.match(a)]
        return out


def healing(L: list[tuple]) -> list[tuple]:
    """The Impact Analyser has "Total" and "All-Time High" two times, for damage and for healing.  The second ones become "Healing Total" ...
    When the panel is scrolled so far that the part is not clear, the line is left out."""
    out, part = [], None
    for i, (k, v, c, y) in enumerate(L):
        if v is None and k in ('Damage', 'Healing'):
            part = k
        elif k in ('HPS', 'Max-HPS', 'DPS', 'Max-DPS'):
            part = 'Healing' if 'HPS' in k else 'Damage'
        if k in ('Total', 'All-Time High') and v is not None:
            p = part or next(('Healing' if 'HPS' in o[0] else 'Damage' for o in L[i + 1:i + 3] if o[0] in ('HPS', 'Max-HPS', 'DPS', 'Max-DPS')), None)
            if p is None:
                continue
            k = f'Healing {k}' if p == 'Healing' else k
        out.append((k, v, c, y))
    return out


def sureness(o: Label) -> float:
    return round(min(1., o.conf / .9), 2) if o.name != '?' else .3


def spoken(o, talk) -> bool:
    """The name is a word of a spell text (Name casts: exura sio "Name"), not the label of a creature."""
    for k in talk:
        if o.name == k.who and abs(o.cx - k.x) < 60 and abs(o.y - NAME_UP - k.y) < 4:
            return True
        rows = [k.base - PITCH * i for i in range(len(k.lines))]
        if abs(o.cx - k.x) < 90 and any(abs(o.y - NAME_UP - y) < 4 and o.name.lower() in words.lower() for (words, _), y in zip(reversed(k.lines), rows)):
            return True
    return False


def yellow(G: np.ndarray, o: Label, width: int) -> bool:
    """Are the letters of this label in the colour of a spell text?  Such a text often looks like a short name."""
    x, y = o.cx - width // 2, o.y - NAME_UP
    A = G[max(0, y - 11):y + 4, max(0, x - 2):x + width + 2].astype(np.int16)
    v = A.max(2)
    return bool(A.size) and float(np.median((A[..., 2] - A[..., 0])[v >= np.percentile(v, 75)])) > 40


# -- names of a segment -----------------------------------------------------------------------------------------------------

def learn(layout: Layout, frames: list[np.ndarray], client: str | None = None, known: Known | None = None, note=lambda *_: None) -> Known:
    """Find the names of creatures and players in sampled frames of one segment."""
    k = known or Known()
    lst = creature_names(client_dir(client))
    k.client = bool(lst)
    if not layout.has('game_window'):
        return k
    R = FrameReader(layout, k, '-')                                   # the map is not needed for names
    G = [R.cut(q, 'game_window') for q in frames]
    if R.sharp and not k.look:                                       # where the letters stand must be known before the names can be read
        k.look = asdict(Look(letters_at(R.creatures, G)))
        R = FrameReader(layout, k, '-')
    book = Book(R.gl, k.all, creatures=lst)
    cast = Book(R.gl, k.players, suffix=' casts:', end=HEAD_END)
    party: Counter = Counter()
    hunt: Counter = Counter()
    lines = {'party_list': Counter(), 'battle_list': Counter()}
    pictures: dict[str, list[np.ndarray]] = {'party_list': [], 'battle_list': []}      # soft video: read their averages
    for i, (q, g) in enumerate(zip(frames, G)):
        a, b = R.creatures.read(g)
        text = R.speech.covers(g)
        book.look(R.creatures, [o for o in b + R.creatures.maybe if not any(x0 < o.cx < x1 and y0 < o.y < y1 for x0, y0, x1, y1 in text)])
        for part, mana in (('party_list', True), ('battle_list', False)):
            if layout.has(part) and R.creatures.soft > .5:
                pictures[part] += lists.name_pictures(R.cut(q, part))
            elif layout.has(part):
                for o in lists.rows(R.cut(q, part), R.gl, mana):
                    book.hint(o['name'], o['conf'])
                    lines[part][o['name']] += o['conf']
                    if mana:
                        cast.hint(o['name'], o['conf'])
                        party[o['name']] += 1
        if R.members and i % 4 == 0:                                  # the party in the Party Hunt panel, with the own character
            for m in R.members.read(R.cut(q, R.panels['Party Hunt'])):
                for b in (book, cast):
                    b.hint(m['name'], min(m['c'].values()))
                hunt[m['name']] += 1
        for s, text, conf in R.speech.headers(g):
            cast.note(text, conf, s)
        # known names are found faster than unknown ones, but the averages of a soft video need all the pictures
        if (i % 8 == 7 and R.creatures.soft <= .5) or i == len(frames) - 1:
            need = max(3., .1 * (i + 1))
            for part, P in pictures.items():
                if P:
                    lines[part] = Counter(read_pictures(P, R.gl))
                    book.hints.update(lines[part])
            cast.hints.update(lines['party_list'] if pictures['party_list'] else {})
            members = vote(lines['party_list'], need)
            party.update(members)
            for n in [*members, *(from_pictures(pictures['battle_list'], R.gl, lst) if pictures['battle_list'] and lst else from_list(lines['battle_list'], lst, need))]:
                if n not in book.names:
                    book.names.append(n)
                R.creatures.names.add(n)
            for n in [*members, *(n for n in hunters(hunt, members) if not any(_near(n, p) for p in k.players))]:
                if n not in k.players:
                    k.players.append(n)
                    R.speech.add(n)
            for n in cast.learn(good=.6):                            # the spell text is easier to read than the labels
                R.speech.add(n)
                R.creatures.names.add(n)
                book.names.append(n)
            for n in book.learn():
                R.creatures.names.add(n)
        note(i + 1, len(frames))
    k.players += [n for n in cast.names if n not in k.players]
    R.creatures = Reader(R.gl, list(dict.fromkeys(book.names + k.all)), at=R.look.at)
    middle: Counter = Counter()
    twice: Counter = Counter()
    seen: Counter = Counter()
    for g in G:
        tile = R.tile(g)
        c: Counter = Counter()
        for o in R.creatures.read(g)[0]:
            if o.conf < .6:
                continue
            c[o.name] += 1
            if abs(o.cx / tile[0] - PLAYER_AT[0]) < .4 and abs(o.y / tile[1] - PLAYER_AT[1]) < .4:
                middle[o.name] += 1
        for w in {w for w, x, y, _ in R.talk(g, R.speech.read(g)) if abs(x) < .3 and abs(y) < .3 and w != '?'}:
            middle[w] += 1
        for n, v in c.items():
            seen[n] += 1
            twice[n] += v > 1
    low = {n.lower() for n in lst}
    monsters = {n for n in seen if n.lower() in low or twice[n] > .1 * seen[n] + 1}
    if k.me is None:
        others = vote(lines['party_list'], max(3., .1 * len(G)))
        k.me = own_name({n: v for n, v in middle.items() if n not in monsters or n in k.players}, others, hunters(hunt, others), max(2, .1 * len(G)))
    for n in list(R.creatures.names.full):
        if n == k.me or n in k.players:
            k.players += [n] if n not in k.players else []
        elif n not in monsters and any(_near(n, p) for p in party):
            k.players.append(n)
        elif n not in k.creatures:
            k.creatures.append(n)
    k.creatures = sorted((n for n in k.creatures if n not in k.players), key=lambda n: -seen[n])
    if R.sharp:
        k.look = look_of(R, G, R.look.at)
    return k


def hunters(seen: Counter, others: list[str]) -> list[str]:
    """Members in the Party Hunt panel that were read again and again and that are not in the party list."""
    most = max(seen.values(), default=0)
    return [n for n in vote(seen, max(2., .5 * most)) if not any(_near(n, o) for o in others)]


def own_name(middle: dict[str, float], others: list[str], hunt: list[str], least: float) -> str | None:
    """The own character is in the middle of the picture and never in its own party list.  When its label and words were not read there: the only
    member of the party hunt that is not in the list."""
    z = [(v, n) for n, v in middle.items() if v >= least and not any(_near(n, o) for o in others)]
    return max(z)[1] if z else hunt[0] if others and len(hunt) == 1 else None


def measured(layout: Layout, frames: list[np.ndarray], k: Known) -> Known:
    """For names that are given and not learned: find out only how this video draws its labels."""
    R = FrameReader(layout, k, '-') if layout.has('game_window') else None
    if R and R.sharp:
        k.look = look_of(R, [R.cut(q, 'game_window') for q in frames])
    return k


def look_of(R: FrameReader, pictures: list[np.ndarray], at: tuple[int, int] | None = None) -> dict:
    """How this video draws its labels (:func:`bars.measure`), with the names that ``R`` knows.  ``pictures``: of the game window."""
    k = R.known
    return asdict(measure(pictures[::max(1, len(pictures) // 20)], R.font, [*k.players, *k.creatures[:20]], at or letters_at(R.creatures, pictures)))


def letters_at(R: Reader, pictures: list[np.ndarray]) -> tuple[int, int]:
    """Where a sharp video puts the names over the bars, from the words that stand there.  No name is needed."""
    f, some = Finder(), pictures[::max(1, len(pictures) // 12)]
    now: list = [None]

    def words(G, b, row):
        if now[0] is not G:
            R.see(G)
            now[0] = G
        w = middle(R.words(Label('?', b.x + 15, b.y, b.hp, 0., colour=(R.bar_colour(G, b.x, b.y) or (None,))[0]), row + 1), R.gl, 7)
        return [(int(np.floor((w.x0 + w.x1) / 2 - SIDE)), -w.cost)] if w and len(w.text) > 4 and w.conf > .5 else []
    return words_at(some, [[b for b in f.find(G) if b.sure and b.fill >= 5 and 90 < b.x < G.shape[1] - 120] for G in some], words)


def _near(a: str, b: str) -> bool:
    from difflib import SequenceMatcher
    return SequenceMatcher(None, a.lower(), b.lower()).ratio() > .84
