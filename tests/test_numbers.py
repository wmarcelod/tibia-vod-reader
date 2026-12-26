import copy

import numpy as np
import pytest

from conftest import label, noise, outlined
from tibia_vod_reader import numbers as nb

W, H = 15 * 64, 11 * 64                                              # game window with tiles of 64 client pixels
PALE = {'orange': (60, 150, 220), 'purple': (195, 60, 160), 'green': (70, 215, 75), 'light blue': (225, 235, 185), 'yellow': (100, 235, 240),
        'light red': (105, 105, 200), 'blue': (210, 150, 125), 'white': (240, 245, 250), 'grey': (140, 145, 150)}          # BGR, as in a compressed video


def film(font, texts, camera=(0, 0), n=5, extra=None, wide=300):
    """Pictures at 4 per second.  ``texts``: (number, tile x, tile y, colour, second in which it starts); ``camera``: movement per picture."""
    big = noise(H + 2 * wide, W + 2 * wide, 3)
    out = []
    for i in range(n):
        dx, dy = camera[0] * i, camera[1] * i
        G = big[wide - dy:wide - dy + H, wide - dx:wide - dx + W].copy()
        if extra:
            extra(G, i)
        for s, x, y, c, t0 in texts:
            age = i / 4 - t0
            if 0 <= age <= 1:
                outlined(G, font, s, (x + 7.5) * 64 + dx, round((y + 5 + nb.START) * 64 + 9 - nb.RISE * age) + dy, PALE[c])
        out.append((i / 4, G))
    return out


def read(gl, F, off=(0., 0.)):
    N = nb.Numbers(gl)
    return nb.records([N.picture(t, G, off if i == 0 else None) for i, (t, G) in enumerate(F)], tile=True)


