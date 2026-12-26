"""The report as one HTML file: tiles, a timeline, and tables with bars and shades in them, so that every number is also there as text.

The file needs nothing from the net and no script runs in it.  Names of players are text of a stranger: ``tag`` escapes everything that is
not already ``Markup``."""
from __future__ import annotations

import re
from html import escape
from importlib import metadata
from statistics import mean, median

from . import report
from .data import Frame, Reading
from .fight import group
from .report import Words, get as _get
from .stats import clock
from .style import CSS

ORDER = ('casts', 'choice', 'heals', 'members', 'life', 'party_health', 'party', 'places', 'beside', 'boxes', 'xp', 'movement', 'supplies', 'kills', 'coverage')
NARROW = 'xp', 'movement', 'supplies', 'kills'                       # two of them side by side on a wide screen
WARN = 'small_video', 'leader_guessed', 'leader_hidden', 'incomplete', 'no_me', 'format_1', 'short', 'no_frames', 'no_place'  # for the top of the page
ROWS = 12                                                            # of the timeline, at most
SPANS = (300, 60), (600, 120), (900, 180), (1800, 300), (3600, 600), (7200, 1200), (14400, 3600)     # seconds of a row, seconds between two marks
HEALTH, MONSTERS, STOPS, ATTACKS, HIGH = (4, 64), (74, 104), (112, 120), (127, 138), 140              # first and last pixel of the parts of a row


class Markup(str):
    """Text that is already HTML."""


def tag(name: str, *inner, **k) -> Markup:
    """``cls`` stands for ``class``, ``_`` for ``-``, and ``None`` leaves an attribute out."""
    a = ''.join(f' {n.replace("cls", "class").replace("_", "-")}="{escape(str(v))}"' for n, v in k.items() if v is not None)
    return Markup(f'<{name}{a}>{_all(inner)}</{name}>')


def _all(parts) -> Markup:
    return Markup(''.join(p if isinstance(p, Markup) else escape(str(p)) for p in parts))


def _split(s: str) -> Markup:
    """``2.5 (8 of 10 from 2.3 to 2.7; n = 719)``: what stands in brackets is small, so the number is seen first."""
    return _all(tag('small', k, cls=_short(k)) if i % 2 else k for i, k in enumerate(re.split(r'(\([^()]*\))', s)))


def _short(s: str) -> str | None:
    """Class for text that stays on one line."""
    return 'n' if len(s) <= 18 else None


# -- tables -----------------------------------------------------------------------------------------------------------------

def _table(w: Words, t: dict, most: float | None = None) -> Markup:
    """``most``: the value of a full bar, the same for all tables that stand together."""
    heat, bars, rows, head = t.get('heat'), t.get('bars'), t['rows'], t['head']
    top = most or max((v for b in bars or () for v in b[:2] if v), default=0) or 1
    digits = r'-?[\d.,]+( %)?'
    digits = f'{digits}|' + w('low_high', low=digits, high=digits)
    number = lambda j: j > 0 and all(re.fullmatch(digits, r[j]) or r[j] == w('none') for r in rows)
    kind = ['h' if heat and any(h[j] is not None for h in heat) else 'r' if number(j) else 'opt' if bars and c == w('group') else None
            for j, c in enumerate(head)]                             # shade, number, column that a phone leaves out
    H = [tag('th', _split(c), scope='col', cls=kind[j]) for j, c in enumerate(head)]
    R = []
    for i, r in enumerate(rows):
        shade = lambda j: f'--v:{heat[i][j]}' if kind[j] == 'h' and heat[i][j] is not None else None
        C = [tag('th', r[0], scope='row', cls=_short(r[0])), *(tag('td', _split(v), cls=kind[j] or _short(v), style=shade(j)) for j, v in enumerate(r[1:], 1))]
        if bars:
            C.insert(1, tag('td', _bar(*bars[i], top), cls='bar'))
        R.append(tag('tr', *C))
    if bars:
        H.insert(1, tag('td', cls='bar'))
    table = tag('table', tag('thead', tag('tr', *H)) if any(head) else '', tag('tbody', *R), cls=None if bars or heat or len(head) > 5 else 'fit')
    return tag('div', tag('h4', t['title']) if t['title'] else '', tag('div', table, cls='scroll', tabindex=0))


