import numpy as np
import pytest

from conftest import plain
from tibia_vod_reader import chat

LINES = ['19:51:58 Some Knight [845]: exori gran', '19:51:59 Some Druid [731]: exura sio "Some Knight', '19:52:03 Some Knight [845]: exori gran',
         '19:52:08 You see a wooden chair.']


def picture(font, lines):
    a = np.full((14 * len(lines) + 6, 600, 3), 60, np.uint8)
    for i, t in enumerate(lines):
        plain(a, font, t, 5, 13 * i + 13, (0, 240, 240))
    return a


def test_lines(font, gl):
    got = chat.Chat(gl).read(picture(font, LINES))
    assert [t for t, _ in got] == LINES
    assert chat.parse(*got[1]) == {'time': '19:51:59', 'who': 'Some Druid', 'level': 731, 'text': 'exura sio "Some Knight', 'conf': got[1][1]}
    assert chat.parse(*got[3])['who'] is None and chat.parse(*got[3])['text'] == 'You see a wooden chair.'


def test_only_new_lines(font, gl):
    R = chat.Chat(gl)
    a, b = R.read(picture(font, LINES[:3])), R.read(picture(font, LINES[1:]))
    assert [t for t, _ in chat.new_lines(a, b)] == LINES[3:]
    assert chat.new_lines(b, b) == []


@pytest.mark.parametrize('soft,right', [('1Z:0Z No loot.', '12:02 No loot.'), ('12:02 No loot.', '12:02 No loot.'), ('1Z:09:1l Hi', '12:09:11 Hi')])
def test_clock_repair(soft, right):
    assert chat._time(soft) == right


def test_known_words_correct_soft_text():
    assert chat.parse('12:09:12 Some Mage [1Z30]: exuro vlto', .9, ['exura vita', 'exori']) == {
        'time': '12:09:12', 'who': 'Some Mage', 'level': 1230, 'text': 'exura vita', 'conf': .9}
