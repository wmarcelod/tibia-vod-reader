"""The part of a hunt that can be shown to others: a list of what goes out, not a list of what stays.  A new column value, kind or panel stays inside
until somebody adds it here.  At the end the result is searched for the names of the people, and nothing comes out when one is found."""
from __future__ import annotations

import json
import re
from collections import Counter
from difflib import SequenceMatcher

import numpy as np

from ..results import areas
from ..spells import spell_table
from . import check, store
from .schema import T

SOURCES = 'video', 'game_log'
DETAIL = {'cast': ('dx', 'dy', 'via'), 'cooldown': ('icon', 'left'), 'use': ('left', 'via'), 'amount': ('from', 'to'), 'equip': ('empty_before', 'empty_after'),
          'hit': ('unit', 'via', 'actor_species', 'target_species'), 'heal': ('unit', 'via'), 'mana': ('unit', 'via'), 'xp': ('unit', 'via'),
          'loot': ('unit', 'via', 'target_species'), 'number': ('right', 'down', 'color', 'seen'), 'target': ('via', 'none'), 'attacker': ('none',), 'cut': ('why',),
          'message': (), 'step': ('dx', 'dy'), 'in_area': ('dx', 'dy', 'hp0', 'hp1', 'by', 'shared'),
          'result': ('dx', 'dy', 'dir', 'dir_conf', 'struck', 'damage', 'most', 'outside', 'wide', 'shared')}          # kind of event -> keys of detail; not 'say': these are words of people
NAMES = {'number', 'use', 'amount', 'equip', 'loot'}                 # kinds whose name is written by the game; all others are looked up
MESSAGES = 'exhausted', 'not possible'
PANELS = 'XP Analyser', 'Hunt Analyser', 'Party Hunt', 'Impact Analyser', 'Input Analyser', 'cooldowns', 'battle list'
                                                                     # not Skills: exact skills lead to one character
LABELS = {'session', 'xp gain', 'xp/h', 'raw xp gain', 'raw xp/h', 'loot', 'loot type', 'supplies', 'balance', 'damage', 'damage/h', 'healing',
          'healing/h', 'total', 'dps', 'hps', 'max-dps', 'max-hps', 'all-time high', 'active groups', 'physical', 'fire', 'earth', 'energy', 'ice', 'holy',
          'death', 'life drain', 'mana drain', 'drowning', 'agony', 'target-dps', 'killed monsters', 'looted items', 'per hour', 'gold value'}
INFO = 'hunt', 'people', 'day', 'place', 'patch', 'party_size', 'complete', 'official', 'known_errors'
POINTS = 'hp', 'hp_max', 'mana', 'mana_max'                          # the full points tell the level, and the level leads to one character
ALIKE = .6                                                           # share of equal letters from which a species can be a name that was read wrong
ENTITY = [(n, c[0]) for n, cols in T.items() for c in cols if c[0] in ('entity', 'actor', 'target', 'viewer') and n != 'entities']


def _letters(s: str) -> str:
    return ''.join(c for c in s.lower() if c.isalnum())


def _species(t: dict[str, store.Table], people: list[str] = ()) -> set[str]:
    """Names that surely are species: two of them were in one picture, and no person has a name like it.  Where names are learned from the video,
    a player who was taken for a monster can give his name, with wrong letters, to other creatures too."""
    who = [_letters(p) for p in people]
    like = lambda s: any(p and SequenceMatcher(None, s, p, False).ratio() >= ALIKE for p in who)
    N, P = t['entities'], t['positions']
    name = {int(e): s for e, k, s in zip(N['entity'], N['kind'], N['species']) if k in ('monster', 'summon') and s}
    n = Counter((int(f), name[int(e)]) for f, e, o in zip(P['frame'], P['entity'], P['obs']) if o == 'seen' and int(e) in name)
    return {s for s in {s for (_, s), c in n.items() if c >= 2} if not like(_letters(s))}


def _detail(kind: str, text: str, species: set[str]) -> str:
    d = {k: v for k, v in json.loads(text).items() if k in DETAIL[kind] and (not k.endswith('_species') or v in species)} if text else {}
    return json.dumps(d, ensure_ascii=False) if d else ''


def _found(t: dict[str, store.Table], info: dict, names: list[str], species: set[str]) -> list[str]:
    """Places in which the name of a person stands as words.  Species that are sure are no place: a player can be called Golem."""
    W = '|'.join(re.escape(n) for n in sorted({n.strip() for n in names if len(n.strip()) > 1}, key=len, reverse=True))
    if not W:
        return []
    r = re.compile(rf'(?<![^\W_])(?:{W})(?![^\W_])', re.I)
    sure = re.compile('|'.join(re.escape(json.dumps(s, ensure_ascii=False)) for s in species) or r'(?!)')          # as a whole value
    named = lambda q: bool(q) and q not in species and bool(r.search(sure.sub('', q)))
    out = [f'{n}.{c}' for n, x in t.items() for c, v in x.items() if v.dtype == object and any(named(str(q)) for q in set(v))]
    return out + ['hunt.json'] * named(json.dumps(info, ensure_ascii=False))


