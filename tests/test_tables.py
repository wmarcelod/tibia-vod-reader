"""Tables of a hunt: from invented readings with a known truth to files, arrays, checks and the part for others."""
import csv
import json
import os
import random
import re

import numpy as np
import pytest
from synthetic import AROUND, D, Hunt, K, file, frame, monster, write

from tibia_vod_reader import cli
from tibia_vod_reader.results import results, shape
from tibia_vod_reader.tables import check, hunt, load, reading, share, store
from tibia_vod_reader.tables.schema import NEVER, ROLES, T, markdown

DOC = os.path.join(os.path.dirname(__file__), '..', 'docs', 'TABLES.md')
SPELLS = ['exevo ulus tera', 'exevo fur tera', 'exevo tera hur', 'exori frigo', 'exura sio', 'exura vita']


def rows(t, **where):
    """Rows as dicts, null as None."""
    m = np.ones(store.size(t), bool)
    for c, v in where.items():
        m &= t[c] == v
    return [{c: None if x == '' or x != x else x for c, x in zip(t, r)} for r in zip(*(v[m].tolist() for v in t.values()))]


def make(tmp_path, *records, **k):
    t, info = hunt.convert([file(tmp_path, *records, **k)])
    check.hunt(t, info)
    return t


@pytest.fixture(scope='module')
def big(tmp_path_factory):
    """10 minutes with everything: chat, a hole, stops without the knight, two layouts."""
    p = tmp_path_factory.mktemp('big')
    h = Hunt(chat=True, gap=(100., 130.), hidden=(3, 7, 20), layouts=2)
    path = write(p / 'big.jsonl', h.rows())
    t, info = hunt.convert([path])
    return h, path, t, info


# -- content ----------------------------------------------------------------------------------------------------------------

def test_the_tables_hold_what_the_hunt_had(big):
    h, path, t, info = big
    assert check.hunt(t, info) == []
    R = h.rows()
    frames = [r for r in R if r['type'] == 'frame']
    assert int(t['frames']['client'].sum()) == int(t['frames']['view'].sum()) == len(frames)
    assert store.size(t['frames']) == 1200                           # also one row for each picture without the client
    assert store.size(t['positions']) == sum(len(f['creatures']) for f in frames)
    casts = [r for r in R if r['type'] == 'cast']
    assert len(rows(t['events'], kind='cast')) >= len(casts)         # the chat has those of the knight that the druid did not see
    assert [(p['person'], p['role'], p['party'], p['own_source'], p['level']) for p in rows(t['people'])] == \
        [('druid-1', 'druid', True, 1, 500), ('knight-1', 'knight', True, None, 500)]
    k = next(r for r in rows(t['positions'], entity=2) if r['t_ms'] == 5000)
    f = next(f for f in frames if f['t'] == 5.)
    assert (k['x'], k['y'], k['dx']) == (h.tile(h.way(5.)) + (f['creatures'][1]['x'],))
    assert info['party_size'] == 2 and info['complete'] and info['may_share'] is False and info['private']['names'] == {'1': D, '2': K}


def test_a_spell_in_the_chat_and_over_the_head_is_one_event(big):
    h, path, t, info = big
    gap = lambda x: 100 <= x < 130
    true = [k for k in h.rows() if k['type'] == 'chat' and k['who'] == K and not gap(k['t'] - .5)]
    mine = rows(t['events'], kind='cast', actor=2)
    assert len(mine) == len(true)
    assert {json.loads(m['detail'])['via'] for m in mine} == {'words', 'chat'}


def test_silence_has_three_kinds(big, tmp_path):
    h, path, t, info = big
    hv = load.Hunt(tables=t)
    at = np.array([50_000, 115_000])
    assert load.covered(hv, 1, 'attack', at).tolist() == [True, False]
    state = lambda e, c, ms: next((r['state'] for r in rows(t['coverage'], channel=c) if r['entity'] == e and r['t0_ms'] < ms <= r['t1_ms']), None)
    assert state(None, 'monsters', 115_000) == 'not_seen' == state(1, 'hp', 115_000)          # the game was not on the screen
    hidden = 1000 * (3 * h.cycle + 5)
    assert state(2, 'position', hidden) == 'not_seen' and state(2, 'attack', hidden) == 'read'   # out of view, but the chat has his words
    t, _ = hunt.convert([write(tmp_path / 'y.jsonl', Hunt(minutes=2, hidden=(3,)).rows())])
    assert state(2, 'attack', hidden) == 'not_seen'
    assert [state(2, c, 20_000) for c in ('position', 'attack', 'hp')] == ['read'] * 3
    assert not [r for r in rows(t['coverage']) if r['channel'] in ('use', 'amount')]           # nobody can say
    t = make(tmp_path, frame(0), {**frame(.5), 'self': {'hp_pct': None, 'mana_pct': 50., 'conf': .9}}, frame(1.))
    assert [(r['t0_ms'], r['t1_ms'], r['state']) for r in rows(t['coverage'], entity=1, channel='hp')] == [(0, 500, 'not_read'), (500, 1000, 'read')]


def test_a_first_look_counts_when_the_second_one_confirms_it(tmp_path):
    gone = lambda **k: monster(5, 1, 0, None, seen=False, **k)
    t = make(tmp_path, frame(0, [monster(5, 1, 0, 90.), monster(6, 2, 0, 50.)]), frame(.5, [gone(since=.5, fill='both')]), frame(1., [monster(5, 1, 1, 80.)]),
             frame(1.5, [gone(since=.5, fill='past')]), frame(2., [monster(7, 3, 0, 70., single=True, known=2.5)]), frame(2.5))
    P = [(p['t_ms'], p['entity'], p['obs'], p['hp_pct'], p['known_ms']) for p in rows(t['positions']) if p['entity'] > 99]
    assert P == [(0, 1000, 'seen', 90., 0), (0, 1001, 'seen', 50., 0), (500, 1000, 'bridged', None, 1000), (1000, 1000, 'seen', 80., 1000),
                 (2000, 1002, 'seen', 70., 2500)]                    # this file has times of its own, so a row without one was known at once
    t = make(tmp_path, frame(0, [monster(5, 1, 0, 90.), monster(6, 2, 0, 50.)]), frame(.5, [monster(5, 1, 0, None, seen=False)]), frame(1., [monster(5, 1, 1, 80.)]))
    assert [(p['t_ms'], p['entity'], p['known_ms']) for p in rows(t['positions']) if p['entity'] > 99] == \
        [(0, 1000, 1000), (0, 1001, NEVER), (500, 1000, 1000), (1000, 1000, 1000)]                # an older file


