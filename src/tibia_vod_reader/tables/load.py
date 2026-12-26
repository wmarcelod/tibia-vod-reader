"""Tables of one hunt -> arrays at any instants, with masks.  Needs only numpy.

An input at the instant ``t`` uses only rows with ``known_ms <= t``.  A label at ``t`` is what happened in ``(t, t + ahead]``.  The two sides never
share a row.  What was not read is a mask, never a zero."""
from __future__ import annotations

import numpy as np

from . import store

HOLD = 1600                                                          # ms: an old value is used that long, and its age is given
LONG = 60.                                                           # seconds: the longest time that ``since`` and ``history`` tell
LATE = .1                                                            # share of casts that may be wider than the window of a label
MONSTER, OTHER = 'monster', ('summon', 'npc', 'unknown')


class Hunt:
    """The tables of a folder (or tables in memory) and small questions about them."""

    def __init__(self, folder: str | None = None, tables: dict[str, store.Table] | None = None, info: dict | None = None):
        self.t = store.read_all(folder) if tables is None else tables
        self.info = info or (store.info(folder) if folder else {})
        P = self.t['people']
        self.people = [int(e) for e in P['entity']]
        self.role = {int(e): r or None for e, r in zip(P['entity'], P['role'])}
        self.person = {int(e): p for e, p in zip(P['entity'], P['person'])}
        self.kind = dict(zip(self.t['entities']['entity'].tolist(), self.t['entities']['kind']))
        F = self.t['frames']
        self._order = np.argsort(F['frame'], kind='stable')          # frame numbers need not begin at 1 or be without holes
        self._frame = F['frame'][self._order]

    def of(self, table: str, **where) -> store.Table:
        """Rows with these values: ``of('events', kind='cast', actor=2)``."""
        t = self.t[table]
        m = np.ones(store.size(t), bool)
        for c, v in where.items():
            m &= t[c] == v
        return store.pick(t, m)

    def who(self, role: str) -> int:
        """Number of the only person with this role."""
        z = [e for e, r in self.role.items() if r == role]
        if len(z) != 1:
            raise ValueError(f'{len(z)} people of this hunt have the role {role}')
        return z[0]

    def source(self, me: int) -> int:
        """The recording for the arrays of one person: his own screen, else the one that shows him most."""
        S, P = self.t['people'], self.t['positions']
        own = S['own_source'][S['entity'] == me]
        if len(own) and own[0] == own[0]:
            return int(own[0])
        n = np.unique(P['source'][(P['entity'] == me) & (P['obs'] == 'seen')], return_counts=True)
        if not len(n[0]):
            raise ValueError(f'person {me} is in no picture of this hunt')
        return int(n[0][n[1].argmax()])

    def segment(self, frame: np.ndarray) -> np.ndarray:
        return self.t['frames']['segment'][self._order[np.searchsorted(self._frame, frame)]]

    def cuts(self, source: int) -> np.ndarray:
        """Jumps of the video: nothing before one says anything about the time after it."""
        return np.sort(self.of('events', kind='cut', source=source)['hi_ms']).astype('i8')


def current(entity: np.ndarray, t: np.ndarray, known: np.ndarray, at: np.ndarray, hold: float, cuts=()) -> tuple[np.ndarray, np.ndarray]:
    """The newest row that was already known, for each entity and instant -> (row, index in ``at``), one pair for each entity with a value.

    A row counts from ``known`` until a newer row of the same entity is known, not longer than ``hold`` after its own time, and not over a cut."""
    if not len(entity) or not len(at):
        return np.zeros(0, int), np.zeros(0, int)
    i = np.lexsort((t, known, entity))
    e, tt, k = entity[i], t[i].astype('i8'), known[i].astype('i8')
    group = np.cumsum(np.r_[True, e[1:] != e[:-1]]) * (1 << 40)
    keep = tt + group >= np.maximum.accumulate(tt + group)           # a row that became known after a newer one is of no use
    i, e, tt, k = i[keep], e[keep], tt[keep], k[keep]
    stop = tt + int(hold) + 1
    stop[:-1] = np.where(e[1:] == e[:-1], np.minimum(stop[:-1], k[1:]), stop[:-1])
    if len(cuts):
        stop = np.minimum(stop, np.r_[cuts, 1 << 40][np.searchsorted(cuts, tt, 'right')])
    a, b = np.searchsorted(at, k), np.searchsorted(at, stop)
    n = np.maximum(0, b - a)
    return np.repeat(i, n), np.repeat(a, n) + np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)


def _intervals(h: Hunt, source: int, entity: int | None, channel: str, causal: bool) -> tuple[np.ndarray, np.ndarray]:
    """Joined intervals in which the channel was read.  ``causal``: without the ones that were known only later."""
    c = h.t['coverage']
    m = (c['source'] == source) & (c['channel'] == channel) & (c['state'] == 'read') & (np.isnan(c['entity']) if entity is None else c['entity'] == entity)
    if causal:
        m &= np.isnan(c['known_ms'])
    a, b = c['t0_ms'][m].astype('i8'), c['t1_ms'][m].astype('i8')
    o = np.argsort(a, kind='stable')
    a, b = a[o], np.maximum.accumulate(b[o])
    first = np.r_[True, a[1:] > b[:-1]] if len(a) else np.zeros(0, bool)
    return a[first], b[np.r_[np.flatnonzero(first)[1:] - 1, len(b) - 1]] if len(b) else b


