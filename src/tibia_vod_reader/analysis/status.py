"""What the reading covers, own health and mana, supplies and experience."""
from __future__ import annotations

import re
from bisect import bisect_left

import numpy as np

from .data import Reading, near
from .fight import BESIDE, group, heard
from .roles import people
from .stats import growth, rate, share, spread

BIG = 15                                                             # points of health in one step that a player should notice
MOST = 12                                                            # a counter that falls by more was read wrong, or the item was moved


# -- coverage ---------------------------------------------------------------------------------------------------------------

def seen(r: Reading, who: str | None) -> float | None:
    """Share of the time in which a player is on the screen."""
    return None if who is None else share(sum(f.dt for f in r.frames if who == r.me or who in f.players), r.seconds)


def camera(r: Reading) -> dict:
    """What a comparison must know of every reading, also when the section ``coverage`` was not asked for."""
    return {'leader_seen': seen(r, r.leader), 'small_video': r.small}


def coverage(r: Reading) -> dict:
    F, n = r.frames, len(r.frames)
    if not n:
        return {'measured': False, 'notes': [{'code': 'no_frames'}]}
    view = [f for f in F if f.view]
    there = {r.me, *r.players, *(k for f in F for k in f.players), *(c.who for c in r.casts)}
    names = [k for k in people(r) if k in there]
    players = {k: {'vocation': r.vocations.get(k), 'own': k == r.me, 'on_screen': seen(r, k), 'heard': share(heard(r, k), r.seconds),
                   'casts': len(r.of(k))} for k in names}
    leader_seen = seen(r, r.leader)
    out = {'measured': True, 'format': r.format, 'fps': r.fps, 'start': r.start, 'end': r.end, 'minutes': round(r.seconds / 60, 1),
           'holes': {'n': F[-1].run, 'minutes': round(max(0., r.end - r.start - r.seconds) / 60, 1)}, 'frames': n, 'layouts': r.parts,
           'own_place': share(sum(f.place is not None for f in F), n), 'on_map': r.on_map,
           'own_health': share(sum(f.hp is not None for f in F), n), 'health_unsure': share(r.unsure, n),
           'chat': r.chat, 'leader': r.leader, 'leader_how': r.leader_how, 'leader_seen': leader_seen, 'players': players,
           'monsters_in_view': spread([len(f.monsters) for f in view], whole=True), 'complete': r.complete, 'notes': []}
    note = lambda code, value=None: out['notes'].append({'code': code} if value is None else {'code': code, 'value': value})
    others = [k for k in names if k != r.me]
    if not r.complete:
        note('incomplete')
    if r.small:
        note('small_video')
    if r.leader_how in ('healed', 'seen', 'alone') and others:
        note('leader_guessed', r.leader)
    if leader_seen is not None and leader_seen < .6:
        note('leader_hidden', leader_seen)
    if others and not any(players[k]['casts'] >= 3 for k in others):
        note('others_silent')
    elif others and not r.chat:
        note('no_chat')
    if not out['own_place']:
        note('no_place')
    elif not r.on_map:
        note('no_map')
    if r.me is None:
        note('no_me')
    if r.format < 2:
        note('format_1')
    if r.seconds < 600:
        note('short', out['minutes'])
    return out


# -- own health and mana ----------------------------------------------------------------------------------------------------

def _below(v: np.ndarray, w: np.ndarray, limits) -> dict:
    return {str(k): share(w[v < k].sum(), w.sum()) for k in limits}


