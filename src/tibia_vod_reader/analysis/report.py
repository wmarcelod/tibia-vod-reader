"""The numbers of an analysis as a report for people: ``sections`` gives titles, rows, tables and notes that a text or a web page can
show, ``text`` prints them, ``compare`` puts several readings side by side."""
from __future__ import annotations

import re

from .stats import clock
from .texts import TEXT

VOCATIONS = ('knight', 'paladin', 'druid', 'sorcerer', 'monk')
BY_CAMERA = ('c_stops', 'h_stops_hour', 'c_seconds', 'c_cycle', 'c_most', 'c_left', 'c_kills', 'h_kills', 'c_distance')  # how often the leader is seen
HIDDEN = .15                                                         # a difference of the time in which the leader is seen that matters
LAPS = 3                                                             # fewer laps are not compared
LIMITS = '95', '80', '60'                                            # percent of the health before a heal


class Words:
    """Texts and numbers in one language."""

    def __init__(self, lang: str):
        self.t = TEXT[lang]

    def __call__(self, key: str, **k) -> str:
        return self.t[key].format(**k) if k else self.t[key]

    def num(self, v, digits: int | None = None) -> str:
        """``None`` is "not measured", never 0."""
        if v is None:
            return self.t['none']
        s = f'{v:,.{digits}f}' if digits is not None else f'{v:,}' if isinstance(v, int) else f'{v:,.2f}'.rstrip('0').rstrip('.')
        return s.translate(str.maketrans({',': self.t['thousands'], '.': self.t['point']}))

    def big(self, v) -> str:
        """Short, for a number that stands alone."""
        return self.num(v / 1e6, 1) + ' M' if v is not None and abs(v) >= 1e6 else self.num(v, 0)

    def percent(self, v, digits: int = 0) -> str:
        """``v`` from 0 to 100.  0 and 100 stand only for exactly none and all."""
        if v is None:
            return self.t['none']
        while digits < 3 and round(v, digits) in (0, 100) and v not in (0, 100):
            digits += 1
        return self.num(v, digits) + ' %'

    def pct(self, v) -> str:
        """``v`` from 0 to 1."""
        return self.percent(None if v is None else round(100 * v, 6), 0 if v is None or v >= .0995 or not v else 1)

    def n(self, v) -> str:
        return self('n', n=self.num(v))

    def spread(self, q: dict | None, unit: str = '', digits: int | None = None) -> str:
        if not q or q['median'] is None:
            return self.t['none'] + (f" ({self('n_of', n=self.num(q['n']), of=self.num(q['of']))})" if q and q.get('of') else '')
        k = [k for k in q if k in ('median', 'q1', 'q3', 'p10', 'p90')]
        n = self.n(q['n']) if q.get('of', q['n']) == q['n'] else self('n_of', n=self.num(q['n']), of=self.num(q['of']))
        return self('wide' if 'p10' in q else 'middle', unit=unit, n=n, **{a: self.num(q[a], digits) for a in k})

    def short(self, q: dict | None, unit: str = '', digits: int | None = None) -> str:
        """Median and n only, for tables."""
        return f"{self.num(q['median'], digits)}{unit} ({self.n(q['n'])})" if q and q['median'] is not None else self.t['none']

    def player(self, name: str | None) -> str:
        """A name as it is, and a role of a report without names ("druid 2", "player 1") in the language of the report."""
        k = re.fullmatch(r'([a-z]+)( \d+)?', name or '')
        if k and k[1] in VOCATIONS:
            return self.t[k[1]] + (k[2] or '')
        if k and k[1] in ('leader', 'player'):
            return self('role_unread', role=self.t['role_' + k[1]] + (k[2] or ''))
        return name or self.t['unknown']

    def monster(self, name: str) -> str:
        return self.t['other'] if name == 'other' else name

    def file(self, name: str) -> str:
        k = re.fullmatch(r'reading (\d+)', name)
        return f"{self.t['reading'].lower()} {k[1]}" if k else name

    def note(self, q: dict) -> str:
        v = q.get('value')
        return self('note_' + q['code'], value=self.pct(v) if q['code'] in ('leader_hidden', 'steps_unknown') else self.num(v) if isinstance(v, (int, float))
                    else v) if v is not None else self('note_' + q['code'])


