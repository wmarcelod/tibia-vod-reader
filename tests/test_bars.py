"""Health bars that cover each other: every bar is found, and the visible piece of a name is enough."""
import cv2
import numpy as np
import pytest

from conftest import label, noise, outlined
from tibia_vod_reader.bars import LETTERS, Bar, Finder, Look, Namer, Seen, Sharp, measure, words_at
from tibia_vod_reader.creatures import AT, NAME_UP, Label
from tibia_vod_reader.reader import PLAYER_AT, yellow

BGR = [tuple(int(v) for v in cv2.cvtColor(np.uint8([[c]]), cv2.COLOR_YCrCb2BGR)[0, 0]) for c in LETTERS]
NAMES = ['Stone Golem', 'Swamp Warden', 'Cave Rat']
TILE = 64


def colour(hp):
    return BGR[0 if hp <= 7 else 1 if hp <= 30 else 2 if hp <= 60 else 3 if hp <= 95 else 4]


def place(i, j, at=AT, off=(0, 0)):
    """Centre and first row of the bar of a creature that stands ``i``, ``j`` tiles from the middle."""
    return round((i + at[0]) * TILE) + off[0], round((j + at[1]) * TILE) + off[1]


@pytest.mark.parametrize('hp', [3, 7, 10, 28, 45, 60, 72, 93, 100])
def test_the_length_of_the_bar_gives_the_health(font, hp):
    img = noise(120, 300)
    label(img, font, 'Stone Golem', 150, 60, hp, colour(hp))
    b = Finder().find(img)[0]
    assert (b.x, b.y) == (135, 60) and abs(b.hp - hp) <= 3 and b.sure


def test_nothing_in_noise_and_no_bar_in_a_black_square():
    img = noise(400, 700, 3)
    cv2.rectangle(img, (200, 100), (263, 163), (0, 0, 0), 4)         # the square around a target
    assert not [b for b in Finder().find(img) if b.sure]


def test_a_covered_name_is_read_from_the_piece_that_is_visible(font, verdana):
    img = noise(200, 400)
    label(img, font, 'Stone Golem', 150, 100, 80, colour(80))
    label(img, font, 'Swamp Warden', 200, 100, 80, colour(80))       # covers the right half of the first name
    N, F = Namer(font, NAMES), Finder()
    B = sorted((b for b in F.find(img) if b.sure), key=lambda b: b.x)
    got = N.fits(img, B)
    assert [f[0].name for f in got] == ['Stone Golem', 'Swamp Warden']
    assert got[0][0].part < .8 < got[1][0].part and all(f[0].points > 1.5 * f[1].points for f in got)


def hunt(font, off=(0, 0)):
    img = noise(11 * TILE, 15 * TILE)
    for name, i, j, hp in (('Stone Golem', 1, 0, 80), ('Swamp Warden', 2, 0, 45), ('Cave Rat', -3, 2, 20), ('Stone Golem', -2, -3, 100)):
        label(img, font, name, *place(i, j, off=off), hp, colour(hp))
    label(img, font, 'Some Knight', *place(3, 2, PLAYER_AT, off), 90, colour(90))
    return img


@pytest.mark.parametrize('off', [(0, 0), (20, 0), (0, -25)])
def test_tiles_are_right_while_the_picture_moves(font, verdana, off):
    S, scroll = Sharp(font, AT, PLAYER_AT).read(hunt(font, off), (TILE, TILE), ['Some Knight'], NAMES)
    assert max(abs(s * TILE - o) for s, o in zip(scroll, off)) <= 1.5
    assert sorted(s.name for s in S) == ['Cave Rat', 'Some Knight', 'Stone Golem', 'Stone Golem', 'Swamp Warden']


def test_a_name_is_found_when_a_text_covers_the_bar(font, verdana):
    img = hunt(font)
    x, y = place(-3, 2)
    img[y - 1:y + 5, x - 17:x + 17] = noise(6, 34, 5)
    S, _ = Sharp(font, AT, PLAYER_AT).read(img, (TILE, TILE), ['Some Knight'], NAMES)
    assert [(s.hp, s.bar) for s in S if s.name == 'Cave Rat'] == [(None, 0.)]


def test_a_bar_without_a_name_says_what_stands_there(font, verdana):
    img = hunt(font)
    for i, j, at in ((5, -3, AT), (-5, -2, PLAYER_AT)):
        label(img, font, 'Qq', *place(i, j, at), 70, colour(70))     # a name that nobody knows
    S, _ = Sharp(font, AT, PLAYER_AT).read(img, (TILE, TILE), ['Some Knight'], NAMES)
    assert sorted((s.player, s.hp) for s in S if s.name == '?') == [(False, 69), (True, 69)]


