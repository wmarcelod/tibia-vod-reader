import cv2
import numpy as np
import pytest

from conftest import noise, plain
from tibia_vod_reader import lists
from tibia_vod_reader.counters import (TOP, TYPES, Figures, Members, by_type, member_records, rising, steady)
from tibia_vod_reader.layout import Layout
from tibia_vod_reader.reader import FrameReader, healing, panel_title
from tibia_vod_reader.text import Scale, glyphs, native

RED, BLUE, GREEN, ORANGE, YELLOW = (40, 40, 220), (220, 130, 40), (60, 190, 60), (90, 140, 230), (70, 230, 240)
PARTY = [('Some Knight', 14916599, 13008207, 5786967), ('Some Druid', -23986, 11879863, 3102666), ('Some Monk', 126003, 9111111, 804322)]


def right(img, font, text, end, base, colour=(192, 192, 192)):
    plain(img, font, text, end - font.width(text), base, colour)


def party_panel(font, members, leader='Some Druid', height=None):
    """A Party Hunt panel at client scale: name, then balance with a coin, damage and healing, each with a small picture."""
    a = noise(height or 40 + 70 * len(members), 176, lo=64, hi=74)
    for i, (name, *values) in enumerate(members):
        y = 40 + 67 * i
        if name == leader:
            cv2.fillConvexPoly(a, np.array([(5, y - 9), (15, y - 9), (10, y)]), YELLOW)
        plain(a, font, name, 20 if name == leader else 6, y, YELLOW if name == leader else (192, 192, 192))
        for k, v in enumerate(values):
            b = y + 18 * (k + 1)
            if v is None:
                continue
            a[b - 9:b, 10:20] = 70
            if k == 0:
                a[b - 9:b, 11:14], a[b - 9:b, 16:19] = GREEN, RED
                cv2.circle(a, (150, b - 4), 4, (20, 190, 250), -1)
            elif k == 1:
                a[b - 8:b - 1, 11:19] = RED
            else:
                a[b - 9:b, 13:17] = a[b - 6:b - 3, 11:19] = BLUE
            right(a, font, f'{v:,}', 145 if k == 0 else 156, b, (GREEN if v >= 0 else ORANGE) if k == 0 else (192, 192, 192))
    return a


@pytest.mark.parametrize('n', [7, 11, 619, 1111, 80648, 111111, 5948224, 19701529, 111711171, 1234567890])
def test_numbers(font, gl, n):
    a = noise(40, 160, lo=64, hi=74)
    right(a, font, f'{n:,}', 154, 25)
    r = Figures(gl).read(a.max(2), 25, 153)
    assert r and r[0] == n and r[1] > .85


def test_a_narrow_one(font, gl, verdana):
    """In some videos the 1 is one pixel narrower than the other digits: the first numbers show it."""
    F = Figures(gl)
    for n in (11711411, 1916131, 111):
        a = noise(40, 160, lo=64, hi=74)
        x = 154
        for i, c in enumerate(reversed(f'{n:,}')):
            x -= font.adv[c] - (c == '1')
            plain(a, font, c, x, 25, (192, 192, 192))
        r = F.read(a.max(2), 25, 153)
        assert r and r[0] == n and r[1] > .85


def test_a_lost_first_digit_is_no_number(font, gl):
    a = noise(40, 160, lo=64, hi=74)
    right(a, font, '8,877,304', 154, 25)
    x = 154 - font.width('8,877,304')
    a[15:26, x:x + 4] = 70                                           # half of the 8 is covered
    r = Figures(gl).read(a.max(2), 25, 153)
    assert r is None or r[1] < .7 or r[0] == 8877304


def test_members(font, gl):
    M = Members(gl)
    a = party_panel(font, PARTY)
    for _ in range(2):                                               # the second time nothing changed: the same answer from memory
        got = [(m['name'], m['balance'], m['damage'], m['healing']) for m in M.read(a)]
        assert got == PARTY
    b = party_panel(font, [('Some Knight', 14916599, 13009999, 5786967), *PARTY[1:]])
    assert M.read(b)[0]['damage'] == 13009999


def test_members_of_a_half_covered_panel(font, gl):
    a = party_panel(font, PARTY)
    a[0:TOP + 26] = 70                                               # scrolled: the first name is not visible, its numbers are
    a[40 + 67 + 30:40 + 67 + 38, 100:150] = 70                       # something hides one number
    got = Members(gl).read(a)
    assert [m['name'] for m in got] == ['Some Druid', 'Some Monk']
    assert got[0]['damage'] is None and got[0]['healing'] == 3102666