def sections(m: dict, lang: str = 'en', most: int = 12) -> list[dict]:
    """-> [{'key', 'title', 'measured', 'rows': [(label, value)], 'tables': [{'title', 'head', 'rows'}], 'notes': [str]}].  ``most``: spells per table.
    For drawing, a table can also have ``heat`` (for each row the shares 0 to 1 of its cells, or None) or ``bars`` (for each row: first and second
    estimate, kind)."""
    w = Words(lang)
    out = []
    for key, f in PARTS.items():
        q = m.get(key)
        if q is not None:
            rows, tables = f(w, q, m, most) if q['measured'] else ([], [])
            out.append({'key': key, 'title': w(key), 'measured': q['measured'], 'rows': rows, 'tables': [t for t in tables if t['rows']],
                        'notes': [w.note(k) for k in q['notes']]})
    return out


def _table(title: str, head: list[str], rows, **draw) -> dict:
    return {'title': title, 'head': head, 'rows': [[str(c) for c in r] for r in rows], **draw}


def _coverage(w: Words, q: dict, m: dict, most: int):
    rows = [(w('time'), w('time_v', minutes=w.num(q['minutes']), start=clock(q['start']), end=clock(q['end']), fps=w.num(q['fps']))),
            (w('holes'), w('holes_v', n=q['holes']['n'], minutes=w.num(q['holes']['minutes']))), (w('me'), w.player(m['me'])),
            (w('leader'), w('leader_v', name=w.player(q['leader']), how=w('how_' + q['leader_how']), seen=w.pct(q['leader_seen'])) if q['leader']
             else w('unknown')),
            (w('own_place'), w('place_map' if q['on_map'] else 'place_track', share=w.pct(q['own_place'])) if q['own_place'] else w('none')),
            (w('own_health'), w('of_pictures', share=w.pct(q['own_health'])) + (w('unsure', share=w.pct(q['health_unsure'])) if q['health_unsure'] else '')),
            (w('monsters_view'), w.spread(q['monsters_in_view']))]
    T = _table('', [w('player'), w('vocation'), w('on_screen'), w('heard'), w('casts_n')],
               [(w.player(k), w.player(p['vocation']), w.pct(p['on_screen']), '-' if p['own'] else w.pct(p['heard']) if p['casts'] else w('none'),
                 w.num(p['casts'])) for k, p in q['players'].items()])
    return rows, [T]


def _per_hour(w: Words, s: dict) -> str:
    k = list(dict.fromkeys(w.num(v, 0) for v in (s['low'], s['high']) if v is not None))
    return w('none') if not k else k[0] if len(k) == 1 else w('low_high', low=k[0], high=k[1])


def _order(b: dict) -> str:
    """``A > B = C``: B and C can stand in either order."""
    o = b['order']
    return o[0] + ''.join((' = ' if [a, c] in b['unclear'] else ' > ') + c for a, c in zip(o, o[1:]))


def _casts(w: Words, q: dict, m: dict, most: int):
    P = q['players']
    T = [_table('', [w('player'), w('vocation'), w('casts_n'), w('interval'), w('turns'), w('kinds')],
                [(w.player(k), w.player(p['vocation']), w.num(p['n']), w.spread(p['attack_interval']),
                  f"{w.pct(p['attack_turns_used']['share'])} ({w.n(p['attack_turns_used']['n'])})",
                  ' / '.join(w.num(p['groups'].get(g, 0)) for g in ('attack', 'healing', 'support'))) for k, p in P.items()])]
    for k, p in P.items():
        S = [(s, v) for s, v in list(p['spells'].items())[:most] if v['n'] >= 3]
        T.append(_table(w('spells_of', name=w.player(k)), [w('spell'), w('group'), w('count'), w('per_hour')],
                        [(s, w(v['group']), w.num(v['n']), _per_hour(w, v)) for s, v in S], bars=[(v['low'], v['high'], v['group']) for _, v in S]))
    return [], T


