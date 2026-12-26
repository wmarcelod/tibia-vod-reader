"""Small pictures: own steps, frozen pictures, covered places, and where spell words can be read."""
import cv2
import numpy as np

from tibia_vod_reader import view

T = view.TILE
RECT = 60., 20., 60. + 15 * 32, 20. + 11 * 32
INNER = view.window(640, 400, RECT)


def ground(seed=1, tiles=60):
    """A floor with a pattern, 16 pixels for each tile."""
    r = np.random.default_rng(seed)
    a = cv2.resize(r.integers(60, 180, (tiles * 4, tiles * 4), np.uint8), None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)
    return cv2.merge([a, cv2.convertScaleAbs(a, alpha=.9), cv2.convertScaleAbs(a, alpha=.7)])


def picture(F, x, y, webcam=None):
    """The video picture when the own character stands at (x, y)."""
    g = F[int((y - 5) * T):int((y + 6) * T), int((x - 7) * T):int((x + 8) * T)].copy()
    g[5 * T:6 * T, 7 * T:8 * T] = (30, 30, 220)
    if webcam is not None:
        g[:4 * T, 11 * T:] = webcam
    q = np.full((400, 640, 3), 40, np.uint8)
    q[20:20 + 11 * 32, 60:60 + 15 * 32] = cv2.resize(g, (15 * 32, 11 * 32), interpolation=cv2.INTER_NEAREST)
    return q


def test_own_steps_come_from_the_floor():
    F = ground()
    a = view.shrink(picture(F, 20, 20), RECT)
    for dx, dy in ((1, 0), (-2, 1), (0, -3)):
        p = view.compare(a, view.shrink(picture(F, 20 + dx, 20 + dy), RECT), INNER)
        assert abs(p.dx - dx) < .1 and abs(p.dy - dy) < .1 and p.conf > .8, (dx, dy, p)
    p = view.compare(a, view.shrink(picture(ground(2), 20, 20), RECT), INNER)
    assert p.conf < .5 and p.inside > .3 and p.outside == 0


def test_the_same_picture_again():
    a = view.shrink(picture(ground(), 20, 20), RECT)
    noise = np.random.default_rng(0).integers(0, 5, a.whole.shape, np.uint8)
    p = view.compare(a, a._replace(whole=a.whole + noise), INNER)
    assert p.same and p.dx is None                                   # a frozen video says nothing about steps
    b = a.game.copy()
    b[2 * T:4 * T, 2 * T:4 * T] = 0                                  # something happens, but nobody moves
    w = a.whole.copy()
    w[40:60, 40:60] = 0
    p = view.compare(a, view.Small(w, b), INNER)
    assert not p.same and (p.dx, p.dy) == (0, 0) and p.conf > .8


def test_a_webcam_over_the_game_window():
    F, r, C = ground(), np.random.default_rng(3), view.Cover()
    room = cv2.resize(r.integers(0, 200, (8, 8, 3), np.uint8), (4 * T, 4 * T), interpolation=cv2.INTER_CUBIC)
    last, x = None, 15
    for i in range(32):
        x += (1 + i % 2) * (1 if i % 16 < 8 else -1)                 # there and back
        s = view.shrink(picture(F, x, 20, room + r.integers(0, 20, 3).astype(np.uint8)), RECT)     # the light in the room changes a little
        if last:
            C.add(last.game, s.game, view.compare(last, s, INNER))
        last = s
    m = C.mask()
    assert m[1:7, 23:29].all() and not m[:, :20].any()
    assert view.clear({'Right': (6., -3.), 'Left': (-5., -3.)}, [], 'me', m, (32., 32.)) == {'Right': False, 'Left': True, 'me': True}
    assert not view.Cover().mask().any()                             # without own steps nobody knows it


def test_words_of_another_player_hide_the_place():
    talk = [('A', 2., 1., [('exori', .9)])]
    assert view.clear({'A': (2., 1.), 'B': (2.3, 1.2), 'C': (-4., 1.)}, talk, 'me', None, (64., 64.)) == {'A': True, 'B': False, 'C': True, 'me': True}
    assert view.clear({}, [], None, None, (64., 64.)) == {'': True}
