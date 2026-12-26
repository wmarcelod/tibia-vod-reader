"""What a player did with each of his turns: a spell, a rune, nothing, or not known.

Most attack spells block the attack group for 2 s and most heals the healing group for 1 s, but not all: the heals of knights block it for 2 s and the
largest attack spells for 4 s.  A turn is as long as the table of spells says.  It begins when the cooldown of the action before is over, so a player who is
always a little late does not lose turns here.  Time that is long enough for a whole turn and has no spell is ``none`` only when his spells could be read
during all of it.  Time in which he was not in the picture has no turns.

A rune shows no words.  The own character has a message for it (``use``), so his runes are turns.  The runes of other players are not visible: for them
``none`` means "no words of a spell", not "nothing"."""
from __future__ import annotations

import numpy as np

from ..results import areas, rune_name
from ..spells import spell_table

TURN = {'attack': 2000, 'healing': 1000}                             # ms, for runes and for time without a spell
NONE, UNKNOWN = 'none', 'not known'


def _read(h, who: int, *channels: str) -> tuple[np.ndarray, np.ndarray]:
    """Joined intervals in which any recording could read one of these channels of the player."""
    c = h.t['coverage']
    m = (c['entity'] == who) & np.isin(c['channel'].astype(str), channels) & (c['state'] == 'read')
    o = np.argsort(c['t0_ms'][m], kind='stable')
    a, b = c['t0_ms'][m][o].astype('i8'), np.maximum.accumulate(c['t1_ms'][m][o].astype('i8'))
    first = np.flatnonzero(np.r_[True, a[1:] > b[:-1]][:len(a)])
    return a[first], b[np.r_[first[1:] - 1, len(b) - 1]] if len(b) else b


def _runes(E, who: int, group: str) -> tuple[list[tuple[int, str]], list[tuple[int, int]]]:
    """Uses of runes of this group -> ([(time, name)], intervals in which other uses can lie).  The message is for one use, but its number can say that
    there were more since the last message; and the group of a rune that is not in the table is not known."""
    out, open_, table = [], [], areas()
    for k in np.flatnonzero((E['kind'] == 'use') & (E['actor'] == who)):
        name = rune_name(E['name'][k], table)
        if name is None:
            continue
        t, n = int(E['t_ms'][k]), E['value'][k]
        g = 'attack' if name in table else 'healing' if name.endswith('healing rune') else None
        if g == group:
            out.append((t, name))
        if g is None or g == group and n > 1:
            open_.append((int(E['lo_ms'][k]), int(E['hi_ms'][k])))
    return out, open_


def turns(h, who: int, groups=('attack', 'healing')) -> dict[str, np.ndarray]:
    """``h``: a ``load.Hunt``, ``who``: number of a person -> one row for each turn: ``group``, ``t0_ms``, ``t1_ms``, ``spell`` (words, name of
    a rune, ``none`` or ``not known``) and ``late_ms``, the time between the end of the turn before and the spell (NaN when a part of it could not be read or there is no spell)."""
    E, out, table = h.t['events'], [], spell_table()
    cuts = np.sort(E['hi_ms'][E['kind'] == 'cut']).astype('i8')
    for g in groups:
        (a, b), (seen, gone), long = _read(h, who, g), _read(h, who, g, 'position'), TURN[g]
        m = (E['kind'] == 'cast') & (E['actor'] == who) & (E['group'] == g)
        runes, open_ = _runes(E, who, g)
        casts = sorted([*zip(E['t_ms'][m].astype('i8').tolist(), E['name'][m].tolist())] + runes, key=lambda c: c[0])
        length = lambda name: round(1000 * table[name].group_cooldown) if name in table else long
        if not len(seen) and not casts:
            continue

        def sure(t0: int, t1: int) -> bool:
            i = int(np.searchsorted(a, t0, 'right')) - 1
            return i >= 0 and t1 <= b[i] and not any(lo < t1 and t0 < hi for lo, hi in open_) and np.searchsorted(cuts, t0, 'right') == np.searchsorted(cuts, t1, 'right')
        at, begun = int(seen[0]) if len(seen) else casts[0][0], False
        for t, name in [*casts, (int(gone[-1]) if len(gone) else at, None)]:
            for t0 in range(at, t - long + 1, long):
                if np.searchsorted(seen, t0 + long) > np.searchsorted(gone, t0, 'right'):         # he was in a picture in this time
                    out.append((g, t0, t0 + long, NONE if sure(t0, t0 + long) else UNKNOWN, np.nan))
                at, begun = t0 + long, True
            if name is not None:
                if out and out[-1][0] == g and out[-1][2] > t:       # two casts can be read a little too close to each other
                    out[-1] = (*out[-1][:2], t, *out[-1][3:])
                out.append((g, t, t + length(name), name or UNKNOWN, max(0, t - at) if begun and sure(min(at, t), t) else np.nan))
                at, begun = t + length(name), True
    return {k: np.array([r[i] for r in out], dtype=d) for i, (k, d) in
            enumerate((('group', object), ('t0_ms', 'i8'), ('t1_ms', 'i8'), ('spell', object), ('late_ms', 'f4')))}