def _choice(w: Words, q: dict, m: dict, most: int):
    rows, T = [], []
    for k, p in q['players'].items():
        name = w.player(k)
        if b := p['priority']:
            rows += [(w('priority_of', name=name), _order(b)),
                     (w('priority_hit', name=name), w('priority_hit_v', hit=w.pct(b['hit_rate']), n=w.num(b['n']), common=w.pct(b['most_common'])))]
        for key, title in (('within_3', 'mix_of'), ('beside', 'mix_beside_of')):
            C = p[key]
            top = sorted({s for c in C.values() for s in c['spells']}, key=lambda s: -sum(c['spells'].get(s, 0) * c['n'] for c in C.values()))[:6]
            T.append(_table(w(title, name=name), [w('spell'), *(f"{b} ({w.n(c['n'])})" for b, c in C.items())],
                            [(s, *(w.pct(c['spells'].get(s, 0)) for c in C.values())) for s in top],
                            heat=[(None, *(c['spells'].get(s, 0) for c in C.values())) for s in top]))
        T.append(_table(w('slow_of', name=name), [w('spell'), w('count'), w('cooldown'), w('ready'), w('per_hour'), w('possible')],
                        [(s, w.num(v['n']), w('cooldown_v', used=w.num(v['cooldown']['seconds']), table=w.num(v['cooldown']['table'])),
                          w.short(v['ready_before_cast'], digits=1), _per_hour(w, v),
                          w('unknown') if v['possible_per_hour'] is None else w.num(v['possible_per_hour'], 0)) for s, v in list(p['slow_spells'].items())[:most]]))
    return rows, T


def _heals(w: Words, q: dict, m: dict, most: int):
    return [], [_table('', [w('healer'), w('spell'), w('target'), w('count'), w('per_hour'), w('every'), w('health_before'), w('under', limits=' / '.join(LIMITS))],
                       [(w.player(h['healer']), h['spell'], w.player(h['target']) if h['target'] else w('self'), w.num(h['n']), _per_hour(w, h), w.spread(h['interval']),
                         w.spread(h['hp'], digits=0), w('none') if not h['hp']['n'] else ' / '.join(w.pct(h['below'][k]) for k in LIMITS)) for h in q['list']])]


def _members(w: Words, q: dict, m: dict, most: int):
    rows, T = [], []
    for kind in ('healing', 'damage'):
        P = [(k, s) for k, v in q['players'].items() if (s := v[kind])]
        if not P:
            rows.append((w(kind + '_table'), w('none')))
            continue
        range_ = lambda q: w('low_high', low=w.num(q['p10']), high=w.num(q['p90'])) + f" ({w.n(q['n'])})" if q['n'] > 2 else w('none')
        T.append(_table(w(kind + '_table'), [w('player'), w('per_second'), w('per_hour'), w('party_share'), w('in_minutes'), w('points'), w('minutes'), w('count')],
                        [(w.player(k), w.num(s['per_second'], 0), w.num(s['per_hour']), w.pct(s['share']), range_(s['minutes']), w.num(s['grown']), w.num(s['seconds'] / 60, 1),
                          w.num(s['n'])) for k, s in P]))
    return rows, T


def _party_health(w: Words, q: dict, m: dict, most: int):
    P = q['players']
    count = lambda s: w('none') if not s['n'] else w.num(s['low']['n']) + (f" ({w('one_picture', n=w.num(s['low']['one_picture']))})" if s['low']['one_picture'] else '')
    rows = [(w('low_of', name=w.player(k)), ', '.join(w('low_v', t=clock(L['t']), v=w.percent(L['lowest']), s=w.num(L['seconds'], 1)) for L in s['low']['list'][:most])
             + (w('and_more', n=w.num(s['low']['n'] - most)) if s['low']['n'] > most else '')) for k, s in P.items() if s['low']['n']]
    return rows, [_table('', [w('player'), w('source'), w('median'), w('time_below', limits=' / '.join(next(iter(P.values()))['below'])), w('moments'), w('count')],
                         [(w.player(k), w('source_' + s['source']), w.percent(s['median']), ' / '.join(w.pct(v) for v in s['below'].values()), count(s), w.num(s['n']))
                          for k, s in P.items()])]


def _places(w: Words, q: dict, m: dict, most: int):
    far = lambda s: '-' if s is None else w.spread(s)
    return [], [_table('', [w('player'), w('on_screen'), w('minutes'), w('to_own'), w('to_leader')],
                       [(w.player(k), w.pct(s['seen']), w.num(s['seconds'] / 60, 1), far(s['to_own']), far(s['to_leader'])) for k, s in q['players'].items()])]


