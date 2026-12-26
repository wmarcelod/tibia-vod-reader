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


def two_windows(font, left, right):
    a = np.full((90, 900, 3), 66, np.uint8)
    for x, L in ((5, left), (505, right)):
        for i, t in enumerate(L):
            plain(a, font, t, x, 13 * i + 13, (200, 200, 200))
    a[:60, 484:496] = 50                                             # scroll bar, then the border
    a[:60, 499:501], a[:60, 501:503] = 118, 40
    return a


def test_two_chat_windows(font, gl):
    log = ['19:52:03 Loot of a cave rat: 3 gold coins.', '19:52:04 You gained 40 experience points.', '19:52:08 Some Druid was healed for 34 hitpoints.']
    W = chat.Windows(gl)
    a, b = W.read(two_windows(font, LINES[:3], log))
    assert [t for t, _ in a] == LINES[:3] and [t for t, _ in b] == log
    assert len(W.read(picture(font, LINES))) == 1
    assert len(chat.Windows(gl).read(two_windows(font, LINES[:3], ['a picture of the stream', 'thank you all'])) ) == 1


def test_many_long_lines_with_little_space(font, gl):
    L = [f'19:52:0{i} Some Knight loses {100 + 7 * i} hitpoints due to an attack by a very hungry cave rat.' for i in range(6)]
    assert [t for t, _ in chat.Chat(gl).read(picture(font, L))] == L


def test_a_letter_in_a_number_is_read_again(font, gl):
    a = picture(font, ['19:52 Some Knight loses 213 hitpoints due to an attack by a cave rat.'])
    g = a.max(2)
    assert chat.Chat(gl)._amounts(g, 13, 5, '19:52 Some Knight loses 2T3 hitpoints due to an attack by a cave rat.').split()[4] == '213'
    b = picture(font, ['19:52 Some Knight loses 1611 hitpoints due to an attack by a cave rat.']).max(2)
    assert chat.Chat(gl)._amounts(b, 13, 5, '19:52 Some Knight loses-L611 hitpoints due to an attack by a cave rat.').split()[3:6] == ['loses', '1611', 'hitpoints']
    text = '19:52 Some Knight loses your hitpoints'
    assert chat.Chat(gl)._amounts(g, 13, 5, text) == text