def _bar(low: float | None, high: float | None, kind: str, top: float) -> Markup:
    """From 0 to the smaller of two estimates in full colour, then pale to the larger one."""
    v = sorted(k for k in (low, high) if k)
    if not v:
        return Markup()
    return tag('span', tag('i', style=f'right:{100 - 100 * v[0] / v[-1]:.1f}%'), cls='b', style=f'--k:var(--{kind});width:{100 * v[-1] / top:.1f}%')


def _keys(items) -> Markup:
    """``items``: (colour, shape, text)."""
    return tag('p', *(tag('span', tag('i', cls=c or None, style=f'--k:var(--{k})'), s) for k, c, s in items), cls='keys')


def _tables(w: Words, T: list[dict]) -> Markup:
    """Tables with bars stand together under one legend and have one scale."""
    bars = [t for t in T if t.get('bars')]
    B = [b for t in bars for b in t['bars']]
    most = max((v for b in B for v in b[:2] if v), default=0)
    keys = [(k, '', w(k)) for k in ('attack', 'healing', 'support', 'other') if any(b[2] == k for b in B)]
    if any(None not in b and b[0] != b[1] for b in B):
        keys.append(('other', 'pale', w('h_estimates')))
    out = []
    for t in T:
        if t not in bars:
            out.append(_table(w, t))
        elif t is bars[0]:
            out.append(tag('div', _keys(keys) if keys else '', tag('div', *(_table(w, k, most) for k in bars), cls='pair'), cls='bars' if keys else None))
    return _all(out)


# -- timeline ---------------------------------------------------------------------------------------------------------------

def _pieces(F: list[Frame], get) -> list[list[tuple[float, float]]]:
    """Points of a line.  It breaks at a hole in the video and where the value was not read."""
    out, before = [], None
    for f in F:
        v = get(f)
        if v is None:
            before = None
            continue
        if before != f.run:
            out.append([])
        out[-1].append((f.t, v))
        before = f.run
    return out


def _line(F: list[Frame], get, t0: float, kind: str) -> Markup:
    a, b = HEALTH
    d = ''
    for p in _pieces(F, get):
        p = [q for i, q in enumerate(p) if not (0 < i < len(p) - 1 and p[i - 1][1] == q[1] == p[i + 1][1])]          # without the middle of flat parts
        d += 'M' + ' '.join(f'{t - t0:.6g},{b - (b - a) * min(v, 100.) / 100:.1f}' for t, v in p * (2 if len(p) == 1 else 1))
    return tag('path', cls=f'l {kind}', d=d) if d else Markup()


def _monsters(F: list[Frame], t0: float, step: float, most: int) -> Markup:
    a, b = MONSTERS
    d = ''
    for p in _pieces(F, lambda f: len(f.monsters) if f.view else None):
        d += f'M{p[0][0] - t0:.6g},{b}'
        for i, (t, v) in enumerate(p):
            if not i or v != p[i - 1][1]:
                d += f'H{t - t0:.6g}V{b - (b - a) * v / most:.1f}'
        d += f'H{p[-1][0] - t0 + step:.6g}V{b}Z'
    return tag('path', cls='m', d=d) if d else Markup()


