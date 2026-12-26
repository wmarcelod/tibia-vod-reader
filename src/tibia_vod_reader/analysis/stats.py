"""Small statistics.  Every result carries its ``n``, and an empty sample gives ``None``, never 0."""
from __future__ import annotations

from bisect import bisect_right

import numpy as np


def quantile(x, q: float, step: float = 0., whole: bool = False) -> float | None:
    """``step``: distance between two possible values.  Times in a reading are multiples of 1 / fps, so half of the intervals
    of 2.2 s are read as 2.0 and the others as 2.5: each value is spread over its step, and the quantile lies between.
    ``whole``: for counts, the result is one of the values."""
    x = np.sort(np.asarray([v for v in x if v is not None], float))
    if not len(x):
        return None
    if whole or not step:
        return float(np.quantile(x, q, method='inverted_cdf' if whole else 'linear'))
    v, n = np.unique(np.round(x / step), return_counts=True)
    c = np.concatenate([[0], np.cumsum(n)]) / n.sum()
    edges = (v[:, None] + (-.5, .5)).ravel()                         # each value goes from v - 1/2 to v + 1/2
    return max(0., float(np.interp([q - 1e-9, q + 1e-9], np.stack([c[:-1], c[1:]], 1).ravel(), edges).mean()) * step)


def spread(x, step: float = 0., digits: int = 2, wide: bool = False, whole: bool = False, least: float = 0.) -> dict:
    """-> {'n', 'median', 'q1', 'q3'}, or p10 and p90 when ``wide``.  ``least``: the shortest time that the game allows.  A value
    up to one step below it is that time; a shorter one is a wrong reading and stays visible."""
    x = [v for v in x if v is not None]

    def f(q: float):
        if not x:
            return None
        v, low = quantile(x, q, step, whole), quantile(x, q, whole=True)
        return int(v) if whole else round(least if v < least and low >= least - step - 1e-6 else v, digits)
    return {'n': len(x), 'median': f(.5), **({'p10': f(.1), 'p90': f(.9)} if wide else {'q1': f(.25), 'q3': f(.75)})}


def share(a: float, b: float, digits: int = 3) -> float | None:
    """0 and 1 only when it is exactly none or all: a rare thing gets more digits."""
    if not b:
        return None
    v = a / b
    return next((r for d in range(digits, 9) if (r := round(v, d)) not in (0, 1) or r == v), v)


def clock(t: float) -> str:
    t = int(t)
    return f'{t // 3600}:{t // 60 % 60:02}:{t % 60:02}' if t >= 3600 else f'{t // 60}:{t % 60:02}'


def rate(n: float, seconds: float, digits: int = 1) -> float | None:
    """Per hour."""
    return round(n * 3600 / seconds, digits) if seconds > 0 else None


# -- counters ---------------------------------------------------------------------------------------------------------------

FEW, STEEP, EDGE = 5, 8, .2                                          # readings; times the usual step; part of the readings


def _rising(V: list[float]) -> tuple[list[int], list[int]]:
    """The longest part of the readings that never falls: a number that lost a digit, or got one, does not fit between its neighbours.
    -> (which readings, length of the longest part after each reading)."""
    low: list[float] = []                                            # smallest last value of a rising part with 1, 2, 3 ... readings
    at: list[int] = []
    before, length = [], []
    for i, v in enumerate(V):
        k = bisect_right(low, v)
        before.append(at[k - 1] if k else -1)
        low[k:k + 1], at[k:k + 1] = [v], [i]
        length.append(len(low))
    out, i = [], at[-1] if at else -1
    while i >= 0:
        out.append(i)
        i = before[i]
    return out[::-1], length


def _parts(z: list[tuple[float, float]]) -> list[list[tuple[float, float]]]:
    """The rising parts of a counter.  It is cut where it began again: it falls to almost nothing, two parts hold clearly more readings than
    one, and it grows from there.  A number that keeps the same wrong reading for a while falls and comes back in one step: no new start."""
    V = [v for _, v in z]
    keep, left = _rising(V)
    right = _rising([-v for v in V[::-1]])[1][::-1]
    cuts = [(left[i - 1] + right[i], i) for i in range(1, len(V)) if V[i] < .02 * max(V[i - 1], float(np.median(V[max(0, i - 5):i])))]
    for n, i in sorted(cuts, reverse=True):
        if n - len(keep) < max(FEW, .05 * len(z)):
            break
        last, new = V[_rising(V[:i])[0][-1]], [V[i:][k] for k in _rising(V[i:])[0]]
        if new[0] < .02 * last and not any(a < .1 * last and b > .5 * last for a, b in zip(new, new[1:])):
            return _parts(z[:i]) + _parts(z[i:])
    return [[z[k] for k in keep]]


