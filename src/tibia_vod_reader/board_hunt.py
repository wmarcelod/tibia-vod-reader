"""The rows of the board from a hunt folder: the tables of one or more screens and of the game log.

One screen gives the pictures.  The creatures of another screen come into the same picture when their places can be compared: both places are on the map, or the
two players see each other, because then one picture says how many tiles are between them.  The clocks have to fit for this, and that is measured: A sees B
at (dx, dy) while B sees A at (-dx, -dy), or, when they see each other too rarely, both have the same monsters on the same tiles.  When the clocks do not fit,
the other screen is left out and the page says why."""
from __future__ import annotations

import json
import os
from collections import Counter, defaultdict

import numpy as np

from .analysis.report import Words
from .board_rows import (CHAT, ELSEWHERE, FILLED, FROM_LIST, GROUPS, LEAST, LOGGED, MONSTER, OTHER, PLAYER, SCREEN, SINGLE, SUMMON, UNKNOWN, UNSURE, finish, short)
from .board_text import TEXT, refuse
from .spells import spell_table
from .tables import store
from .tables.schema import NEVER, T

KIND = {'person': PLAYER, 'monster': MONSTER, 'summon': SUMMON}
SOURCES = 'video', 'game_log'                                        # any other kind is left alone
VIEW = 7, 5                                                          # tiles that a screen shows on each side
HOLE = 2.2                                                           # steps without a picture
MAP = 'map', 'carried'
PAIRS, FITS = 30, .5                                                 # pictures in which both see each other, and the share of them with places that agree
LOOK = 15_000                                                        # ms: how far a better clock is searched for
SAMPLE, SHARED = 400, .25                                            # clocks from monsters: pictures that are compared, and the least share on one tile
KEPT = 2100                                                          # ms: so long at most is a bar shown that is read less often than the pictures
CLEARER = 2                                                          # monsters that a tile beside the read place must fit more
HOLD = 3000                                                          # ms: so long the last place of the other screen is used while nobody sees anybody
APART = 2                                                            # tiles between one walking monster on two screens: two pictures, two instants
SAME, WHOLE = 1000, 2000                                             # ms between two records of one spell: of two pictures, and of a picture and the log
STATES = {'not_seen': 0, 'not_read': 1, 'read': 2}
SEEN_BY_THE_BOARD = 'position', 'monsters'                           # channels that the board shows by itself
CHANNELS = 'hp', 'mana', 'attack', 'healing', 'support'
none = lambda v: v is None or v != v
Rows = dict[str, np.ndarray]


class _Names:
    """People by pseudonym, creatures by species.  ``anonymous``: a species that can be a person is left out."""

    def __init__(self, t: dict[str, Rows], anonymous: bool, w: Words):
        from .tables.share import _species
        P, N = t['people'], t['entities']
        self.out: list[list] = []
        self.number: dict[str, int] = {}
        self.w, self.anonymous = w, anonymous
        self.sure = {s.lower() for s in _species(t)} if anonymous else set()
        self.role = {int(e): r for e, r in zip(P['entity'], P['role'])}
        self.person = {int(e): p for e, p in zip(P['entity'], P['person'])}
        self.kind = dict(zip(N['entity'].tolist(), N['kind'].tolist()))
        species = {s for s in N['species'].tolist() if s}
        self.case = {s.lower(): s for s in sorted(species, key=str.islower, reverse=True)}      # the log writes them in small letters
        self.kinds = {e: self.case[s.lower()] if s else None for e, s in zip(N['entity'].tolist(), N['species'].tolist())}
        self.scope = dict(zip(N['entity'].tolist(), N['id_scope'].tolist()))

    def _put(self, name: str, job: str | None = None) -> int:
        if name not in self.number:
            self.number[name] = len(self.out)
            self.out.append([name, self.w(job) if job in self.w.t else job, job] if job else [name, None, None])
        return self.number[name]

    def species(self, name: str | None) -> int | None:
        name = self.case.get(name.lower(), name) if name else None
        return None if not name or self.anonymous and name.lower() not in self.sure else self._put(name)

    def __call__(self, e) -> int | None:
        """Name of an entity."""
        if none(e):
            return None
        e = int(e)
        if e in self.person:
            return self._put(self.person[e], self.role.get(e))
        return None if self.anonymous and self.kind.get(e) == 'summon' else self.species(self.kinds.get(e))      # a summon can have a name of a player in it