def test_bars_without_a_name_are_nobody(tmp_path):
    bar = lambda i, x, kind: {'id': i, 'name': None, 'kind': kind, 'x': x, 'y': 2, 'hp': 60., 'conf': .3, 'known': 9.}
    knight = {'id': 2, 'name': K, 'kind': 'player', 'x': 2, 'y': 0, 'hp': 90., 'conf': .9, 'cast_visible': True}
    t = make(tmp_path, *(frame(i / 2, [knight, bar(8, 4, 'player'), bar(9, -4, 'unknown')]) for i in range(4)))
    assert [p['person'][:-2] for p in rows(t['people'])] == ['player', 'player']
    assert [(e['kind'], e['species']) for e in rows(t['entities']) if e['entity'] > 99] == [('unknown', None)] * 2
    assert {p['entity'] for p in rows(t['positions'])} == {1, 2, 1000, 1001}


def test_a_time_that_the_reader_gives_is_used(tmp_path):
    words = {'type': 'cast', 't': 1., 'who': D, 'spell': 'exura vita', 'x': 0, 'y': 0, 'conf': .9}
    t = make(tmp_path, frame(0), frame(.5), frame(1.), {**words, 'known': 1.5, 't_before': .5}, frame(1.5), frame(9.), {**words, 't': 9., 't_before': None})
    assert [(e['lo_ms'], e['hi_ms'], e['known_ms']) for e in rows(t['events'])] == [(500, 1000, 1500), (6000, 9000, 9000)]
    t = make(tmp_path, frame(0), frame(.5), frame(1.), words, frame(1.5))                      # an older reader: words count from the second picture
    assert [(e['lo_ms'], e['hi_ms'], e['known_ms']) for e in rows(t['events'])] == [(500, 1000, 1500)]


def test_places_are_compared_only_inside_a_segment(tmp_path):
    at = lambda t, x, z=7, **k: {**frame(t, **k), 'position': {'x': x, 'y': 100, 'z': z, 'conf': .9, 'error': 1}, 'track': {'x': x - 1000, 'y': 0}}
    lost = {**frame(1.), 'track': {'x': 2, 'y': 0}}
    t = make(tmp_path, at(0, 1000), at(.5, 1001), lost, at(1.5, 1003), at(2., 1050), at(2.5, 1050, 8), {'type': 'cut', 't': 3., 'conf': .9, 'why': ['place']}, at(3., 1051, 8),
             {'type': 'gap', 't': 3.5, 'end': 9., 'reason': 'other scene'}, at(9.5, 1051, 8), at(10., 1051, 8, repeated=True), at(10.5, 1051, 8, floor=True))
    F = [(f['t_ms'], f['x'], f['place'], f['segment']) for f in rows(t['frames'], client=True)]
    assert F[:4] == [(0, 1000, 'map', 0), (500, 1001, 'map', 0), (1000, 1002, 'carried', 0), (1500, 1003, 'map', 0)]
    assert [s for *_, s in F[4:]] == [1, 2, 3, 4, 4, 5] and F[8][1] is None
    assert [e['kind'] for e in rows(t['events'])] == ['cut']


def test_all_new_records_have_a_place(tmp_path):
    me = {'hp': 700, 'hp_max': 1000, 'hp_pct': 70., 'hp_conf': .9, 'mana': None, 'mana_max': None, 'mana_pct': 40., 'mana_conf': .3, 'conf': .3}
    knight = {'id': 2, 'name': K, 'kind': 'player', 'x': 2, 'y': 0, 'hp': 90., 'conf': .9, 'cast_visible': True}
    F = [frame(i / 2, [monster(5, 1, 0, 90. - i), knight], self=me, cast_visible=True, position={'x': 500, 'y': 600, 'z': 7, 'conf': .9, 'error': 2},
               party_list=[{'name': K, 'hp': 90., 'mana': 20., 'conf': .9}]) for i in range(9)]
    new = [{'type': 'member', 't': 1., 'name': K, 'damage': 1000, 'healing': None, 'balance': -50, 'conf': .9, 'known': 4.},
           {'type': 'log', 't': 1., 'time': '17:02', 'kind': 'hit', 'who': 'a cave rat', 'by': 'You', 'value': 321, 'unit': 'hitpoints', 'what': None, 'conf': .9},
           {'type': 'log', 't': 1., 'time': '17:02', 'kind': 'heal', 'who': K, 'by': 'you', 'value': 50, 'unit': 'hitpoints', 'what': None, 'conf': .9},
           {'type': 'log', 't': 1., 'time': '17:02', 'kind': 'loot', 'who': None, 'by': 'Cave Rat', 'value': None, 'unit': None, 'what': '2 gold coins', 'conf': .9},
           {'type': 'log', 't': 1., 'time': '17:02', 'kind': 'xp', 'who': 'You', 'by': None, 'value': 99, 'unit': 'experience points', 'what': None, 'conf': .9},
           {'type': 'use', 't': 1.5, 'item': 'great mana potion', 'left': 10, 'count': 1, 'conf': .9},
           {'type': 'log', 't': 2., 'time': '17:02', 'kind': 'use', 'who': 'You', 'by': None, 'value': 1, 'unit': None, 'what': 'great mana potion', 'conf': .9},
           {'type': 'log', 't': 4., 'time': '17:02', 'kind': 'use', 'who': 'You', 'by': None, 'value': 95, 'unit': None, 'what': 'mana potions', 'conf': .9},
           {'type': 'chat', 't': 1., 'time': '17:02', 'who': None, 'level': None, 'text': 'Loot of a cave rat: 2 gold coins', 'conf': .9},
           {'type': 'chat', 't': 3., 'time': '17:02', 'who': None, 'level': None, 'text': 'Welcome', 'conf': .9},
           {'type': 'message', 't': 2., 'text': 'You are exhausted.', 'kind': 'exhausted', 'conf': .9},
           {'type': 'number', 't': 2., 'at': [1.1, -.4], 'value': 321, 'color': 'orange', 'kind': 'fire', 'seen': 4, 'conf': .9, 'known': 3.1},
           {'type': 'target', 't': 2., 'id': 5, 'via': 'frame', 'conf': .9}, {'type': 'target', 't': 3., 'id': None, 'via': 'frame', 'conf': .9},
           {'type': 'attacker', 't': 2., 'id': 5, 'conf': .9}, {'type': 'clock', 't': 2., 'client': '17:02'}, {'type': 'unheard of', 't': 2.},
           {'type': 'cast', 't': 4., 'who': D, 'spell': 'exura vita', 'x': 0, 'y': 0, 'conf': .9}]
    path = file(tmp_path, *sorted(F + new, key=lambda r: r['t']))
    L = [json.loads(k) for k in open(path, encoding='utf-8')]
    L[1]['monsters'] = ['Cave Rat']
    t, info = hunt.convert([write(tmp_path / 'y.jsonl', L)])
    assert check.hunt(t, info) == []
    E = {(e['kind'], e['t_ms']): {**e, 'detail': json.loads(e['detail'] or '{}')} for e in rows(t['events'])}
    kinds = {k: v for (k, _), v in E.items()}
    assert (kinds['hit']['actor'], kinds['hit']['target'], kinds['hit']['value'], kinds['hit']['detail']['target_species']) == (1, None, 321, 'Cave Rat')
    assert (kinds['heal']['actor'], kinds['heal']['target']) == (1, 2) and kinds['xp']['target'] == 1 and kinds['loot']['name'] == '2 gold coins'
    assert (kinds['loot']['actor'], kinds['loot']['detail']['target_species']) == (None, 'Cave Rat')
    assert [(e['name'], e['value'], json.loads(e['detail'])['left']) for e in rows(t['events'], kind='use')] == [('great mana potion', 1, 10), ('mana potions', 1, 95)]
    assert info['left_out'] == {'record unheard of': 1, 'uses that the centre message has too': 1, 'chat lines without a speaker and without a meaning': 1}
    n = kinds['number']
    assert (n['lo_ms'], n['hi_ms'], n['known_ms'], n['x'], n['name'], n['value']) == (1500, 2000, 3100, None, 'fire', 321)
    assert n['detail'] == {'right': 1.1, 'down': -.4, 'color': 'orange', 'seen': 4}
    assert {c['known_ms'] for c in rows(t['counters'], panel='Party Hunt')} == {4000}
    assert [(e['actor'], e['target'], json.loads(e['detail']).get('none')) for e in rows(t['events'], kind='target')] == [(1, 1000, None), (1, None, True)]
    assert (kinds['attacker']['actor'], kinds['attacker']['target']) == (1000, 1) and kinds['message']['name'] == 'exhausted'
    C = [(c['panel'], c['name'], c['entity'], c['value'], c['text']) for c in rows(t['counters'])]
    assert ('Party Hunt', 'damage', 2, 1000, None) in C and ('Party Hunt', 'balance', 2, -50, None) in C and ('clock', 'client', None, None, '17:02') in C
    assert not [c for c in C if c[1] == 'healing']                   # it was not read
    V = [(v['hp'], v['mana_pct'], v['conf']) for v in rows(t['vitals'], via='own_bar')][:2]
    assert V[0] == (700, None, pytest.approx(.9)) and V[1] == (None, 40., pytest.approx(.3))
    assert {f['place_err'] for f in rows(t['frames'])} == {1}
    assert not [r for r in rows(t['coverage'], entity=1, channel='mana') if r['state'] == 'read']