@pytest.mark.parametrize('cx, off', [(20, 0), (380, 0), (20, -1), (380, 1)])
def test_a_name_at_the_edge_is_moved_into_the_window(font, verdana, cx, off):
    """The client keeps the whole name in the game window, so it is not over the middle of the bar there.  ``off``: the picture is cut a
    pixel beside the edge of the game window."""
    img = noise(120, 400)
    c = np.nonzero(np.any(np.logical_or(*(a > .5 for a in font.outlined('Swamp Warden'))), 0))[0]      # columns with a letter or its contour
    x = off + (1 - c[0] if cx < 200 else 399 - c[-1])
    img[60:64, cx - 15:cx + 16] = 0
    img[61:63, cx - 14:cx + 15] = colour(100)
    outlined(img, font, 'Swamp Warden', x + 2 + int(np.ceil(font.width('Swamp Warden') / 2)), 57, colour(100))
    b = Finder().find(img)[0]
    f = Namer(font, NAMES).fits(img, [b])[0]
    assert b.x == cx - 15 and f[0].name == 'Swamp Warden' and f[0].wide > .9 and f[0].part > .6


def test_a_bar_with_a_covered_end_keeps_its_place(font, verdana):
    img = noise(120, 400)
    label(img, font, 'Stone Golem', 150, 60, 100, colour(100))
    label(img, font, 'Swamp Warden', 212, 66, 100, colour(100))      # its first letters are over the end of the bar
    b = next(b for b in Finder().find(img) if abs(b.y - 60) < 2)
    assert abs(b.x - 135) <= 1 and Namer(font, NAMES).fits(img, [b])[0][0].name == 'Stone Golem'


def test_the_square_around_a_target_is_no_bar_behind_an_arc():
    img = noise(200, 300, 3)
    cv2.rectangle(img, (100, 60), (163, 123), (0, 0, 0), 4)
    img[110:130, 108:122] = img[110:130, 108:122] // 3 + np.array([140, 0, 0], np.uint8)
    assert not [b for b in Finder().find(img) if b.sure]


def test_labels_are_darker_where_the_floor_is_dark(font, verdana):
    img = noise(120, 300)
    label(img, font, 'Stone Golem', 150, 60, 72, tuple(int(v * .6) for v in colour(72)))
    b = Finder().find(img)[0]
    assert abs(b.light - .6) < .06 and b.sure and abs(b.hp - 72) <= 3 and Namer(font, NAMES).fits(img, [b])[0][0].name == 'Stone Golem'


def test_the_square_around_a_target_is_no_bar_when_one_end_is_covered():
    img = noise(200, 300, 3)
    cv2.rectangle(img, (100, 60), (163, 123), (0, 0, 0), 4)
    img[40:80, 80:131] = noise(40, 51, 8)                            # 35 columns of the upper side are left, and they end at a corner
    assert not [b for b in Finder().find(img) if b.sure]


def test_a_dark_floor_is_no_name(font, verdana):
    """The letters of a creature that is nearly dead are dark, so on a dark floor only their red colour says something."""
    img = noise(160, 400) // 9
    at = np.array([(x, y) for x in range(80, 300, 5) for y in range(60, 130, 5)])
    N = Namer(font, NAMES)
    assert not N.search(img, at, NAMES, light=.8)
    label(img, font, 'Swamp Warden', 195, 100, 3, tuple(int(v * .8) for v in colour(3)))
    assert N.search(img, at, NAMES, light=.8)[0][3].name == 'Swamp Warden'


@pytest.mark.parametrize('hp', [3, 7])
def test_the_name_of_a_creature_that_is_nearly_dead(font, verdana, hp):
    img = hunt(font)
    label(img, font, 'Swamp Warden', *place(4, -2), hp, (12, 12, 133))
    S, _ = Sharp(font, AT, PLAYER_AT).read(img, (TILE, TILE), ['Some Knight'], NAMES)
    assert [(s.name, s.hp, s.points > 900) for s in S if s.hp and s.hp <= 7] == [('Swamp Warden', hp, True)]


def test_no_bar_at_the_lower_edge():
    img = noise(120, 300)
    img[-1, 100:131] = 0                                             # the last row is black there, and the picture ends
    assert not [b for b in Finder().find(img) if b.sure]


def test_two_names_with_the_same_end(font, verdana):
    """Most letters are the same, so the wrong name fits well too; one clear letter is enough."""
    img = noise(120, 400)
    two = ['Cave Rat Champion', 'Cave Hat Champion']
    label(img, font, two[0], 200, 60, 80, colour(80))
    F = Namer(font, two).fits(img, Finder().find(img)[:1])[0]
    S, _ = Sharp(font, AT, PLAYER_AT).read(img, (TILE, TILE), [], two)
    assert F[1].points > .75 * F[0].points and S[0].name == two[0]