class _Screen:
    """The pictures of one video source, in the order of time."""

    def __init__(self, t: dict[str, Rows], source: int, viewer: int, first: int, last: int):
        F = t['frames']
        q = np.flatnonzero((F['source'] == source) & F['client'] & (F['t_ms'] >= first) & (F['t_ms'] <= last))
        q = q[np.argsort(F['t_ms'][q], kind='stable')]
        self.source, self.viewer, self.F = source, viewer, store.pick(F, q)
        self.t = self.F['t_ms'].astype('i8')
        self.off = np.sort(F['t_ms'][(F['source'] == source) & ~F['client'].astype(bool)])      # the client was not on the screen
        S = t['sources']
        i = int(np.flatnonzero(S['source'] == source)[0])
        d = np.diff(self.t)
        self.step = float(S['step_ms'][i]) if S['step_ms'][i] == S['step_ms'][i] else float(np.median(d)) if len(d) else 500.
        self.offset = int(S['offset_ms'][i])
        self.placed = ~np.isnan(self.F['x'])
        self.on_map = np.isin(self.F['place'].astype(str), MAP) & self.placed
        P = t['positions']
        q = np.flatnonzero((P['source'] == source) & (P['obs'] != 'listed'))
        order = np.argsort(self.F['frame'], kind='stable')
        k = np.searchsorted(self.F['frame'][order], P['frame'][q])
        ok = k < len(order)
        ok[ok] = self.F['frame'][order][k[ok]] == P['frame'][q][ok]
        q, k = q[ok], order[k[ok]]
        o = np.argsort(k, kind='stable')
        self.P, k = store.pick(P, q[o]), k[o]
        self.a, self.b = np.searchsorted(k, np.arange(len(self.t))), np.searchsorted(k, np.arange(len(self.t)), 'right')
        self.kind = None
        self.rows = [*zip(self.P['entity'].tolist(), self.P['dx'].tolist(), self.P['dy'].tolist(), self.P['hp_pct'].tolist(), self.P['conf'].tolist(),
                          (self.P['obs'] == 'seen').tolist(), (self.P['known_ms'] == NEVER).tolist())]

    def picture(self, k: int) -> list[tuple]:
        """[(entity, dx, dy, health, conf, seen, never confirmed)]"""
        return [r for r in self.rows[self.a[k]:self.b[k]] if r[1] == r[1] and r[2] == r[2]]

    def nearest(self, t: int) -> int | None:
        i = int(np.searchsorted(self.t, t))
        k = min((j for j in (i - 1, i) if 0 <= j < len(self.t)), key=lambda j: abs(self.t[j] - t), default=None)
        return k if k is not None and abs(self.t[k] - t) <= self.step / 2 + 1 else None

    def sight(self, e: int) -> np.ndarray:
        """Pictures in which this player was read: t, dx, dy."""
        m = (self.P['entity'] == e) & (self.P['obs'] == 'seen') & ~np.isnan(self.P['dx']) & ~np.isnan(self.P['dy'])
        return np.c_[self.P['t_ms'][m], self.P['dx'][m], self.P['dy'][m]].astype('i8')


# -- two screens --------------------------------------------------------------------------------------------------------------

def _mirror(A: np.ndarray, B: np.ndarray, near: float, shift: int = 0) -> tuple[float, int]:
    """Share of the pictures in which A sees B where B sees A, within one tile -> (share, pictures)."""
    if not len(A) or not len(B):
        return 0., 0
    t = B[:, 0] + shift
    i = np.clip(np.searchsorted(t, A[:, 0]), 1, max(1, len(t) - 1))
    i = np.minimum(i, len(t) - 1)
    i = np.where(np.abs(t[np.maximum(i - 1, 0)] - A[:, 0]) <= np.abs(t[i] - A[:, 0]), np.maximum(i - 1, 0), i)
    ok = np.abs(t[i] - A[:, 0]) <= near
    n = int(ok.sum())
    return (float((np.abs(A[ok, 1:] + B[i[ok], 1:]).max(1) <= 1).mean()) if n else 0.), n


