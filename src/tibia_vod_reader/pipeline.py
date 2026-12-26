"""Whole videos: find the layouts, learn the names, read the frames (in several processes) and write one JSON object per line."""
from __future__ import annotations

import hashlib
import json
import math
import re
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, field
from importlib.metadata import PackageNotFoundError, version
from typing import Iterator

import numpy as np

from . import chat, events, layout as lo, lists, numbers, serverlog, signs, slots, tracks, video, view
from .counters import TYPES, member_records
from .fetch import origin
from .gamedata import client_dir, creature_names
from .message import SENTENCES
from .names import known_name
from .reader import FrameReader, Known, learn, measured
from .results import results
from .spells import spell_book
from .vitals import check

FORMAT = 2
SELF = 'hp', 'hp_max', 'hp_pct', 'hp_conf', 'mana', 'mana_max', 'mana_pct', 'mana_conf', 'conf'


@dataclass
class Options:
    fps: float = 2.0
    start: float = 0.0
    end: float | None = None
    jobs: int = 1
    client: str | None = None
    names: list[str] = field(default_factory=list)                   # player names that the person already knows
    me: str | None = None
    lists_every: float = 1.0
    tables_every: float = 5.0
    members_every: float = 2.0                                       # Party Hunt panel
    chunk: float = 60.0
    names_every: float = 1200.0                                      # a long video shows other creatures later: learn the names again
    vocabulary: dict | None = None                                   # {me, players, monsters}: use exactly these names and learn none
    official: bool | None = None                                     # does the video show the official game?  Only the person knows
    numbers: bool = False                                            # floating numbers: more pictures per second


# -- layouts ----------------------------------------------------------------------------------------------------------------

