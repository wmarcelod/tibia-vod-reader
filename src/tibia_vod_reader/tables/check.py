"""Rules of the tables.  ``hunt`` checks one hunt, ``splits`` a division into train, validation and test.  An error stops with ``ValueError``; what
is only suspicious comes back as a list of sentences."""
from __future__ import annotations

import csv
import json
import os
from collections import Counter, defaultdict

import numpy as np

from . import store
from .load import Hunt
from .schema import PEOPLE, ROLES, T

SIDES = 'train', 'validation', 'test'
VALUES = {('entities', 'kind'): ('person', 'monster', 'summon', 'npc', 'unknown'), ('entities', 'id_scope'): ('creature', 'track', 'sighting'),
          ('frames', 'place'): ('', 'map', 'carried', 'local'), ('positions', 'obs'): ('seen', 'bridged', 'listed'), ('positions', 'facing'): ('', *'NESW'),
          ('people', 'role'): ('', *ROLES), ('events', 'origin'): ('observed', 'derived'), ('events', 'group'): ('', 'attack', 'healing', 'support'),
          ('coverage', 'state'): ('read', 'not_seen', 'not_read')}
SLACK = 1000                                                         # ms: an event can begin before the first picture that shows it
JUMP = 8                                                             # tiles between two pictures of one segment


def _stop(bad: list[str], what: str) -> None:
    if bad:
        raise ValueError(f'{what}: {len(bad)} rule{"s" if len(bad) > 1 else ""} broken\n  ' + '\n  '.join(bad))