class _Joined:
    """The other screen ``b`` in the pictures of ``a``: for each picture its picture of the same moment, and how many tiles its player is away."""

    def __init__(self, a: _Screen, b: _Screen, kind: dict[int, str], species: dict[int, str]):
        self.a, self.b, self.kind, self.species = a, b, kind, species
        A, B, near = a.sight(b.viewer), b.sight(a.viewer), max(a.step, b.step) / 2 + 1
        self.share, self.n = _mirror(A, B, near)
        self.why = self.better = None
        self.checked = self.n >= PAIRS                               # were the clocks compared at all?
        self.blind = not any(kind.get(r[0]) == 'monster' for r in a.rows)      # the reader of the own screen has no monsters: nothing to compare
        both_map = bool(a.on_map.any() and b.on_map.any())
        if self.checked and self.share < FITS:
            step = int(max(100, min(a.step, b.step)))
            z = max((*_mirror(A, B, near, d), -abs(d), d) for d in range(-LOOK // step * step, LOOK + 1, step))
            self.why = 'clocks'
            self.better = (z[3] / 1000, z[0], z[1]) if z[0] >= .6 and z[1] >= PAIRS else None
        elif not self.checked and both_map:
            self._monsters()
        elif not self.checked:
            self.why = 'apart'
        self.at: list[tuple[int, int, int] | None] = [None] * len(a.t)          # (picture of b, x, y)
        self.pictures = self.placed = 0
        self.hit: Counter = Counter()                                # monsters of b in the field of a: the same tile, beside it, not there
        self.link: dict[int, int] = {}
        self.sees = {t: (x, y) for t, x, y in A.tolist()}              # where the own screen shows the other player
        if self.why not in ('clocks', 'monsters'):
            self._places()

    def _fit(self, here: list, there: list) -> Counter:
        """How many monsters of the other screen stand on one of the same name, for each place that its player can have."""
        mine: dict[str, set] = defaultdict(set)
        for e, x, y, *_ in here:
            if self.kind.get(e) == 'monster':
                mine[self.species.get(e)].add((x, y))
        return Counter((p - x, q - y) for e, x, y, *_ in there if self.kind.get(e) == 'monster' for p, q in mine.get(self.species.get(e), ()))

    @staticmethod
    def _best(O: list, fit: Counter) -> tuple[int, int]:
        """The players walk at slightly different moments, and a place on the map can be a tile wrong: the monsters say which place is right."""
        o = max(O, key=lambda o: fit[o])
        near = max(((x + i, y + j) for x, y in O for i in (-1, 0, 1) for j in (-1, 0, 1)), key=lambda q: (fit[q], -abs(q[0] - o[0]) - abs(q[1] - o[1])))
        return near if fit[near] >= fit[o] + CLEARER else o

    def _monsters(self) -> None:
        """The clocks, when the two do not see each other often enough: with a wrong offset the monsters of the common field are not on the same tiles."""
        a, b = self.a, self.b
        K = np.flatnonzero(a.on_map)
        K = K[np.linspace(0, len(K) - 1, min(SAMPLE, len(K))).astype(int)].tolist()

        def share(late: int) -> tuple[float, int]:
            n = same = 0
            for k in K:
                j = b.nearest(int(a.t[k]) - late)
                if j is None or not b.on_map[j] or a.F['z'][k] != b.F['z'][j]:
                    continue
                o = int(b.F['x'][j] - a.F['x'][k]), int(b.F['y'][j] - a.F['y'][k])
                if abs(o[0]) > 2 * VIEW[0] or abs(o[1]) > 2 * VIEW[1]:
                    continue
                here, there = a.picture(k), [r for r in b.picture(j) if r[5]]
                if not any(self.kind.get(r[0]) == 'monster' for r in here):
                    continue                                         # it can be that they were not read
                fit = self._fit(here, there)
                o = self._best([o], fit)
                n += sum(self.kind.get(e) == 'monster' and abs(x + o[0]) <= VIEW[0] and abs(y + o[1]) <= VIEW[1] for e, x, y, *_ in there)
                same += fit[o]
            return (same / n if n else 0.), n
        now, n = share(0)
        z = max(((*q, -abs(d), d) for d in range(-LOOK, LOOK + 1, 1000) for q in [share(d)] if q[1] >= PAIRS), default=(0., 1, 0, 0))
        clear = z[0] - now > max(.1, 1.5 / min(max(n, 1), z[1]) ** .5)          # three standard errors, if the monsters were all independent
        self.checked = n >= PAIRS or z[0] >= FITS and clear
        if self.checked and (n < PAIRS or now < SHARED or clear):
            self.why, self.share, self.n = 'monsters', now, n
            self.better = (z[3] / 1000, z[0], z[1]) if z[3] and z[0] >= FITS and clear else None

    def _places(self) -> None:
        a, b = self.a, self.b
        votes: dict[int, Counter] = defaultdict(Counter)
        sees = self.sees
        seen = {t: (-x, -y) for t, x, y in b.sight(a.viewer).tolist()}
        xy = lambda s, k: (float(s.F['x'][k]), float(s.F['y'][k])) if s.placed[k] else None
        last = None                                                  # (time, both segments, how far the two systems are from each other)
        for k, t in enumerate(a.t.tolist()):
            j = b.nearest(t)
            if j is None:
                continue
            self.pictures += 1
            if self.why:
                continue
            p, q, zone = xy(a, k), xy(b, j), (int(a.F['segment'][k]), int(b.F['segment'][j]))
            O = [sees.get(t), seen.get(int(b.t[j]))]
            if a.on_map[k] and b.on_map[j] and a.F['z'][k] == b.F['z'][j]:
                O.insert(0, (q[0] - p[0], q[1] - p[1]))
            if last and p and q and last[1] == zone and t - last[0] <= HOLD:
                O.append((last[2][0] + q[0] - p[0], last[2][1] + q[1] - p[1]))
            O = list(dict.fromkeys((int(x), int(y)) for x, y in filter(None, O)))
            if not O:
                continue
            here, there = a.picture(k), b.picture(j)
            fit = self._fit(here, there)
            o = self._best(O, fit)
            self.at[k] = (j, *o)
            self.placed += 1
            if (sees.get(t) or seen.get(int(b.t[j])) or fit[o] >= fit[O[0]] + CLEARER) and p and q:       # they see each other, or the monsters are clear
                last = t, zone, (o[0] - q[0] + p[0], o[1] - q[1] + p[1])
            for e, f, how in self._pairs(here, there, o):
                if how != 'hidden':
                    self.hit[how] += 1
                    if f is not None:
                        votes[e][f] += 1
        for e, c in votes.items():
            f, n = c.most_common(1)[0]
            if n >= 2 and n > .5 * sum(c.values()):
                self.link[e] = f

    def _pairs(self, here: list, there: list, o: tuple[int, int]) -> list[tuple[int, int | None, str]]:
        """Monsters that both screens show: first on the same tile, then beside it.  -> (monster of b, monster of a, how).  Those that the other screen only
        filled in come last and are ``hidden``: they say nothing about how well the screens agree.  Of two on one tile the one that was read comes first."""
        free = [(e, x, y) for e, x, y, *_ in sorted(here, key=lambda r: not r[5]) if self.kind.get(e) == 'monster']
        out = []
        for read in (True, False):
            left = [(e, x + o[0], y + o[1]) for e, x, y, _, _, seen, _ in there
                    if self.kind.get(e) == 'monster' and seen == read and abs(x + o[0]) <= VIEW[0] and abs(y + o[1]) <= VIEW[1]]
            for how, far in (('same', 0), ('beside', 1), ('beside', APART)):
                rest = []
                for e, x, y in left:
                    m = next((q for q in free if max(abs(q[1] - x), abs(q[2] - y)) <= far and self.species.get(q[0]) == self.species.get(e)), None)
                    if m:
                        free.remove(m)
                        out.append((e, m[0], how if read else 'hidden'))
                    else:
                        rest.append((e, x, y))
                left = rest
            out += [(e, None, 'alone' if read else 'hidden') for e, *_ in left]
        return out

    def more(self, k: int, here: list) -> list[tuple]:
        """Rows of the other screen that this picture does not have, with the places from the own character.  A monster that the own screen only filled in, and
        that the other one read, is there with the place and the health of the other."""
        j, ox, oy = self.at[k]
        there = self.b.picture(j)
        mine = {r[0]: r for r in here}
        pair = {e: f for e, f, _ in self._pairs(here, there, (ox, oy)) if f is not None}
        out, done = [], set()
        for e, x, y, hp, conf, seen, never in there:
            if e == self.a.viewer:
                continue
            e = pair.get(e) or self.link.get(e, e)
            old = mine.get(e)
            if old is not None and (old[5] or not seen) or e in done:             # what the own screen read itself stays
                continue
            done.add(e)
            out.append((e, x + ox, y + oy, hp, conf, seen, never))
        e = self.b.viewer                                            # his own screen does not list him, but it shows where he is
        if e not in done and (e not in mine or not mine[e][5]):
            out.append((e, ox, oy, float('nan'), 1., True, False))
        return out


# -- the folder ---------------------------------------------------------------------------------------------------------------

def screens(t: dict[str, Rows]) -> list[tuple[int, int, int]]:
    """Video sources with pictures: (source, viewer, pictures), the one with the most pictures first."""
    F, S = t['frames'], t['sources']
    n = {int(s): int((F['client'] & (F['source'] == s)).sum()) for s in S['source']}
    Z = [(int(s), int(v), n[int(s)]) for s, k, v in zip(S['source'], S['kind'], S['viewer']) if k == 'video' and v == v and n[int(s)]]
    return sorted(Z, key=lambda z: (-z[2], z[0]))


def build(folder: str, start: float | None = None, end: float | None = None, anonymous: bool = False, lang: str = 'en', screen: str | None = None) -> dict:
    """``start`` and ``end``: seconds of the hunt.  ``screen``: person whose screen is shown alone; without it all screens together."""
    info = store.info(folder)
    if not store.parquet() and any(os.path.exists(os.path.join(folder, f'{n}.parquet')) for n in T):
        raise refuse('no_pyarrow', f'{folder}: reading Parquet files needs pyarrow (pip install pyarrow)')
    try:
        t = store.read_all(folder)
    except (FileNotFoundError, KeyError) as e:
        raise refuse('not_complete', f'{folder}: the tables of the hunt are not complete ({e})') from None
    except (ValueError, OSError) as e:                               # the message does not always say which hunt it is
        raise ValueError(f'{folder}: {e}') from None
    try:
        return tables(t, info, start, end, anonymous, lang, screen, folder)
    except (KeyError, TypeError, IndexError, AttributeError) as e:
        raise ValueError(f'{folder}: a table has a value that does not fit the others ({type(e).__name__}: {e})') from None


def tables(t: dict[str, Rows], info: dict, start: float | None = None, end: float | None = None, anonymous: bool = False, lang: str = 'en',
           screen: str | None = None, folder: str = 'the hunt') -> dict:
    """The same for tables that are in memory."""
    if start is not None and end is not None and start >= end:
        raise refuse('no_pictures', f'the end of the time range ({end:g} s) is not after its start ({start:g} s)')
    w, text = Words(lang), TEXT[lang]
    names = _Names(t, anonymous, w)
    Z = screens(t)
    if not Z:
        raise refuse('no_video', f'{folder}: no screen of this hunt has pictures, and the board needs at least one video')
    if screen is not None:
        chosen = [z for z in Z if names.person.get(z[1]) == screen] or [z for z in Z if names.role.get(z[1]) == screen]
        if len(chosen) != 1:
            raise refuse('no_screen', f'{folder}: there is no screen of {screen!r}; there are: {", ".join(names.person.get(z[1], "?") for z in Z)}')
        Z = chosen
    whole = t['frames']['t_ms'][(t['frames']['source'] == Z[0][0]) & t['frames']['client']]
    first, last = int(whole.min()) if start is None else round(start * 1000), int(whole.max()) if end is None else round(end * 1000)
    if not ((whole >= first) & (whole <= last)).any():
        raise refuse('no_pictures', f'{folder}: there are no pictures from {first / 1000:g} s to {last / 1000:g} s; '
                                    f'this screen goes from {whole.min() / 1000:g} s to {whole.max() / 1000:g} s')
    a = _Screen(t, Z[0][0], Z[0][1], first, last)
    a.kind = names.kind
    J = []
    for s, v, _ in Z[1:]:
        b = _Screen(t, s, v, first - 1000, last + 1000)
        if len(b.t) and v != a.viewer:
            J.append(_Joined(a, b, names.kind, names.kinds))
    used = [j for j in J if j.why not in ('clocks', 'monsters')]
    logs = [int(s) for s, k in zip(t['sources']['source'], t['sources']['kind']) if k == 'game_log']
    good = [a.source, *(j.b.source for j in used), *logs]
    who, frames = _frames(t, a, used, names)
    me = names(a.viewer)
    acts = _acts(t, a, used, logs, names, anonymous, first, last)
    E = t['events']
    mine = lambda kind: [i for i in np.flatnonzero((E['kind'] == kind) & (E['source'] == a.source) & (E['hi_ms'] >= first) & (E['hi_ms'] <= last))]
    P = t['people']
    members = [e for e, p, r in zip(P['entity'].tolist(), P['party'].tolist(), P['role']) if p == 1 or p != p and r]
    members = [n for n in dict.fromkeys([me, *(names(e) for e in members)]) if n is not None]
    knights = [names(e) for e, p, r in zip(P['entity'].tolist(), P['party'].tolist(), P['role']) if r == 'knight' and p != 0]
    totals = _totals(t, good, logs, names, first, last)
    cover, absent = _cover(t, good, names, members, first, last)
    seconds = sum(f[1] for f in frames)
    d = {'lang': lang, 'file': w('reading') + ' 1' if anonymous else str(info.get('hunt') or os.path.basename(folder.rstrip('/\\'))),
         'start': short(first / 1000), 'end': short((last + a.step) / 1000),
         'fps': short(round(1000 / a.step, 2)), 'step': short(a.step / 1000), 'seconds': short(seconds), 'map': bool(a.on_map.all()), 'me': me,
         'leader': knights[0] if len(knights) == 1 else None, 'names': names.out, 'members': members, 'who': who, 'frames': frames, 'acts': acts,
         'target': [[short(E['hi_ms'][i] / 1000), _uid(E['target'][i])] for i in mine('target')],
         'attacker': [[short(E['hi_ms'][i] / 1000), _uid(E['actor'][i])] for i in mine('attacker') if E['actor'][i] == E['actor'][i]],
         'cuts': [short(E['hi_ms'][i] / 1000) for i in mine('cut')], 'numbers': any(q[1] == 'n' for q in acts), 'totals': totals, 'cover': cover,
         'absent': absent,
         'screens': [names(j.b.viewer) for j in used], 'sentences': _sentences(a, J, names, text, w, bool(logs)), 'logged': any(q[1] == 'l' for q in acts),
         'film': short(-a.offset / 1000), 'hunt': True,
         'video': {'width': None, 'height': None, 'duration': None}, 'source': None}
    return finish(d)


_uid = lambda e: None if none(e) else int(e)


def _sentences(a: _Screen, J: list[_Joined], names: _Names, text: dict, w: Words, logged: bool) -> list[str]:
    """What the page says about its sources, with the numbers and how many pictures they are from."""
    call = lambda e: names.person.get(e, '?')
    out = [text['screen_of'].format(who=call(a.viewer), n=w.num(len(a.t)))]
    for j in J:
        who = call(j.b.viewer)
        unchecked = '' if j.checked else ' ' + text['screen_unchecked']
        if j.why in ('clocks', 'monsters'):
            out.append(text['screen_clocks' if j.why == 'clocks' else 'screen_monsters'].format(who=who, p=w.percent(100 * j.share), n=w.num(j.n))
                       + (' ' + text['screen_better'].format(s=w.num(j.better[0], 1), p=w.percent(100 * j.better[1]), n=w.num(j.better[2])) if j.better else ''))
        elif j.why == 'apart':
            out.append(text['screen_apart'].format(who=who, n=w.num(j.n)) + unchecked)
        else:
            all_ = sum(j.hit.values())
            out.append(text['screen_joined'].format(who=who, n=w.num(j.placed), of=w.num(j.pictures))
                       + (' ' + text['screen_agree'].format(p=w.percent(100 * j.hit['same'] / all_), q=w.percent(100 * j.hit['beside'] / all_),
                                                            n=w.num(all_)) if all_ and not j.blind else '') + unchecked)
    return out + ([text['log_used']] if logged else [])


# -- pictures -----------------------------------------------------------------------------------------------------------------

def _newest(a: _Screen, t: np.ndarray, rows: np.ndarray) -> list[tuple[int, int]]:
    """[(picture, row)]: bars and panels can be read at other instants than the game window, so each picture has the newest row of one step before it.  When they
    are read less often than the pictures, a row stays until the next one is due, but not longer than 2 s.  ``t``: times of all rows, ``rows``: mask."""
    q = np.flatnonzero(rows)
    q = q[np.argsort(t[q], kind='stable')]
    keep = max(a.step, min(KEPT, 1.05 * float(np.median(np.diff(t[q]))))) if len(q) > 1 else a.step
    i = np.searchsorted(t[q], a.t, 'right') - 1
    k = np.flatnonzero(i >= 0)
    k = k[t[q][i[k]] > a.t[k] - keep]
    return [*zip(k.tolist(), q[i[k]].tolist())]


def _bars(t: dict[str, Rows], a: _Screen, good: list[int]) -> list[list | None]:
    """Own bars in each picture: [health %, mana %, points, full, mana points, full mana, flags], or None.

    Some sources have the points and not how many are full.  Then the percentage is the one of the party list on another screen, with a flag, or it stays
    unknown.  The bar over his own head is not used: in 7 hunts 87 to 92 % of its values were more than 15 points away from the own bar (n = 4,203)."""
    V = t['vitals']
    out: list[list] = [[None] * 6 + [0] for _ in a.t]
    him = (V['entity'] == a.viewer) & np.isin(V['source'], good)
    own = him & (V['source'] == a.source) & (V['via'] == 'own_bar')
    lists = him & (V['via'] == 'party_list') & ~(V['conf'] < LEAST)
    for n, c in enumerate(('hp', 'mana')):
        P, N, M = (V[c + e] for e in ('_pct', '', '_max'))
        for k, i in _newest(a, V['t_ms'], own & ~(np.isnan(P) & np.isnan(N))):
            pct, v, full = float(P[i]), float(N[i]), float(M[i])
            out[k][n], out[k][2 + 2 * n], out[k][3 + 2 * n] = short(pct if pct == pct else 100 * v / full if v == v and full > 0 else None), short(v), short(full)
            out[k][6] |= int(V['conf'][i] < LEAST) << n
        for k, i in _newest(a, V['t_ms'], lists & ~np.isnan(P)):
            if out[k][n] is None:
                out[k][n] = short(float(P[i]))
                out[k][6] |= FROM_LIST << n
    return [o if any(v is not None for v in o[:6]) else None for o in out]


def _party(t: dict[str, Rows], a: _Screen, good: list[int], names: _Names) -> dict[int, dict[int, list]]:
    """Health and mana of the others in each picture: from the party lists, and from the own bars of the players whose screens are there too.
    -> {picture: {name: [health %, mana %]}}, with the points behind them when only these were read."""
    V = t['vitals']
    out: dict[int, dict[int, list]] = defaultdict(dict)
    q = np.flatnonzero(np.isin(V['source'], good) & (V['entity'] != a.viewer) & ~(V['conf'] < LEAST) & (V['t_ms'] >= a.t[0] - a.step) & (V['t_ms'] <= a.t[-1]))
    q = q[np.argsort(V['t_ms'][q], kind='stable')]
    k = np.searchsorted(a.t, V['t_ms'][q])
    for i, k_ in zip(q.tolist(), k.tolist()):
        if a.t[k_] - V['t_ms'][i] > a.step + 1:
            continue
        own, e = V['via'][i] == 'own_bar', int(V['entity'][i])
        value = {c: [float(V[k][i]) for k in (c + '_pct', c, c + '_max')] for c in ('hp', 'mana')}
        hp, mana = (p if p == p else 100 * v / full if v == v and full > 0 else None for p, v, full in value.values())
        r = out[k_].setdefault(e, [None, None, None, None, False, False])
        for c, v, points in ((0, hp, value['hp'][1]), (1, mana, value['mana'][1])):      # his own bar is better than the short one in a list
            if v is not None and (own or not r[c + 4]):
                r[c], r[c + 4] = short(v), own
            elif v is None and points == points:
                r[c + 2] = short(points)
    cut = lambda r: r[:4] if any(v is None and p is not None for v, p in zip(r, r[2:4])) else r[:2]
    return {k: {names(e): cut(r) for e, r in m.items() if names(e) is not None} for k, m in out.items()}


def _frames(t: dict[str, Rows], a: _Screen, J: list[_Joined], names: _Names) -> tuple[list, list]:
    C = t['counters']
    q = _newest(a, C['t_ms'], (C['source'] == a.source) & (C['panel'] == 'cooldowns') & (C['name'] == 'active groups'))
    groups = {k: sum(1 << n for n, g in enumerate(GROUPS) if g in C['text'][i].split()) for k, i in q}
    good = [a.source, *(j.b.source for j in J)]
    bars, party = _bars(t, a, good), _party(t, a, good, names)
    who: dict[tuple, int] = {}

    def creature(e: int) -> int:
        kind = KIND.get(names.kind.get(e), UNKNOWN)
        alone = names.scope.get(e) in ('sighting', 'species')        # a number for one picture only says nothing about the next one
        return who.setdefault((None if alone else e, e, kind, names(e)), len(who))
    segment = {s: i for i, s in enumerate(dict.fromkeys(a.F['segment'].tolist()))}
    out, run = [], 0
    X, Y, Z = (a.F[c].tolist() for c in 'xyz')
    off = np.diff(np.searchsorted(a.off, np.r_[a.t, a.t[-1]]))
    for k, now in enumerate(a.t.tolist()):
        wait = int(a.t[k + 1]) - now if k + 1 < len(a.t) else a.step
        hole = wait > HOLE * a.step + 10 or bool(off[k])
        here, joined = None, 0
        if a.F['view'][k]:
            rows = [r for r in a.picture(k) if r[0] != a.viewer]
            more: dict[int, tuple] = {}                              # entity -> its row on another screen, which is better than the own one
            for n, j in enumerate(J):
                if j.at[k] is not None:
                    joined |= 1 << n
                    known = [*(r for r in rows if r[0] not in more), *(m for m, _ in more.values()), (a.viewer, 0, 0, 0, 1, True, False)]
                    more.update((r[0], (r, OTHER | n << SCREEN)) for r in j.more(k, known))
            health = lambda r: short(round(r[3], 1)) if r[3] == r[3] else party[k].get(names(r[0]), [None])[0] if k in party and r[0] in names.person else None
            here = [v for r, g in [*((r, 0) for r in rows if r[0] not in more), *more.values()]
                    for v in (creature(r[0]), int(r[1]), int(r[2]), health(r),
                              g | (0 if r[5] else FILLED) | (UNSURE if r[5] and r[4] < LEAST else 0) | (SINGLE if r[5] and r[6] else 0))]
        out.append([short(now / 1000), short((a.step if hole else wait) / 1000), run, segment[a.F['segment'][k]], short(X[k]), short(Y[k]), short(Z[k]),
                    bars[k], groups.get(k),
                    [[n, *v] for n, v in party[k].items()] if k in party else None, here, joined])
        run += hole
    return [list(k) for k in who], out


# -- actions ------------------------------------------------------------------------------------------------------------------

def _once(rows: list[dict], order: dict) -> list[dict]:
    """The same spell or item of one person in two sources is one: a source takes away one row of a better one, and no row is used twice by it."""
    kept: dict[tuple, list[dict]] = defaultdict(list)
    out = []
    for r in sorted(rows, key=lambda r: (order(r), r['t'])):
        key, at = (r['kind'], r['actor'], r['name'].lower().removesuffix('s')), r['t'] // WHOLE      # only the neighbours in time are looked at
        if r['actor'] is None:
            out.append(r)
            continue
        free = [q for k in (at - 1, at, at + 1) for q in kept.get((*key, k), ())
                if q['source'] != r['source'] and r['source'] not in q['by'] and abs(q['t'] - r['t']) <= max(q['wide'], r['wide'])]
        if free:
            q = min(free, key=lambda q: abs(q['t'] - r['t']))
            q['by'].add(r['source'])
            for c in ('x', 'y', 'target', 'left'):
                if q[c] is None:
                    q[c] = r[c]
        else:
            kept[(*key, at)].append(r)
            out.append(r)
    return out


def _acts(t: dict[str, Rows], a: _Screen, J: list[_Joined], logs: list[int], names: _Names, anonymous: bool, first: int, last: int) -> list[list]:
    """See ``board_rows._acts`` for the form of the rows."""
    E, spells = t['events'], spell_table()
    good = {a.source: None, **{j.b.source: j for j in J}, **dict.fromkeys(logs)}
    q = np.flatnonzero(np.isin(E['source'], list(good)))
    when = np.where(np.isin(E['source'][q], logs), E['t_ms'][q], E['hi_ms'][q])
    q, when = q[(when >= first) & (when <= last)], when[(when >= first) & (when <= last)]
    C = {c: E[c][q].tolist() for c in ('kind', 'source', 'actor', 'name', 'group', 'target', 'value', 'conf', 'detail', 'origin')}
    single, lines, out = [], {}, []
    for i, now in enumerate(when.tolist()):
        e = {c: v[i] for c, v in C.items()}
        kind, log = e['kind'], e['source'] in logs
        if kind not in ('cast', 'use', 'equip', 'number', 'message', 'hit', 'heal', 'mana', 'xp', 'loot', 'death', 'effect'):
            continue
        m = json.loads(e['detail']) if e['detail'] else {}
        s = now / 1000
        if kind in ('cast', 'use'):
            x, y = _place(a, good[e['source']], now, m.get('dx'), m.get('dy')) if not log else (None, None)
            how = LOGGED if log else CHAT if m.get('via') == 'chat' else ELSEWHERE if e['source'] != a.source else int(not e['conf'] < LEAST)
            single.append({'t': now, 'kind': kind, 'source': e['source'], 'actor': _uid(e['actor']), 'name': e['name'], 'group': e['group'],
                           'target': _uid(e['target']), 'x': x, 'y': y,
                           'left': short(m.get('left')), 'n': short(e['value']), 'how': how, 'by': set(), 'wide': WHOLE if log else SAME})
        elif kind == 'equip':
            out.append([s, 'e', e['name'], int(bool(m.get('empty_before'))), int(bool(m.get('empty_after'))), names(e['actor'])])
        elif kind == 'number':
            x, y = (m.get(k) if m.get(k) is not None else m.get(o) for k, o in (('dx', 'right'), ('dy', 'down')))
            if e['source'] == a.source and None not in (x, y) and e['value'] == e['value']:
                out.append([s, 'n', short(x), short(y), short(e['value']), e['name']])
        elif kind == 'message':
            if m.get('text') and not anonymous and e['source'] == a.source:
                out.append([s, 'm', str(m['text']), e['name']])
        else:                                                        # lines of the log: many in one second, so those that say the same are one row with a sum
            who, by = (names(e[c]) if e[c] == e[c] else names.species(m.get(f'{c}_species')) for c in ('target', 'actor'))
            who = names(e['actor']) if kind == 'xp' and who is None else who
            key = now, kind, who, None if kind == 'xp' else by, m.get('unit') if m.get('unit') == 'mana' else None, e['name'] if kind == 'effect' else None
            r = lines.setdefault(key, [0, 0, Counter(), e['origin'] == 'derived'])
            r[0] += 1
            if e['value'] == e['value']:
                r[1] += e['value']
                if kind == 'loot':
                    r[2][e['name']] += e['value']
    own = {names.person.get(s.viewer): s.source for s in (a, *(j.b for j in J))}
    order = lambda r: 3 if r['source'] in logs else 0 if own.get(names.person.get(r['actor'])) == r['source'] else 1 if r['source'] == a.source else 2
    known = lambda words: words if words in spells or not anonymous else names.w('other')
    for r in _once(single, order):
        g = r['group'] or (spells[r['name']].group if r['name'] in spells else 'other')
        out.append([r['t'] / 1000, 'c', names(r['actor']), known(r['name']), g, names(r['target']), r['x'], r['y'], r['how'], None] if r['kind'] == 'cast'
                   else [r['t'] / 1000, 'u', r['name'], r['left'], r['n'], names(r['actor'])])
    for (now, kind, who, by, unit, name), (n, v, items, made) in lines.items():
        what = ', '.join((f'{names.w.num(short(k))} ' if k != 1 else '') + i for i, k in items.most_common()) if items else name
        out.append([now / 1000, 'l', kind, who, by, short(v) if v else None, unit, n, what, int(made)])
    for r in out:
        r[0] = short(r[0])
    return sorted(out, key=lambda r: r[0])


def _place(a: _Screen, j: _Joined | None, now: int, dx, dy) -> tuple[int | None, int | None]:
    """Place of the words of a spell, in tiles from the own character."""
    if dx is None or dy is None:
        return None, None
    if j is None:
        return short(round(dx)), short(round(dy))
    k = int(np.searchsorted(a.t, now + 2, 'right')) - 1
    if k < 0 or j.at[k] is None or now - a.t[k] > a.step + 1:
        return None, None
    if not round(dx) and not round(dy) and int(a.t[k]) in j.sees:    # his own spell stands where he is drawn
        return j.sees[int(a.t[k])]
    return j.at[k][1] + round(dx), j.at[k][2] + round(dy)


# -- numbers over time --------------------------------------------------------------------------------------------------------

def _totals(t: dict[str, Rows], good: list[int], logs: list[int], names: _Names, first: int, last: int) -> list[list]:
    """Damage and healing of a member as sums: [name, 0: party panel | 1: game log, from, to, [time, damage, healing, ...]].  The log has all damage of its own
    player only, so nobody else gets a number from it."""
    C, out, done = t['counters'], [], set()
    panel = np.array([str(p).lower().replace('_', ' ') == 'party hunt' for p in C['panel']], bool)
    read = ~np.isnan(C['entity']) & ~np.isnan(C['value']) & ~(C['conf'] < LEAST)
    q = np.flatnonzero(panel & read & np.isin(C['source'], good) & (C['t_ms'] >= first) & (C['t_ms'] <= last))
    L: dict[int, dict[int, dict]] = defaultdict(lambda: defaultdict(dict))
    best: dict[int, int] = {}
    for e, n in Counter(zip(C['entity'][q].tolist(), C['source'][q].tolist())).most_common():
        best.setdefault(int(e[0]), e[1])                             # two screens show the same panel at other moments: only one of them
    for i in q.tolist():
        e = int(C['entity'][i])
        if C['source'][i] == best[e] and C['name'][i] in ('damage', 'healing'):
            L[e][int(C['t_ms'][i])][C['name'][i]] = short(float(C['value'][i]))
    for e, m in L.items():
        done.add(e)
        out.append([names(e), 0, None, None, [v for k in sorted(m) for v in (short(k / 1000), m[k].get('damage'), m[k].get('healing'))]])
    E, S = t['events'], t['sources']
    for s in logs:
        i = int(np.flatnonzero(S['source'] == s)[0])
        e = _uid(S['viewer'][i])
        if e is None or e in done:
            continue
        m = (E['source'] == s) & (E['actor'] == e) & ~np.isnan(E['value']) & (E['t_ms'] >= first) & (E['t_ms'] <= last)
        m &= np.isin(E['kind'].astype(str), ('hit', 'heal'))
        if not m.any():
            continue
        hit, heal = (dict(_sums(E['t_ms'][m & (E['kind'] == k)], E['value'][m & (E['kind'] == k)])) for k in ('hit', 'heal'))
        d = h = 0
        L_ = []
        for k in sorted({*hit, *heal}):
            d, h = d + hit.get(k, 0), h + heal.get(k, 0)
            L_ += [short(k / 1000), short(float(d)) if hit else None, short(float(h)) if heal else None]
        out.append([names(e), 1, short(max(first, int(S['t0_ms'][i])) / 1000), short(min(last, int(S['t1_ms'][i])) / 1000), L_])
    return out


def _sums(k: np.ndarray, v: np.ndarray) -> list[tuple[int, float]]:
    u, i = np.unique(k, return_inverse=True)
    return [*zip(u.tolist(), np.bincount(i, v).tolist())] if len(u) else []


def _cover(t: dict[str, Rows], good: list[int], names: _Names, members: list[int], first: int, last: int) -> tuple[list, dict]:
    """What could be read of whom and when: [[name or None for the view, channel, [from, to, state, ...]]], and for each member the channels of which nothing at
    all is in the data.  Of two sources the better state counts."""
    C = t['coverage']
    q = np.flatnonzero(np.isin(C['source'], good) & (C['t1_ms'] > first) & (C['t0_ms'] < last))
    L: dict[tuple, list] = defaultdict(list)
    for e, c, a, b, s in zip(C['entity'][q].tolist(), C['channel'][q].tolist(), C['t0_ms'][q].tolist(), C['t1_ms'][q].tolist(), C['state'][q].tolist()):
        if s in STATES and (c != 'position' or s == 'not_read'):     # who is out of view can be seen on the board itself
            L[None if e != e else names(e), c].append((a, b, STATES[s]))
    out = []
    for (n, c), I in L.items():
        edge = sorted({v for a, b, _ in I for v in (a, b)})
        best = np.full(len(edge), -1)
        for s in range(3):
            for a, b, k in I:
                if k == s:
                    best[np.searchsorted(edge, a):np.searchsorted(edge, b)] = s
        F: list = []
        for a, b, s in zip(edge, edge[1:], best.tolist()):
            if s < 0:
                continue
            if F and F[-1] == s and F[-2] == short(a / 1000):
                F[-2] = short(b / 1000)
            else:
                F += [short(a / 1000), short(b / 1000), s]
        out.append([n, c, F])
    V, E = t['vitals'], t['events']
    vs, es = np.isin(V['source'], good), np.isin(E['source'], good) & (E['kind'] == 'cast')
    P = t['positions']
    viewer = np.zeros(int(t['sources']['source'].max()) + 1)
    viewer[t['sources']['source']] = np.nan_to_num(t['sources']['viewer'], nan=-1)
    bar = {int(e) for e in np.unique(P['entity'][np.isin(P['source'], good) & ~np.isnan(P['hp_pct']) & (viewer[P['source']] != P['entity'])])}      # over his head
    absent = {}
    number = {names(e): e for e in t['people']['entity'].tolist()}
    for n in members:
        e = number.get(n)
        mine, casts = vs & (V['entity'] == e), es & (E['actor'] == e)
        there = {'hp': e in bar or (~np.isnan(V['hp_pct'][mine]) | ~np.isnan(V['hp'][mine])).any(),
                 'mana': (~np.isnan(V['mana_pct'][mine]) | ~np.isnan(V['mana'][mine])).any(),
                 **{g: (casts & (E['group'] == g)).any() for g in GROUPS}}
        lost = [c for c in CHANNELS if not there[c] and not any(n == k and c == h and 2 in F[2::3] for k, h, F in out)]
        if lost:
            absent[n] = lost
    return out, absent
