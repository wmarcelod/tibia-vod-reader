import pytest

from tibia_vod_reader import pipeline
from tibia_vod_reader.reader import Known
from tibia_vod_reader.serverlog import meaning

NAMES = ['Some Knight', 'Some Druid', 'Cave Rat', 'Stone Golem']


@pytest.mark.parametrize('text,want', [
    ('A cave rat loses 1378 hitpoints due to an attack by Some Knight.', ('hit', 'Cave Rat', 'Some Knight', 1378, 'hp', None)),
    ('A cave rat loses 16 hitpoints due to an attack by Some Knight. (damage reflection)', ('hit', 'Cave Rat', 'Some Knight', 16, 'hp', 'damage reflection')),
    ('A cave rat loses 2,378 hitpoints due to your critical attack.', ('hit', 'Cave Rat', 'Some Monk', 2378, 'hp', 'critical')),
    ('You lose 24 hitpoints due to an attack by a stone golem.', ('hit', 'Some Monk', 'Stone Golem', 24, 'hp', None)),
    ('You lose 24 mana.', ('hit', 'Some Monk', None, 24, 'mana', None)),
    ('Some Druid was healed by Some Knight for 398 hitpoints.', ('heal', 'Some Druid', 'Some Knight', 398, 'hp', None)),
    ('Some Druid was healed for 398 hitpoints.', ('heal', 'Some Druid', None, 398, 'hp', None)),
    ('You were healed for 398 hitpoints. (lifesteal)', ('heal', 'Some Monk', None, 398, 'hp', 'lifesteal')),
    ('Some Knight healed himself for 1660 hitpoints.', ('heal', 'Some Knight', 'Some Knight', 1660, 'hp', None)),
    ('You heal Some Druid for 12 hitpoints.', ('heal', 'Some Druid', 'Some Monk', 12, 'hp', None)),
    ('Some Druid gained 201 mana.', ('mana', 'Some Druid', None, 201, 'mana', None)),
    ('You gained 12,345 experience points (150% bonus).', ('xp', 'Some Monk', None, 12345, 'xp', '150% bonus')),
    ("Loot of a cave rat: 3 gold coins, a cheese.", ('loot', None, 'Cave Rat', None, None, '3 gold coins, a cheese')),
    ('Loot of a cave rat: nothing.', ('loot', None, 'Cave Rat', None, None, 'nothing')),
    ('Using one of 95 great mana potions...', ('use', 'Some Monk', None, 95, None, 'great mana potions')),
    ('Using the last great mana potion...', ('use', 'Some Monk', None, 0, None, 'great mana potion')),
    # as a soft video is read
    ('Some Kntght toses 370 hitpoinrs due Io an attack tiy a cave rat', ('hit', 'Some Knight', 'Cave Rat', 370, 'hp', None)),
    ('Some Drutd healed hetself foz 34 httpoints.', ('heal', 'Some Druid', 'Some Druid', 34, 'hp', None)),
    ('A cave rat ioses 1361 hitpomts due ta youc criticai attacs  {mcreased damage by Gxpose Weakness)',
     ('hit', 'Cave Rat', 'Some Monk', 1361, 'hp', 'critical, increased damage by expose weakness')),
    ('A cave rat loses 7 hitpoints due to an attack by Some Knight. (active pcey bonus, curse charm}', ('hit', 'Cave Rat', 'Some Knight', 7, 'hp', 'active prey bonus, curse charm')),
    ('Vou gained 9 mana.', ('mana', 'Some Monk', None, 9, 'mana', None)),
    ('Loot o( a cave rat: nothtng.', ('loot', None, 'Cave Rat', None, None, 'nothing'))])
def test_sentences(text, want):
    assert tuple(meaning(text, NAMES, 'Some Monk').values()) == want


@pytest.mark.parametrize('text', ['You see a wooden chair.', 'A cave rat loses 1Z hitpoints due to an attack.', 'Server is saving game in 5 minutes.', 'No loot.',
                                  'You advanced to level 45.', 'You are poisoned.', 'Your mana is low'])
def test_no_meaning(text):
    assert meaning(text, NAMES, 'Some Monk') is None


def test_records_of_chat_and_status_line():
    v = {'t': 0., 'ok': 1., 'vitals': None}
    a, b = ('12:01 Some Druid was healed for 34 hitpoints.', .9), ('12:02 You gained 40 mana.', .95)
    talk = ('12:02 Some Knight [40]: exura ico', .97)
    frames = [{**v, 'chat': [[('12:00 Hi', .9)], [('12:00 No loot.', .9)]]},
              {**v, 't': 1., 'chat': [[('12:00 Hi', .9), talk], [('12:00 No loot.', .9), a, b]], 'message': ('You are exhausted.', .9)},
              {**v, 't': 1.5, 'message': ('You are exhausted.', .9)}, {**v, 't': 2., 'message': ('Sorry, not possible.', .8)},
              {**v, 't': 5., 'message': ('Sorry, not possible.', .8)}]
    out = pipeline.records(frames, Known(players=['Some Druid', 'Some Knight'], me='Some Monk'), {'empty': {}, 'looks': {}}, pipeline.Options())
    assert [(r['window'], r['who']) for r in out if r['type'] == 'chat'] == [(1, 'Some Knight'), (2, None), (2, None)]
    log = [r for r in out if r['type'] == 'log']
    assert log[0] == {'type': 'log', 't': 1., 'time': '12:01', 'kind': 'heal', 'who': 'Some Druid', 'by': None, 'value': 34, 'unit': 'hp', 'what': None, 'conf': .9}
    assert log[1]['who'] == 'Some Monk' and log[1]['kind'] == 'mana'
    assert [(r['t'], r['kind']) for r in out if r['type'] == 'message'] == [(1., 'exhausted'), (2., 'not possible'), (5., 'not possible')]
    frames = [{**v, 'chat': [[('12:00 Hi', .9)]]}, {**v, 't': 1., 'chat': [[('12:00 Hi', .9), talk]]}]
    assert 'window' not in [r for r in pipeline.records(frames, Known(), {'empty': {}, 'looks': {}}, pipeline.Options()) if r['type'] == 'chat'][0]


def test_names_of_damage_sources():
    own = {n.lower(): n for n in ('Cave Rat', 'Stone Golem Lord')}
    assert [pipeline._source(t, own) for t in ('cave rat', 'stone gol', '(other)', 'Total', 'Fire')] == ['Cave Rat', 'Stone Golem Lord', '(other)', 'Total', 'Fire']
