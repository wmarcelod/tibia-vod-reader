"""What everybody casts: how often, which spell when, and whom the healers heal."""
from __future__ import annotations

from bisect import bisect_left
from collections import Counter, defaultdict
from dataclasses import dataclass

import numpy as np

from .data import Cast, Frame, Reading, near
from .stats import quantile, rate, share, spread

HEARD, SILENT = 3., 8.                                               # seconds
BREAK = 10.                                                          # a longer time without an attack is a walk or a pause, not a slow attack
TURN = 2.                                                            # seconds between two attack spells that the game allows
BINS = ((0, 1), (2, 3), (4, 5), (6, 7), (8, 99))                     # monsters within 3 tiles
BESIDE = ((0, 0), (1, 1), (2, 3), (4, 99))                           # monsters at distance 1
CELL = 15                                                            # casts that a cell of the table needs


def group(r: Reading, c: Cast) -> str:
    return r.spells[c.words].group if c.words in r.spells else 'other'


def gaps(r: Reading, C: list[Cast]) -> list[float | None]:
    """Seconds from the cast before, ``None`` across a hole in the video."""
    out: list[float | None] = [None] if C else []
    for a, b in zip(C, C[1:]):
        out.append(b.t - a.t if r.run_at(a.t) == r.run_at(b.t) else None)
    return out


def heard(r: Reading, who: str) -> float:
    """Seconds in which this player was heard: gaps of up to 3 s between two of his casts."""
    return sum(g for g in gaps(r, r.of(who)) if g is not None and g <= HEARD)


def times(r: Reading, who: str, pick) -> list[float | None]:
    """Seconds between two casts for which ``pick`` is true.  ``None`` across a hole in the video, and for another player also when he was
    silent for more than 3 s in between: he can have cast the same spell there without being heard."""
    out, last, ok = [], None, True
    C = r.of(who)
    for c, g in zip(C, gaps(r, C)):
        ok = ok and g is not None and (who == r.me or g <= HEARD)
        if pick(c):
            if last is not None:
                out.append(c.t - last if ok else None)
            last, ok = c.t, True
    return out


def interval(r: Reading, G: list[float | None], words, most: float = float('inf')) -> dict:
    """Spread of the times in ``G`` that are known and shorter than ``most``.  ``of``: all of them.  When less than half can be used there is
    no median: the long times are lost first, so it would be too short."""
    known = [g for g in G if g is not None and g < most]
    least = min((r.spells[w].group_cooldown for w in words if w in r.spells), default=0.)
    s = {**spread(known, r.step, wide=True, least=least), 'of': len(G)}
    return s if 2 * len(known) >= len(G) else {**s, 'median': None, 'p10': None, 'p90': None}


@dataclass(slots=True)
class Pace:
    """How often a player casts each spell.  The own spells are always on the own screen, so one rate is enough.  Other players are seen or
    heard only for a part of the time, so there are two: all casts, where silence counts for up to 8 s, and only the stretches in which he
    was heard without a break of more than 3 s."""
    own: bool
    n: Counter
    inside: Counter                                                  # casts in the stretches
    long: float                                                      # seconds
    short: float

    def rates(self, w: str) -> tuple[float | None, float | None]:
        """Casts per hour, the smaller estimate first."""
        a, b = rate(self.n[w], self.long), rate(self.inside[w], self.short)
        return (a, b) if None in (a, b) or a <= b else (b, a)

    def possible(self, w: str, cooldown: float) -> float | None:
        """Casts per hour that the cooldown allows.  ``None`` when more were seen: then the cooldown is not the one of this player."""
        more = max(rate(max(0, k - 1), s) or 0 for k, s in ((self.n[w], self.long), (self.inside[w], self.short)))
        return rate(1, cooldown) if more <= 3600 / cooldown else None


def pace(r: Reading, who: str) -> Pace:
    C = r.of(who)
    G = gaps(r, C)
    n = Counter(c.words for c in C)
    if who == r.me:
        return Pace(True, n, n, r.seconds, r.seconds)
    near_ = [(c, g) for c, g in zip(C, G) if g is not None and g <= HEARD]
    return Pace(False, n, Counter(c.words for c, _ in near_), sum(min(SILENT, g) for g in G if g is not None), sum(g for _, g in near_))


def speakers(r: Reading, least: int = 3) -> list[str]:
    n = Counter(c.who for c in r.casts)
    return [k for k in dict.fromkeys([r.me, *(k for k, _ in n.most_common())]) if k and n[k] >= least]