def share(t: dict[str, store.Table], info: dict, names: list[str] | None = None, points: bool = False) -> tuple[dict[str, store.Table], dict, dict[str, int]]:
    """-> (tables, content of hunt.json, how many rows of each table stay inside).

    ``names``: more names to search for; the ones under ``private`` in hunt.json are always used.  ``points``: also give health and mana in points."""
    names = [*(info.get('private') or {}).get('names', {}).values(), *(names or [])]
    if not names and any(not str(p).startswith('unknown-') for p in t['people']['person']):
        raise ValueError('hunt.json has no names of people under "private", so the result can not be searched for them')
    S, known = t['sources'], _species(t, names)
    good = S['source'][np.isin(S['kind'].astype(str), SOURCES)]
    out = {n: store.pick(x, np.isin(x['source'], good) if 'source' in x else np.ones(store.size(x), bool)) for n, x in t.items()}

    E = out['events'] = store.pick(out['events'], np.isin(out['events']['kind'].astype(str), list(DETAIL)))
    spells = spell_table()
    actions = {*spells, *areas()}                                    # a result can also be of a rune
    words = {'cast': spells, 'cooldown': spells, 'message': MESSAGES, 'result': actions, 'in_area': actions}
    E['name'] = np.array([n if k in NAMES or not n or n in words.get(k, ()) or k == 'cooldown' and re.fullmatch(r'icon \d+', n) else 'other'
                          for k, n in zip(E['kind'], E['name'])], object)
    E['detail'] = np.array([_detail(k, d, known) for k, d in zip(E['kind'], E['detail'])], object)

    C = out['counters']
    person = {int(e): p for e, p in zip(t['people']['entity'], t['people']['person'])}
    label = lambda p, n: n in known or p != 'battle list' and n.lower() in LABELS
    line = [p in PANELS and (e == e or label(p, n)) for p, n, e in zip(C['panel'], C['name'], C['entity'])]
    C = out['counters'] = store.pick(C, np.array(line, bool))
    C['name'] = np.array([n if e != e or n.lower() in LABELS else person.get(int(e), 'other') for n, e in zip(C['name'], C['entity'])], object)
    C['text'] = np.where((C['panel'] == 'cooldowns') | np.array([n.lower() in ('session', 'loot type') for n in C['name']], bool), C['text'], '')
    C = out['counters'] = store.pick(C, ~np.isnan(C['value']) | (C['text'] != '') | (C['panel'] == 'cooldowns'))

    out['people'] = {**out['people'], 'level': np.full(store.size(out['people']), np.nan)}
    own = out['people']['own_source']
    out['people']['own_source'] = np.where(np.isin(own, good), own, np.nan)
    if not points:
        out['vitals'] = {c: np.full(len(v), np.nan) if c in POINTS else v for c, v in out['vitals'].items()}
        out['vitals'] = store.pick(out['vitals'], ~np.isnan(out['vitals']['hp_pct']) | ~np.isnan(out['vitals']['mana_pct']))
    N = out['entities']
    used = np.concatenate([out[n][c].astype('f8') for n, c in ENTITY])
    N = out['entities'] = store.pick(N, np.isin(N['entity'], used))  # nothing that only a source that stays has seen
    sure = np.array([s in known for s in N['species']], bool)
    N['kind'] = np.where((N['kind'] == 'monster') & ~sure, 'unknown', N['kind'])
    N['species'] = np.where(sure, N['species'], '')

    about = {'anonymous': True, **{k: info[k] for k in INFO if k in info}}
    if where := _found(out, about, names, known):
        raise ValueError(f'the name of a person is still in {", ".join(where)}: nothing was written')
    check.hunt(out)
    return out, about, {n: store.size(t[n]) - store.size(out[n]) for n in T}


def export(folder: str, to: str, names: list[str] | None = None, kind: str | None = None) -> dict[str, int]:
    """A complete folder -> a folder for others.  A person decides it for each hunt: hunt.json must say ``"may_share": true``."""
    info = store.info(folder)
    if info.get('may_share') is not True:
        raise ValueError(f'{folder}: hunt.json does not say "may_share": true. A hunt goes out only after a person decided it.')
    t, about, lost = share(store.read_all(folder), info, names)
    store.write(to, t, about, kind)
    return lost