def test_what_an_action_did_is_one_row_and_one_for_each_creature(tmp_path):
    knight = {'id': 2, 'name': K, 'kind': 'player', 'x': 2, 'y': 0, 'hp': 60., 'conf': .9}
    place = {'x': 500, 'y': 600, 'z': 7, 'conf': .9, 'error': 1}
    F = [frame(i / 2, [monster(5, 2, 0, 90. - i), monster(6, 4, 1, 50.), knight], position=place) for i in range(9)]
    on = lambda i, x, y, **k: {'id': i, 'x': x, 'y': y, 'hp0': 89., 'hp1': 88., 'value': None, 'by': None, **k}
    wave = {'type': 'result', 't': 1., 'who': D, 'spell': 'exevo tera hur', 'target': None, 'dir': 'e', 'dir_conf': .9, 'tiles': sorted(map(list, shape('exevo tera hur', 'e'))),
            'in_area': 2, 'struck': 1, 'damage': None, 'conf': .8, 'known': 2.1, 'on': [on(5, 2, 0, by='bar', value=120, shared=True), on(6, 4, 1), on(77, 5, 0)], 'shared': True}
    rune = {**wave, 't': 2., 'spell': 'avalanche rune', 'target': 5, 'dir': None, 'tiles': sorted([x + 2, y] for x, y in shape('avalanche rune')), 'on': [], 'known': 3.1}
    heal = {**wave, 't': 3., 'spell': f'exura sio "{K}"', 'target': K, 'tiles': None, 'dir': None, 'in_area': 1, 'on': [{**on(2, 2, 0, by='bar', name=K), 'hp0': 60., 'hp1': 95.}], 'known': 4.}
    lost = {k: v for k, v in {**wave, 't': 4., 'tiles': None, 'dir': None, 'in_area': None, 'struck': None, 'on': None, 'known': 4.}.items() if k != 'shared'}
    words = [{'type': 'cast', 't': r['t'], 'who': D, 'spell': r['spell'], 'x': 0, 'y': 0, 'conf': .9, 't_before': r['t'] - .7} for r in (wave, heal, lost)]
    t, info = hunt.convert([file(tmp_path, *sorted([*F, *words, wave, rune, heal, lost], key=lambda r: r['t']))])
    assert check.hunt(t, info) == [] and info['left_out'] == {'result: creature that is in no picture': 1}
    R = [{**r, 'detail': json.loads(r['detail'] or '{}')} for r in rows(t['events'], kind='result')]
    casts = {r['t_ms']: r for r in rows(t['events'], kind='cast')}
    assert [(r['name'], r['group'], r['target'], r['value'], r['x'], r['y'], r['hi_ms'], r['known_ms'], r['origin']) for r in R] == [
        ('exevo tera hur', 'attack', None, 2, 500, 600, 1000, 2100, 'derived'), ('avalanche rune', 'attack', 1000, 2, 502, 600, 2000, 3100, 'derived'),
        ('exura sio', 'healing', 2, 1, None, None, 3000, 4000, 'derived'), ('exevo tera hur', 'attack', None, None, None, None, 4000, 4000, 'derived')]
    assert R[0]['detail'] == {'dx': 0, 'dy': 0, 'dir': 'e', 'dir_conf': .9, 'struck': 1, 'shared': True} and R[3]['detail'] == {'dir_conf': .9}
    assert all((r['actor'], r['lo_ms']) == (1, casts[r['t_ms']]['lo_ms']) for r in (R[0], R[2], R[3])) and R[1]['lo_ms'] == 1500
    A = [(r['name'], r['target'], r['value'], r['x'], r['y'], json.loads(r['detail'])) for r in rows(t['events'], kind='in_area')]
    assert A == [('exevo tera hur', 1000, 120, 502, 600, {'dx': 2, 'dy': 0, 'hp0': 89., 'hp1': 88., 'by': 'bar', 'shared': True}),
                 ('exevo tera hur', 1001, None, 504, 601, {'dx': 4, 'dy': 1, 'hp0': 89., 'hp1': 88.}),
                 ('exura sio', 2, None, 502, 600, {'dx': 2, 'dy': 0, 'hp0': 60., 'hp1': 95., 'by': 'bar'})]