def moved(font, dx, dy, names, tone=1., w=15 * TILE, h=11 * TILE, seed=3):
    """Labels of a client that puts the letters ``dx`` columns and ``dy`` rows beside the usual place; ``tone``: brightness of its colours."""
    img, r = noise(h, w), np.random.default_rng(seed)
    for k, n in enumerate(names):
        cx, y, hp = 110 + 150 * (k % 6), 60 + 90 * (k // 6), int(r.integers(35, 100))
        c = tuple(int(min(255, v * tone)) for v in colour(hp))
        label(img, font, '', cx, y, hp, c)
        outlined(img, font, n, cx + font.width(n) % 2 + (dx[n] if isinstance(dx, dict) else dx), y - 3 + dy, c)
    return img


NAMES = ['Stone Golem', 'Swamp Warden', 'Cave Rat', 'Some Knight']


@pytest.mark.parametrize('at', [(0, 0), (-4, 2), (-2, 1), (2, -1)])
def test_the_place_of_the_letters_is_measured(font, verdana, at):
    P = [moved(font, *at, NAMES * 3, seed=i) for i in range(2)]
    a = measure(P, font, NAMES)
    assert a.at == at and a.named > .9 and a.way == 'bars' and a.bars == 24
    assert set(a.names.values()) == {at[0]}
    if at != (0, 0):                                                 # without the measured place most names are lost
        F = Finder()
        got = [sum(o[0].points > 200 for G in P for o in Namer(font, NAMES, k).fits(G, [b for b in F.find(G) if b.sure])) for k in (Look(), a)]
        assert got[1] > 20 > 2 * got[0]


def test_a_client_that_centres_each_name_differently(font, verdana):
    dx = {'Stone Golem': -2, 'Swamp Warden': -3, 'Cave Rat': -2, 'Some Knight': -1, 'Bog Lurker': -3}
    a = measure([moved(font, dx, 1, NAMES * 3, seed=i) for i in range(2)], font, NAMES)
    assert a.names == {n: dx[n] for n in NAMES} and a.at[1] == 1 and {a.at[0], *a.more} >= {-2, -3}
    G = moved(font, dx, 1, ['Bog Lurker', 'Stone Golem'])            # a name that was not measured is tried at the places of the others
    N = Namer(font, [*NAMES, 'Bog Lurker'], a)
    assert sorted(F[0].name for F in N.fits(G, [b for b in Finder(a.colours).find(G) if b.sure]) if F[0].points > 300) == ['Bog Lurker', 'Stone Golem']


def test_the_place_without_any_name():
    """The words over the bars say where the letters are; a few wrong ones do not matter."""
    B = [[Bar(100 * i, 50, 80, 3, 30., 25.) for i in range(4)] for _ in range(4)]
    words = lambda G, b, row: [((-3 if b.x else 2), -.1 if row == 1 else -.5)]
    assert words_at([None] * 4, B, words) == (-3, 1)
    assert words_at([None], [B[0][:2]], words) == (0, 0)             # too few


@pytest.mark.parametrize('tone', [.75, 1.25])
def test_brightness_comes_from_the_video(font, verdana, tone):
    P = [moved(font, 0, 0, NAMES * 3, tone, seed=i) for i in range(3)]
    a = measure(P, font, NAMES)
    B = [b for G in P for b in Finder(a.colours).find(G) if b.sure]
    assert a.named > .9 and len(B) == 36 and all(.9 <= b.light <= 1.1 for b in B if b.level)


def test_few_names_ask_for_the_old_way_too(font, verdana):
    P = [moved(font, 0, 0, ['Bog Lurker'] * 9 + ['Cave Rat'] * 3)]
    a = measure(P, font, NAMES)
    assert a.named < .5 and a.way == 'both'
    assert measure([noise(300, 400)], font, NAMES).way == 'both'     # no bar at all


def test_letters_that_fit_no_known_name(font, verdana):
    G = moved(font, 0, 0, ['Bog Lurker', '', 'Cave Rat'])
    b = sorted((b for b in Finder().find(G) if b.sure), key=lambda b: b.x)
    N = Namer(font, ['Cave Rat', 'Stone Golem'])
    assert N.other(G, b, N.fits(G, b)) == [True, False, False]
    S, _ = Sharp(font, AT, PLAYER_AT).read(G, (TILE, TILE), [], ['Cave Rat', 'Stone Golem'])
    assert [s.odd for s in sorted(S, key=lambda s: s.cx)] == [True, False, False]


def test_labels_of_both_ways_are_joined(font):
    S = [Seen('?', 100, 50, 80, 0., 30.), Seen('Cave Rat', 300, 50, 80, 400., 30.), Seen('Some Knight', 500, 50, 80, 80., 30., True, True)]
    more = [Seen('Stone Golem', 101, 50, 80, 200., 1.), Seen('Swamp Warden', 301, 50, 80, 200., 1.), Seen('Some Knight', 700, 50, None, 250., 0., False, True)]
    S, _ = Sharp(font, AT, PLAYER_AT).join(S, more, (TILE, TILE), ['Some Knight'], (0., 0.))
    assert [(s.name, s.cx) for s in S] == [('Stone Golem', 100), ('Cave Rat', 300), ('?', 500), ('Some Knight', 700)]


def test_the_colour_of_a_spell_text(font):
    w = font.width('Some Knight')
    for bgr, answer in (((90, 200, 90), False), ((70, 240, 240), True), ((230, 230, 230), False)):
        G = noise(80, 200)
        M = font.mask('Some Knight') > 0
        G[30:30 + M.shape[0], 100 - w // 2:100 - w // 2 + M.shape[1]][M] = bgr
        assert yellow(G, Label('Some Knight', 100, 38 + NAME_UP, 100, .6), w) is answer