def find_layouts(info: video.VideoInfo, start: float = 0., end: float | None = None, every: float = 20., most: int = 240, say=print) -> list[lo.Layout]:
    """Calibrate on frames of the whole range.  Where the layout does not fit for some time, calibrate again there."""
    end = info.duration if end is None else min(end, info.duration)
    n = int(min(most, max(24, (end - start) / every)))
    S = video.sample(info, n, start, end)
    if not S:
        raise ValueError('no frame could be read in this time range')
    out: list[lo.Layout] = []

    def work(S: list, depth: int = 0) -> None:
        pick = S[::max(1, len(S) // 30)][:36]
        lay = lo.calibrate([q for _, q in pick])
        if not lay.anchors:
            say(f'  {S[0][0]:.0f}-{S[-1][0]:.0f} s: no game client was found here')
            return
        good = [lo.check(q, lay) >= .45 for _, q in S]
        if not any(good):
            return
        runs, i = [], 0                                              # [good?, first, last]
        for i, g in enumerate(good):
            if runs and runs[-1][0] == g:
                runs[-1][2] = i
            else:
                runs.append([g, i, i])
        long = [r for r in runs if r[0] or r[2] - r[1] >= 2]         # a short bad run is a menu or a loading screen
        bad = [r for r in long if not r[0]] if depth < 3 else []
        cut = lambda i: start if i <= 0 else end if i >= len(S) else (S[i - 1][0] + S[i][0]) / 2
        first, last = good.index(True), len(good) - 1 - good[::-1].index(True)
        edges = [first] + [v for r in bad if first < r[1] <= last for v in (r[1], r[2] + 1)] + [last + 1]
        for a, b in zip(edges[::2], edges[1::2]):
            k = lo.Layout.from_dict(lay.as_dict())
            k.start, k.end = round(cut(a) if a or S[0][0] > start else start, 2), round(cut(b), 2)
            out.append(k)
        for _, a, b in bad:
            work(S[a:b + 1], depth + 1)

    work(S)
    out.sort(key=lambda o: o.start)
    for a, b in zip(out, out[1:]):                                   # the borders come from sampled frames
        if a.end > b.start:
            a.end = b.start = (a.end + b.start) / 2
    if out:
        out[0].start = min(out[0].start, start) if out[0].start - start < 2 * every else out[0].start
        if end - out[-1].end < 2 * every:
            out[-1].end = end
    return out


def learn_names(path: str, lay: dict, o: dict, a: float, b: float, known: dict, n: int = 40) -> dict:
    """Names in one part of the video, and how the labels are drawn there.  With names from a file only the second is looked for.
    (Arguments and result are plain values, because this also runs in other processes.)"""
    lay_, opt = lo.Layout.from_dict(lay), Options(**o)
    S = [q for _, q in video.sample(video.probe(path), n, a, b)]
    S, k = [q for q in S if lo.check(q, lay_) >= .45] or S, Known(**known)
    return asdict(measured(lay_, S, k) if opt.vocabulary else learn(lay_, S, opt.client, k))


def all_names(info: video.VideoInfo, lay: lo.Layout, o: Options, a: float, b: float, before: Known, pool=None) -> list[tuple[float, Known]]:
    """-> [(end, names)] for the windows of ``names_every`` seconds.  The players of the first window are known in all others."""
    n = max(1, round((b - a) / o.names_every))
    ends = [a + (b - a) * (i + 1) / n for i in range(n)]
    ask = lambda k, x, y: (info.path, lay.as_dict(), asdict(o), x, y, asdict(Known(players=list(k.players), me=k.me)))
    out = [Known(**learn_names(*ask(before, a, ends[0])))]
    args = [ask(out[0], x, y) for x, y in zip(ends, ends[1:])]
    out += [Known(**k) for k in (pool.map(learn_names, *zip(*args)) if pool and args else (learn_names(*x) for x in args))]
    me = next((k.me for k in out if k.me), None)
    players = list(dict.fromkeys(p for k in out for p in k.players))
    for k in out:
        k.me, k.players = me, players
        k.creatures = [c for c in k.creatures if c not in players]
    return list(zip(ends, out))


def names_file(path: str) -> dict:
    """Names from a JSON file with ``me``, ``players`` and ``monsters``, or from the ``layout`` records of another reading (.jsonl)."""
    with open(path, encoding='utf-8-sig') as f:
        text = f.read()
    try:
        rows = [json.loads(text)]
    except ValueError:
        try:
            rows = [r for r in map(json.loads, filter(str.strip, text.splitlines())) if r.get('type') == 'layout']
        except (ValueError, AttributeError):
            rows = []
    if not rows or not all(isinstance(r, dict) and ('players' in r or 'monsters' in r) for r in rows):
        raise ValueError(f'{path}: no lists "players" and "monsters" were found')
    names = lambda k: list(dict.fromkeys(str(n) for r in rows for n in r.get(k) or []))
    me = next((r['me'] for r in rows if r.get('me')), None)
    return {'me': me, 'players': names('players') + ([me] if me and me not in names('players') else []), 'monsters': names('monsters')}


def vocabulary(o: Options, known: list[Known]) -> dict:
    """Where each list of names comes from, and its hash: two readings with the same hashes can be put together.  ``video``: learned from
    pictures of the whole part, so also from later ones than the record that uses the name."""
    def entry(names, *where: str) -> dict:
        names = sorted(set(names))
        return {'from': list(where), 'names': len(names), 'sha256': hashlib.sha256('\n'.join(names).encode()).hexdigest()[:16]}
    fixed = ['file'] if o.vocabulary else []
    client = creature_names(client_dir(o.client))
    return {'spells': entry(spell_book(), 'package'), 'creatures': entry(client, *(['client'] if client else [])),
            'players': entry((n for k in known for n in k.players), *(['person'] if o.names or o.me else []), *(fixed or ['video'])),
            'monsters': entry((n for k in known for n in k.creatures), *(fixed or ['video']))}


# -- reading ----------------------------------------------------------------------------------------------------------------

def _work(path: str, lay: dict, known: dict, o: dict, a: float, b: float) -> dict:
    import cv2
    cv2.setNumThreads(1)
    opt = Options(**o)
    R = FrameReader(lo.Layout.from_dict(lay), Known(**known), opt.client, opt.lists_every, opt.tables_every, opt.members_every, opt.numbers)
    k = max(1, math.ceil(numbers.RATE / opt.fps - .01)) if R.numbers else 1
    out: list[dict] = []
    for i, (t, q) in enumerate(video.frames(video.probe(path), opt.fps * k, a, b)):
        if i % k == 0:
            out.append(R.read(t, q))
        elif 'numbers' in out[-1]:
            out[-1]['numbers'].append(R.between(t, q))
    return {'frames': out, 'worn': {k: v.seen for k, v in R.equipment.looks.items()}, 'icons': R.cooldowns.looks.seen,
            'worn_now': R.equipment.now, 'first': R.first, 'last': R.last, 'cover': R.cover}


def read_segment(info: video.VideoInfo, lay: lo.Layout, known: list[tuple[float, Known]], o: Options, pool=None, say=print) -> tuple[list[dict], dict]:
    a, b = max(o.start, lay.start), min(o.end or info.duration, lay.end or info.duration)
    step = max(o.chunk, 20.)
    n = max(1, round((b - a) / step))
    cuts = [a + round((b - a) * i / n * o.fps) / o.fps for i in range(n)] + [b]
    names = lambda t: asdict(next((k for end, k in known if t < end), known[-1][1]))
    args = [(info.path, lay.as_dict(), names((x + y) / 2), asdict(o), x, y) for x, y in zip(cuts, cuts[1:]) if y > x]
    frames: list[dict] = []
    looks = {k: slots.Looks() for k in slots.WORN}
    icons = slots.Looks(16., .80, 120)
    worn: dict[str, int | None] = dict.fromkeys(slots.WORN)
    inner = view.window(lay.width, lay.height, lay.rect('game_window'), lay.rect('minimap'))
    cover, last = view.Cover(), []                                   # last: the small pictures at the end of the chunk before
    t0 = time.time()
    for i, r in enumerate(pool.map(_work, *zip(*args)) if pool else (_work(*x) for x in args)):
        m = {k: looks[k].merge(_as_looks(v)) for k, v in r['worn'].items()}
        mi = icons.merge(_as_looks(r['icons']))
        for f in r['frames']:
            for e in f.get('equipment') or []:
                e['from'], e['to'] = m[e['slot']].get(e['from'], 0), m[e['slot']].get(e['to'], 0)
            for e in f.get('icons') or []:
                e['icon'] = mi.get(e['icon'], 0)
        first = _first_worn(r, m)                                    # a change exactly between two chunks
        for k, v in first.items():
            if worn[k] is not None and v is not None and v != worn[k] and r['frames']:
                r['frames'][0].setdefault('equipment', []).append({'t': round(r['frames'][0]['t'], 2), 'slot': k, 'from': worn[k], 'to': v})
        for k, v in r['worn_now'].items():
            worn[k] = m[k].get(v, 0) if v else worn[k]
        for j, (f, k) in enumerate(zip(r['frames'], r['first'])):    # the first two pictures of a chunk did not know the ones before
            f.update(view.follows((last + r['first'][:j])[-2:], k, inner))
        cover.merge(r['cover'])
        last = (last + r['last'])[-2:]
        frames += r['frames']
        say(f'  {min(b, args[i][5]):.0f} / {b:.0f} s   ({(args[i][5] - a) / max(.1, time.time() - t0):.2f} x real time)')
    empty = {k: [i + 1 for i, s in enumerate(v.seen) if slots.is_empty(s)] for k, v in looks.items()}
    own = {'bars': lay.has('hp'), 'table': lay.has('skills'), 'numbers': bool(lay.parts['hp'].get('numbers')) if lay.has('hp') else lay.has('skills')}
    return frames, {'empty': empty, 'looks': {k: v.seen for k, v in looks.items()}, 'own': own, 'covered': cover.mask(),
                    'tile': (lay.tile[0] / lay.scale.x, lay.tile[1] / lay.scale.y) if lay.has('game_window') else None}


def _as_looks(seen: list[np.ndarray]) -> slots.Looks:
    k = slots.Looks()
    k.seen = seen
    return k


def _first_worn(r: dict, m: dict) -> dict:
    out = {}
    for k, v in r['worn_now'].items():
        e = next((e for f in r['frames'] for e in f.get('equipment') or [] if e['slot'] == k), None)
        out[k] = e['from'] if e else m[k].get(v, 0) if v else None
    return out


# -- events and records -----------------------------------------------------------------------------------------------------

FAMILIAR = re.compile(r'(knight|paladin|druid|sorcerer|monk) familiar', re.I)                       # the only summons that have their own name


def _creature(q: dict, kind: dict[str, str], clear: dict) -> dict:
    """One row of ``creatures``.  A player whose name is not known has no ``cast_visible``: his words would be those of somebody else."""
    r = tracks.row(q, kind)
    if r['kind'] == 'player' and q['name']:
        r['cast_visible'] = q['seen'] and clear.get(q['name'], False)
    return r


def missing(v: dict | None, own: dict) -> str | None:
    """Why health or mana is null.  ``own``: what this layout has: ``bars`` with or without ``numbers``, or the ``table`` of the Skills panel."""
    if v and None not in (v['hp'], v['mana']):
        return None
    if not own.get('bars') and not own.get('table') or not own.get('numbers') and v and None not in (v['hp_pct'], v['mana_pct']):
        return 'not in this layout'                                  # no bar at all, or a bar without a number
    empty = lambda k: v[k] is None and not v[k + '_pct']
    return 'covered' if not v or empty('hp') and empty('mana') else 'unreadable'


def confidences(r: dict) -> Iterator[tuple[str, float]]:
    """(kind, conf) of every value in a record that has a confidence.  Rows that were filled in have none of their own."""
    if r.get('conf') is not None and r['type'] != 'summary':
        yield r['type'], r['conf']
    for k in ('self', 'position', 'step'):
        if (r.get(k) or {}).get('conf') is not None:
            yield k, r[k]['conf']
    for k in ('creatures', 'party_list', 'battle_list', 'values'):
        for q in r.get(k) or []:
            if q.get('conf') is not None and q.get('seen', True):
                yield 'panel' if k == 'values' else k, q['conf']


def spread(c: Counter) -> dict:
    """{value: times} -> number of values, the value that 10 % are not above, and the median."""
    V, n = sorted(c.items()), sum(c.values())
    at = lambda q: next(v for i, (v, _) in enumerate(V) if sum(k for _, k in V[:i + 1]) >= q * n)
    return {'n': n, 'p10': at(.1), 'median': at(.5)}


def records(frames: list[dict], known: Known, extra: dict, o: Options) -> list[dict]:
    """Raw frames of one segment -> output records, sorted by time."""
    spells = spell_book()
    frames = [f if v is None else {**f, 'vitals': v} for f, v in zip(frames, check([f.get('vitals') for f in frames]))]
    good = [f for f in frames if 'labels' in f]
    sight = lambda f: view.clear(f['players'], f['talk'], known.me, extra.get('covered'), extra['tile']) if extra.get('tile') else {}
    clear = [f['clear'] if 'clear' in f else sight(f) for f in good]
    E, cam = events.casts([{**f, 'clear': k} for f, k in zip(good, clear)], known.me)
    casts = events.possible(E, spells)
    pair = lambda f: f.get('pair') if f.get('pair') and f['pair'].dx is not None else None
    followed, way, _ = tracks.follow([{'t': f['t'], 'labels': f['labels'], 'pos': (*f['pos'][:3], max(1, round(1 / f['pos'][4]))) if f.get('pos') else None,
                                       'step': (pair(f).dx, pair(f).dy, pair(f).conf) if pair(f) else None} for f in good], cam, known.me, set(known.players))
    floors = signs.floors(frames)
    last = frames[-1]['t'] if frames else 0.
    icon_names = slots.name_icons([e for f in frames for e in f.get('icons') or []], [(e['t'], e['spell'].split(' "')[0]) for e in casts if e['who'] == known.me])
    T = {id(f): (L, p, k) for f, L, p, k in zip(good, followed, way, clear)}
    kind = {**{n: 'summon' if FAMILIAR.fullmatch(n) else 'monster' for n in known.creatures}, **dict.fromkeys(known.players, 'player')}
    names = [*known.players, *known.creatures]
    out: list[dict] = []
    gap = None
    used: dict[str, int] = {}
    lines: dict[int, list] = {}                                      # what each chat window showed before
    heard: list[tuple[float, float, str]] = []                       # new chat lines, for the clock
    status: tuple[str, float] = '', -1e9                             # sentence of the status line and when it was seen
    party: list[tuple[float, list[dict]]] = []
    before = None
    for f in frames:
        t = round(f['t'], 2)
        if 'vitals' not in f:
            gap = gap or {'type': 'gap', 't': t, 'end': t, 'reason': 'the client is covered or another scene is shown'}
            gap['end'] = t
            continue
        if gap:
            out.append({**gap, 'known': t})
            gap = None
        r: dict = {'type': 'frame', 't': t}
        p = f.get('pair')
        if p and p.same:
            r['repeated'] = True
        v = f['vitals']
        why = missing(v, extra.get('own', {}))
        r['self'] = {k: v[k] for k in SELF} if v and why != 'covered' and any(v[k] is not None for k in ('hp', 'hp_pct', 'mana', 'mana_pct')) else None
        if why:
            r['self_why'] = why
        if f.get('pos'):
            x, y, z, c, zoom = f['pos']
            r['position'] = {'x': x, 'y': y, 'z': z, 'conf': round(c, 2), 'error': 1 if zoom >= 1 else int(1 / zoom)}
        elif f.get('floor'):
            r['position'] = {'z': f['floor'][0], 'conf': round(f['floor'][1], 2)}
        if id(f) in floors:
            r['floor'] = True
        if id(f) in T:
            tracked, (x, y), seen = T[id(f)]
            r['track'] = {'x': x, 'y': y}
            r['step'] = {'dx': round(p.dx, 2), 'dy': round(p.dy, 2), 'conf': round(p.conf, 2)} if p and p.dx is not None else None
            r['cast_visible'] = seen.get(known.me or '', False)
            r['creatures'] = [_creature(q, kind, seen) for q in tracked]
        if f.get('groups') is not None:
            r['groups'] = [slots.GROUPS[i] for i in f['groups']]
        for k in ('party_list', 'battle_list'):
            if f.get(k) is not None:
                n = known.players if k == 'party_list' else [*known.creatures, *known.players]
                r[k] = [{a: known_name(b, n) if a == 'name' else b for a, b in m.items() if a != 'y'} for m in f[k]]
        out.append(r)
        if f.get('chat'):
            for w, L in enumerate(f['chat'], 1):
                for text, c in chat.new_lines(lines[w], L) if lines.get(w) and L else []:
                    k = chat.parse(text, c, spells)
                    out.append({'type': 'chat', 't': t, **k, **({'window': w} if len(f['chat']) > 1 else {})})
                    heard.append((t, t if before is None else before, k['time']))
                    m = serverlog.meaning(k['text'], names, known.me) if k['who'] is None else None
                    if m:
                        out.append({'type': 'log', 't': t, 'time': k['time'], **m, 'conf': c})
                lines[w] = L or lines.get(w)
        before = t
        if f.get('message'):
            text, c = f['message']
            if text != status[0] or t - status[1] > 1.:
                out.append({'type': 'message', 't': t, 'text': text, 'kind': SENTENCES[text], 'conf': c})
            status = text, t
        if f.get('members'):
            party.append((t, f['members']))
        if f.get('used'):
            n, item, c = f['used']
            was = used.get(item)
            if was is not None and 0 < was - n <= 12:
                out.append({'type': 'use', 't': t, 'item': item, 'left': n, 'count': was - n, 'conf': c})
            if was is None or n < was or n > was + 3:
                used[item] = n
        out += [{'type': 'amount', **e} for e in f.get('amounts') or [] if e['from'] is not None]
        for e in f.get('icons') or []:
            w = icon_names.get(e['icon'])
            out.append({'type': 'cooldown', **e, 'spell': w[0] if w else None, 'known': round(last + events.AFTER, 2)})      # the name comes from the whole part
        for k, L in (f.get('tables') or {}).items():
            if L:
                own = {n.lower(): n for n in known.creatures} if k == 'Input Analyser' else {}                          # lines "name  27.5%"
                out.append({'type': 'panel', 't': t, 'panel': k, 'values': [{'label': _source(a, own), 'value': b, 'conf': c} for a, b, c in L]})
    if gap:
        out.append({**gap, 'known': round(last + events.AFTER, 2)})
    out += [{**r, 'known': round(last + events.AFTER, 2)} for r in member_records(party, known.players)]                 # all readings decide which ones are right
    out += [{'type': 'cast', **e} for e in casts]
    clocks, jumps = signs.clocks(heard)
    out += [{'type': 'clock', **e} for e in clocks] + [{'type': 'cut', **e} for e in signs.cuts(good, followed, jumps)]
    out += numbers.records([p for f in frames for p in f.get('numbers') or []])
    for e in slots.moving_pictures([e for f in frames for e in f.get('equipment') or []], extra['looks']):
        em = extra['empty'].get(e['slot'], [])
        out.append({'type': 'equip', **e, 'empty_before': e['from'] in em, 'empty_after': e['to'] in em})
    out.sort(key=lambda r: r['t'])
    return sorted(out + results(out, known.me), key=lambda r: r['t'])


def _source(text: str, creatures: dict[str, str]) -> str:
    """Creature of a line in "Damage Sources".  The client cuts long names ("stone gol...")."""
    if not creatures or text in lists.LABELS or text in TYPES or len(text) < 4:
        return text
    n = list(creatures)
    k = known_name(text.lower(), n)
    k = k if k in creatures else known_name(text.lower() + '...', n)
    return creatures.get(k, text)


def run(path: str, out: str, o: Options, layouts: list[lo.Layout] | None = None, source: dict | None = None, say=print) -> dict:
    """Read the video and write ``out`` (JSON lines).  -> the summary, which is also the last line of the file."""
    t0 = time.time()
    info = video.probe(path)
    o.end = info.duration if o.end is None else min(o.end, info.duration)
    say(f'video: {info.width}x{info.height}, {info.fps:.0f} fps, {info.duration:.0f} s')
    if layouts is None:
        say('looking for the parts of the screen ...')
        layouts = find_layouts(info, o.start, o.end, say=say)
    layouts = [k for k in layouts if (k.end or info.duration) > o.start and k.start < o.end]
    if not layouts:
        raise ValueError('no Tibia client was found in this video')
    try:
        ver = version('tibia-vod-reader')
    except PackageNotFoundError:
        ver = 'dev'
    count: Counter = Counter()
    sure: dict[str, Counter] = defaultdict(Counter)
    pool = ProcessPoolExecutor(o.jobs) if o.jobs > 1 else None
    try:
        with open(out, 'w', encoding='utf-8') as f:
            def put(r: dict) -> None:
                count[r['type']] += 1
                for k, v in confidences(r):
                    sure[k][v] += 1
                f.write(json.dumps(r, ensure_ascii=False, separators=(',', ':')) + '\n')
            fixed = o.vocabulary or {'me': None, 'players': [], 'monsters': []}
            me = o.me or fixed['me']
            before = Known(players=list(dict.fromkeys(o.names + ([me] if me else []) + fixed['players'])), me=me, creatures=list(fixed['monsters']))
            parts = []
            for i, lay in enumerate(layouts):                        # all names first: the first record says where they come from
                a, b = max(o.start, lay.start), min(o.end, lay.end or o.end)
                say(f'part {i + 1} of {len(layouts)}: {a:.0f}-{b:.0f} s, {"names from the file" if o.vocabulary else "learning names ..."}')
                if o.vocabulary:
                    known = [(b, Known(**learn_names(info.path, lay.as_dict(), asdict(o), a, b, asdict(before))))]
                else:
                    known = all_names(info, lay, o, a, b, before, pool)
                k = Known(**asdict(known[0][1]))
                k.creatures = list(dict.fromkeys(c for _, w in known for c in w.creatures))
                before = before if o.vocabulary else Known(players=k.players, me=k.me)
                say(f'  own character: {k.me or "not found"}; players: {", ".join(k.players) or "-"}; monsters: {", ".join(k.creatures) or "-"}')
                parts.append((a, b, lay, known, k))
            put({'type': 'meta', 't': o.start, 'format': FORMAT, 'version': ver, 'video': {**info.as_dict(), 'source': source}, 'fps': o.fps,
                 'start': o.start, 'end': o.end, 'source': origin(source and source['address'], path), 'official': o.official,
                 'vocabulary': vocabulary(o, [k for *_, k in parts])})
            for i, (a, b, lay, known, k) in enumerate(parts):
                if len(parts) > 1:
                    say(f'reading part {i + 1} of {len(parts)} ...')
                put({'type': 'layout', 't': a, 'end': b, 'me': k.me, 'players': k.players, 'monsters': k.creatures, 'scale': [lay.scale.x, lay.scale.y],
                     'blur': lay.scale.blur, 'labels': k.labels(), 'available': {p: lay.has(p) or bool(lay.parts.get(p, {}).get('found')) for p in lo.PARTS}})
                frames, extra = read_segment(info, lay, known, Options(**{**asdict(o), 'start': a, 'end': b}), pool, say)
                for r in records(frames, k, extra, o):
                    put(r)
            s = {'type': 'summary', 't': o.end, 'records': dict(count), 'conf': {k: spread(c) for k, c in sorted(sure.items())},
                 'seconds': round(time.time() - t0, 1), 'speed': round((o.end - o.start) / (time.time() - t0), 2)}
            put(s)
    finally:
        if pool:
            pool.shutdown()
    return s