def life(r: Reading) -> dict:
    """Section ``life``, in percent of the full health.  ``damage``: what the client counted, when its Input Analyser was open."""
    F = [f for f in r.frames if f.hp is not None]
    if not F:
        return {'measured': False, 'notes': [{'code': 'no_health'}]}
    v, w = np.array([f.hp for f in F], float), np.array([f.dt for f in F])
    steps = [(a, b.t - a.t, max(0., a.hp - b.hp)) for a, b in zip(F, F[1:]) if a.run == b.run and b.t - a.t <= 1]
    loss = lambda S: {'seconds': round(sum(dt for _, dt, _ in S), 1),
                      'per_second': None if not S else round(sum(d for *_, d in S) / sum(dt for _, dt, _ in S), 2)}
    low = min(F, key=lambda f: f.hp)
    full = [f.full for f in F if f.full]
    beside = {}
    for a, b in BESIDE:
        S = [s for s in steps if s[0].view and a <= sum(near((m.x, m.y), (0, 0)) <= 1 for m in s[0].monsters) <= b]
        if sum(dt for _, dt, _ in S) >= 10:
            beside[str(a) if a == b else f'{a}+' if b == 99 else f'{a}-{b}'] = loss(S)
    out = {'measured': True, 'health': {'n': len(v), 'median': round(float(np.median(v)), 1), 'p05': round(float(np.quantile(v, .05)), 1),
                                        'min': round(low.hp, 3), 'min_t': round(low.t, 2), 'min_points': low.points, 'full_points': low.full,
                                        'below': _below(v, w, (70, 50, 30))},
           'loss': loss(steps), 'damage': _damage(r, float(np.median(full)) if full else None), 'loss_by_monsters_beside': beside,
           'largest_loss': {str(k): _largest(F, k) for k in (1, 2, 5)}, 'reaction': _reaction(r, steps)}
    M = [f for f in r.frames if f.mana is not None]
    if M:
        m, w = np.array([f.mana for f in M], float), np.array([f.dt for f in M])
        out['mana'] = {'n': len(m), 'median': round(float(np.median(m)), 1), 'below': _below(m, w, (50, 25))}
    else:
        out['mana'] = None
    out['notes'] = [{'code': 'loss_low'}]
    return out


def _damage(r: Reading, full: float | None) -> dict | None:
    """Points per second from the counter of the Input Analyser, and in percent of the full health."""
    V = r.panels.get(('Input Analyser', 'Total'))
    s = growth(*zip(*V), r.cuts) if V else None
    return s and {'n': s['n'], 'seconds': s['seconds'], 'points_per_second': round(s['per_hour'] / 3600, 1),
                  'per_second': round(s['per_hour'] / 36 / full, 2) if full else None}


def _largest(F: list, seconds: float) -> dict | None:
    """Largest fall of the health from any moment to a later one within so many seconds, and when it ended.  ``None`` when no two
    pictures are so near to each other."""
    most = None
    for i, a in enumerate(F):
        for k in range(i + 1, len(F)):
            b = F[k]
            if b.run != a.run or b.t - a.t > seconds + 1e-6:
                break
            if most is None or a.hp - b.hp > most[0]:
                most = max(0., a.hp - b.hp), b.t
    return most and {'loss': round(most[0], 3), 't': round(most[1], 2) if most[0] else None}


def _reaction(r: Reading, steps: list) -> dict | None:
    """Seconds to the next own heal after a big loss, and the same measure from every moment.  When both are the same, the player heals
    in a fixed rhythm and does not wait for the loss."""
    H = [c.t for c in r.of(r.me) if group(r, c) == 'healing' and c.target in (None, r.me)]
    if len(H) < 5:
        return None

    def wait(t: float) -> float | None:
        i = bisect_left(H, t - 1e-6)
        return H[i] - t if i < len(H) and r.run_at(H[i]) == r.run_at(t) else None
    big = [wait(a.t + dt) for a, dt, d in steps if d >= BIG]
    return {'after_loss': spread(big), 'any_moment': spread([wait(a.t + dt) for a, dt, _ in steps])}


# -- supplies and experience ------------------------------------------------------------------------------------------------

