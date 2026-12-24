"""Reads single frames with one layout.  What needs more than one frame (casts, tracks) is in :mod:`events`."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

import cv2
import numpy as np

from . import lists, vitals
from .chat import Chat
from .creatures import AT, NAME_UP, Reader, short
from .font import default_font
from .gamedata import client_dir, creature_names
from .layout import Layout, check
from .mapmatch import WIDE, H as MAP_H, W as MAP_W, WorldMap, floor_of
from .names import Book, from_list, from_pictures, read_pictures, vote
from .slots import Amounts, Cooldowns, Equipment
from .speech import HEAD_END, PITCH, Speech, yellow
from .text import glyphs, native

PLAYER_AT = (7.27, 4.73)          # the label of a player is a quarter of a tile up and to the left
TABLES = ('Skills', 'XP Analyser', 'Hunt Analyser', 'Party Hunt', 'Input Analyser', 'Impact Analyser', 'Supply Analyser', 'Loot Analyser')


@dataclass
class Known:
    """Names of one layout segment."""
    creatures: list[str] = field(default_factory=list)
    players: list[str] = field(default_factory=list)
    me: str | None = None
    client: bool = False                                             # the names of the person's own client were used

    @property
    def all(self) -> list[str]:
        return self.players + [n for n in self.creatures if n not in self.players]


class FrameReader:
    def __init__(self, layout: Layout, known: Known | None = None, client: str | None = None, lists_every: float = 1., tables_every: float = 5.):
        self.lay, self.known = layout, known or Known()
        self.sc = layout.scale
        self.font = default_font()
        self.gl = glyphs(self.sc)
        self.creatures = Reader(self.gl, self.known.all)
        self.creatures.extra = {n: short(n) for n in self.known.creatures if short(n)}
        self.speech = Speech(self.gl, names=self.known.players)
        self.map = WorldMap(client_dir(client)) if layout.has('minimap') else None
        self.amounts = Amounts(layout, glyphs(self.sc, size=8))
        self.equipment = Equipment()
        self.cooldowns = Cooldowns(layout)
        self.chat = Chat(self.gl) if layout.has('chat') else None
        self.chat_picture: np.ndarray | None = None
        self.lists_every, self.tables_every = lists_every, tables_every
        self.next_list = self.next_table = -1e9
        self.memory = lists.Memory()
        self.panel_memory = lists.Memory(250, 12., 18.)
        self.vit = self._vitals()
        self.skill_rows: dict[str, int] = {}
        self.pictures: dict[str, np.ndarray] = {}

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
        if r['ok'] < .45:
            return r
        r['vitals'] = self.vitals(q)
        if self.lay.has('game_window'):
            G = self.cut(q, 'game_window')
            talk = self.speech.read(G)
            r['labels'], r['players'], r['phase'] = self.labels(G, talk)
            r['talk'] = self.talk(G, talk)
            r['used'] = self.speech.used_item(G)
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
        if t >= self.next_table:
            self.next_table = t + self.tables_every
            r['tables'] = self.tables(q)
        return r

    def labels(self, G: np.ndarray, talk=()) -> tuple[list[dict], dict, tuple | None]:
        """-> (labels with tile positions relative to the own character, players with exact positions, scroll of the camera)."""
        me, tile = self.known.me, self.tile(G)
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
        off = off or (0., 0.)
        out, players = [], {}
        for o in found + loose:
            player = o.name in self.known.players
            a = PLAYER_AT if player else AT
            x, y = o.cx / tile[0] - a[0], o.y / tile[1] - a[1]
            if player:
                players[o.name] = (round(x, 2), round(y, 2))
            out.append({'name': o.name, 'x': round(x - off[0]), 'y': round(y - off[1]), 'hp': None if o.hp is None else min(100, o.hp),
                        'conf': round(min(1., o.conf / .9), 2) if o.name != '?' else .3})
        return out, players, off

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
        for p in self.lay.parts.get('panels', {}).get('items', []):
            if p['title'] not in TABLES or p['title'] in out:
                continue
            c = self.cut(q, p['rect'])
            old = self.pictures.get(p['title'])
            g = c[..., 1].astype(np.int16)
            if old is not None and old.shape == g.shape and np.abs(g - old).max() < 60:
                continue
            self.pictures[p['title']] = g
            out[p['title']] = [(k, v, s) for k, v, s, _ in lists.table(c, self.gl, self.panel_memory) if v is not None]
        return out


def spoken(o, talk) -> bool:
    """The name is a word of a spell text (Name casts: exura sio "Name"), not the label of a creature."""
    for k in talk:
        if o.name == k.who and abs(o.cx - k.x) < 60 and abs(o.y - NAME_UP - k.y) < 4:
            return True
        rows = [k.base - PITCH * i for i in range(len(k.lines))]
        if abs(o.cx - k.x) < 90 and any(abs(o.y - NAME_UP - y) < 4 and o.name.lower() in words.lower() for (words, _), y in zip(reversed(k.lines), rows)):
            return True
    return False


# -- names of a segment -----------------------------------------------------------------------------------------------------

def learn(layout: Layout, frames: list[np.ndarray], client: str | None = None, known: Known | None = None, note=lambda *_: None) -> Known:
    """Find the names of creatures and players in sampled frames of one segment."""
    k = known or Known()
    lst = creature_names(client_dir(client))
    k.client = bool(lst)
    if not layout.has('game_window'):
        return k
    R = FrameReader(layout, k, '-')                                   # the map is not needed for names
    book = Book(R.gl, k.all, creatures=lst)
    cast = Book(R.gl, k.players, suffix=' casts:', end=HEAD_END)
    party: Counter = Counter()
    lines = {'party_list': Counter(), 'battle_list': Counter()}
    pictures: dict[str, list[np.ndarray]] = {'party_list': [], 'battle_list': []}      # soft video: read their averages
    G = [R.cut(q, 'game_window') for q in frames]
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
            for n in members:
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
    R.creatures = Reader(R.gl, list(dict.fromkeys(book.names + k.all)))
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
        z = [(v, n) for n, v in middle.items() if n not in monsters or n in k.players]
        if z and max(z)[0] >= max(2, .1 * len(G)):
            k.me = max(z)[1]
    for n in list(R.creatures.names.full):
        if n == k.me or n in k.players:
            k.players += [n] if n not in k.players else []
        elif n not in monsters and any(_near(n, p) for p in party):
            k.players.append(n)
        elif n not in k.creatures:
            k.creatures.append(n)
    k.creatures = sorted((n for n in k.creatures if n not in k.players), key=lambda n: -seen[n])
    return k


def _near(a: str, b: str) -> bool:
    from difflib import SequenceMatcher
    return SequenceMatcher(None, a.lower(), b.lower()).ratio() > .84