def test_the_results_of_a_hunt_are_all_in_the_tables(tmp_path):
    R = Hunt(minutes=3).rows()
    did = results(R, D)
    t, info = hunt.convert([write(tmp_path / 'x.jsonl', [*R[:-1], *did, R[-1]])])
    assert check.hunt(t, info) == [] and not any('result' in k for k in info['left_out'])
    E = rows(t['events'], kind='result')
    assert len(E) == len(did) > 100 and len(rows(t['events'], kind='in_area')) == sum(len(r['on'] or ()) for r in did) > 200
    of = {(r['hi_ms'], r['actor'], r['name']): r for r in E}
    n = 0
    for r in did:
        e = of[round(1000 * r['t']), 1 if r['who'] == D else 2, r['spell'].split(' "')[0]]
        d = json.loads(e['detail'] or '{}')
        assert (e['value'], d.get('struck')) == (r['in_area'], r['struck'])
        if r['tiles']:                                               # the tiles come back from the middle, the name and the side
            assert [[x + d['dx'], y + d['dy']] for x, y in shape(e['name'], d.get('dir'), d.get('wide', False))] == r['tiles']
            n += 1
    assert n > 60


def test_a_walk_is_a_row(tmp_path):
    walked = {'from': [3, 0], 'to': [4, 1], 't': .5}
    t = make(tmp_path, frame(0, [monster(5, 3, 0, 90.)]), frame(.5, [monster(5, 3, 0, 90.)]), frame(1., [monster(5, 3, 0, None, seen=False, since=.5, fill='both', known=1.5)]),
             {**frame(1.5, [monster(5, 3, 1, 80., moved=walked)], position={'x': 500, 'y': 600, 'z': 7, 'conf': .9, 'error': 1}), 'track': {'x': 1, 'y': 0}})
    e, = rows(t['events'], kind='step')
    assert (e['actor'], e['lo_ms'], e['hi_ms'], e['known_ms'], e['x'], e['y'], json.loads(e['detail'])) == (1000, 500, 1500, 1500, 503, 601, {'dx': 1, 'dy': 1})


def test_people_get_the_same_numbers_in_every_run(tmp_path):
    """The order comes from the party list, not from the order of a set, which changes from one run of Python to the next."""
    party = [f'{a} {b}' for a in ('Red', 'Blue', 'Old') for b in ('Knight', 'Druid', 'Monk')]
    rows = [{'type': 'meta', 't': 0., 'format': 2, 'fps': 2., 'start': 0., 'end': 10.}, {'type': 'layout', 't': 0., 'end': 10., 'me': None, 'players': [], 'monsters': []}]
    rows += [{**frame(t / 2), 'party_list': [{'name': n, 'hp': 100, 'mana': 100, 'conf': 1.} for n in party]} for t in range(20)]
    assert reading.names(reading.load(write(tmp_path / 'p.jsonl', rows)))[1] == party


def test_a_reading_that_was_stopped_and_a_file_of_something_else(tmp_path):
    p = tmp_path / 'x.jsonl'
    text = open(file(tmp_path, *(frame(i / 2) for i in range(10))), encoding='utf-8').read().split('\n')
    p.write_text('\n'.join(text[:-2]) + '\n{"type":"fra', encoding='utf-8')
    t, info = hunt.convert([str(p)])
    assert info['complete'] is False and store.size(t['frames']) == 10
    p.write_text('hello\n{}\n', encoding='utf-8')
    with pytest.raises(ValueError, match='line 1'):
        hunt.convert([str(p)])


# -- files ------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('kind', store.KINDS)
def test_a_folder_gives_the_same_tables_back(big, tmp_path, kind):
    if kind == 'parquet':
        pytest.importorskip('pyarrow')
    h, path, t, info = big
    store.write(str(tmp_path / 'a'), t, info, kind)
    b = store.read_all(str(tmp_path / 'a'))
    for n in T:
        for c in t[n]:
            assert t[n][c].dtype == b[n][c].dtype, (n, c)
            if t[n][c].dtype == object:
                assert (t[n][c] == b[n][c]).all(), (n, c)
            else:
                np.testing.assert_allclose(b[n][c].astype('f8'), t[n][c].astype('f8'), rtol=1e-5, err_msg=f'{n}.{c}')
    assert check.folder(str(tmp_path / 'a')) == []
    assert list(store.read(str(tmp_path / 'a'), 'events', ('kind', 't_ms'))) == ['kind', 't_ms']


def test_without_pyarrow_everything_goes_on_with_csv(big, tmp_path, monkeypatch, capsys):
    h, path, t, info = big
    monkeypatch.setitem(__import__('sys').modules, 'pyarrow', None)
    monkeypatch.setitem(__import__('sys').modules, 'pyarrow.parquet', None)
    assert cli.main(['tables', path, '-o', str(tmp_path / 'a')]) == 0
    out = capsys.readouterr()
    assert out.out.strip() == str(tmp_path / 'a') and 'pyarrow is not installed' in out.err
    assert sorted(os.listdir(tmp_path / 'a')) == sorted([*(f'{n}.csv' for n in T), 'hunt.json'])
    with open(tmp_path / 'a' / 'positions.csv', encoding='utf-8', newline='') as f:
        r = list(csv.DictReader(f))
    assert len(r) == store.size(t['positions']) and r[0]['facing'] == '' and r[0]['x'].isdigit()
    with pytest.raises(ValueError, match='pyarrow'):
        store.write(str(tmp_path / 'b'), t, info, 'parquet')


def test_a_folder_is_never_mixed(big, tmp_path):
    h, path, t, info = big
    a = str(tmp_path / 'a')
    store.write(a, t, info, 'csv')
    i = json.loads((tmp_path / 'a' / 'hunt.json').read_text(encoding='utf-8'))
    i['day'] = 'A'
    (tmp_path / 'a' / 'hunt.json').write_text(json.dumps(i), encoding='utf-8')
    store.write(a, t, info, 'csv')
    assert (store.info(a)['revision'], store.info(a)['day']) == (2, 'A')                       # what a person wrote stays
    with pytest.raises(ValueError, match='another hunt'):
        store.write(a, t, {**info, 'hunt': 'h-other'}, 'csv')
    (tmp_path / 'a' / 'people.csv').write_text('changed', encoding='utf-8')
    with pytest.raises(ValueError, match='people: the file is missing or was changed'):
        check.folder(a)
    os.remove(tmp_path / 'a' / 'hunt.json')
    with pytest.raises(ValueError, match='files of something else'):
        store.write(a, t, info, 'csv')
    with pytest.raises(ValueError, match='no hunt.json'):
        store.info(a)