def hunt(t: dict[str, store.Table], info: dict | None = None) -> list[str]:
    """Nulls, numbers, times and states of one hunt.  -> warnings."""
    bad: list[str] = []
    odd: list[str] = []

    def rule(wrong, text: str, to: list[str] = bad) -> None:
        n = int(np.count_nonzero(wrong))
        if n:
            to.append(f'{text} ({n} of {np.size(wrong)} rows)' if np.size(wrong) > 1 else text)

    for n, cols in T.items():
        if n not in t or list(t[n]) != [c[0] for c in cols]:
            bad.append(f'{n}: the table or one of its columns is missing')
        elif len({len(v) for v in t[n].values()}) > 1:
            bad.append(f'{n}: the columns have different lengths')
    _stop(bad, 'schema')
    for n, cols in T.items():
        for c, typ, unit, null, _ in cols:
            v = t[n][c]
            if typ == 'str':
                rule([x == '' for x in v] if not null else [], f'{n}.{c} is empty')
                if (n, c) in VALUES:
                    rule([x not in VALUES[n, c] for x in v], f'{n}.{c} has a value that is not in the schema')
            else:
                rule(np.isnan(v.astype('f8')) if not null else [], f'{n}.{c} is null')
                if unit in ('%', '0..1'):
                    rule((v < 0) | (v > (100 if unit == '%' else 1)), f'{n}.{c} is outside of its range')
    S, Q, N, F, P, E, C = (t[k] for k in ('sources', 'people', 'entities', 'frames', 'positions', 'events', 'coverage'))
    for n, k in (('sources', 'source'), ('people', 'entity'), ('entities', 'entity'), ('frames', 'frame'), ('events', 'event')):
        rule([len(np.unique(t[n][k])) != len(t[n][k])], f'{n}.{k}: a number is used twice')
    person = N['kind'] == 'person'
    rule(~np.isin(Q['entity'], N['entity'][person]), 'people: a person is not in entities')
    rule(person != (N['entity'] <= PEOPLE), f'entities: people have the numbers 1 to {PEOPLE}, all others 1000 and up')
    rule((N['entity'] < 1) | (N['entity'] > PEOPLE) & (N['entity'] < 1000), 'entities: a number between the people and the others')
    for n, c in [(n, c) for n in T for c in ('viewer', 'entity', 'actor', 'target') if c in t[n] and n not in ('people', 'entities')]:
        v = t[n][c].astype('f8')
        rule(~np.isnan(v) & ~np.isin(v, N['entity']), f'{n}.{c}: a number that is not in entities')
    for n in T:
        if 'source' in t[n] and n != 'sources':
            rule(~np.isin(t[n]['source'], S['source']), f'{n}: a source that is not in sources')
    rule(~np.isnan(Q['own_source']) & ~np.isin(Q['own_source'], S['source']), 'people: own_source is not in sources')
    _stop(bad, 'numbers')

    order = np.argsort(S['source'])
    at = lambda v, c: S[c][order][np.searchsorted(S['source'][order], v)].astype('i8')
    rule(S['t0_ms'] >= S['t1_ms'], 'sources: the end is not after the start')
    for n, c in [(n, c) for n in T for c in ('t_ms', 'hi_ms', 't0_ms', 't1_ms') if c in t[n] and n != 'sources']:
        v, slack = t[n][c].astype('i8'), SLACK if c == 't_ms' and n == 'events' else 0
        rule((v < at(t[n]['source'], 't0_ms') - slack) | (v > at(t[n]['source'], 't1_ms')), f'{n}.{c} is outside of its source')
    for n in ('positions', 'vitals', 'counters'):
        rule(t[n]['known_ms'] < t[n]['t_ms'], f'{n}: known before the picture')
    rule((E['lo_ms'] >= E['hi_ms']) | (E['t_ms'] < E['lo_ms']) | (E['t_ms'] > E['hi_ms']), 'events: the time is not between lo_ms and hi_ms')
    rule(E['known_ms'] < E['hi_ms'], 'events: known before the end of its interval')
    for d in E['detail']:
        try:
            ok = not d or isinstance(json.loads(d), dict)
        except ValueError:
            ok = False
        if not ok:
            bad.append('events.detail is not a JSON object')
            break

    o = np.argsort(F['frame'], kind='stable')
    i = np.minimum(np.searchsorted(F['frame'][o], P['frame']), max(0, len(o) - 1))
    if len(P['frame']) and (not len(o) or (F['frame'][o][i] != P['frame']).any()):
        bad.append('positions: a frame that is not in frames')
        _stop(bad, 'hunt')
    j = o[i] if len(P['frame']) else np.zeros(0, int)
    rule((F['t_ms'][j] != P['t_ms']) | (F['source'][j] != P['source']), 'positions: time or source are not the ones of the frame')
    rule((P['obs'] == 'seen') & ~F['view'][j], 'positions: seen in a picture whose game window was not read')
    rule((P['obs'] == 'bridged') & (P['known_ms'] <= P['t_ms']), 'positions: a filled row is known only later')
    rule(np.abs(P['x'] - P['dx'] - F['x'][j]) > 0, 'positions: x is not the place of the viewer plus dx')
    rule(np.isnan(P['x']) & ~np.isnan(P['dx']) & ~np.isnan(F['x'][j]), 'positions: x is missing although the place of the viewer is known')
    key = P['frame'].astype('i8') * (1 << 32) + P['entity']
    rule([len(np.unique(key)) != len(key)], 'positions: the same one twice in a picture')
    rule(np.isnan(F['x']) != (F['place'] == ''), 'frames: a place without its kind, or a kind without a place')

    o = np.lexsort((F['t_ms'], F['source']))
    same = F['source'][o][1:] == F['source'][o][:-1]
    g = F['segment'][o]
    first = np.r_[True, g[1:] != g[:-1]] if len(g) else np.zeros(0, bool)
    rule([len(np.unique(g[first])) != first.sum()], 'frames: a segment comes back after another one')
    rule(~same & (g[1:] == g[:-1]), 'frames: two sources share a segment')
    rule(same & (np.diff(F['t_ms'][o]) <= 0), 'frames: two readings at the same time')
    q = o[~np.isnan(F['x'][o])]
    together = F['segment'][q][1:] == F['segment'][q][:-1]
    rule(together & (np.maximum(np.abs(np.diff(F['x'][q])), np.abs(np.diff(F['y'][q]))) > JUMP), 'frames: a jump inside a segment')
    rule(together & ((F['place'][q][1:] == 'local') != (F['place'][q][:-1] == 'local')), 'frames: local places and map places in one segment')

    rule(C['t0_ms'] >= C['t1_ms'], 'coverage: the end is not after the start')
    o = np.lexsort((C['t0_ms'], np.unique(C['channel'].astype(str), return_inverse=True)[1], np.nan_to_num(C['entity'], nan=-1), C['source']))
    a = [(s, e if e == e else None, c) for s, e, c in zip(C['source'][o].tolist(), C['entity'][o].tolist(), C['channel'][o])]
    rule([p == q and x > y for p, q, x, y in zip(a, a[1:], C['t1_ms'][o], C['t0_ms'][o][1:])], 'coverage: two intervals of one channel overlap')
    if info and info.get('tables'):
        rule([info['tables'].get(n, {}).get('rows') != store.size(t[n]) for n in T], 'hunt.json has other numbers of rows')
    _stop(bad, 'hunt')

    rule([len(set(Q['person'])) < len(Q['person'])], 'two people have the same pseudonym', odd)
    rule([len(S['source']) > 1 and np.isnan(S['offset_err_ms']).any()], 'the clocks of the sources were not compared', odd)
    rule([not (E['kind'] == 'cast').any()], 'no spell was read', odd)
    rule([not F['view'].any()], 'the game window was never read', odd)
    return odd


