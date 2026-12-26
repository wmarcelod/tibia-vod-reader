"""One or more readings of the same hunt -> the nine tables and the content of ``hunt.json``."""
from __future__ import annotations

import hashlib
import json
import os
from collections import Counter

import numpy as np

from ..analysis.data import nearest
from ..analysis.roles import vocation
from ..spells import spell_table
from . import reading, store
from .schema import PEOPLE, ROLES, T

AROUND = 2500                                                        # ms around the given offset in which the clocks are compared
SAME = 1000                                                          # ms between the first pictures of the same words on two screens
PAIRS = 30                                                           # pictures in which both see each other, or casts, for a share
WRONG, WEAK = .3, .6                                                 # agreement of the two places: under this it is not the same hunt; under this it is odd


# -- two clocks -------------------------------------------------------------------------------------------------------------

def _sight(r: reading.Reading, name: str | None) -> np.ndarray:
    """Pictures of ``r`` in which this player was read: rows of t (ms), x, y."""
    S = [(reading.millis(k['t']), c['x'], c['y']) for k in r.rows if k['type'] == 'frame' and not k.get('repeated')
         for c in k.get('creatures') or [] if name and c['kind'] == 'player' and c['name'] == name and c.get('seen', True)]
    return np.array(S, 'i8').reshape(-1, 3)


def mirror(a: reading.Reading, b: reading.Reading, offset: int, around: int = AROUND, step: int = 50) -> tuple[int, int, float, int] | None:
    """The clocks of two screens agree when A sees B at (dx, dy) while B sees A at (-dx, -dy).
    -> (offset, half width of its error, agreement, pictures), or None when they did not see each other often enough."""
    A, B = _sight(a, b.me), _sight(b, a.me)
    if len(A) < PAIRS or len(B) < PAIRS:
        return None
    near = max(a.step, b.step) // 2 + 1
    out = []
    for d in range(-around, around + 1, step):
        t = B[:, 0] + offset + d
        i = np.clip(np.searchsorted(t, A[:, 0]), 1, len(t) - 1)
        i -= np.abs(t[i - 1] - A[:, 0]) <= np.abs(t[i] - A[:, 0])
        ok = np.abs(t[i] - A[:, 0]) <= near
        out.append((float((A[ok, 1:] == -B[i[ok], 1:]).all(1).mean()) if ok.sum() >= PAIRS else 0., int(ok.sum()), d))
    best = max(g for g, _, _ in out)
    good = [d for g, _, d in out if g >= best - .03]                 # pictures every 0.5 s give the same pairs for many shifts
    top = min((d for g, _, d in out if g == best), key=abs)
    lo = hi = top
    while lo - step in good:
        lo -= step
    while hi + step in good:
        hi += step
    d = 0 if lo <= 0 <= hi else (lo + hi) // 2
    g, n, _ = min(out, key=lambda q: abs(q[2] - d))
    return offset + d, max(hi - d, d - lo, step), g, n


def clocks(a: reading.Reading, b: reading.Reading) -> int | None:
    """Offset of the second reading from the minutes of the chat clock that both show."""
    A, B = ({k['client']: reading.millis(k['t']) for k in r.rows if k['type'] == 'clock' and k.get('client')} for r in (a, b))
    D = [A[m] - B[m] for m in A if m in B]
    return int(np.median(D)) if D else None


# -- people -----------------------------------------------------------------------------------------------------------------

def read_people(path: str) -> dict[str, str]:
    """The file that keeps the pseudonyms of a data set: name -> pseudonym.  It is private."""
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding='utf-8-sig') as f:
            d = json.load(f)
        if not isinstance(d, dict) or not all(isinstance(v, str) for v in d.values()) or len(set(d.values())) < len(d):
            raise ValueError
    except ValueError:
        raise ValueError(f'{path}: this is not a file with one pseudonym for each name') from None
    return d


def write_people(path: str, book: dict[str, str]) -> None:
    with open(path + '.part', 'w', encoding='utf-8', newline='\n') as f:
        json.dump(book, f, ensure_ascii=False, indent=1)
    os.replace(path + '.part', path)