# -- no look into the future ------------------------------------------------------------------------------------------------

def test_rows_and_inputs_do_not_change_when_the_video_goes_on(big, tmp_path):
    """Cut the file at any time: what was known then must be the same as in the whole file."""
    h, path, t, info = big
    R = h.rows()
    whole = load.Hunt(tables=t)
    rnd = random.Random(4)
    keep = {'positions': None, 'vitals': None, 'counters': None, 'events': 'event'}
    known = lambda t, n, end: sorted(str({k: v for k, v in r.items() if k != keep[n]}) for r in rows(store.pick(t[n], t[n]['known_ms'] <= end)))
    for cut in [100., 130., *(rnd.randrange(20, 1190) / 2 for _ in range(3)), *(rnd.uniform(10, 595) for _ in range(4))]:
        part = [{**k, 'end': min(k['end'], cut)} if k['type'] in ('gap', 'layout') else k for k in R if k['t'] <= cut and k['type'] != 'summary']
        q, _ = hunt.convert([write(tmp_path / 'cut.jsonl', part)])
        end = int(1000 * cut)
        for n in keep:
            assert known(q, n, end) == known(t, n, end), (cut, n)
        at = np.append(np.arange(max(0, end - 20_000), end, 250), end)
        a, b = load.inputs(load.Hunt(tables=q), at, 1, SPELLS), load.inputs(whole, at, 1, SPELLS)
        for k in a:
            np.testing.assert_array_equal(a[k], b[k], err_msg=f'{cut} {k}')
        looked = at[at < q['frames']['t_ms'].max() - 1000]           # a state is known with the next picture, in the party list one second later
        for e, c in {(r['entity'], r['channel']) for r in rows(t['coverage'])}:
            np.testing.assert_array_equal(load.covered(load.Hunt(tables=q), e, c, looked), load.covered(whole, e, c, looked), err_msg=f'{cut} {e} {c}')


def test_inputs_against_a_slow_and_simple_way(big):
    h, path, t, info = big
    hv = load.Hunt(tables=t)
    rnd = np.random.default_rng(1)
    at = np.sort(rnd.integers(0, 600_000, 60))
    X = load.inputs(hv, at, 1, SPELLS)
    P = rows(t['positions'], obs='seen')
    seg = {f['frame']: f['segment'] for f in rows(t['frames'])}
    casts = rows(t['events'], kind='cast', actor=1)
    for i, now in enumerate(at.tolist()):
        new: dict = {}
        for p in P:
            if p['known_ms'] <= now and now - p['t_ms'] <= load.HOLD and (p['entity'] not in new or p['t_ms'] > new[p['entity']]['t_ms']):
                new[p['entity']] = p
        me = new.pop(1, None)
        assert X['me'][i, 1] == (me is not None)
        near = {e: (p['x'] - me['x'], p['y'] - me['y'], p['hp_pct'], (now - p['t_ms']) / 1000) for e, p in new.items() if me and seg[p['frame']] == seg[me['frame']]}
        assert X['count'][i] == sum(e > 99 for e in near)
        got = sorted(tuple(np.round(r[:4], 3).tolist()) for r in X['monsters'][i] if r[4])
        assert got == sorted(tuple(np.round(np.array(v, 'f4'), 3).tolist()) for e, v in near.items() if e > 99)
        assert X['people'][i, 0, 4] == (2 in near) and (2 not in near or X['people'][i, 0, :2].tolist() == list(near[2][:2]))
        for j, w in enumerate(SPELLS):
            last = max((c['t_ms'] for c in casts if c['name'] == w and c['known_ms'] <= now), default=None)
            assert X['since'][i, j] == pytest.approx(min(60., (now - last) / 1000) if last is not None else 60., abs=.002)
    assert len(AROUND) <= X['count'].max() <= 2 * len(AROUND)


def test_labels_know_what_nobody_saw(big):
    h, path, t, info = big
    hv = load.Hunt(tables=t)
    at = np.arange(0, 599_000, 500)
    Y = load.labels(hv, at, 1, 1000, SPELLS)
    casts = {(c['hi_ms'], c['name']) for c in rows(t['events'], kind='cast', actor=1) if c['group'] == 'attack'}
    hole = lambda a, b: a < 130_000 and b > 99_500                   # the words of the first picture after the hole can be older than it
    for i, now in enumerate(at.tolist()):
        inside = [w for ms, w in sorted(casts) if now < ms <= now + 1000]
        if Y['attack_ok'][i]:
            assert not hole(now, now + 1000) and Y['attack'][i] == (SPELLS.index(inside[0]) + 1 if inside else 0), now
        else:
            assert Y['attack'][i] == 0 and hole(now, now + 1000), now
    assert Y['attack_ok'].mean() > .9 and (Y['attack'] > 0).sum() > 100
    only = load.labels(hv, at, 1, 1000, SPELLS[:1])                  # a spell that is not in the list is no "nothing"
    assert only['attack_ok'].sum() < Y['attack_ok'].sum() and set(only['attack'].tolist()) == {0, 1}
    with pytest.raises(ValueError, match='use a longer one'):
        load.labels(hv, at, 1, 200, SPELLS)
    assert load.labels(hv, at, 1, 1000, SPELLS)['step'].any()


def test_nothing_goes_over_a_cut(tmp_path):
    words = {'type': 'cast', 'who': D, 'spell': 'exevo tera hur', 'x': 0, 'y': 0, 'conf': .9, 'seen': 3}
    F = [frame(i / 2, [monster(5, 1, 0, 90.)] if i < 10 else []) for i in range(40)]
    t = make(tmp_path, *sorted([*F, {**words, 't': 3.}, {'type': 'cut', 't': 5., 'conf': .9, 'why': ['place']}], key=lambda r: r['t']))
    h = load.Hunt(tables=t)
    X = load.inputs(h, np.array([4900, 5000, 5400]), 1, ['exevo tera hur'])
    assert X['count'].tolist() == [1, 0, 0] and X['since'][:, 0].tolist() == [pytest.approx(2.15), 60., 60.]
    assert X['history'][0] > 4 and X['history'][2] < .5
    Y = load.labels(h, np.array([3500, 4200, 5000]), 1, 1000, ['exevo tera hur'])
    assert Y['attack_ok'].tolist() == [True, False, True]


# -- two screens ------------------------------------------------------------------------------------------------------------

