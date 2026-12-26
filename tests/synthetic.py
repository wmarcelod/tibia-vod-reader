"""An invented hunt with a known truth, written in the format of the reader.

A knight walks a square of 40 x 40 tiles with 2 tiles per picture and stops 8 times per lap.  At each stop six monsters stand around him, four of them
die, and two stay behind with 60 % health.  A druid follows 2 tiles behind him, a little later.  The names are invented."""
from __future__ import annotations

import json
from dataclasses import dataclass, field

D, K = 'Some Druid', 'Some Knight'
SIDE, STOPS = 40, 8
AROUND = ((1, 0), (0, 1), (0, -1), (1, 1), (2, 0), (1, -1))          # tiles of the monsters around the knight; the first four die
BAR = ('exevo ulus tera', 22.), ('exevo fur tera', 6.), ('exevo tera hur', 4.), ('exori frigo', 2.)   # the druid casts the first one that is ready
KNIGHT = 'exori gran', 'exori', 'exori mas', 'exori min'
POINTS = {'druid': (2000, 900), 'knight': (500, 3000)}                 # healing and damage per second in the Party Hunt panel


@dataclass
class Hunt:
    minutes: float = 10.
    fps: int = 2
    stop: float = 10.                                                # seconds of a stop
    late: float = 1.                                                 # the druid is so much later than the knight
    turn: float = 2.5                                                # seconds between two attack spells of the druid
    format: int = 2
    place: str | None = 'map'                                        # 'map', 'pixel2' (map pixel of 2 tiles) or None
    knight: str | None = 'Some Knight'
    druid: str = 'Some Druid'
    chat: bool = False
    party: bool = True
    panel: bool = False                                              # the Party Hunt panel is open; it is reset once in the middle
    hidden: tuple[int, ...] = ()                                     # numbers of the stops in which the knight is not seen
    gap: tuple[float, float] | None = None                           # the client is not on the screen
    layouts: int = 1
    lost_steps: bool = False                                         # the track misses a tile now and then
    truth: dict = field(default_factory=dict)

    def __post_init__(self):
        self.leg = 4 * SIDE // STOPS                                 # tiles from stop to stop
        self.walk = self.leg / 2 / self.fps                          # seconds
        self.cycle = self.stop + self.walk
        n = int(self.minutes * 60 / self.cycle)
        self.truth = {'cycle': self.cycle, 'lap': self.cycle * STOPS, 'boxes': n, 'box': self.stop, 'kills': 4 * n}

    def way(self, t: float) -> int:
        """Tiles that the knight has walked.  Each cycle begins with the stop."""
        k, r = divmod(max(0., t), self.cycle)
        return int(k) * self.leg + int(max(0., r - self.stop + 1 / self.fps) * 2 * self.fps + 1e-6)

    @staticmethod
    def tile(s: int) -> tuple[int, int]:
        side, r = divmod((s + SIDE // 2) % (4 * SIDE), SIDE)         # the first stop is in the middle of a side
        x, y = ((r, 0), (SIDE, r), (SIDE - r, SIDE), (0, SIDE - r))[side]
        return 32000 + x, 31000 + y

    def rows(self) -> list[dict]:
        step, end = 1 / self.fps, self.minutes * 60
        names = [n for n in (self.druid, self.knight) if n]
        out: list[dict] = [{'type': 'meta', 't': 0., 'format': self.format, 'version': 'x', 'video': {'name': 'hunt.mp4', 'width': 1920, 'height': 1080},
                            'fps': self.fps, 'start': 0., 'end': end}]
        cut = [end * k / self.layouts for k in range(self.layouts + 1)]
        for a, b in zip(cut, cut[1:]):
            out.append({'type': 'layout', 't': a, 'end': b, 'me': self.druid, 'players': names, 'monsters': ['Stone Golem', 'Cave Rat'], 'scale': [1., 1.],
                        'available': {'game_window': True}})
        events: list[dict] = []
        n = round(end * self.fps)
        way0, slip, before = None, 0, None
        ready: dict[str, float] = {}
        part = -1
        for i in range(n):
            t = i * step
            if self.gap and self.gap[0] <= t < self.gap[1]:
                continue
            p = sum(t >= c for c in cut[1:-1])
            k, r = divmod(t, self.cycle)
            k = int(k)
            K, D = self.tile(self.way(t)), self.tile(self.way(t - self.late) - 2)
            if p != part:                                            # the track and the numbers of the creatures begin again
                part, way0, slip = p, D, 0
            f: dict = {'type': 'frame', 't': t, 'self': {'hp': None, 'hp_max': None, 'hp_pct': self.health(t), 'mana': None, 'mana_max': None,
                                                         'mana_pct': 40. if t % 100 < 10 else 90., 'conf': .9}}
            if self.place:
                e = 2 if self.place == 'pixel2' else 1
                f['position'] = {'x': D[0] // e * e, 'y': D[1] // e * e, 'z': 7, 'conf': .9, 'error': e}
            if self.format >= 2:
                if self.lost_steps and before and D[0] != before[0] and i % 14 == 0:
                    slip += 1
                f['track'] = {'x': D[0] - way0[0] - slip, 'y': D[1] - way0[1]}
            before = D
            seen = self.knight is not None and k not in self.hidden and self._view(K, D)
            C = [{'id': 1, 'name': self.druid, 'kind': 'player', 'x': 0, 'y': 0, 'hp': 100, 'conf': .9}]
            if seen:
                C.append({'id': 2, 'name': self.knight, 'kind': 'player', 'x': K[0] - D[0], 'y': K[1] - D[1], 'hp': 90, 'conf': .9})
            C += self._monsters(t, D)
            f['creatures'] = C
            if self.party and i % self.fps == 0 and self.knight:
                f['party_list'] = [{'name': self.knight, 'hp': 80. if i % (4 * self.fps) else 97., 'mana': 50., 'conf': .9}]
            events.append(f)
            events += self._casts(t, seen, (K[0] - D[0], K[1] - D[1]), ready)
            if t % 5 == 0:
                events += self._counters(t)
            if self.panel and t % 2 == 0:
                since = t - self.minutes * 30 * (t >= self.minutes * 30)
                events += [{'type': 'member', 't': t, 'name': getattr(self, k), 'healing': int(a * since), 'damage': int(b * since),
                            'balance': None, 'conf': .9} for k, (a, b) in POINTS.items()]
        if self.gap:
            events.append({'type': 'gap', 't': self.gap[0], 'end': self.gap[1], 'reason': 'other scene'})
        out += sorted(events, key=lambda q: q['t'])
        out.append({'type': 'summary', 't': end, 'records': {}, 'seconds': 1., 'speed': 1.})
        return out

    @staticmethod
    def _view(a, b) -> bool:
        return abs(a[0] - b[0]) <= 7 and abs(a[1] - b[1]) <= 5

    @staticmethod
    def health(t: float) -> float:
        """Every 10 s a hit of 20 %, half a second later the heal."""
        return 80. if t % 10 == 4 else 100.

    def _monsters(self, t: float, D) -> list[dict]:
        out = []
        k, r = divmod(t, self.cycle)
        for q in (int(k) - 1, int(k)):                               # those of the stop before are still there
            if q < 0:
                continue
            age = t - q * self.cycle
            K = self.tile(q * self.leg)
            for j, (dx, dy) in enumerate(AROUND):
                hp = 100 - 10 * int(age) if j < 4 else 100 - 4 * min(10, int(age))
                x, y = K[0] + dx - D[0], K[1] + dy - D[1]
                if hp > 10 and abs(x) <= 7 and abs(y) <= 5:
                    out.append({'id': 10 + 10 * q + j, 'name': 'Stone Golem' if j % 2 else 'Cave Rat', 'kind': 'monster', 'x': x, 'y': y, 'hp': hp, 'conf': .9})
        return out

    def _casts(self, t: float, seen: bool, at, ready: dict) -> list[dict]:
        out: list[dict] = []

        def cast(who, spell, x, y, visible=True):
            if visible:
                out.append({'type': 'cast', 't': t, 'who': who, 'spell': spell, 'x': x, 'y': y, 'seen': 3, 'conf': .9})
            if self.chat:
                m = int(t) // 60
                out.append({'type': 'chat', 't': t + .5, 'time': f'{20 + m // 60:02}:{m % 60:02}', 'who': who, 'level': 500, 'text': spell, 'conf': .9})
        if t % self.turn == 0:
            w = next((w for w, _ in BAR if ready.get(w, 0) <= t), None)
            if w:
                ready[w] = t + dict(BAR)[w]
                cast(self.druid, w, 0, 0)
        if t % 1.5 == 0 and self.knight:
            cast(self.druid, f'exura sio "{self.knight}"', 0, 0)
        if t % 10 == 4.5:
            cast(self.druid, 'exura vita', 0, 0)
        if self.knight and t % 2 == 0:
            cast(self.knight, KNIGHT[int(t) // 2 % 4], *at, visible=seen)
        return out

    def _counters(self, t: float) -> list[dict]:
        k = int(t // 5)
        left = 500 - k + (100 if t >= self.minutes * 30 else 0)      # one refill in the middle
        xp = 5_000_000 + 10_000 * int(t)
        out = [{'type': 'panel', 't': t, 'panel': 'XP Analyser',
                'values': [{'label': 'XP Gain', 'value': xp // 10 if k % 11 == 5 else xp, 'conf': .9}, {'label': 'Raw XP/h', 'value': 20_000_000, 'conf': .9}]},
               {'type': 'panel', 't': t, 'panel': 'Hunt Analyser',
                'values': [{'label': 'Loot', 'value': 1000 * k, 'conf': .9}, {'label': 'Supplies', 'value': 400 * k, 'conf': .9},
                                                                             {'label': 'Balance', 'value': 600 * k, 'conf': .9}]}]
        if k:
            before = left + 1 - (100 if t == self.minutes * 30 else 0)
            out += [{'type': 'use', 't': t, 'item': 'great mana potion', 'left': left + 1, 'count': 1, 'conf': .9},
                    {'type': 'amount', 't': t, 'bar': 1, 'slot': 4, 'from': before, 'to': left},
                    {'type': 'amount', 't': t + .5, 'bar': 2, 'slot': 9, 'from': before, 'to': left}]
        return out


def write(path, rows: list[dict]) -> str:
    path.write_text('\n'.join(json.dumps(r) for r in rows) + '\n', encoding='utf-8', newline='\n')
    return str(path)


# -- small files, line by line ----------------------------------------------------------------------------------------------

def file(tmp_path, *rows, **meta) -> str:
    """A finished file with these records and one layout.  The own character is the druid."""
    head = [{'type': 'meta', 't': 0., 'format': 2, 'fps': 2, 'start': 0., 'end': rows[-1]['t'] if rows else 0., **meta},
            {'type': 'layout', 't': 0., 'end': 1e6, 'me': D, 'players': [D, K], 'monsters': [], 'scale': [1., 1.], 'available': {}}]
    return write(tmp_path / 'x.jsonl', [*head, *rows, {'type': 'summary', 't': rows[-1]['t'] if rows else 0.}])


def frame(t, creatures=(), **k):
    return {'type': 'frame', 't': t, 'track': {'x': 0, 'y': 0}, 'self': {'hp_pct': k.pop('hp', 100.), 'conf': .9}, 'creatures': list(creatures), **k}


def monster(i, x, y, hp, **k):
    return {'id': i, 'name': 'Cave Rat', 'kind': 'monster', 'x': x, 'y': y, 'hp': hp, 'conf': .9, **k}
