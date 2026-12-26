from collections import Counter

import cv2
import pytest

from conftest import label, noise, outlined
from tibia_vod_reader import reader
from tibia_vod_reader.creatures import Reader
from tibia_vod_reader.font import ASCENT
from tibia_vod_reader.names import Book
from tibia_vod_reader.speech import Speech
from tibia_vod_reader.text import Scale, glyphs


def test_known_names_and_health(font, gl, verdana):
    img = noise(400, 700)
    label(img, font, 'Stone Golem', 200, 100, 100)
    label(img, font, 'Hero', 400, 180, 48, (0, 192, 192))
    label(img, font, 'Stone Golem', 300, 300, 10, (0, 0, 192))
    found, loose = Reader(gl, ['Stone Golem', 'Hero', 'Dragon Lord']).read(img)
    got = sorted((o.name, o.cx, o.y) for o in found)
    assert got == [('Hero', 400, 180), ('Stone Golem', 200, 100), ('Stone Golem', 300, 300)]
    hp = {(o.cx, o.y): o.hp for o in found}
    assert abs(hp[200, 100] - 100) <= 4 and abs(hp[400, 180] - 48) <= 4 and abs(hp[300, 300] - 10) <= 4


def test_nothing_in_noise(font, gl):
    found, loose = Reader(gl, ['Stone Golem', 'Hero']).read(noise(400, 700, 3))
    assert not found and len(loose) <= 1


def test_unknown_names_are_learned(font, gl, verdana):
    R, B = Reader(gl), Book(gl)
    for i in range(6):
        img = noise(300, 500, i)
        label(img, font, 'Swamp Warden', 150 + 7 * i, 100 + 5 * i, 90)
        label(img, font, 'Bramble', 330 - 9 * i, 200, 60)
        found, loose = R.read(img)
        B.look(R, loose + R.maybe)
    assert set(B.learn()) == {'Swamp Warden', 'Bramble'}


@pytest.mark.parametrize('known', [True, False])
def test_spell_text(font, gl, known):
    img = noise(300, 600)
    yellow = (0, 255, 255)
    outlined(img, font, 'Some Knight casts:', 300, 120, yellow)
    outlined(img, font, 'exori gran', 300, 133, yellow)
    outlined(img, font, 'exura ico', 300, 146, yellow)
    T = Speech(gl, names=['Some Knight'] if known else []).read(img)
    assert len(T) == 1
    assert T[0].who == 'Some Knight' and [w for w, _ in T[0].lines] == ['exori gran', 'exura ico'] and abs(T[0].x - 300) <= 1


def test_a_player_between_two_tiles_of_a_small_video(font):
    """No clear bar: the name is looked for in the whole picture, but not inside a spell text."""
    soft = glyphs(Scale(.7, .7, .85), font.path)
    G = noise(300, 400, 4, 40, 110)

    def write(text, x, base):
        m, d = font.outlined(text)
        p = G[base - ASCENT - 1:base - ASCENT - 1 + m.shape[0], x:x + m.shape[1]]
        p[d] = 0
        p[m] = (60, 220, 60)
    write('Bubble', 143, 187)
    write('Bubble', 250, 80)                                         # a word of a spell text
    G = cv2.GaussianBlur(G, (0, 0), .85)
    r = Reader(soft, ['Bubble', 'Cachero'])
    r.read(G)
    o = r.find_names(['Bubble', 'Cachero'], [], G, [(200, 60, 330, 100)])
    assert [k.name for k in o] == ['Bubble'] and abs(o[0].y - 191) <= 1 and abs(o[0].cx - 143 - font.width('Bubble') / 2) <= 3


def test_own_name():
    """The party list never shows the own character, so a name of the list in the middle of the picture is somebody else."""
    others = ['Some Knight', 'Some Druid']
    hunt = reader.hunters(Counter({'Some Knight': 9, 'Some Dru1d': 9, 'Blue Monk': 8, 'x': 1}), others)
    assert hunt == ['Blue Monk']
    assert reader.own_name({'Some Knight': 12, 'Blue Monk': 5}, others, hunt, 4.) == 'Blue Monk'
    assert reader.own_name({'Some Knight': 12, 'Blue Monk': 1}, others, [], 4.) is None
    assert reader.own_name({'Some Knight': 12}, others, hunt, 4.) == 'Blue Monk'    # not in the list, but in the party hunt
    assert reader.own_name({'Some Knight': 12}, others, ['Blue Monk', 'Red Monk'], 4.) is None
    assert reader.own_name({'Some Knight': 12}, [], hunt, 4.) == 'Some Knight'      # no party list in the picture