def knights_file(h: Hunt, late: float) -> list[dict]:
    """The same hunt on the screen of the knight, whose video begins ``late`` seconds earlier.  He shows one of two healing spells of the druid."""
    out = [{'type': 'meta', 't': 0., 'format': 2, 'fps': 2, 'start': 0., 'end': h.minutes * 60 + late},
           {'type': 'layout', 't': 0., 'end': 1e6, 'me': K, 'players': [D, K], 'monsters': [], 'scale': [1., 1.], 'available': {}}]
    n = 0
    for r in h.rows():
        t = r['t'] + late
        if r['type'] == 'frame' and len(r['creatures']) > 1 and r['creatures'][1]['name'] == K:
            k = r['creatures'][1]
            out.append(frame(t, [{'id': 1, 'name': K, 'kind': 'player', 'x': 0, 'y': 0, 'hp': 90., 'conf': .9},
                                 {'id': 2, 'name': D, 'kind': 'player', 'x': -k['x'], 'y': -k['y'], 'hp': 100., 'conf': .9}],
                             position={'x': r['position']['x'] + k['x'], 'y': r['position']['y'] + k['y'], 'z': 7, 'conf': .9, 'error': 1}))
        elif r['type'] == 'cast':
            n += r['who'] == D and 'sio' in r['spell']
            if r['who'] == K or 'sio' not in r['spell'] or n % 2:
                out.append({**r, 't': t})
    return [*out, {'type': 'clock', 't': 60 + late, 'client': '20:01'}, {'type': 'summary', 't': h.minutes * 60 + late}]


def test_two_screens_get_one_clock(tmp_path):
    h = Hunt(minutes=5)
    a = write(tmp_path / 'a.jsonl', [*h.rows()[:-1], {'type': 'clock', 't': 60., 'client': '20:01'}, h.rows()[-1]])
    b = write(tmp_path / 'b.jsonl', knights_file(h, 7.))
    said = []
    for offset in -7., -6.2, None:                                   # right, a little wrong, not given: then from the clock of the chat
        t, info = hunt.convert([a, b], offset, say=said.append)
        S = rows(t['sources'])
        assert abs(S[1]['offset_ms'] + 7000) <= S[1]['offset_err_ms'] <= 250 and S[0]['offset_ms'] == 0
        assert check.hunt(t, info) == []
    assert 'in 100% of' in said[0]
    assert [(p['person'], p['own_source']) for p in rows(t['people'])] == [('druid-1', 1), ('knight-1', 2)]
    assert len(np.unique(t['frames']['frame'])) == store.size(t['frames'])
    miss = {(r['source'], r['entity'], r['channel']): r['miss'] for r in rows(t['coverage'], state='read') if r['miss'] is not None}
    assert .3 < miss[2, 1, 'healing'] < .6 and miss[2, 1, 'attack'] < .05                      # his screen lost every second one
    v = load.Hunt(tables=t)
    assert (v.source(1), v.source(2)) == (1, 2)
    with pytest.raises(ValueError, match='do not agree'):
        hunt.convert([a, b], 23.)
    c = write(tmp_path / 'c.jsonl', [r for r in knights_file(h, 7.) if r['type'] != 'clock'])
    with pytest.raises(ValueError, match='--offset'):
        hunt.convert([a, c])
    with pytest.raises(ValueError, match='same file'):
        hunt.convert([a, a], 0.)


# -- rules ------------------------------------------------------------------------------------------------------------------

def broken(t, name, column, row, value):
    x = {n: {c: v.copy() for c, v in q.items()} for n, q in t.items()}
    x[name][column][row] = value
    return x


@pytest.mark.parametrize('name, column, value, what', [
    ('positions', 'known_ms', -5, 'known before'), ('positions', 'entity', 77_777, 'not in entities'), ('positions', 'hp_pct', 140, 'range'),
    ('positions', 'dx', 5, 'plus dx'), ('positions', 'frame', 9_999_999, 'not in frames'), ('events', 'lo_ms', 9_000_000, 'between'),
    ('events', 'detail', '[1]', 'JSON'), ('events', 't_ms', -90_000, 'outside of its source'), ('coverage', 'state', 'maybe', 'schema'),
    ('coverage', 't1_ms', 0, 'not after the start'), ('entities', 'entity', 500, 'between the people'), ('frames', 'x', 5, 'jump'), ('sources', 'kind', '', 'empty'),
    ('events', 'event', 2, 'twice'), ('people', 'own_source', 9, 'not in sources')])
def test_a_broken_table_stops(big, name, column, value, what):
    with pytest.raises(ValueError, match=what):
        check.hunt(broken(big[2], name, column, 0, value))


def test_missing_columns_and_overlaps_stop(big):
    t = big[2]
    with pytest.raises(ValueError, match='people: the table or one of its columns is missing'):
        check.hunt({**t, 'people': {'entity': t['people']['entity']}})
    twice = {c: np.r_[v, v[:1]] for c, v in t['coverage'].items()}
    with pytest.raises(ValueError, match='overlap'):
        check.hunt({**t, 'coverage': twice})
    with pytest.raises(ValueError, match='must not be null'):
        store.table('events', [{'event': 1}])


def test_splits_keep_days_and_people_apart(big):
    t, info = big[2], big[3]
    info = {**info, 'people': 'data set'}

    def one(name, day, knight='knight-1', druid='druid-1'):
        x = {**t, 'people': {**t['people'], 'person': np.array([druid, knight], object)}}
        return load.Hunt(tables=x, info={**info, 'hunt': name, 'day': day})
    H = {'a': one('a', 'mon'), 'b': one('b', 'mon'), 'c': one('c', 'tue', 'knight-2', 'druid-2')}
    S = lambda **k: [{'hunt': h, 'role': '', 'side': s} for h, s in k.items()]
    notes = check.splits(H, S(a='train', b='train', c='test'), least=50)
    assert any('gives 100% of the train casts' in n for n in notes)
    assert check.splits(H, S(a='train', b='train', c='test'), 'new_person', 50)
    with pytest.raises(ValueError, match='the day mon is in test and in train'):
        check.splits(H, S(a='train', b='test'), least=50)
    H['d'] = one('d', 'wed')
    with pytest.raises(ValueError, match='druid-1 is in train'):
        check.splits(H, S(a='train', d='test'), 'new_person', 50)
    check.splits(H, S(a='train', d='test'), 'new_day', 50)
    with pytest.raises(ValueError, match='only .* casts in test'):
        check.splits(H, S(a='train', d='test'), least=100_000)
    with pytest.raises(ValueError, match='no "day"'):
        check.splits({'a': one('a', None)}, S(a='train'))
    with pytest.raises(ValueError, match='one hunt only'):
        check.splits({'a': load.Hunt(tables=t, info={**big[3], 'day': 'x'})}, S(a='train'))
    with pytest.raises(ValueError, match='2 times'):
        check.splits({'a': H['a'], 'e': H['a']}, S(a='train', e='train'), least=1)


# -- for others -------------------------------------------------------------------------------------------------------------