def test_members_of_a_small_video(font, verdana):
    """The panel in a video where a client pixel is 0.75 video pixels, and one where it is 0.5: that is too small to be sure."""
    a = party_panel(font, PARTY)
    for k, some in ((.75, True), (.5, False)):
        v = cv2.resize(a, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
        s = Scale(k, k, .5)
        got = Members(glyphs(s, font.path)).read(native(v, s, 0, 0, a.shape[1], a.shape[0]))
        true = {n: dict(zip(('balance', 'damage', 'healing'), v)) for n, *v in PARTY}
        values = [(m[k], true.get(m['name'], {}).get(k)) for m in got for k in ('balance', 'damage', 'healing') if m[k] is not None]
        assert all(x == y for x, y in values) and (len(values) >= 6) == some


def test_damage_by_type(font, gl):
    a = noise(120, 176, lo=64, hi=74)
    rows = [('Fire', 1103368, '12.1'), ('Physical', 46902269, '90.0'), ('Holy', 253198, '3.2'), ('Death', 7, '0.1')]
    for i, (k, n, p) in enumerate(rows):
        y = 40 + 15 * i
        a[y - 9:y, 5:14] = np.clip(69 + np.array(TYPES[k]), 0, 255)
        right(a, font, f'({p}%)', 156, y)
        right(a, font, f'{n:,}', 156 - font.width(f'({p}%)') - 4, y)
    plain(a, font, 'Max-DPS:', 6, 110)
    right(a, font, '11,087', 156, 110)
    got = by_type(a, Figures(gl))
    assert [(k, n) for k, n, *_ in got] == [(k, n) for k, n, _ in rows]
    rest = lists.table(a, gl, None, [o[3] for o in got])
    assert [(o[0], o[1]) for o in rest] == [('Max-DPS', 11087)]


def test_a_long_name_that_reaches_its_value(font, gl):
    a = noise(60, 176, lo=64, hi=74)
    plain(a, font, 'some worm', 6, 40)
    right(a, font, '29.1%', 156, 40)
    x = 6 + font.width('some worm')
    plain(a, font, 'x' * ((156 - font.width('29.1%') - 5 - x) // font.adv['x']), x, 40)
    (name, v, *_), = lists.table(a, gl)
    assert v == 29.1 and name.startswith('some worm')


def test_a_long_number_that_reaches_its_label(font, gl):
    a = noise(60, 176, lo=64, hi=74)
    plain(a, font, 'Gold Value:', 6, 40)
    right(a, font, '1,574,760', 145, 40)
    a[31:41, 148:156] = (20, 190, 250)                               # the coin
    assert [(k, v) for k, v, *_ in lists.table(a, gl)] == [('Gold Value', 1574760)]


def test_the_colour_gives_the_sign_of_a_balance(font, gl):
    a = noise(120, 176, lo=64, hi=74)
    for i, (label, text, colour) in enumerate((('Balance:', '334 k', ORANGE), ('Balance:', '7,411 k', GREEN), ('Balance:', '-150 k', ORANGE), ('Balance:', '9,000', (192, 192, 192)),
                                               ('Loot:', '0', (192, 192, 192)))):
        plain(a, font, label, 6, 40 + 18 * i)
        right(a, font, text, 145, 40 + 18 * i, colour)
        cv2.circle(a, (151, 36 + 18 * i), 4, (20, 190, 250), -1)
    got = [(k, v) for k, v, *_ in lists.table(a, gl) if v is not None]
    assert got == [('Balance', -334000), ('Balance', 7411000), ('Balance', -150000), ('Loot', 0)]                  # white: the sign is not known


def test_labels_of_a_soft_video():
    assert [lists.label(t) for t in ('KP/h:', 'TataL', 'Leadei', 'Max-DPS', 'Max-HPS', 'stone rat')] == ['XP/h', 'Total', 'Leadei', 'Max-DPS', 'Max-HPS', 'stone rat']


def test_a_comma_that_was_read_as_a_point():
    assert lists.value('266.018') is None and lists.value('14,379.963') is None and lists.value('12.1%') == 12.1 and lists.value('266,018') == 266018


def test_a_line_with_an_unknown_picture_gives_no_label(font, gl):
    a = noise(60, 176, lo=64, hi=74)
    a[31:40, 5:14] = (250, 250, 250)
    right(a, font, '(12.1%)', 156, 40)
    right(a, font, '1,103,368', 156 - font.width('(12.1%)') - 4, 40)
    (kind, n, _, row), = by_type(a, Figures(gl))
    assert kind is None and n is None and lists.table(a, gl, None, [row]) == []


def test_panels_of_a_frame(font, gl):
    """All panels of one picture: no label for an unknown damage type and no killed monsters."""
    a = noise(150, 400, lo=64, hi=74)
    plain(a, font, 'Max-DPS:', 6, 40)
    right(a, font, '11,087', 156, 40)
    for y, colour in ((60, (250, 250, 250)), (75, np.clip(69 + np.array(TYPES['Fire']), 0, 255))):
        a[y - 9:y, 5:14] = colour
        right(a, font, '(12.1%)', 156, y)
        right(a, font, f'{1103368 + y:,}', 156 - font.width('(12.1%)') - 4, y)
    plain(a, font, 'Loot:', 206, 40)
    right(a, font, '12,345', 356, 40)
    plain(a, font, '35x some rat', 218, 60)
    right(a, font, 'king', 356, 60)
    parts = {'panels': {'items': [{'title': t, 'rect': [x, 0, x + 176, 150]} for t, x in (('Input Analyser', 0), ('Hunt Anolyser', 200), ('Party List', 200))]}}
    R = FrameReader(Layout(400, 150, gl.scale, parts), client='-')
    assert {k: [(l, v) for l, v, _ in L] for k, L in R.tables(a).items()} == {'Input Analyser': [('Max-DPS', 11087), ('Fire', 1103443)], 'Hunt Analyser': [('Loot', 12345)]}
    assert R.tables(a) == {}                                         # nothing changed


@pytest.mark.parametrize('hp', [8, 62, 131])
def test_the_edge_of_a_health_bar_is_not_a_second_member(font, gl, hp):
    """In a soft video a few pixels above the bar can have its colour, with a row between them that has not."""
    a = noise(80, 176, lo=64, hi=74)
    plain(a, font, 'Some Knight', lists.BAR_X + 1, 38)
    a[41:47, lists.BAR_X:lists.BAR_X + lists.BAR_W] = 20
    a[43:46, lists.BAR_X:lists.BAR_X + hp] = GREEN
    a[41, lists.BAR_X:lists.BAR_X + 5] = GREEN
    a[49:52, lists.BAR_X:lists.BAR_X + 100] = BLUE
    r, = lists.rows(a, gl, True)
    assert (r['name'], r['hp'], r['mana']) == ('Some Knight', round(100 * hp / lists.BAR_W, 1), 76.3)


def test_total_of_healing_is_not_the_total_of_damage():
    L = [('Damage', None, .9, 28), ('Total', 100, .9, 45), ('Max-DPS', 9, .9, 60), ('All-Time High', 11, .9, 75), ('Healing', None, .9, 90),
         ('Total', 50, .9, 105), ('Max-HPS', 5, .9, 120), ('All-Time High', 6, .9, 135)]
    assert [k for k, v, *_ in healing(L) if v is not None] == ['Total', 'Max-DPS', 'All-Time High', 'Healing Total', 'Max-HPS', 'Healing All-Time High']
    assert [k for k, *_ in healing(L[5:])] == ['Healing Total', 'Max-HPS', 'Healing All-Time High']              # scrolled down
    assert healing([('Total', 50, .9, 105)]) == []                   # damage or healing?


@pytest.mark.parametrize('read,title', [('Party Hunt', 'Party Hunt'), ('Party4!unt', 'Party Hunt'), ('Suppls Analyser', 'Supply Analyser'),
                                        ('Bonus Analyser', None), ('Misc Analyser', None), ('Party List', None), ('Unlisted Panel', None)])
def test_panel_titles(read, title):
    assert panel_title(read) == title


def test_counters_do_not_go_down():
    true = [1000 * i + 50000 for i in range(40)]
    S = [(2. * i, v, .9) for i, v in enumerate(true)]
    for i, wrong in ((0, 9950000), (7, 97000), (15, 6500), (22, 9072000), (39, 8089000)):        # too high, too low, at both ends
        S[i] = (S[i][0], wrong, .72)
    keep = rising(S)
    assert [i for i, k in enumerate(keep) if not k] == [0, 7, 15, 22, 39]


def test_a_reset_is_no_error():
    S = [(2. * i, v, .9) for i, v in enumerate([*range(500000, 520000, 1000), *range(0, 20000, 1000)])]
    assert all(rising(S))
    S[30] = (60., 910000, .75)
    assert [i for i, k in enumerate(rising(S)) if not k] == [30]


def test_a_single_far_balance_is_wrong():
    V = [100, 105, 7105, 110, 90, 95000, 95100]                      # a big loot changes the balance and it stays there
    assert steady([(2. * i, v, .9) for i, v in enumerate(V)]) == [True, True, False, True, True, True, True]


def test_member_records():
    line = lambda name, d, h=5, b=None, c=.9: {'name': name, 'damage': d, 'healing': h, 'balance': b, 'c': {k: c for k, v in (('damage', d), ('healing', h), ('balance', b)) if v is not None}}
    frames = [(2. * i, [line('Some Knight' if i % 3 else 'Some Knlght', 1000 + 10 * min(i, 3)), line('Some Druid', None, None)]) for i in range(12)]
    frames[5][1][0].update(damage=99999)                             # a wrong digit
    out = member_records(frames, ['Some Knight'])
    assert {r['name'] for r in out} == {'Some Knight'}               # nothing was read of the druid
    assert [(r['t'], r['damage']) for r in out] == [(0., 1000), (2., 1010), (4., 1020), (6., 1030), (16., 1030)]
    assert set(out[0]) == {'type', 't', 'name', 'damage', 'healing', 'balance', 'conf'} and out[0]['balance'] is None
