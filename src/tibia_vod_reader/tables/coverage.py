"""When does silence mean "it did not happen"?  Every picture says for each person and channel: read, not seen, or not read.  Equal answers
of neighbouring pictures become one interval."""
from __future__ import annotations

import bisect
from collections import defaultdict

HEARD = 3000                                                         # ms: silence of another player counts between two of his casts that are not farther apart
PROOF = 3                                                            # casts of another player that show that this client displays his words
PANEL = 12_000                                                       # ms: the lines of an open Party Hunt panel are written at least every 10 s
SPELLS = 'attack', 'healing', 'support'
SEEN = {'covered': 'not_seen', 'not in this layout': None}           # reason of a missing health bar -> state; all other reasons are 'not_read'


def sure(s: dict, k: str, least: float = .5) -> bool:
    """Health and mana have their own confidence; older files have only the smaller one of the two."""
    c = s.get('conf') if s.get(k + '_conf') is None else s[k + '_conf']
    return c is None or c >= least


class Looks:
    """What each picture could show.  A state of None is no row: nobody can say."""

    def __init__(self, step: int):
        self.step = step
        self.view: list[tuple[int, str | None]] = []                 # the game window
        self.own: dict[str, list[tuple[int, str | None]]] = defaultdict(list)          # channels of the person of the screen
        self.people: dict[int, dict[int, tuple[str, int | None]]] = defaultdict(dict)          # person -> picture -> state, known
        self.visible: dict[int, dict[int, bool]] = defaultdict(dict)          # person -> picture -> the place of his words can be seen
        self.lists: list[int] = []
        self.listed: dict[int, set[int]] = defaultdict(set)
        self.members: dict[int, list[int]] = defaultdict(list)

    def picture(self, t: int, r: dict, view: bool, place: bool, frozen: bool, available: dict) -> None:
        self.view.append((t, 'read' if view else 'not_read' if frozen or available.get('game_window', True) else None))
        self.own['position'].append((t, 'read' if place else 'not_read' if available.get('minimap') else None))
        s, why = r.get('self') or {}, r.get('self_why')
        for k in ('hp', 'mana'):
            there = not frozen and any(s.get(n) is not None for n in (k, k + '_pct')) and sure(s, k)
            nothing = SEEN.get(why, 'not_read') if why else 'not_read' if available.get('hp', True) else None
            self.own[k].append((t, 'read' if there else nothing))
        self.own['cooldown'].append((t, 'read' if r.get('groups') is not None and not frozen else 'not_read' if available.get('cooldowns') else None))
        if r.get('party_list') is not None and not frozen:
            self.lists.append(t)

    def nothing(self, t: int) -> None:
        """The client is not on the screen."""
        self.view.append((t, 'not_seen'))
        for k in ('position', 'hp', 'mana', 'cooldown'):
            self.own[k].append((t, 'not_seen'))

    def person(self, t: int, e: int, there: bool, known: int) -> None:
        self.people[e][t] = 'read' if there else 'not_read', None if known <= t else known

    def words(self, t: int, visible: dict[int, bool]) -> None:
        for e, v in visible.items():
            self.visible[e][t] = v

    def list_row(self, t: int, e: int) -> None:
        self.listed[e].add(t)

    def member(self, t: int, e: int) -> None:
        self.members[e].append(t)

    def runs(self, states: list[tuple], gap: float | None = None) -> list[tuple[int, int, str, int | None]]:
        """[(t, state[, known])] in the order of time -> [(t0, t1, state, known)] with t0 < t <= t1.  A picture stands for the time since the one before."""
        out: list[list] = []
        gap, last = gap or 2.2 * self.step, None
        for t, state, *known in states:
            k = known[0] if known else None
            a = last if last is not None and t - last <= gap else t - self.step
            last = t
            if out and out[-1][1] == a and out[-1][2:] == [state, k]:
                out[-1][1] = t
            else:
                out.append([a, t, state, k])
        return [tuple(r) for r in out if r[2]]

    def _others(self, H: list[int], known: list[int], states: dict[int, str | None], visible: dict[int, bool]) -> list[tuple]:
        """Words of another player, picture by picture.  Read: the place over him can be seen and this client shows his words, or the picture is
        between two casts of him that are close together.  The second is known only at the later cast."""
        proof = known[PROOF - 1] if len(known) >= PROOF else None
        out = []
        for t, s in self.view:
            i = bisect.bisect_left(H, t)
            if s == 'read' and proof is not None and t > proof and visible.get(t):
                out.append((t, 'read', None))
            elif 0 < i < len(H) and H[i] - H[i - 1] <= HEARD:
                out.append((t, 'read', known[i]))
            elif s != 'read':
                out.append((t, s, None))
            else:
                out.append((t, 'not_seen' if states.get(t) != 'read' or visible.get(t) is False else None, None))
        return out

    def rows(self, source: int, me: int, people: list[int], start: int, events: list[dict]) -> list[dict]:
        out: list[dict] = []

        def add(entity: int | None, channel: str, runs: list[tuple]) -> None:
            for a, b, state, known in runs:
                if b > max(a, start):
                    out.append({'entity': entity, 'channel': channel, 'source': source, 't0_ms': max(a, start), 't1_ms': b, 'state': state, 'known_ms': known})

        add(None, 'monsters', self.runs(self.view))
        for k, v in self.own.items():
            if any(s in ('read', 'not_read') for _, s in v):         # else this part was never on the screen
                add(me, k, self.runs(v))
        hidden = self.visible.get(me, {})
        own = self.runs([(t, 'not_seen' if s == 'read' and hidden.get(t) is False else s) for t, s in self.view])
        for c in SPELLS:
            add(me, c, own)
        casts: dict[int, dict[int, int]] = defaultdict(dict)
        for v in events:
            if v['kind'] == 'cast' and v['actor'] is not None:
                casts[v['actor']].setdefault(v['hi_ms'], v['known_ms'])
        for e in people:
            if e == me:
                continue
            P = self.people.get(e, {})
            add(e, 'position', self.runs([(t, *(P.get(t) or ('not_seen', None))) if s == 'read' else (t, s, None) for t, s in self.view]))
            H = sorted(casts.get(e, {}))
            if H:
                states = {t: s for t, (s, _) in P.items()}
                talk = self.runs(self._others(H, [casts[e][t] for t in H], states, self.visible.get(e, {})))
                for c in SPELLS:
                    add(e, c, talk)
        gap = 2.2 * max(self.step, 1000)
        for e, L in self.listed.items():
            if e != me:                                              # his own bar says it already
                add(e, 'hp', self.runs([(t, 'read' if t in L else 'not_read') for t in self.lists], gap))
        for e, L in self.members.items():
            add(e, 'party hunt', self.runs([(t, 'read') for t in dict.fromkeys(L)], PANEL))
        return out