def text_of(folder) -> str:
    out = []
    for f in sorted(os.listdir(folder)):
        if f.endswith('.parquet'):
            out += [str(v) for c in store.read(folder, f[:-8]).values() for v in set(c.tolist())]
        else:
            out.append(open(os.path.join(folder, f), encoding='utf-8').read())
    return '\n'.join(out)


def test_no_name_goes_out(tmp_path, capsys):
    """Names stand in labels, in the battle list, in chat, in the log and in a creature that the reader took for a monster."""
    X = 'Some Stranger'
    F = [frame(i / 2, [monster(5, 1, 0, 90.), monster(6, 2, 0, 90.), {**monster(7, 3, 0, 50.), 'name': X}, {**monster(8, 4, 0, 50.), 'kind': 'unknown', 'name': 'Some Kni'}],
               battle_list=[{'name': K, 'hp': 50., 'conf': .9}, {'name': 'Cave Rat', 'hp': 40., 'conf': .9}, {'name': X, 'hp': 40., 'conf': .9}],
               self={'hp': 7654, 'hp_max': 8000, 'hp_pct': 95.7, 'mana': 1, 'mana_max': 2, 'mana_pct': 50., 'conf': .9}) for i in range(9)]
    new = [{'type': 'chat', 't': 1., 'time': '17:02', 'who': K, 'level': 777, 'text': 'my name is Bob', 'conf': .9},
           {'type': 'member', 't': 1., 'name': K, 'damage': 1000, 'healing': 1, 'balance': 2, 'conf': .9}, {'type': 'clock', 't': 1., 'client': '17:02'},
           {'type': 'panel', 't': 1., 'panel': 'Party Hunt', 'values': [{'label': K, 'value': 5, 'conf': .9}, {'label': 'Loot', 'value': 5, 'conf': .9}]},
           {'type': 'panel', 't': 1., 'panel': 'Skills', 'values': [{'label': 'Magic Level', 'value': 131, 'conf': .9}]},
           {'type': 'log', 't': 1., 'time': '17:02', 'kind': 'hit', 'who': X, 'by': K, 'value': 5, 'unit': 'hitpoints', 'what': None, 'conf': .9},
           {'type': 'message', 't': 1., 'text': f'{X} is here', 'kind': 'other', 'conf': .9},
           *({'type': 'result', 't': 2., 'who': D, 'spell': w, 'target': X, 'dir': None, 'tiles': None, 'in_area': 1, 'struck': 1, 'damage': None, 'conf': .9, 'known': 3.,
              'on': [{'id': 7, 'x': 3, 'y': 0, 'hp0': 50., 'hp1': 40., 'value': None, 'by': 'bar'}]} for w in ('avalanche rune', f'exura sio "{X}"', f'{X} rune')),
           *({'type': 'cast', 't': t, 'who': K, 'spell': w, 'x': 1, 'y': 0, 'conf': .9} for t, w in ((1., 'exori gran'), (2., f'exura sio "{X}"'), (3., f'hello {X}')))]
    path = file(tmp_path, *sorted(F + new, key=lambda r: r['t']))
    out = str(tmp_path / 'o')
    assert cli.main(['tables', path, '-o', out, '--anonymous', '--role', f'{K}=knight']) == 0
    text = text_of(out) + capsys.readouterr().err
    for word in 'Some', 'Bob', '17:02', '777', '7654', '131', 'hello', 'Stranger', 'private', 'x.jsonl':
        assert word not in text, word
    t = store.read_all(out)
    assert check.folder(out) == [] and [e['name'] for e in rows(t['events'], kind='cast')] == ['exori gran', 'exura sio', 'other']
    assert [(e['kind'], e['species']) for e in rows(t['entities']) if e['entity'] > 99] == [('monster', 'Cave Rat')] * 2 + [('unknown', None)] * 2
    assert [[e['name'] for e in rows(t['events'], kind=k)] for k in ('result', 'in_area')] == [['avalanche rune', 'exura sio', 'other']] * 2
    assert not rows(t['events'], kind='say') and [e['name'] for e in rows(t['events'], kind='message')] == ['other']
    C = {(c['panel'], c['name'], c['entity']) for c in rows(t['counters'])}
    assert C == {('Party Hunt', 'damage', 2), ('Party Hunt', 'healing', 2), ('Party Hunt', 'balance', 2), ('Party Hunt', 'knight-1', 2), ('Party Hunt', 'Loot', None),
                 ('battle list', 'knight-1', 2), ('battle list', 'Cave Rat', None)}
    assert {round(v['hp_pct'], 1) for v in rows(t['vitals'], via='own_bar')} == {95.7} and np.isnan(t['vitals']['hp']).all()


def test_a_name_that_is_left_stops_everything(big, tmp_path):
    t, info = big[2], big[3]
    x = {**t, 'entities': {**t['entities'], 'species': np.where(t['entities']['kind'] == 'monster', f'Old {K}', '').astype(object)}}
    assert set(share.share(x, info)[0]['entities']['species']) == {''}       # a species that is called like the player does not go out, also with two of them in one picture
    wrong = K.replace('o', '0').replace('l', 'i')                    # a player who was taken for monsters and read with wrong letters
    x['entities']['species'] = np.where(t['entities']['kind'] == 'monster', wrong, '').astype(object)
    assert set(share.share(x, info)[0]['entities']['species']) == {''}
    events = {**t['events'], 'detail': np.where(t['events']['kind'] == 'cast', json.dumps({'via': f'seen by {K}'}), '').astype(object)}
    with pytest.raises(ValueError, match='events.detail: nothing was written'):
        share.share({**t, 'events': events}, info)
    with pytest.raises(ValueError, match='no names of people'):
        share.share(t, {**info, 'private': {}})
    a = str(tmp_path / 'a')
    store.write(a, t, info, 'csv')
    with pytest.raises(ValueError, match='may_share'):
        share.export(a, str(tmp_path / 'b'))
    i = store.info(a)
    (tmp_path / 'a' / 'hunt.json').write_text(json.dumps({**i, 'may_share': True}), encoding='utf-8')
    share.export(a, str(tmp_path / 'b'), kind='csv')
    assert check.folder(str(tmp_path / 'b')) == [] and 'Some' not in text_of(tmp_path / 'b')


# -- command and documentation ----------------------------------------------------------------------------------------------