def _timeline(w: Words, r: Reading, m: dict) -> Markup:
    F = r.frames
    if not F:
        return Markup()
    rows = lambda long: range(int(r.start // long), max(int(r.start // long) + 1, -int(-r.end // long)))
    long, tick = next((k for k in SPANS if len(rows(k[0])) <= ROWS), SPANS[-1])
    most = max(5, *(len(f.monsters) for f in F))
    attack = [c for c in r.of(r.me) if group(r, c) == 'attack']
    boxes = list(enumerate((m.get('boxes') or {}).get('list') or [], 1))
    holes = [(a.t + a.dt, b.t) for a, b in zip(F, F[1:]) if a.run != b.run]
    y = [(HEALTH[0] + 3, '100 %'), (sum(HEALTH) / 2, '50 %'), (HEALTH[1] - 3, '0 %'), (MONSTERS[0] + 3, w.num(most)), (MONSTERS[1] - 3, '0'),
         (sum(STOPS) / 2, w('h_stops')), (sum(ATTACKS) / 2, w('h_attacks'))]
    axis = tag('div', *(tag('span', s, style=f'top:{p:g}px') for p, s in y), cls='axis', aria_hidden='true')
    times = lambda t0: tag('div', *(tag('span', clock(t0 + x), style=f'left:{100 * x / long:.4g}%') for x in range(0, long, tick)), cls='times')
    out = []
    for n in rows(long):
        t0 = n * long
        G = F[r.at(t0 - 1e-3) + 1:r.at(t0 + long - 1e-3) + 1]

        def block(kind: str, a: float, b: float, y0: int, y1: int, *inner) -> Markup:
            """A box over a time, cut at the ends of the row."""
            a, b = max(a - t0, 0), min(b - t0, long)
            return tag('rect', *inner, cls=kind, x=f'{a:.6g}', y=y0, width=f'{b - a:.6g}', height=y1 - y0) if b > a else Markup()

        marks = ''.join(f'M{x},{HEALTH[0]}V{ATTACKS[1]}' for x in range(tick, long, tick)) + f'M0,{HEALTH[0]}H{long}M0,{sum(HEALTH) // 2}H{long}'
        casts = ''.join(f'M{c.t - t0:.6g},{ATTACKS[0]}V{ATTACKS[1]}' for c in attack if t0 <= c.t < t0 + long)
        svg = [tag('path', cls='g', d=marks), *(block('w', q['t'], q['end'], HEALTH[0], MONSTERS[1]) for _, q in boxes),
               *(block('o', a, b, HEALTH[0], ATTACKS[1]) for a, b in holes), _monsters(G, t0, r.step, most),
               tag('path', cls='a', d=f'M0,{HEALTH[1]}H{long}M0,{MONSTERS[1]}H{long}'),
               _line(G, lambda f: f.mana, t0, 'mana'), _line(G, lambda f: f.hp, t0, 'health'),
               tag('path', cls='t', d=casts) if casts else Markup(), *_columns(w, G, t0, long // 60, attack, boxes),
               *(block('s', q['t'], q['end'], *STOPS, tag('title', _stop(w, i, q))) for i, q in boxes)]
        out.append(tag('div', axis, tag('svg', *svg, viewBox=f'0 0 {long} {HIGH}', preserveAspectRatio='none', role='img',
                                        aria_label=w('low_high', low=clock(t0), high=clock(t0 + long))), times(t0), cls='row'))
    keys = [('health', 'line', w('health')), ('mana', 'line', w('mana')), ('other', 'pale', w('monsters_view')), *[('warn', 'pale', w('h_hole'))] * bool(holes)]
    broken = tag('p', w('h_break'), cls='notes') if any(f.hp is None for f in F) else ''
    table = tag('details', tag('summary', w('h_as_table')), _minutes(w, r, tick, attack))
    return tag('section', tag('h3', w('h_timeline')), _keys(keys), *out, broken, table, cls='card wide')


def _stop(w: Words, n: int, q: dict) -> str:
    return w('h_stop', n=n, a=clock(q['t']), b=clock(q['end']), s=w.num(q['seconds'], 1), most=q['monsters_most'],
             left=w('none') if q['health_left'] is None else w.num(q['health_left'], 0) + ' %')


def _columns(w: Words, G: list[Frame], t0: float, wide: int, attack: list, boxes: list) -> list[Markup]:
    """Columns over the plots that are not visible until the mouse is there, and that say all numbers of their moment."""
    def between(V: list, show=w.percent) -> str:
        V = sorted(v for v in V if v is not None)
        a = list(dict.fromkeys(show(v) for v in (V[0], V[-1]))) if V else [w('none')]
        return a[0] if len(a) == 1 else w('low_high', low=a[0], high=a[1])

    out = []
    for k, f in _by_time(G, wide, t0).items():
        a, b = t0 + k * wide, t0 + (k + 1) * wide
        cast = list(dict.fromkeys(c.words for c in attack if a <= c.t < b))
        text = [w('low_high', low=clock(a), high=clock(b)), f"{w('health')}: {between([q.hp for q in f])}", f"{w('mana')}: {between([q.mana for q in f])}",
                f"{w('monsters_view')}: {between([len(q.monsters) if q.view else None for q in f], w.num)}",
                *([f"{w('h_attack_spells')}: {', '.join(cast)}"] if cast else []), *(_stop(w, n, q) for n, q in boxes if q['t'] < b and q['end'] > a)]
        out.append(tag('rect', tag('title', '\n'.join(text)), cls='c', x=k * wide, y=0, width=wide, height=HIGH))
    return out


def _by_time(F: list[Frame], seconds: int, t0: float = 0.) -> dict[int, list[Frame]]:
    out: dict[int, list[Frame]] = {}
    for f in F:
        out.setdefault(int((f.t - t0) // seconds), []).append(f)
    return out


def _minutes(w: Words, r: Reading, tick: int, attack: list) -> Markup:
    def some(f, V: list, digits: int | None = None) -> str:
        V = [v for v in V if v is not None]
        return w('none') if not V else w.percent(f(V)).removesuffix(' %') if digits is None else w.num(f(V), digits)

    own = bool(r.of(r.me))                                           # when nothing of him was read, the number of his spells is not 0
    rows = [[clock(k * tick), some(min, [f.hp for f in G]), some(median, [f.hp for f in G]), some(median, [f.mana for f in G]),
             some(mean, [len(f.monsters) if f.view else None for f in G], 1), w.num(sum(c.t // tick == k for c in attack)) if own else w('none'), w.num(len(G))]
            for k, G in _by_time(r.frames, tick).items()]
    head = [w(k) for k in ('h_time', 'h_lowest', 'h_median', 'h_mana', 'h_mean', 'h_attack_spells', 'h_pictures')]
    return _table(w, {'title': '', 'head': head, 'rows': rows})


# -- one reading ------------------------------------------------------------------------------------------------------------

def _limits(w: Words, texts: list[str]) -> Markup:
    return tag('ul', *(tag('li', k) for k in texts), cls='card limits', aria_label=w('h_limits')) if texts else Markup()


def _numbers(w: Words, m: dict, laps: int = 1) -> list[tuple]:
    """The most important numbers: (section, text, value, how it is shown, size of the sample).  ``laps``: fewer are not shown."""
    xp, raw, turn = report.counted_xp(m), report.raw_xp(m), _get(m, 'casts', 'players', m['me'], 'attack_interval')
    n = lambda q, *path: '' if not (v := _get(q, *path)) else w.n(v)
    minutes = lambda *path: '' if not (v := _get(m, *path)) else w.num(v / 60, 1) + ' min'
    unit = lambda v, u, digits=None: w('none') if v is None else w.num(v, digits) + u
    lap = _get(m, 'movement', 'laps', 'median_s') if (_get(m, 'movement', 'laps', 'n') or 0) >= laps else None
    stop, loss = _get(m, 'boxes', 'seconds', 'median'), _get(m, 'life', 'loss', 'per_second')
    low = _get(m, 'life', 'health', 'below', '50')
    return [('xp', 'h_xp', v := _get(xp, 'per_hour'), w.big(v), n(xp, 'n')), ('xp', 'h_raw', v := _get(raw, 'median'), w.big(v), n(raw, 'n')),
            ('boxes', 'h_stops_hour', v := _get(m, 'boxes', 'per_hour'), w.num(v, 0), n(m, 'boxes', 'n')),
            ('boxes', 'c_seconds', stop, unit(stop, ' s', 1), n(m, 'boxes', 'seconds', 'n')),
            ('movement', 'c_lap', lap, unit(lap, ' s', 0), n(m, 'movement', 'laps', 'n')),
            ('movement', 'tiles_minute', v := _get(m, 'movement', 'tiles_per_minute'), w.num(v, 0), minutes('movement', 'seconds')),
            ('casts', 'h_own_interval', v := _get(turn, 'median'), w.num(v), n(turn, 'n')),
            ('life', 'loss', loss, unit(loss, ' %'), minutes('life', 'loss', 'seconds')),
            ('life', 'h_low_health', low, w.pct(low), n(m, 'life', 'health', 'n')),
            ('kills', 'h_kills', v := _get(m, 'kills', 'per_hour'), w.num(v, 0), n(m, 'kills', 'n'))]


def _tiles(w: Words, m: dict) -> Markup:
    return tag('dl', *(tag('div', tag('dt', w(k)), tag('dd', s, cls='none') if v is None else tag('dd', s, tag('small', size)), cls='card')
                       for part, k, v, s, size in _numbers(w, m) if part in m and k not in ('c_seconds', 'loss')), cls='tiles')


def _reading(w: Words, r: Reading, m: dict, lang: str) -> Markup:
    top = [w.note(k) for k in _get(m, 'coverage', 'notes') or () if k['code'] in WARN]
    S = {s['key']: s for s in report.sections(m, lang)}
    out = [_timeline(w, r, m)] if 'life' in m or 'boxes' in m else []
    for key in ORDER:
        if s := S.get(key):
            body = [tag('h3', s['title'])]
            if s['rows']:
                body.append(tag('dl', *(k for a, b in s['rows'] for k in (tag('dt', a), tag('dd', _split(b)))), cls='facts'))
            body.append(_tables(w, s['tables']) if s['measured'] else tag('p', w('none')))
            if L := s['measured'] and _get(m, key, 'list') if key == 'boxes' else None:
                body.append(_every_stop(w, L))
            if notes := [k for k in s['notes'] if key != 'coverage' or k not in top]:
                body.append(tag('ul', *(tag('li', k) for k in notes), cls='notes'))
            out.append(tag('section', *body, cls='card' if key in NARROW else 'card wide'))
    return _all([_limits(w, top), _tiles(w, m), tag('div', *out, cls='grid')])


def _every_stop(w: Words, L: list[dict]) -> Markup:
    rows = [[str(i), clock(q['t']), w.num(q['seconds'], 1), *(w.num(q[k]) for k in ('monsters_start', 'monsters_most', 'monsters_end', 'health_left'))]
            for i, q in enumerate(L, 1)]
    head = [w(k) for k in ('h_number', 'h_start', 'h_length', 'h_m_start', 'h_m_most', 'h_m_end', 'h_left')]
    return tag('details', tag('summary', w('h_every_stop')), _table(w, {'title': '', 'head': head, 'rows': rows}))


# -- several readings -------------------------------------------------------------------------------------------------------

def _compare(w: Words, M: list[dict], lang: str) -> Markup:
    names, rows = report.compare(M, lang)
    T = []
    star = report.camera(M)
    for same in zip(*(_numbers(w, m, report.LAPS) for m in M)):
        if any(v is not None for _, _, v, *_ in same) and same[0][1] != 'h_low_health':
            T.append({'title': w(same[0][1]) + ' *' * (star and same[0][1] in report.BY_CAMERA), 'head': ['', ''],
                      'bars': [(v, v, 'one') for _, _, v, *_ in same],
                      'rows': [[name, shown if v is None or not size else f'{shown} ({size})'] for name, (_, _, v, shown, size) in zip(names, same)]})
    notes = dict.fromkeys(f'{name}: {w.note(k)}' for name, m in zip(names, M) for k in _get(m, 'coverage', 'notes') or () if k['code'] in WARN)
    every = _table(w, {'title': '', 'head': ['', *names], 'rows': [[k, *v] for k, v in rows]})
    return _all([_limits(w, [*report.compare_notes(M, lang), *notes]),
                 tag('section', tag('div', *(_table(w, t) for t in T), cls='three'), cls='card') if T else '',
                 tag('section', tag('h3', w('h_numbers')), every, cls='card')])


def page(R: list[Reading], M: list[dict], lang: str = 'en') -> str:
    """``R``: the readings, for the timeline.  ``M``: what ``measure`` gave for each of them."""
    w = Words(lang)
    try:
        version = metadata.version('tibia-vod-reader')
    except metadata.PackageNotFoundError:
        version = 'dev'
    if len(M) == 1:
        r, m = R[0], M[0]
        title = f"{w('report')}: {w.file(m['file'])}"
        read = w('time_v', minutes=w.num(m['seconds'] / 60, 1), start=clock(r.start), end=clock(r.end), fps=w.num(r.fps))
        head = [tag('h1', w('report')), tag('p', f"{w.file(m['file'])}: {read}", cls='sub'),
                tag('p', f"{w('me')}: {w.player(m['me'])}. {w('leader')}: {w.player(m['leader'])}. {w('n_means')}", cls='sub')]
        body = _reading(w, r, m, lang)
    else:
        title = w('comparison', n=len(M))
        head = [tag('h1', title), tag('p', w('n_means'), cls='sub')]
        body = _all([_compare(w, M, lang), tag('h2', w('h_each')),
                     *(tag('details', tag('summary', w.file(m['file'])), _reading(w, r, m, lang), cls='reading') for r, m in zip(R, M))])
    meta = ('<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">')          # nothing can be loaded or run
    return (f'<!doctype html>\n<html lang="{"pt-BR" if lang == "pt" else lang}"><head>{meta}{tag("title", title)}<style>{CSS}</style></head>\n'
            f'<body>{tag("main", tag("header", *head), body, tag("footer", w("h_made", version=version)))}</body></html>\n')