def casts(r: Reading) -> dict:
    """Section ``casts``.  ``low`` and ``high`` are the two estimates of ``Pace``, the smaller one first.  They are not strict bounds:
    stretches with many casts are heard better."""
    players = {}
    for who in speakers(r):
        C, p = r.of(who), pace(r, who)
        kinds = Counter(group(r, c) for c in C)
        attack = {c.words for c in C if group(r, c) == 'attack'}
        turns = sum(k for w, k in p.inside.items() if w in attack)
        G = times(r, who, lambda c: c.words in attack)
        A = [g for g in G if g is not None and g < BREAK]
        few = sum(g < TURN * .85 - r.step for g in A)                # faster than the game allows: read twice, or another player
        players[who] = {
            'vocation': r.vocations.get(who), 'own': p.own, 'n': len(C), 'minutes_long': round(p.long / 60, 1), 'minutes_short': round(p.short / 60, 1),
            'heard_share': share(heard(r, who), r.seconds),
            'groups': {k: kinds[k] for k in ('attack', 'healing', 'support', 'other') if kinds[k]},
            'attack_interval': interval(r, G, attack, BREAK), 'attack_turns_used': {'n': turns, 'share': share(turns * TURN, p.short)},
            'too_fast': {'n': len(A), 'share': share(few, len(A))},
            'spells': {w: {'n': k, 'group': r.spells[w].group if w in r.spells else 'other', **dict(zip(('low', 'high'), p.rates(w)))}
                       for w, k in p.n.most_common()}}
    notes = [{'code': 'two_estimates'}] if any(not p['own'] for p in players.values()) else []
    if r.me and not r.of(r.me):
        notes.append({'code': 'no_own_casts'})
    return {'measured': bool(players), 'players': players, 'notes': notes or ([] if players else [{'code': 'no_casts'}])}


# -- which spell when -------------------------------------------------------------------------------------------------------

def monsters_at(r: Reading, c: Cast) -> tuple[int, int] | None:
    """(monsters at distance 1, monsters within 3 tiles) of the caster at the moment of the cast."""
    i = r.at(c.t)
    f = r.frames[i] if i >= 0 else None
    if f is None or not f.view or c.t - f.t > r.step + .1:
        return None
    p = _spot(r, f, c)
    if p is None or abs(p[0]) > 5 or abs(p[1]) > 3:                  # too near to the border of the view to count around him
        return None
    d = [near((m.x, m.y), p) for m in f.monsters]
    return sum(k <= 1 for k in d), sum(k <= 3 for k in d)


def _spot(r: Reading, f: Frame, c: Cast) -> tuple[int, int] | None:
    if c.who == r.me:
        return 0, 0
    if c.who in f.players:
        return f.players[c.who].x, f.players[c.who].y
    return (c.x, c.y) if c.x is not None else None


def cooldowns(r: Reading, C: list[Cast]) -> dict[str, dict]:
    """The shortest usual interval of a spell when it is shorter than the table, because characters can lower their cooldowns.  A longer
    interval is a habit, not a cooldown."""
    D = defaultdict(list)
    last: dict[str, Cast] = {}
    for c in C:
        if c.words in last and r.run_at(last[c.words].t) == r.run_at(c.t):
            D[c.words].append(c.t - last[c.words].t)
        last[c.words] = c
    out = {}
    for w in {c.words for c in C}:
        table = r.spells[w].cooldown if w in r.spells else 2.
        seen = quantile(D[w], .06, r.step) if len(D[w]) >= 12 else None
        out[w] = {'seconds': round(max(seen, 1.) if seen and seen < table - r.step / 2 else table, 1), 'table': table,
                  'observed': None if seen is None else round(seen, 1), 'n': len(D[w])}
    return out


def choice(r: Reading) -> dict:
    """Section ``choice``, for players with 40 or more attack casts."""
    players = {}
    for who in speakers(r, 40):
        C = r.of(who)
        A = [c for c in C if group(r, c) == 'attack']
        if len(A) < 40:
            continue
        N = [monsters_at(r, c) for c in A]
        cool = cooldowns(r, C)
        first = _first_ready(r, A, cool)
        slow = {}
        p = pace(r, who)
        for w, k in p.n.most_common():
            if w in r.spells and r.spells[w].cooldown >= 6 and k >= 5:
                wait = [max(0., g - cool[w]['seconds']) for g in times(r, who, lambda c: c.words == w) if g is not None]
                slow[w] = {'n': k, 'cooldown': cool[w], 'ready_before_cast': spread(wait, r.step), **dict(zip(('low', 'high'), p.rates(w))),
                           'possible_per_hour': p.possible(w, cool[w]['seconds'])}
        players[who] = {'vocation': r.vocations.get(who), 'n': len(A), 'counted': sum(k is not None for k in N), 'beside': _table(A, N, 0, BESIDE),
                        'within_3': _table(A, N, 1, BINS),
                        'slow_spells': slow, 'priority': first}
    return {'measured': bool(players), 'players': players, 'notes': [{'code': 'cooldown_seen' if players else 'few_attacks'}]}


def _table(A: list[Cast], N: list, k: int, bins) -> dict:
    out = {}
    for a, b in bins:
        W = Counter(c.words for c, n in zip(A, N) if n is not None and a <= n[k] <= b)
        t = sum(W.values())
        if t >= CELL:
            out[f'{a}' if a == b else f'{a}+' if b == 99 else f'{a}-{b}'] = {'n': t, 'spells': {w: share(v, t) for w, v in W.most_common()}}
    return out