def test_the_command(big, tmp_path, capsys):
    path = big[1]
    book = str(tmp_path / 'people.json')
    a = str(tmp_path / 'a')
    assert cli.main(['tables', path, '-o', a, '--csv', '--people', book, '--role', f'{K}=Monk']) == 0
    assert json.load(open(book, encoding='utf-8')) == {D: 'druid-1', K: 'monk-1'}
    assert store.info(a)['people'] == 'data set' and store.read(a, 'people')['role'].tolist() == ['druid', 'monk']
    assert cli.main(['tables', path, '-o', a, '--csv', '--people', book]) == 0
    assert store.read(a, 'people')['person'].tolist() == ['druid-1', 'monk-1'] and store.info(a)['revision'] == 2
    capsys.readouterr()
    for bad, text in ((['--role', 'Nobody=druid'], 'not in the reading'), (['--role', f'{K}=king'], 'must be one of'), (['--role', 'x'], 'NAME=VOCATION'),
                      (['--offset', '3'], 'needs a second reading')):
        assert cli.main(['tables', path, '-o', a, *bad]) == 1
        assert text in capsys.readouterr().err
    assert cli.main(['tables', str(tmp_path / 'nothing.jsonl')]) == 1
    assert cli.main(['tables', a, '--anonymous', '-o', str(tmp_path / 'b')]) == 1 and 'may_share' in capsys.readouterr().err
    offset = lambda *k: cli._parser().parse_args(['tables', 'a', 'b', *k]).offset
    assert (offset('--offset', '-12.5'), offset('--offset=-0:01:35'), offset('--offset', '3'), offset()) == (-12.5, -95., 3., None)


def test_the_command_does_not_load_the_reader(big, tmp_path):
    import subprocess
    import sys
    code = 'import sys; from tibia_vod_reader import cli; r = cli.main(sys.argv[1:]); assert r == 0 and "cv2" not in sys.modules, r'
    src = os.path.dirname(os.path.dirname(cli.__file__))
    r = subprocess.run([sys.executable, '-c', code, 'tables', big[1], '-o', str(tmp_path / 'a'), '--csv'], capture_output=True, text=True,
                       env={**os.environ, 'PYTHONUTF8': '1', 'PYTHONPATH': src})
    assert r.returncode == 0, r.stderr


def test_the_documentation_has_all_columns_and_kinds():
    text = open(DOC, encoding='utf-8').read()
    for n in T:
        section = text.split(f'### `{n}`\n')[1].split('\n#')[0]
        assert section.rstrip().endswith(markdown(n)), f'docs/TABLES.md differs from tables/schema.py in {n}'
    kinds = text.split('### Kinds of events')[1].split('\n## ')[0]
    for k, keys in share.DETAIL.items():
        line = next((q for q in kinds.split('\n') if q.startswith('|') and f'`{k}`' in q.split('|')[1]), None)
        assert line and all(f'`{d}`' in line or 'the same' in line for d in keys), k
    arrays = text.split('| Array |')[1].split('`labels` gives')[0]
    assert set(re.findall(r'^\| `(\w+)` \|', arrays, re.M)) | {'t', 'who'} == \
        set(load.inputs(load.Hunt(tables=hunt_of_nothing()), np.array([0]), 1))


def hunt_of_nothing():
    row = {'source': 1, 'kind': 'video', 'viewer': 1, 't0_ms': 0, 't1_ms': 1000, 'offset_ms': 0, 'made_by': 'x'}
    R = {'sources': [row], 'people': [{'entity': 1, 'person': 'druid-1', 'own_source': 1}], 'entities': [{'entity': 1, 'kind': 'person', 'id_scope': 'creature'}]}
    return {n: store.table(n, R.get(n, [])) for n in T}


def code() -> list[str]:
    return re.findall(r'```python\n(.*?)```', open(DOC, encoding='utf-8').read(), re.S)


def test_the_code_of_the_documentation_runs(big, tmp_path, monkeypatch):
    tiles, arrays, splits, *_ = code()
    exec(compile(tiles, 'docs/TABLES.md', 'exec'), {})
    os.makedirs(tmp_path / 'hunts')
    monkeypatch.chdir(tmp_path)
    store.write('hunts/one', big[2], big[3])
    exec(compile(arrays, 'docs/TABLES.md', 'exec'), {})
    z = np.load('hunts/one.npz')
    assert len(z['y_attack']) == len(z['x_monsters']) > 1000 and z['x_people'].shape[1:] == (len(ROLES), 5) and (z['y_attack'] > 0).any()
    store.write('hunts/two', big[2], {**big[3], 'day': 'tue', 'hunt': 'h-two', 'people': 'data set'})
    i = json.load(open('hunts/one/hunt.json', encoding='utf-8'))
    (tmp_path / 'hunts' / 'one' / 'hunt.json').write_text(json.dumps({**i, 'day': 'mon', 'people': 'data set'}), encoding='utf-8')
    (tmp_path / 'splits.csv').write_text('hunt,role,side\none,druid,train\ntwo,druid,test\n', encoding='utf-8')
    exec(compile(splits, 'docs/TABLES.md', 'exec'), {})


DOCS = [('docs/TABLES.md', 'my_hunt'), ('README.md', 'my_hunt'), ('README.pt-BR.md', 'minha_hunt')]


def example(doc: str, word: str) -> tuple[str, str]:
    """The Python block with this word, and the text between it and the next block."""
    text = open(os.path.join(os.path.dirname(os.path.dirname(DOC)), doc), encoding='utf-8').read()
    m = next(m for m in re.finditer(r'```python\n(.*?)```(.*?)(?=```python|\n## |\Z)', text, re.S) if word in m[1])
    return m[1], m[2]


@pytest.fixture(scope='module')
def invented(tmp_path_factory):
    """The hunt of the examples: 30 minutes with the Party Hunt panel."""
    d = tmp_path_factory.mktemp('invented')
    t, info = hunt.convert([write(d / 'x.jsonl', Hunt(30, panel=True).rows())])
    for n in ('my_hunt', 'minha_hunt'):
        store.write(str(d / f'{n}.tables'), t, info, 'csv')
    return d


@pytest.mark.parametrize('doc, name', DOCS)
def test_the_questions_of_the_documentation(invented, monkeypatch, capsys, doc, name):
    pytest.importorskip('pandas')
    monkeypatch.chdir(invented)
    source, after = example(doc, 'near')
    exec(compile(source, doc, 'exec'), {})
    assert capsys.readouterr().out.split() == re.search(r'```\n(.*?)```', after, re.S)[1].split()
    code_only = lambda q: re.sub(r' *#.*', '', q).replace('minha_hunt', 'my_hunt')
    assert code_only(source) == code_only(example(*DOCS[0][:1], 'near')[0])


@pytest.mark.parametrize('doc, name', DOCS[1:])
def test_the_model_of_the_readme(invented, monkeypatch, capsys, doc, name):
    pytest.importorskip('sklearn')
    monkeypatch.chdir(invented)
    source, after = example(doc, 'RandomForestClassifier')
    exec(compile(source, doc, 'exec'), {})
    assert f'`{capsys.readouterr().out.strip()}`' in after