def covered(h: Hunt, entity: int | None, channel: str, at: np.ndarray, ahead: int = 0, causal: bool = True, source: int = 1) -> np.ndarray:
    """True where the channel was read: during all of ``(t, t + ahead]``, or at the instant ``t`` when ``ahead`` is 0.  ``entity`` None: the view."""
    a, b = _intervals(h, source, entity, channel, causal)
    at = np.asarray(at, 'i8')
    if not len(a):
        return np.zeros(len(at), bool)
    i = np.searchsorted(a, at, 'right' if ahead else 'left') - 1
    return (i >= 0) & (at + ahead <= b[np.maximum(i, 0)])


def _fill(n: int, *shape: int) -> np.ndarray:
    return np.zeros((n, *shape), 'f4')


def inputs(h: Hunt, at, me: int, spells=(), people=None, monsters: int = 40, hold: int = HOLD, sure: float = .5,
           source: int | None = None) -> dict[str, np.ndarray]:
    """What was known about the scene around the person ``me`` at the instants ``at`` (ms, increasing).  Places are tiles from ``me``.  ``people``: numbers
    of the others in the order that you want, 0 for an empty place; without it all of the hunt.  All arrays are described in docs/TABLES.md."""
    at = np.asarray(at, 'i8')
    n, source = len(at), h.source(me) if source is None else source
    P, V, cuts = h.of('positions', source=source), h.of('vitals', source=source), h.cuts(source)
    out: dict[str, np.ndarray] = {'t': at}
    P = store.pick(P, P['obs'] == 'seen')                            # filled and listed places are no input
    seg = h.segment(P['frame'])
    lost = np.isnan(P['x'])                                          # own place not known: only places of the same picture can be compared
    x, y = np.where(lost, P['dx'], P['x']), np.where(lost, P['dy'], P['y'])
    seg = np.where(lost, -1 - P['frame'].astype('i8'), seg)

    mine = np.flatnonzero(P['entity'] == me)
    r, k = current(P['entity'][mine], P['t_ms'][mine], P['known_ms'][mine], at, hold, cuts)
    r = mine[r]
    where, piece = np.zeros((n, 2)), np.full(n, np.iinfo('i8').min)
    where[k], piece[k] = np.c_[x[r], y[r]], seg[r]
    out['me'] = _fill(n, 2)
    out['me'][k] = np.c_[(at[k] - P['t_ms'][r]) / 1000, np.ones(len(k))]

    r, k = current(P['entity'], P['t_ms'], P['known_ms'], at, hold, cuts)
    m = (P['entity'][r] != me) & (seg[r] == piece[k])
    r, k = r[m], k[m]
    e = P['entity'][r]
    row = np.c_[x[r] - where[k, 0], y[r] - where[k, 1], np.nan_to_num(P['hp_pct'][r], nan=-1), (at[k] - P['t_ms'][r]) / 1000, np.ones(len(k))]
    others = [p for p in h.people if p != me] if people is None else list(people)
    out['who'] = np.array(others, 'i4')
    out['people'] = _fill(n, len(others), 5)
    for j, p in enumerate(others):
        if p and p != me:
            out['people'][k[e == p], j] = row[e == p]

    kind = np.array([h.kind.get(q, 'unknown') for q in e.tolist()], object)
    out['others'] = np.bincount(k[np.isin(kind, OTHER)], minlength=n)
    m = kind == MONSTER
    k, e, row = k[m], e[m], row[m]
    o = np.lexsort((e, np.abs(row[:, :2]).max(1) if len(row) else e, k))
    k, row = k[o], row[o]
    place = np.arange(len(k)) - np.searchsorted(k, k)
    out['monsters'] = _fill(n, monsters, 5)
    out['monsters'][k[place < monsters], place[place < monsters]] = row[place < monsters]
    out['count'] = np.bincount(k, minlength=n)
    pictures = np.sort(h.of('frames', source=source)['t_ms']).astype('i8')
    j = np.searchsorted(pictures, at, 'right') - 1
    look = np.r_[-1 << 40, pictures][j + 1]                          # the last picture: nobody knows yet if the next one can be read
    fresh = (at - look <= hold) & (np.searchsorted(cuts, look, 'right') == np.searchsorted(cuts, at, 'right'))
    out['view'] = covered(h, None, 'monsters', look, source=source) & fresh

    out['own'] = _fill(n, 4)
    good = (V['entity'] == me) & (V['via'] == 'own_bar') & ~(V['conf'] < sure)
    for j, c in enumerate(('hp_pct', 'mana_pct')):
        v = np.flatnonzero(good & ~np.isnan(V[c]))
        r, k = current(V['entity'][v], V['t_ms'][v], V['known_ms'][v], at, hold, cuts)
        out['own'][k, 2 * j], out['own'][k, 2 * j + 1] = V[c][v[r]], 1
    out['list'] = _fill(n, len(others), 2)
    v = np.flatnonzero((V['via'] == 'party_list') & ~(V['conf'] < sure) & ~np.isnan(V['hp_pct']))
    r, k = current(V['entity'][v], V['t_ms'][v], V['known_ms'][v], at, hold, cuts)
    e = V['entity'][v[r]]
    for j, p in enumerate(others):
        if p and p != me:
            out['list'][k[e == p], j] = np.c_[V['hp_pct'][v[r]][e == p], np.ones((e == p).sum())]

    c = h.of('events', kind='cast', actor=me, source=source)
    out['since'] = np.full((n, len(spells)), LONG, 'f4')
    for j, w in enumerate(spells):
        m = c['name'] == w
        r, k = current(np.zeros(m.sum(), int), c['t_ms'][m], c['known_ms'][m], at, 1000 * LONG, cuts)
        out['since'][k, j] = np.minimum(LONG, (at[k] - c['t_ms'][m][r]) / 1000)
    out['history'] = _fill(n)
    a, b = _intervals(h, source, me, 'attack', True)
    if len(a):
        i = np.maximum(np.searchsorted(a, look, 'left') - 1, 0)
        begin = np.maximum(a[i], np.r_[-1 << 40, cuts][np.searchsorted(cuts, at, 'right')])
        out['history'] = np.where(fresh & (a[i] < look) & (look <= b[i]), np.clip((at - begin) / 1000, 0, LONG), 0).astype('f4')
    return out