def _first_ready(r: Reading, A: list[Cast], cool: dict[str, dict]) -> dict | None:
    """The attack spells as a list of priorities: always cast the first one that is ready.  At each place of the list stands the spell that
    is used most often when it is ready, among the casts that the spells before it do not explain.  Then single spells are moved as long as
    more casts are explained.  ``unclear``: neighbours in the list that can stand in either order, because almost as many casts speak for the
    other one.  The hit rate is measured on the half of the video that was not used to make the list, and compared with always naming the
    most common spell."""
    n = Counter(c.words for c in A)
    top = [w for w, k in n.most_common() if k >= max(5, .02 * len(A))]
    A = [c for c in A if c.words in top]
    if len(A) < 60 or len(top) < 2:
        return None
    ready = np.zeros((len(A), len(top)), bool)
    last: dict[str, float] = {}
    for i, c in enumerate(A):
        for j, w in enumerate(top):
            ready[i, j] = c.t - last.get(w, -1e9) >= cool[w]['seconds'] - r.step / 2 - .05
        last[c.words] = c.t
    y = np.array([top.index(c.words) for c in A])

    def order(use: np.ndarray) -> list[int]:
        left, rest, out = use.copy(), list(range(len(top))), []
        while rest:
            b = max(rest, key=lambda j: ((y == j) & ready[:, j] & left).sum() / max(1, (ready[:, j] & left).sum()))
            out.append(b)
            rest.remove(b)
            left &= ~ready[:, b]
        most = right(out)[use].sum()
        while True:
            moved = [[*q[:k], j, *q[k:]] for i, j in enumerate(out) for q in [out[:i] + out[i + 1:]] for k in range(len(out)) if k != i]
            n, best = max(((right(o)[use].sum(), o) for o in moved), key=lambda q: q[0])
            if n <= most:
                return out
            most, out = n, best

    def right(o: list[int]) -> np.ndarray:
        """Which casts the list names."""
        q = ready[:, o]
        return np.where(q.any(1), np.array(o)[q.argmax(1)], o[-1]) == y

    half = np.arange(len(A)) < len(A) // 2
    good = common = 0
    for train in (half, ~half):
        good += int(right(order(train))[~train].sum())
        common += int((y[~train] == np.bincount(y[train]).argmax()).sum())
    best = order(np.ones(len(A), bool))
    unclear, a = [], right(best)
    for i in range(len(best) - 1):
        b = right([*best[:i], best[i + 1], best[i], *best[i + 2:]])
        more, less = int((a & ~b).sum()), int((b & ~a).sum())
        if more - less < 2 * (more + less) ** .5 or not more:        # a difference that chance also gives
            unclear.append([top[best[i]], top[best[i + 1]]])
    return {'order': [top[j] for j in best], 'unclear': unclear, 'n': len(A), 'hit_rate': share(good, len(A)), 'most_common': share(common, len(A))}


# -- heals ------------------------------------------------------------------------------------------------------------------

def health_before(r: Reading, who: str | None, c: Cast, old: float = 1.) -> float | None:
    """Health of a player in the last picture without the words, when it is not older than a second: the picture with the words already shows the healed
    bar.  The newest picture counts, whichever bar it has: the party list is read only once per second, the bar over a player in every picture."""
    if c.before is None:
        return None
    i = bisect_left(r.times, c.t - 1e-6) - 1
    while i >= 0 and c.t - r.times[i] <= old + r.step * .1 + 1e-6:
        f = r.frames[i]
        if r.times[i] <= c.before + .006:                            # both times are rounded
            q = f.players.get(who)
            v = f.hp if who == r.me and who is not None else v if (v := (f.party or {}).get(who)) is not None else q.hp if q and q.seen else None
            if v is not None:
                return v
        i -= 1
    return None


def heals(r: Reading) -> dict:
    """Section ``heals``.  Heals without a name are for the healer himself (or for everybody around him: then the health is still his).
    ``low`` and ``high``: casts per hour, as in ``casts``."""
    L = defaultdict(list)
    for c in r.casts:
        if group(r, c) == 'healing':
            L[c.who, c.words, c.target].append(c)
    out, paces = [], {}
    for (who, w, target), C in sorted(L.items(), key=lambda k: -len(k[1])):
        if len(C) < 5:
            continue
        p = paces.setdefault(who, pace(r, who))
        hp = [h for c in C if (h := health_before(r, target or who, c)) is not None]
        out.append({'healer': who, 'spell': w, 'target': target, 'n': len(C),
                    **{k: None if v is None else round(v * len(C) / p.n[w], 1) for k, v in zip(('low', 'high'), p.rates(w))},
                    'interval': interval(r, times(r, who, lambda c: c.words == w and c.target == target), [w]),
                    'hp': spread(hp, digits=0, wide=True), 'full_share': share(sum(h >= 95 for h in hp), len(hp)),
                    'below': {str(k): share(sum(h < k for h in hp), len(hp)) for k in (95, 80, 60)}})
    return {'measured': bool(out), 'list': out, 'notes': [{'code': 'health_before'}] if out else [{'code': 'no_heals'}]}