def supplies(r: Reading) -> dict:
    """Section ``supplies``.  ``items``: from the message "Using one of ...".  ``slots``: from the numbers on the action bars; the
    reader does not know which item it is."""
    items: dict[str, dict] = {}
    for _, item, k in r.uses:
        q = items.setdefault(item, {'n': 0, 'used': 0})
        q['n'], q['used'] = q['n'] + 1, q['used'] + k
    for q in items.values():
        q['per_hour'] = rate(q['used'], r.seconds)
    slots = []
    for keys, V in _same_item(r.amounts):
        n, used = _used(V)
        if n >= 3:
            slots.append({'slots': [f'{a} {b}' if a == 'worn' else f'{a}/{b}' for a, b in keys], 'n': n, 'used': used, 'per_hour': rate(used, r.seconds)})
    panels = {}
    for (p, label), V in r.panels.items():
        if label.lower() in ('loot', 'supplies') and (s := growth(*zip(*V), r.cuts)):
            panels.setdefault(p, {})[label] = s
    for L in panels.values():                                        # the balance itself goes up and down, so a wrong number in it can not be found
        k = {label.lower(): s for label, s in L.items()}
        if len(k) == 2:
            a, b = k['loot'], k['supplies']
            L['Balance'] = {'n': min(a['n'], b['n']), 'per_hour': a['per_hour'] - b['per_hour'], 'grown': a['grown'] - b['grown'],
                            'seconds': max(a['seconds'], b['seconds'])}
    some = bool(items or slots or panels)
    return {'measured': some, 'items': dict(sorted(items.items(), key=lambda k: -k[1]['used'])), 'slots': sorted(slots, key=lambda k: -k['used']),
            'panels': panels,
            'notes': ([] if items else [{'code': 'item_unknown'}] if slots else []) if some else [{'code': 'no_supplies'}]}


def _values(changes: list[tuple[float, int, int]]) -> list[int]:
    """The numbers that a slot showed, without single wrong ones: a number outside of its two neighbours, which fit together."""
    V: list[int] = []
    for _, a, b in changes:
        V += [b] if V and V[-1] == a else [a, b]
    return [v for i, v in enumerate(V) if not (0 < i < len(V) - 1 and 0 <= V[i - 1] - V[i + 1] <= MOST and not V[i + 1] <= v <= V[i - 1])]


def _used(changes: list) -> tuple[int, int]:
    V = _values(changes)
    D = [a - b for a, b in zip(V, V[1:]) if 1 <= a - b <= MOST]
    return len(D), sum(D)


def _same_item(amounts: dict) -> list[tuple[list, list]]:
    """Slots that show the same number at the same time hold the same item: one counts."""
    out: list[tuple[list, list]] = []
    for k, V in sorted(amounts.items(), key=lambda q: -len(q[1])):
        for keys, W in out:
            same = sum(any(abs(t - u) <= 1 and to == v for u, _, v in W) for t, _, to in V)
            if same >= 3 and same >= .5 * len(V):
                keys.append(k)
                break
        else:
            out.append(([k], V))
    return out


def xp(r: Reading) -> dict:
    """Section ``xp``.  ``gain``: growth of the counters.  ``shown``: the values per hour that the client calculated itself."""
    gain, shown = {}, {}
    for (p, label), V in r.panels.items():
        k = label.lower()
        if not re.fullmatch(r'(raw )?xp( gain)?( ?/ ?h)?', k):       # a player in a party panel can have xp in the name
            continue
        if '/h' in k:
            v = [x for _, x in V]
            shown.setdefault(p, {})[label] = {'n': len(v), 'median': round(float(np.median(v))), 'first': round(float(np.median(v[:3]))),
                                              'last': round(float(np.median(v[-3:])))}
        elif s := growth(*zip(*V), r.cuts):
            gain.setdefault(p, {})[label] = s
    some = bool(gain or shown)
    return {'measured': some, 'gain': gain, 'shown': shown, 'notes': [] if some else [{'code': 'no_xp'}]}