def _pseudonym(role: str | None, taken: set[str]) -> str:
    n = next(n for n in range(1, len(taken) + 2) if f'{role or "player"}-{n}' not in taken)
    taken.add(f'{role or "player"}-{n}')
    return f'{role or "player"}-{n}'


def _level(R: list[reading.Reading], who, e: int) -> int | None:
    """The first level in the chat that two lines agree on."""
    seen: Counter = Counter()
    for r in R:
        for k in r.rows:
            if k['type'] == 'chat' and k.get('level') and k.get('who') and who(k['who']) == e:
                seen[k['level']] += 1
                if seen[k['level']] == 2:
                    return k['level']
    return None


def _lost(t: dict[str, list[dict]], own: list[int], slack: int) -> list[dict]:
    """How many casts of a player does the screen of the other one lose, while its silence counts as "read"?  His own screen is the truth.
    Fills ``coverage.miss``."""
    out = []
    for source, e in ((1, own[1]), (2, own[0])):
        if own[0] == own[1]:
            break
        for g in ('attack', 'healing', 'support'):
            rows = [c for c in t['coverage'] if (c['source'], c['entity'], c['channel'], c['state']) == (source, e, g, 'read')]
            a = np.array([(c['t0_ms'], c['t1_ms']) for c in rows], 'i8').reshape(-1, 2)
            a = a[a[:, 0].argsort()]
            true, seen = [], {}
            for v in t['events']:
                if v['kind'] == 'cast' and v['actor'] == e and v['group'] == g:
                    if v['source'] == source:
                        seen.setdefault(v['name'], []).append(v['t_ms'])
                    elif len(a) and a[i := max(0, int(np.searchsorted(a[:, 0], v['t_ms'])) - 1), 0] + slack < v['t_ms'] <= a[i, 1] - slack:
                        true.append(v)
            if len(true) >= PAIRS:
                lost = 0
                for v in sorted(true, key=lambda v: v['t_ms']):      # one for one: the next healing spell is not this one
                    L = seen.get(v['name'], [])
                    q = next((q for q in L if abs(q - v['t_ms']) <= SAME + slack), None)
                    if q is None:
                        lost += 1
                    else:
                        L.remove(q)
                miss = lost / len(true)
                for c in rows:
                    c['miss'] = round(miss, 3)
                out.append({'table': 'events', 'source': source, 'entity': e, 'channel': g, 'what': 'casts that this screen lost while the channel was read',
                            'value': round(miss, 3), 'n': len(true), 'how': 'against his own screen'})
    return out


# -- the hunt ---------------------------------------------------------------------------------------------------------------