def folder(path: str) -> list[str]:
    """The rules for a folder: also the files must be the ones of hunt.json.  -> warnings."""
    i = store.info(path)
    bad = []
    for n in T:
        p = next((p for k in store.KINDS if os.path.exists(p := os.path.join(path, f'{n}.{k}'))), None)
        if p is None or store.digest(p) != i['tables'].get(n, {}).get('sha256'):
            bad.append(f'{n}: the file is missing or was changed after hunt.json was written')
    _stop(bad, path)
    return hunt(store.read_all(path), i)


# -- splits -----------------------------------------------------------------------------------------------------------------

def read_splits(path: str) -> list[dict]:
    """A CSV file with the columns ``hunt, role, side`` (and more).  An empty role is all roles."""
    with open(path, encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def splits(hunts: dict[str, Hunt], rows: list[dict], protocol: str = 'new_day', least: int = 300, mix: float = .25) -> list[str]:
    """``hunts``: name -> Hunt; ``rows``: [{'hunt', 'role', 'side'}].  -> warnings.

    ``new_day``: other days than in train.  ``new_person``: a person of the test is never in train for this role.  In both, all hunts of one day are
    on one side for a role, and each side has at least ``least`` casts for it."""
    if protocol not in ('new_day', 'new_person'):
        raise ValueError('the protocol must be new_day or new_person')
    bad: list[str] = []
    odd: list[str] = []
    side: dict[tuple[str, str], str] = {}
    for r in rows:
        if r['hunt'] not in hunts or r['side'] not in SIDES or (r.get('role') or 'knight') not in ROLES:
            bad.append(f"a line that can not be used: {r['hunt']}, {r.get('role')}, {r['side']}")
            continue
        for role in [r['role']] if r.get('role') else ROLES:
            if side.setdefault((r['hunt'], role), r['side']) != r['side']:
                bad.append(f"{r['hunt']}, {role}: in {side[r['hunt'], role]} and in {r['side']}")
    used = sorted({h for h, _ in side})
    if none := [h for h in used if not hunts[h].info.get('day')]:
        bad.append(f'hunt.json has no "day" (any name that is the same for all hunts of one day): {", ".join(none)}')
    if own := [h for h in used if hunts[h].info.get('people') != 'data set']:
        bad.append(f'the pseudonyms count for one hunt only, so nobody can see the same person twice; make the tables with --people FILE: {", ".join(own)}')
    twice = Counter(hunts[h].info.get('hunt') for h in used)
    bad += [f'the hunt {k} is there {n} times' for k, n in twice.items() if k and n > 1]
    _stop(bad, 'splits')

    for role in ROLES:
        S = {h: s for (h, k), s in side.items() if k == role and role in hunts[h].role.values()}
        if not S:
            continue
        days, people, kinds = defaultdict(set), defaultdict(Counter), {s: Counter() for s in SIDES}
        for h, s in S.items():
            days[hunts[h].info['day']].add(s)
            for e, k in hunts[h].role.items():
                if k == role:
                    q = hunts[h].source(e) if (hunts[h].t['positions']['entity'] == e).any() else None
                    n = store.size(hunts[h].of('events', kind='cast', actor=e, source=q)) if q is not None else 0
                    people[hunts[h].person[e]][s] += n
                    own = q is not None and bool((hunts[h].of('people', entity=e)['own_source'] == q).any())
                    kinds[s]['own screen' if own else 'screen of another player'] += n
        bad += [f'{role}: the day {d} is in {" and in ".join(sorted(v))}' for d, v in days.items() if len(v) > 1]
        for p, v in people.items():
            if protocol == 'new_person' and 'train' in v and len(v) > 1:
                others = ', '.join(f'{s} ({n})' for s, n in v.items() if s != 'train')
                (bad if 'test' in v else odd).append(f'{role}: {p} is in train ({v["train"]} casts) and in {others}')
        total = {s: sum(k.values()) for s, k in kinds.items()}
        bad += [f'{role}: only {total[s]} casts in {s}' for s in SIDES if total[s] < least and (s != 'validation' or s in S.values())]
        if total['train'] and total['test']:
            a, b = (kinds[s]['own screen'] / total[s] for s in ('train', 'test'))
            if abs(a - b) > mix:
                odd.append(f'{role}: {a:.0%} of the train casts and {b:.0%} of the test casts are from his own screen, so the result mixes two differences')
        top = max(people, key=lambda p: people[p]['train'])
        if total['train'] and people[top]['train'] > .75 * total['train']:
            odd.append(f"{role}: {top} gives {people[top]['train'] / total['train']:.0%} of the train casts")
    _stop(bad, 'splits')
    return odd
