"""Corrections by hand, on artificial pictures."""
import cv2
import numpy as np
import pytest

from tibia_vod_reader import boxes, cli, fix, layout
from tibia_vod_reader.text import Scale


def empty(w=900, h=700):
    return layout.Layout(w, h, Scale(1., 1., .1), {k: layout.missing('x') for k in layout.PARTS})


def group(img, x, y, parts):
    for a, b, w, h in parts.values():
        img[y + b:y + b + h, x + a] = img[y + b, x + a:x + a + w] = 25
        img[y + b:y + b + h, x + a + w - 1] = img[y + b + h - 1, x + a:x + a + w] = 115


def test_a_box_near_the_equipment_finds_the_slots():
    q = np.full((700, 900, 3), 70, np.uint8)
    group(q, 700, 200, boxes.EQUIPMENT)
    lay = empty()
    assert fix.correct(lay, [q] * 3, 'equipment', (691, 188, 815, 351))
    p = lay.parts['equipment']
    assert p['rect'] == [700, 200, 808, 342] and p['by_hand']
    assert not fix.correct(lay, [q] * 3, 'equipment', (691, 188, 815, 351), exact=True)
    assert lay.rect('equipment') == (691, 188, 799, 330)


def test_a_box_near_the_minimap_finds_its_border():
    q = np.full((700, 900, 3), 70, np.uint8)
    q[97:211, 645:755] = 116                                         # light frame, then the dark line around the map
    q[99:210, 647:754] = 23
    q[100:209, 648:754] = np.random.default_rng(1).choice([0, 102, 153], (109, 106, 3))
    q[209:210, 648:755], q[210:212, 645:757] = 116, 70
    q[100:210, 754], q[97:212, 755:757] = 116, 70
    lay = empty()
    fix.correct(lay, [q] * 3, 'minimap', (640, 92, 758, 214))
    x0, y0, x1, y1 = lay.rect('minimap')
    assert abs(x0 - 648) <= 1 and abs(y0 - 100) <= 1 and (x1 - x0, y1 - y0) == (106, 109)


@pytest.mark.parametrize('d', [0, 9])
def test_a_box_near_the_game_window_finds_the_moving_picture(d):
    r = np.random.default_rng(2)
    F = []
    for _ in range(10):
        q = np.full((700, 900, 3), 70, np.uint8)
        q[50:380, 200:650] = cv2.resize(r.integers(0, 255, (33, 45, 3), np.uint8), (450, 330), interpolation=cv2.INTER_NEAREST)
        F.append(q)
    lay = empty()
    assert fix.correct(lay, F, 'game_window', (200 - d, 50 + d, 650 + d, 380 - d))
    assert np.abs(np.array(lay.rect('game_window')) - (200, 50, 650, 380)).max() < 1
    still = [F[0]] * 10                                              # nothing moves: the box is used, with the right shape
    assert not fix.correct(lay, still, 'game_window', (200, 50, 660, 380))
    x0, y0, x1, y1 = lay.rect('game_window')
    assert (x1 - x0) / (y1 - y0) == pytest.approx(15 / 11, abs=.001) and abs(x0 - 200) < 6


def test_action_bars_in_a_box_replace_only_what_was_there():
    q = np.full((700, 900, 3), 70, np.uint8)
    for i in range(12):                                              # a light frame, and a dark line around it
        cv2.rectangle(q, (99 + 36 * i, 599), (134 + 36 * i, 634), (25, 25, 25), 1)
        cv2.rectangle(q, (100 + 36 * i, 600), (133 + 36 * i, 633), (115, 115, 115), 1)
    lay = empty()
    lay.parts['action_bars'] = {'found': True, 'slot': [34, 34], 'bars': [{'horizontal': True, 'confidence': 1., 'slots': [[104 + 36 * i, 603] for i in range(8)]},
                                                                          {'horizontal': False, 'confidence': 1., 'slots': [[20, 36 * i] for i in range(8)]}]}
    fix.correct(lay, [q] * 3, 'action_bars', (90, 590, 545, 645))
    bars = lay.parts['action_bars']['bars']
    assert [b['horizontal'] for b in bars] == [False, True] and bars[1]['slots'] == [[100 + 36 * i, 600] for i in range(12)]
    with pytest.raises(ValueError, match='in this box'):
        fix.correct(lay, [q] * 3, 'action_bars', (300, 100, 700, 200))


def test_the_own_bars_are_found_together():
    F = []
    for i in range(6):
        q = np.full((700, 900, 3), 40, np.uint8)
        q[20:30, 300:300 + 150 - 5 * i] = (0, 0, 200)
        q[34:44, 300:440] = (200, 40, 40)
        F.append(q)
    lay = empty()
    fix.correct(lay, F, 'hp', (290, 12, 460, 52))
    assert np.abs(np.array(lay.rect('hp')[:2] + lay.rect('mana')[:2]) - (300, 20, 300, 34)).max() <= 1
    with pytest.raises(ValueError, match='in this box'):
        fix.correct(lay, F, 'hp', (500, 200, 700, 300))


def test_a_list_is_moved_to_its_health_bars():
    q = np.full((700, 900, 3), 70, np.uint8)
    for i in range(4):
        q[140 + 22 * i:142 + 22 * i, 526:526 + 131 - 30 * i] = (0, 190, 0)
    lay = empty()
    assert fix.correct(lay, [q] * 2, 'battle_list', (492, 105, 690, 260))
    assert lay.rect('battle_list') == (500, 105, 675, 260)
    fix.correct(lay, [q] * 2, 'battle_list', (492, 130, 690, 260))    # the title and the first name are not in the box
    assert lay.rect('battle_list') == (500, 112, 675, 260)


def test_a_part_that_is_not_on_the_screen():
    lay = empty()
    lay.parts['hp'] = lay.parts['mana'] = {'found': True, 'rect': [0, 0, 9, 9]}
    assert fix.correct(lay, [], 'hp', None) and not lay.has('hp') and not lay.has('mana')
    fix.correct(lay, [], 'action_bars', None)
    assert lay.parts['action_bars']['bars'] == []
    with pytest.raises(ValueError):
        fix.correct(lay, [], 'panels', None)


def test_box_on_the_command_line():
    assert cli.corners('1,2,30.5,40') == (1., 2., 30.5, 40.)
    for t in ('1,2,3', 'a,b,c,d', ''):
        with pytest.raises(cli.argparse.ArgumentTypeError):
            cli.corners(t)