def convert(paths: list[str], offset: float | None = None, roles: dict[str, str] | None = None, book: dict[str, str] | None = None,
            say=lambda *_: None, names: bool = True) -> tuple[dict[str, store.Table], dict]:
    """``offset``: hunt time of the second reading is its own time plus this many seconds; without it the clocks of the chat are used.
    ``roles``: name -> vocation, where the spells do not tell it.  ``book``: name -> pseudonym of the data set; new people are added to it.
    ``names``: messages may name the players.  -> (tables, content of hunt.json).  The names are only in ``hunt.json`` under ``private``, in labels and
    in chat lines."""
    if not 1 <= len(paths) <= 2:
        raise ValueError('give one reading, or two of the same hunt')
    files = [store.digest(p) for p in paths]
    if len(set(files)) < len(files):
        raise ValueError('the two readings are the same file')
    R = [reading.load(p) for p in paths]
    shift, error, errors = [0], [0], []
    if len(R) == 2:
        d = reading.millis(offset) if offset is not None else clocks(*R)
        if d is None:
            raise ValueError('the two readings have no common minute of the chat clock: give --offset (time in the first video minus time in the second)')
        test = mirror(*R, d)
        if test and test[2] < WRONG:
            raise ValueError(f'the two screens do not agree: with the best offset near {d / 1000:g} s the players see each other on the same tile in '
                             f'{test[2]:.0%} of {test[3]} pictures. Is it the same hunt, and is the offset right?')
        if test:
            say(f'offset {test[0] / 1000:g} s, error at most {test[1] / 1000:g} s: the two players see each other on the same tile in {test[2]:.0%} of '
                f'{test[3]} pictures' + ('. This is not much: look at a moment that both screens show' if test[2] < WEAK else ''))
            errors.append({'table': 'positions', 'what': 'two screens put the two players on the same tile', 'value': round(test[2], 3), 'n': test[3],
                           'how': 'place of each one on the screen of the other, at the best offset'})
        else:
            say('the clocks of the two readings could not be compared: the players did not see each other often enough')
        shift.append(test[0] if test else d)
        error.append(test[1] if test else None)
    elif offset is not None:
        raise ValueError('--offset needs a second reading')

    N = [reading.names(r) for r in R]
    full = list(dict.fromkeys(n for (listed, _), r in zip(N, R) for n in [*([r.me] if r.me else []), *listed]))
    member = list(dict.fromkeys(nearest(n, full) for _, m in N for n in m))
    own = [r.me if r.me else f'?{i}' for i, r in enumerate(R)]       # the character of the screen exists, also without a name
    order = list(dict.fromkeys([*own, *member, *full]))[:PEOPLE]
    number = {n: i + 1 for i, n in enumerate(order)}
    known, cache = [n for n in order if n[0] != '?'], {None: None, '?': None}

    def who(name: str | None) -> int | None:
        if name not in cache:
            cache[name] = number.get(nearest(name, known))
        return cache[name]

    spells = spell_table()
    out = reading.Rows()
    for i, r in enumerate(R):
        s = reading.Source(out, r, i + 1, shift[i], number[own[i]], list(number.values()), who, spells)
        s.fill()
        out.t['sources'][i]['offset_err_ms'] = error[i]

    given = {}
    for n, role in (roles or {}).items():
        e = who(n) or next((number[k] for k in known if k.lower() == n.lower()), None)
        if role not in ROLES:
            raise ValueError(f'--role {n}={role}: the role must be one of {", ".join(ROLES)}')
        if e is None:
            raise ValueError(f'--role {n}={role}: this player is not in the reading' + (f'; there are: {", ".join(known) or "none"}' if names else ''))
        given[e] = role
    if len(R) == 2:
        errors += _lost(out.t, [number[n] for n in own], error[1] or 0)
    words: dict[int, Counter] = {}
    for v in out.t['events']:
        if v['kind'] == 'cast' and v['actor'] and (v['conf'] is None or v['conf'] >= reading.LEAST):
            words.setdefault(v['actor'], Counter())[v['name']] += 1
    key = hashlib.sha256(''.join(files).encode()).hexdigest()[:10]
    taken = set((book or {}).values())
    for n, e in number.items():
        role = given.get(e) or vocation(words.get(e, Counter()), spells)
        if n[0] == '?':
            person = f'unknown-{key}-{e}'                            # nobody knows if he is in another hunt too
        elif book is not None and n in book:
            person = book[n]
        else:
            person = _pseudonym(role, taken)
            if book is not None:
                book[n] = person
        out.t['people'].append({'entity': e, 'person': person, 'role': role, 'level': _level(R, who, e) if n[0] != '?' else None,
                                'party': None if not member else n in member or n in own, 'own_source': own.index(n) + 1 if n in own else None})
        out.t['entities'].append({'entity': e, 'kind': 'person', 'id_scope': 'creature'})
    out.t['entities'].sort(key=lambda q: q['entity'])
    out.t['events'].sort(key=lambda v: (v['hi_ms'], v['source']))
    for i, v in enumerate(out.t['events']):
        v['event'] = i + 1
    about = {'hunt': f'h-{key}', 'people': 'hunt' if book is None else 'data set', 'day': None, 'place': None, 'patch': None,
             'party_size': len({*member, *own}) if member else None, 'complete': all(r.complete for r in R),
             'official': next((r.meta['official'] for r in R if r.meta.get('official') is not None), None), 'known_errors': errors,
             'left_out': dict(sorted(out.left_out.items())), 'may_share': False,
             'private': {'names': {str(e): n for n, e in number.items() if n[0] != '?'}, 'files': [os.path.basename(p) for p in paths],
                         'meta': [{k: v for k, v in r.meta.items() if k not in ('type', 't')} for r in R]}}
    return {n: store.table(n, out.t[n]) for n in T}, about