def test_numbers_of_all_colours(gl, font, verdana):
    T = [(str(1027 + 139 * i), -5 + 3 * (i % 4), -3 + 2 * (i // 4), c, 0) for i, c in enumerate(PALE)]
    R = read(gl, film(font, T))
    assert sorted((r['value'], r['color'], r['x'], r['y']) for r in R) == sorted((int(s), c, x, y) for s, x, y, c, _ in T)
    assert {r['color']: r['kind'] for r in R} == {**nb.KINDS, 'grey': 'unknown'}
    assert all(r['age'] <= .1 and r['t'] == 0 and r['known'] >= .75 and r['conf'] >= .8 for r in R)


def test_the_place_of_the_text(gl, font, verdana):
    N = nb.Numbers(gl)
    r, = nb.records([N.picture(t, G) for t, G in film(font, [('1840', 2, -1, 'white', 0)])])
    assert set(r) == {'type', 't', 'at', 'value', 'color', 'kind', 'seen', 'conf', 'known'}      # no tile: that is only an estimate
    assert abs(r['at'][0] - 2) < .05 and abs(r['at'][1] - (-1 - .5 + nb.START + 5 / 64)) < .05


def test_text_that_does_not_rise_is_no_number(gl, font, verdana):
    def still(G, i):
        outlined(G, font, '100', 500, 340, (185, 185, 185))          # a counter beside a player
        outlined(G, font, 'Low lag (173 ms)', 80, 14, (240, 240, 240))
        label(G, font, 'Cave Rat', 700, 200, 60)
    assert read(gl, film(font, [], extra=still)) == []
    assert [r['value'] for r in read(gl, film(font, [('250', 1, 1, 'orange', .25)], extra=still))] == [250]


@pytest.mark.parametrize('camera', [(64, 0), (0, -64), (-16, 16)])
def test_the_camera_moves(gl, font, verdana, camera):
    R = read(gl, film(font, [('1840', 1, 0, 'white', 0), ('733', -2, 1, 'green', .25)], camera, n=4))
    assert sorted((r['value'], r['t']) for r in R) == [(733, .25), (1840, 0)]
    assert next((r['x'], r['y']) for r in R if r['value'] == 1840) == (1, 0)


def test_two_numbers_on_one_tile_are_two_records(gl, font, verdana):
    def second(G, i):
        x, y = 8.5 * 64 + 16 + 2 + 12, round((6 + nb.START) * 64 + 9 - nb.RISE * i / 4)            # right of 1429, with two pixels between them
        outlined(G, font, '875', x, y, PALE['purple'])
    R = read(gl, film(font, [('1429', 1, 1, 'purple', 0)], n=4, extra=second))
    assert sorted((r['value'], r['x'], r['y']) for r in R) == [(875, 1, 1), (1429, 1, 1)]


@pytest.mark.parametrize('number', ['1420', '1220', '67772', '30256'])
def test_a_client_that_draws_the_2_one_pixel_further_right(gl, font, verdana, number):
    def drawn(G, i):
        for a, c in enumerate(number):
            outlined(G, font, c, 500 + nb.STEP * a + (c == '2'), 340 - round(nb.RISE * i / 4), PALE['white'])
    assert [r['value'] for r in read(gl, film(font, [], n=4, extra=drawn))] == [int(number)]


def test_a_digit_that_is_covered_in_one_picture_is_voted(gl, font, verdana):
    F = film(font, [('1536', 0, 0, 'orange', 0)], n=4)
    F[1][1][:, 8 * 60 - 18:8 * 60 - 6] = 90                          # an effect over the first digit
    R = read(gl, F)
    assert [r['value'] for r in R] == [1536]


def test_a_number_that_is_lost_for_a_moment_gives_one_record(gl, font, verdana):
    N = nb.Numbers(gl)
    P = [N.picture(t, G) for t, G in film(font, [('1840', 1, 0, 'white', 0)], n=4)]
    P[2]['move'] = 40., 40.                                          # the movement of the camera was read wrong
    R = nb.records(P)
    assert [(r['value'], r['t'], r['seen'], r['known']) for r in R] == [(1840, 0, 4, 1.31)]
    F = [(t + d, G) for d in (0, 1.25) for t, G in film(font, [('1840', 1, 0, 'white', 0)], n=4)]
    assert [r['value'] for r in read(gl, F)] == [1840, 1840]         # two hits, one after the other


def test_what_is_known_does_not_change(gl, font, verdana):
    """The same pictures, cut after each one: a record that is known by then is the same with all pictures."""
    N, T = nb.Numbers(gl), [('1840', 1, 0, 'white', 0), ('1840', 1, 0, 'white', 1.25), ('733', -2, 1, 'green', .5), ('96', -4, -2, 'orange', 1.75)]
    P = [N.picture(t, G) for t, G in film(font, T, n=14)]
    P[2]['move'] = 40., 40.
    P[7]['found'] = []
    whole, n = nb.records(copy.deepcopy(P)), 0
    for i in range(1, len(P)):
        now = P[i - 1]['t']
        part = [r for r in nb.records(copy.deepcopy(P[:i])) if r['known'] <= now]
        assert part == [r for r in whole if r['known'] <= now]
        n += bool(part)
    assert len(whole) == 4 and n > 5


def test_pure_red_is_left_out(gl, font, verdana):
    PALE['red'] = (20, 20, 200)
    try:
        assert read(gl, film(font, [('512', 0, 0, 'red', 0)])) == []
    finally:
        del PALE['red']


def test_colours_have_names():
    assert [nb.colour(c) for c in ((255, 255, 255), (150, 145, 140), (212, 105, 110), (204, 6, 16), (217, 151, 53), (117, 144, 211))] \
        == ['white', 'grey', 'light red', 'red', 'orange', 'blue']


def test_nothing_from_nothing():
    assert nb.follow([]) == [] and nb.records([]) == []
    assert nb.value({'t': [0.], 'cols': {0: (np.zeros(10), 1)}, 'side': [0.], 'rise': 0.}) is None