def _beside(w: Words, q: dict, m: dict, most: int):
    T = [_table(w('beside_players'), [w('player'), w('minutes_view'), w('beside_mean')],
                [(w.player(k), w.num(s['seconds'] / 60, 1), w.num(s['mean'], 1)) for k, s in q['players'].items()])]
    rows = [(k, n, v) for k, s in q['players'].items() for n, v in list(s['species'].items())[:most // 2]]
    stay = lambda v: '-' if v is None else w('at', v=w('least_s', s=w.num(v['seconds'], 0)), t=clock(v['t']))
    T.append(_table(w('beside_species'), [w('player'), w('monster'), w('time_beside'), w('of_time'), w('mean'), w('longest')],
                    [(w.player(k), w.monster(n), w('least_min', m=w.num(v['seconds'] / 60, 1)), w.pct(v['share']), w.num(v['mean'], 1), stay(v['longest']))
                     for k, n, v in rows]))
    return [], T


def _life(w: Words, q: dict, m: dict, most: int):
    h, mana, d = q['health'], q['mana'], q['damage']
    low = w.percent(h['min'], 1)
    if h['min_points'] is not None and h['full_points']:
        low = w('points_v', points=w.num(h['min_points']), full=w.num(h['full_points']), share=low)
    rows = [(w('health'), w('health_v', median=w.num(h['median']), p05=w.num(h['p05']), n=w.n(h['n']))), (w('lowest'), w('at', v=low, t=clock(h['min_t']))),
            (w('below', limits=' / '.join(h['below'])), ' / '.join(w.pct(v) for v in h['below'].values())),
            (w('loss'), w('none') if q['loss']['per_second'] is None else w('loss_v', v=w.num(q['loss']['per_second']), s=w.num(q['loss']['seconds'], 0)))]
    if d:
        rows.append((w('damage'), w('damage_v' if d['per_second'] is not None else 'damage_points', v=w.num(d['points_per_second'], 0),
                                    share=w.num(d['per_second']), n=w.n(d['n']))))
    rows += [(w('largest', s=k), w('none') if v is None else w.percent(v['loss']) if v['t'] is None else w('at', v=w.percent(v['loss']), t=clock(v['t'])))
             for k, v in q['largest_loss'].items()]
    if (k := q['reaction']) and k['after_loss']['n']:
        rows.append((w('reaction'), w('reaction_v', loss=w.num(k['after_loss']['median'], 1), n=w.n(k['after_loss']['n']),
                                      any=w.num(k['any_moment']['median'], 1))))
    if mana:
        rows += [(w('mana'), w('mana_v', median=w.num(mana['median']), n=w.n(mana['n']))),
                 (w('below_mana', limits=' / '.join(mana['below'])), ' / '.join(w.pct(v) for v in mana['below'].values()))]
    return rows, [_table(w('loss_beside'), [w('monsters'), w('loss')],
                         [(k, w('loss_s', v=w.num(v['per_second']), s=w.num(v['seconds'], 0))) for k, v in q['loss_by_monsters_beside'].items()],
                         bars=[(v['per_second'], v['per_second'], 'health') for v in q['loss_by_monsters_beside'].values()])]


def _growth(w: Words, s: dict) -> str:
    return w('growth_v', per_hour=w.num(s['per_hour']), grown=w.num(s['grown']), minutes=w.num(s['seconds'] / 60, 1), n=w.n(s['n']))


def _supplies(w: Words, q: dict, m: dict, most: int):
    v = lambda k: w('used_v', per_hour=w.num(k['per_hour'], 0), used=w.num(k['used']), n=w.num(k['n']))
    return [*((w('used_of', item=k), v(s)) for k, s in q['items'].items()), *((w('slot_of', slots=' = '.join(s['slots'])), v(s)) for s in q['slots'][:most]),
            *((f'{p}: {k}', _growth(w, s)) for p, L in q['panels'].items() for k, s in L.items())], []


def _xp(w: Words, q: dict, m: dict, most: int):
    return [*((w('gain_of', panel=p, label=k), _growth(w, s)) for p, L in q['gain'].items() for k, s in L.items()),
            *((w('shown_of', panel=p, label=k), w('shown_v', median=w.num(s['median']), first=w.num(s['first']), last=w.num(s['last']), n=w.n(s['n'])))
              for p, L in q['shown'].items() for k, s in L.items())], []


def _lap(w: Words, a: dict) -> str:
    return w('lap_v', median=w.num(a['median_s'], 0), q1=w.num(a['q1_s'], 0), q3=w.num(a['q3_s'], 0), n=w('one_lap') if a['n'] == 1 else w('laps', n=a['n']),
             per_hour=w.num(a['per_hour'])) if a['starts'] else w('none')


def _movement(w: Words, q: dict, m: dict, most: int):
    return [(w('tiles_minute'), w('tiles_minute_v', v=w.num(q['tiles_per_minute'], 0), minutes=w.num(q['seconds'] / 60, 1))),
            (w('standing'), w.pct(q['standing_share'])), (w('lap'), _lap(w, q['laps']))], []


def _party(w: Words, q: dict, m: dict, most: int):
    row = lambda k, d: (k, *(w.pct(v) for v in d['share'].values()),
                        f"{w.pct(d['straight_at_2']['share'])} ({w.n(d['straight_at_2']['n'])})" if d['straight_at_2']['n'] else w('none'), w.num(d['n']))
    P = [(w.player(k), d) for k, d in q['distance'].items()] + ([(w('walking', name=w.player(m['me'])), q['distance_while_walking'])]
                                                                if q['distance_while_walking'] else [])
    head = [w('player'), *(next(iter(q['distance'].values()), q['distance_while_walking'] or {'share': {}})['share']), w('straight'), w('count')]
    return [], [_table(w('distance_table'), head, [row(k, d) for k, d in P], heat=[(None, *d['share'].values(), None, None) for _, d in P]),
                _table(w('beside_table'), [w('player'), w('mean'), w('three'), w('count')],
                       [(w.player(k), w.num(b['mean'], 1), w.pct(b['three_or_more']), w.num(b['n'])) for k, b in q['monsters_beside'].items()])]


def _boxes(w: Words, q: dict, m: dict, most: int):
    rows = [(w('stops_n'), w('stops_v', n=q['n'], per_hour=w.num(q['per_hour'], 0))), (w('stop_time'), w.pct(q['time_share']))]
    if not q['n']:
        return rows, []
    rows += [(w('stop_seconds'), w.spread(q['seconds'], ' s', 1)),
             (w('stop_monsters'), ' / '.join(w.num(q[k]['median']) for k in ('monsters_start', 'monsters_most', 'monsters_end')) + f" ({w.n(q['n'])})"),
             (w('health_left'), w('health_left_v', v=w.spread(q['health_left'], ' %', 0))),
             (w('cycle'), w('cycle_v', v=w.spread(q['cycle_s'], ' s', 1), out=q['cycle_s']['left_out']))]
    if 'own' in q:
        rows += [(w(k, tiles=q['own']['near_tiles']) if k == 'arrival' else w(k), w.spread(q['own'][k], ' s', 1)) for k in ('arrival', 'leave', 'first_step')]
    rows.append((w('gone'), w('gone_v', v=w.num(q['left_behind']['per_box'], 1), n=w.n(q['left_behind']['n']))))
    T = [(k, s, v) for k, S in q['spells'].items() for s, v in list(S.items())[:most // 2] if v['n'] >= 10]
    return rows, [_table(w('ages'), [w('player'), w('spell'), w('age_2'), w('age_5'), w('age_later'), w('age_median'), w('count')],
                         [(w.player(k), s, w.pct(v['within_2s']), w.pct(v['from_2_to_5s']), w.pct(v['later']), w.num(v['median'], 1), w.num(v['n']))
                          for k, s, v in T], heat=[(None, None, v['within_2s'], v['from_2_to_5s'], v['later'], None, None) for *_, v in T])]


def _kills(w: Words, q: dict, m: dict, most: int):
    return [(w('kills_n'), w('kills_v', per_hour=w.num(q['per_hour'], 0), n=w.num(q['n']))),
            *([(w('kinds_monsters'), ', '.join(f'{w.monster(k)} {n}' for k, n in list(q['monsters'].items())[:most]))] if q['monsters'] else [])], []


PARTS = {'coverage': _coverage, 'casts': _casts, 'choice': _choice, 'heals': _heals, 'members': _members, 'life': _life, 'party_health': _party_health,
         'supplies': _supplies, 'xp': _xp, 'movement': _movement, 'party': _party, 'places': _places, 'beside': _beside, 'boxes': _boxes, 'kills': _kills}


# -- text -------------------------------------------------------------------------------------------------------------------

def _wrap(s: str, first: str, rest: str, width: int = 118) -> list[str]:
    out, line = [], first
    for k in s.split():
        if len(line) + len(k) > width and line.strip():
            out.append(line.rstrip())
            line = rest
        line += k + ' '
    return [*out, line.rstrip()]


def _grid(head: list[str], rows: list[list[str]], indent: str = '  ') -> list[str]:
    W = [max(len(r[i]) for r in [head, *rows]) for i in range(len(head))]
    return [indent + '  '.join(c.ljust(n) for c, n in zip(r, W)).rstrip() for r in [head, ['-' * n for n in W], *rows]]


def text(m: dict, lang: str = 'en') -> str:
    w = Words(lang)
    out = [w('report'), f"{w('reading')}: {w.file(m['file'])}", w('n_means')]
    for s in sections(m, lang):
        out += ['', s['title'], '=' * len(s['title'])]
        a = min(56, max((len(k) for k, _ in s['rows']), default=0))
        for k, v in s['rows']:
            out += _wrap(v, f'  {k.ljust(a)}  ', ' ' * (a + 4))
        if not s['measured']:
            out.append('  ' + w('none'))
        for t in s['tables']:
            out += [''] * bool(t['title'] or s['rows']) + ([f"  {t['title']}"] if t['title'] else []) + _grid(t['head'], t['rows'])
        if s['notes']:
            out.append('')
            for k in s['notes']:
                out += _wrap(k, '  * ', '    ')
    return '\n'.join(out) + '\n'


# -- comparison -------------------------------------------------------------------------------------------------------------

def counted_xp(m: dict) -> dict | None:
    """The growth of the XP counter that was read most often.  Not the raw one, which has no bonus in it."""
    G = [s for p in (m.get('xp') or {}).get('gain', {}).values() for k, s in p.items() if not k.lower().startswith('raw')]
    return max(G, key=lambda s: s['n'], default=None)


def raw_xp(m: dict) -> dict | None:
    """Raw XP per hour as the client shows it."""
    return next((s for p in (m.get('xp') or {}).get('shown', {}).values() for k, s in p.items() if k.lower().startswith('raw')), None)


def get(m, *path):
    for k in path:
        m = m.get(k) if isinstance(m, dict) else None
    return m


def camera(M: list[dict]) -> bool:
    """The leader was not seen equally often in these readings, so the rows of ``BY_CAMERA`` say more about the video than about the hunt."""
    seen = [v for m in M if (v := m['camera']['leader_seen']) is not None]
    return len({m['camera']['small_video'] for m in M}) > 1 or bool(seen) and max(seen) - min(seen) > HIDDEN


def compare_notes(M: list[dict], lang: str = 'en') -> list[str]:
    """What a person must know before the readings are compared."""
    w = Words(lang)
    own = {m['vocations'].get(m['me']) for m in M} - {None}
    roles = all(re.fullmatch(r'reading \d+', m['file']) for m in M)
    return [w(k) for k, there in (('note_c_camera', camera(M)), ('note_c_vocations', len(own) > 1), ('note_c_roles', roles)) if there]


def compare(M: list[dict], lang: str = 'en') -> tuple[list[str], list[tuple[str, list[str]]]]:
    """-> (names of the readings, [(label, one value for each reading)]).  A row that no reading has is left out."""
    w = Words(lang)
    none = w('none')
    star = camera(M)
    with_n = lambda v, n: none if v is None or n is None else f"{v} ({w.n(n)})"
    med = lambda *path, unit='', digits=1: [w.short(get(m, *path), unit, digits) for m in M]
    rows: list[tuple[str, list[str]]] = []
    add = lambda label, V: rows.append((label, V)) if any(v != none for v in V) else None
    mark = lambda k: w(k) + ' *' * star
    pct = lambda *path: [w.pct(get(m, *path)) for m in M]

    add(w('c_minutes'), [w.num(m['seconds'] / 60, 1) for m in M])
    add(w('me'), [w.player(m['me']) for m in M])
    add(w('leader'), [w.player(m['leader']) for m in M])
    add(w('c_leader_seen'), pct('coverage', 'leader_seen'))
    add(w('tiles_minute'), [w.num(get(m, 'movement', 'tiles_per_minute'), 0) for m in M])
    add(w('standing'), pct('movement', 'standing_share'))
    add(w('c_lap'), [with_n(f"{w.num(get(m, 'movement', 'laps', 'median_s'), 0)} s",
                            n if (n := get(m, 'movement', 'laps', 'n') or 0) >= LAPS else None) for m in M])
    add(mark('c_stops'), [with_n(w.num(get(m, 'boxes', 'per_hour'), 0), get(m, 'boxes', 'n')) for m in M])
    add(mark('c_seconds'), med('boxes', 'seconds', unit=' s'))
    add(mark('c_cycle'), med('boxes', 'cycle_s', unit=' s'))
    add(mark('c_most'), med('boxes', 'monsters_most', digits=None))
    add(mark('c_left'), med('boxes', 'health_left', digits=0))
    add(mark('c_kills'), [with_n(w.num(get(m, 'kills', 'per_hour'), 0), get(m, 'kills', 'n')) for m in M])
    own = [get(m, 'party', 'distance', m['me']) for m in M]
    add(mark('c_distance'), [with_n(' / '.join(w.pct(d['share'][k]) for k in '234'), d['n']) if d else none for d in own])
    add(w('c_hp_median'), [with_n(f"{w.num(get(m, 'life', 'health', 'median'))} %", get(m, 'life', 'health', 'n')) for m in M])
    add(w('c_hp_low'), pct('life', 'health', 'below', '50'))
    add(w('loss'), [none if (v := get(m, 'life', 'loss', 'per_second')) is None else f'{w.num(v)} %' for m in M])
    for v in VOCATIONS:
        P = [next((p for p in (get(m, 'casts', 'players') or {}).values() if p['vocation'] == v), None) for m in M]
        add(w('c_interval', vocation=w(v)), [w.short(p['attack_interval'], ' s', 2) if p else none for p in P])
    S = [get(m, 'casts', 'players', m['me'], 'spells') or {} for m in M]
    top = sorted({k for s in S for k, v in s.items() if v['n'] >= 5}, key=lambda k: -max(s[k]['low'] or 0 for s in S if k in s))[:12]
    for k in top:                                                    # own spells are always seen: a spell that is missing was not cast
        add(w('c_own_spell', spell=k), [with_n(w.num(s[k]['low'], 0), s[k]['n']) if k in s else '0' if s else none for s in S])
    for p in dict.fromkeys(p for m in M for p in get(m, 'supplies', 'panels') or ()):
        for label, key in (('Supplies', 'c_supplies'), ('Loot', 'c_loot')):
            add(w(key, panel=p), [with_n(w.num(get(m, 'supplies', 'panels', p, label, 'per_hour')), get(m, 'supplies', 'panels', p, label, 'n')) for m in M])
    add(w('c_xp'), [with_n(w.num(s['per_hour']), s['n']) if s else none for s in map(counted_xp, M)])
    add(w('c_raw'), [with_n(w.num(s['median']), s['n']) if s else none for s in map(raw_xp, M)])
    return [w.file(m['file']) for m in M], rows


def comparison(M: list[dict], lang: str = 'en') -> str:
    w = Words(lang)
    head, rows = compare(M, lang)
    out = [w('comparison', n=len(M)), w('n_means'), '', *_grid(['', *head], [[k, *v] for k, v in rows], ''), '']
    notes = compare_notes(M, lang)
    notes += dict.fromkeys(f"{w.file(m['file'])}: {w.note(q)}" for m in M for k in PARTS if m.get(k) for q in m[k]['notes'] if k == 'coverage')
    for k in notes:
        out += _wrap(k, '* ', '  ')
    return '\n'.join(out) + '\n'