def _tile(h: Hunt, me: int, at: np.ndarray, source: int, near: int) -> tuple[np.ndarray, np.ndarray]:
    """Read tile of a person, not older than ``near`` ms -> ((x, y), segment), segment -1 where there is none."""
    P = h.of('positions', source=source, entity=me, obs='seen')
    P = store.pick(P, ~np.isnan(P['x']))
    if not len(P['t_ms']):
        return np.zeros((len(at), 2)), np.full(len(at), -1)
    o = np.argsort(P['t_ms'], kind='stable')
    t = P['t_ms'][o].astype('i8')
    i = np.searchsorted(t, at, 'right') - 1
    j = np.maximum(i, 0)
    return np.c_[P['x'], P['y']][o][j], np.where((i >= 0) & (at - t[j] <= near), h.segment(P['frame'][o])[j], -1)


def labels(h: Hunt, at, me: int, ahead: int, spells, groups=('attack', 'healing'), source: int | None = None, near: int = 300) -> dict[str, np.ndarray]:
    """What ``me`` did in ``(t, t + ahead]``: for each group the first spell (0 nothing, 1 the first of ``spells``, ...) and a mask, and the step in tiles.

    The mask is False where the silence says nothing (not read, or over a cut), where the time of a cast crosses the border of the window, and where
    the spell is not in ``spells``."""
    at = np.asarray(at, 'i8')
    n, source = len(at), h.source(me) if source is None else source
    cuts = h.cuts(source)
    whole = np.searchsorted(cuts, at, 'right') == np.searchsorted(cuts, at + ahead, 'right')
    code = {w: j + 1 for j, w in enumerate(spells)}
    out: dict[str, np.ndarray] = {'t': at}
    for g in groups:
        c = h.of('events', kind='cast', actor=me, group=g, source=source)
        o = np.argsort(c['hi_ms'], kind='stable')
        lo, hi = c['lo_ms'][o].astype('i8'), c['hi_ms'][o].astype('i8')
        wide = hi - lo
        if len(wide) and (wide > ahead).mean() > LATE:
            raise ValueError(f'{g}: the time of a cast is known only to {int(np.quantile(wide, 1 - LATE))} ms. In a window of {ahead} ms only the answer '
                             f'"nothing" could be sure, so use a longer one')
        y, m = np.zeros(n, 'i4'), covered(h, me, g, at, ahead, False, source) & whole
        if len(lo):
            a, b = np.searchsorted(hi, at, 'right'), np.searchsorted(hi, at + ahead, 'right')
            inside = b > a
            y[inside] = np.array([code.get(w, -1) for w in c['name'][o]])[a[inside]]
            low = np.r_[np.minimum.accumulate(lo[::-1])[::-1], 1 << 40]          # the earliest border of this cast and all later ones
            m &= (low[a] >= at) & (low[b] >= at + ahead) & (y >= 0)
        out[g], out[g + '_ok'] = np.where(m, y, 0), m
    (p, s), (q, z) = _tile(h, me, at, source, near), _tile(h, me, at + ahead, source, near)
    ok = (s >= 0) & (s == z) & whole
    out['step'], out['step_ok'] = np.where(ok[:, None], q - p, 0).astype('i4'), ok
    return out