def _sound(p: list[tuple[float, float]]) -> list[tuple[float, float]] | None:
    """A part of a counter without the wrong numbers that fit by chance: too small ones at its start and too large ones at its end.  They show as a
    step that is much larger than the usual one, with only a few readings, or only one number, on its outer side.  ``None``: a step that multiplies the
    number, with many readings on both sides.  One of the two sides is wrong, and nobody can tell which."""
    while len(p) > 1:
        V = [v for _, v in p]
        up = sorted(b - a for a, b in zip(V, V[1:]) if b > a)
        if not up:
            break
        usual = float(np.median(up[:-1])) if len(up) > 1 else 0.     # without the largest one
        for i, (a, b) in enumerate(zip(V, V[1:])):
            many, first = b >= 7 * a > 0, i + 1 <= len(V) - i - 1
            side = V[:i + 1] if first else V[i + 1:]
            digit = b >= 10 * a > 0 and len(side) < FEW              # a digit was lost, or there is one too many
            if not digit and (b - a <= STEEP * usual or not (usual or many)):
                continue
            if len(side) < FEW or side[0] == side[-1] and len(side) < EDGE * len(V):
                p = p[i + 1:] if first else p[:i + 1]
                break
            if many:
                return None
        else:
            break
    return p


def counter(T, V, cuts=(), least: int = 4) -> tuple[list[list[tuple[float, float]]], int]:
    """The readings of a counter that fit together, as rising parts, and how many there were.  No part: there is no answer.

    The numbers are whole: with a point in it, a comma was read wrong.  A counter is never negative and never falls: readings that do not fit are left out,
    and when more than 40 % do not fit there is no answer.  ``cuts``: moments where the video jumps, so the time between two readings is not known."""
    z = [(t, v) for t, v in zip(T, V) if v is not None and not isinstance(v, float) and v >= 0]
    edges = [-np.inf, *sorted(cuts), np.inf]
    out = [_sound(p) for a, b in zip(edges, edges[1:]) if (q := [k for k in z if a <= k[0] < b]) for p in _parts(q)]
    if None in out or sum(len(p) for p in out if p) < .6 * len(z):
        return [], len(z)
    return [p for p in out if len(p) >= least and p[-1][0] > p[0][0]], len(z)


def total(P: list[list[tuple[float, float]]], n: int) -> dict | None:
    """What ``counter`` gave as a growth per hour: the last reading that fits minus the first one, divided by the time between them.  Where the counter
    began again the parts are added."""
    if not P:
        return None
    seconds, grown = sum(p[-1][0] - p[0][0] for p in P), sum(p[-1][1] - p[0][1] for p in P)
    return {'n': n, 'per_hour': round(grown * 3600 / seconds), 'grown': int(grown), 'seconds': round(float(seconds), 1), 'first': int(P[0][0][1]),
            'last': int(P[-1][-1][1]), 'restarts': sum(b[0][1] < a[-1][1] for a, b in zip(P, P[1:])), 'left_out': n - sum(map(len, P))}


def growth(T, V, cuts=(), least: int = 4) -> dict | None:
    """Growth per hour of a counter.  Loot and supplies grow in bursts, so a median of the growth between pairs of readings would be wrong."""
    return total(*counter(T, V, cuts, least))


def blocks(P: list[list[tuple[float, float]]], long: float = 60., hole: float = 30.) -> list[float]:
    """Growth per second in every whole minute of the parts.  A minute with a hole of more than 30 s between two readings is left out."""
    out = []
    for p in P:
        t, y = np.array(p, float).T
        E = np.arange(t[0], t[-1] + 1e-6, long)
        bad = [(a, b) for a, b in zip(t, t[1:]) if b - a > hole]
        G = np.diff(np.interp(E, t, y)) / long
        out += [float(g) for g, a in zip(G, E) if not any(x < a + long and y_ > a for x, y_ in bad)]
    return out
