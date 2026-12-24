import cv2
import numpy as np
import pytest

from conftest import noise, outlined, plain
from tibia_vod_reader.lists import rows, table, value
from tibia_vod_reader.font import ASCENT
from tibia_vod_reader.lists import Memory
from tibia_vod_reader.names import Book, from_list, from_pictures, known_name, read_pictures, vote
from tibia_vod_reader.speech import HEAD_END, item_message
from tibia_vod_reader.text import Scale, glyphs, native, read_line


@pytest.mark.parametrize('text', ['Skills', 'Battle List', 'Hit Points', 'Quara Looter', 'Next Level'])
def test_panel_text(font, gl, text):
    g = np.full((30, 180), 60, np.uint8)
    img = np.dstack([g] * 3).copy()
    plain(img, font, text, 10, 20)
    r = read_line(img.max(2), 20, gl)
    assert r is not None and r.text.strip() == text


@pytest.mark.parametrize('text,number', [('1,234', 1234), ('30,436 k', 30436000), ('12%', 12.), ('-4.33%', -4.33), ('41:57', '41:57'), ('01:38h', '01:38h'),
                                         ('5h 11min', '5h 11min'), ('12,34', None), ('k', None), ('', None), ('abc', None)])
def test_value(text, number):
    assert value(text) == number


def test_native_keeps_pixels():
    a = noise(40, 60)
    assert np.array_equal(native(a, Scale(1., 1.), 5, 7, 20, 10), a[7:17, 5:25])


def test_table(font, gl):
    p = np.full((90, 175, 3), 60, np.uint8)
    for i, (k, v) in enumerate([('XP Gain', '1,234,567'), ('Raw XP/h', '19,110,676'), ('Session', '01:38h')]):
        plain(p, font, k + ':', 10, 34 + 16 * i)
        plain(p, font, v, 155 - font.width(v), 34 + 16 * i)
    got = {k: v for k, v, _, _ in table(p, gl)}
    assert got == {'XP Gain': 1234567, 'Raw XP/h': 19110676, 'Session': '01:38h'}


def test_item_message():
    assert item_message('Usinq one of I 885 avaianche runes..') == (1885, 'avalanche runes')
    assert item_message('Using one of 95 great spirit potions...') == (95, 'great spirit potions')
    assert item_message('Using the last ultimate mana potion...') == (1, 'ultimate mana potion')
    assert item_message('Using one of 171') is None
    assert item_message('Using one of 130 y avaianche runes') is None
    assert item_message('You are full.') is None


def test_names_from_many_bad_readings():
    party = {'Gando avenger': 5., 'Ganda avenger': 4., 'Gande avenqer': 2., 'Gamda avenger': 2., 'Lone Druid': 3., 'LoneDrHd': 3., 'Lono DrUd': 2., 'Some Knight': 9., 'Sume Knight': 2., 'i/(r': 1.}
    assert vote(party, 3.) == ['Some Knight', 'Ganda avenger', 'Lone Druid']
    seen = {'Stone Goiem': 4., 'Rotten Man-m...': 5., 'Dragon Lord': 1.}
    assert from_list(seen, ['stone golem', 'rotten man-maggot', 'dragon lord', 'stone rhino']) == ['Stone Golem', 'Rotten Man-maggot']


def test_average_of_noisy_pictures(font):
    soft = glyphs(Scale(.7, .7, .85), font.path)
    book = Book(soft, suffix=' casts:', end=HEAD_END)
    rng = np.random.default_rng(3)
    for i in range(12):
        c = noise(26, HEAD_END + 15, i, 0, 150)[..., 0].astype(np.float32)
        m, d = font.outlined('Bubble casts:')
        x = HEAD_END - font.width('Bubble casts:') - 4 + 1
        y = 16 - ASCENT - 1
        p = c[y:y + m.shape[0], x:x + m.shape[1]]
        p[d] = 0
        p[m] = 230
        book.note('', 0., cv2.GaussianBlur(c, (0, 0), .85) + rng.normal(0, 8, c.shape))
    assert book.learn() == ['Bubble']


def test_known_name():
    names = ['Rotten Golem', 'Rotten Man-maggot', 'Lone Druid', 'Hero']
    assert [known_name(t, names) for t in ('Rotten Man-m...', 'LoneDrud', 'Hero', 'Dragon', 'Rotten')] == ['Rotten Man-maggot', 'Lone Druid', 'Hero', 'Dragon', 'Rotten']


def test_a_changed_digit_is_read_again():
    m = Memory(9, 12., 18.)
    a = np.full((14, 90), 60, np.uint8)
    b = a.copy()
    b[3:11, 80:82] = 200
    assert [m.get(p, lambda: (n, 1.), '0')[0] for p, n in ((a, 'one'), (a + 5, 'two'), (b, 'three'))] == ['one', 'one', 'three']
    assert m.get(a, lambda: ('four', 1.), 'a')[0] == 'four'


SOFT = Scale(.7, .7, .85)


def list_line(font, text, seed, half=False):
    """One line of a list in a small video: 16 x 112, baseline above row 12."""
    a = np.full((17, 112), 66, np.float32)
    m = font.mask(text)[:, :108].astype(np.float32)
    a[12 - ASCENT:12 - ASCENT + m.shape[0], 2:2 + m.shape[1]] += 130 * m
    a = cv2.GaussianBlur(a, (0, 0), .85)
    a = ((a[:-1] + a[1:]) / 2 if half else a[:-1]) + np.random.default_rng(seed).normal(0, 9, (16, 112))
    return np.clip(a, 0, 255).astype(np.uint8)


def test_unusual_name_in_a_small_video(font):
    """The direct reading can fail, and the other known names are far away: the search has to look at all the texts."""
    soft = glyphs(Scale(.71, .71, .85), font.path)
    rng = np.random.default_rng(4)
    m, d = font.outlined('Wuzyxq casts:')
    x, y = HEAD_END - font.width('Wuzyxq casts:') - 2, 16 - ASCENT - 1
    P = []
    for i in range(12):
        c = noise(26, HEAD_END + 15, i, 0, 150)[..., 0].astype(np.float32)
        p = c[y:y + m.shape[0], x:x + m.shape[1]]
        p[d] = 0
        p[m] = 230
        P.append(cv2.GaussianBlur(c, (0, 0), .85) + rng.normal(0, 8, c.shape))
    book = Book(soft, suffix=' casts:', end=HEAD_END)
    A = np.mean(P, axis=0).astype(np.float32)
    assert abs(book._width(A) - font.width('Wuzyxq')) <= 1
    book.hint('Bubble', 9.)
    for p in P:
        book.note('', 0., p)
    assert book.learn(good=.6) == ['Wuzyxq']



def test_lines_of_a_small_video_are_read_from_averages(font):
    soft = glyphs(SOFT, font.path)
    P = [list_line(font, n, 10 * i + k, i % 2 == 1) for k, n in enumerate(('Lone Kitty', 'Brave ranger')) for i in range(12)]
    r = read_pictures(P, soft)
    assert set(vote(r, 3.)) == {'Lone Kitty', 'Brave ranger'} and sum(r.values()) == 24


def test_creatures_of_a_small_video_are_compared_with_the_client_list(font):
    soft = glyphs(SOFT, font.path)
    names = ['stone golem', 'stone rhino', 'rotten golem', 'swamp warden', 'wild warden of the woods']
    P = [list_line(font, n, 100 * k + i) for k, n in enumerate(('Stone Golem', 'Swamp Warden', 'Unknown Thing')) for i in range(5)]
    assert set(from_pictures(P, soft, names)) == {'Stone Golem', 'Swamp Warden'}
