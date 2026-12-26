import argparse
import struct
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from conftest import noise, plain
from tibia_vod_reader import boxes, gamedata, layout, mapmatch, slots
from tibia_vod_reader.cli import seconds
from tibia_vod_reader.text import Scale, glyphs


@pytest.fixture()
def client(tmp_path):
    """A folder that looks like an installed client: three creature names and two explored map squares."""
    (tmp_path / 'assets').mkdir()
    (tmp_path / 'minimap').mkdir()
    entry = lambda i, n: b'\x0a' + bytes([len(n) + 4]) + b'\x08' + bytes([i]) + b'\x12' + bytes([len(n)]) + n
    (tmp_path / 'assets' / 'staticdata-0.dat').write_bytes(b''.join(entry(i, n) for i, n in enumerate((b'stone golem', b'hero', b'swamp warden'), 1)))
    r = np.random.default_rng(5)
    for x in (32000, 32256):
        a = cv2.resize(r.integers(0, 6, (52, 52, 3), np.uint8) * 51, (256, 256), interpolation=cv2.INTER_NEAREST)
        cv2.imencode('.png', a)[1].tofile(str(tmp_path / 'minimap' / f'Minimap_Color_{x}_31744_7.png'))
    return tmp_path


def test_client_files(client):
    assert gamedata.client_dir('-') is None
    d = gamedata.client_dir(str(client))
    assert set(gamedata.creature_names(d)) == {'stone golem', 'hero', 'swamp warden'}
    assert set(gamedata.map_files(d)) == {(32000, 31744, 7), (32256, 31744, 7)}


@pytest.mark.parametrize('zoom', [1, 2])
def test_position(client, zoom):
    w = mapmatch.WorldMap(client)
    x0, y0, a = w.floor(7)
    big = cv2.resize(a, None, fx=zoom, fy=zoom, interpolation=cv2.INTER_NEAREST)
    cx, cy = (int(c) for c in mapmatch.CROSS)
    for i, (x, y) in enumerate([(32200, 31850), (32201, 31851), (32203, 31851)]):
        ox, oy = (x - x0) * zoom - cx, (y - y0) * zoom - cy
        p = w.locate(i * .5, big[oy:oy + mapmatch.H, ox:ox + mapmatch.W], 7)
    assert p and max(abs(p.x - 32203), abs(p.y - 31851)) <= 1 and p.z == 7 and p.zoom == zoom


@pytest.mark.parametrize('floor', [0, 7, 15])
def test_floor_slider(floor):
    a = np.full((mapmatch.H, mapmatch.WIDE, 3), 65, np.uint8)
    y = int(mapmatch.FLOOR0) + 4 * floor
    a[max(0, y - 3):y + 4, 156:161] = 130
    assert mapmatch.floor_of(a)[0] == floor


def test_looks():
    k = slots.Looks()
    a, b = noise(20, 28, 1, 0, 255), noise(20, 28, 2, 0, 255)
    near = np.clip(a.astype(int) + np.random.default_rng(0).integers(-6, 7, a.shape), 0, 255).astype(np.uint8)
    assert [k.id(p) for p in (a, b, near, a, b)] == [1, 2, 1, 1, 2]
    other = slots.Looks()
    other.id(b), other.id(a)
    assert k.merge(other) == {0: 0, 1: 2, 2: 1}


def test_equipment_change():
    x, y, w, h = slots.EQUIPMENT['ring']
    a = np.full((142, 108, 3), 60, np.uint8)
    b = a.copy()
    b[y:y + h, x:x + w] = noise(h, w, 4, 0, 255)
    E, out = slots.Equipment(), []
    for t, p in enumerate([a, a, a, b, b, b, a, a]):
        out += E.read(t, p)
    assert [(o['t'], o['slot'], o['from'], o['to']) for o in out] == [(3, 'ring', 1, 2), (6, 'ring', 2, 1)]


def test_icon_names():
    new = [{'t': t, 'icon': i} for t, i in ((1, 1), (3, 2), (7, 1), (9, 2), (13, 1))]
    casts = [(1.2, 'exori'), (3.1, 'exura'), (7.1, 'exori'), (9., 'exura'), (13., 'exori')]
    assert {k: v[0] for k, v in slots.name_icons(new, casts).items()} == {1: 'exori', 2: 'exura'}


def test_layout_file(tmp_path):
    a = layout.Layout(1280, 720, Scale(.75, .75, .5), {'game_window': {'found': True, 'rect': [10., 20., 760., 570.]}}, 3., 9.)
    layout.save([a], str(tmp_path / 'l.json'))
    b, = layout.load(str(tmp_path / 'l.json'))
    assert b.as_dict() == a.as_dict() and b.tile == (50., 50.) and b.has('game_window') and not b.has('minimap')


def test_times():
    assert (seconds('95'), seconds('1:35'), seconds('1:18:47')) == (95, 95, 4727)
    with pytest.raises(argparse.ArgumentTypeError):
        seconds('1h')


def test_animated_item_is_no_change():
    a = noise(20, 28, 1, 0, 255)
    b = a.copy()
    b[8:12, 10:14] = 255
    E = [{'t': 2. * i, 'slot': 'ring', 'from': 1 + i % 2, 'to': 2 - i % 2} for i in range(12)] + [{'t': 40., 'slot': 'ring', 'from': 1, 'to': 3}]
    looks = {k: [] for k in slots.WORN}
    looks['ring'] = [a, b, noise(20, 28, 9, 0, 255)]
    assert slots.moving_pictures(E, looks) == E[:4] + E[-1:]         # at first nobody knows that it is animated
    looks['ring'][1] = noise(20, 28, 7, 0, 255)                      # two different items: every change counts
    assert slots.moving_pictures(E, looks) == E
    B = [{**e, 'slot': 'backpack'} for e in E]                       # nobody changes the backpack again and again
    assert slots.moving_pictures(B, {**looks, 'backpack': looks['ring']}) == B[:4] + B[-1:]


@pytest.mark.parametrize('n', [7, 24, 180, 1547])
def test_slot_numbers(font, n):
    small = glyphs(Scale(1., 1., .1), font.path, 8)
    lay = layout.Layout(100, 60, Scale(1., 1., .1), {'action_bars': {'found': True, 'bars': [{'horizontal': True, 'slots': [[20., 10.]]}]}})

    def picture(n):
        q = np.full((60, 100, 3), 70, np.uint8)
        c = q[10:44, 20:54]
        c[4:20, 6:26] = (40, 40, 180)
        w = small.font.width(str(n))
        m = small.font.mask(str(n))[:10]                             # rows above the baseline
        p = c[30 - 10:30, 31 - w - 1:31 - w - 1 + m.shape[1]]
        dark = cv2.dilate((m[:, :p.shape[1]] > .3).astype(np.uint8), np.ones((3, 3))) > 0
        p[dark] = 0
        np.maximum(p, (m[:, :p.shape[1], None] * 225).astype(np.uint8), out=p)
        return q
    A = slots.Amounts(lay, small)
    A.read(0, picture(n)), A.read(.5, picture(n))
    assert A.count == [n]
    out = A.read(1., picture(n - 1)) + A.read(1.5, picture(n - 1))
    assert [(o['from'], o['to']) for o in out] == [(n, n - 1)]


def test_empty_slot():
    p = np.full((20, 28, 3), 60, np.uint8)
    p[5:15, 8:20] = 100
    assert slots.is_empty(p)
    p[6:14, 9:19] = 200                                              # a grey item has white and black
    assert not slots.is_empty(p)


def test_cooldown_icon_starts_once():
    """The line of a new spell starts full and gets shorter: only the start is an event."""
    rng = np.random.default_rng(1)
    icon = rng.integers(40, 150, (24, 22, 3), np.uint8)
    p = {'found': True, 'rect': (0, 0, 247, 24), 'pitch': 25, 'groups': 10, 'dynamic_x': 255}
    C = slots.Cooldowns(SimpleNamespace(parts={'cooldowns': p}))
    new = []
    for i, n in enumerate((20, 15, 10, 5, 3, 20, 16)):
        c = np.full((24, 555, 3), 60, np.uint8)
        c[:, 255:277] = icon
        c[21:23, 256:276] = 0
        c[21:23, 256:256 + n] = 230
        new += C.read(i * .5, lambda x, y, w, h: c[y:y + h, x:x + w])[1]
    assert [(e['t'], e['left']) for e in new] == [(0., 1.), (2.5, 1.)]


def test_no_change_to_the_same_or_an_unknown_picture():
    e = [{'t': 1., 'slot': 'ring', 'from': 1, 'to': 1}, {'t': 2., 'slot': 'ring', 'from': 1, 'to': 0}, {'t': 9., 'slot': 'ring', 'from': 1, 'to': 2}]
    assert [o['t'] for o in slots.moving_pictures(e, {k: [] for k in slots.WORN})] == [9.]


@pytest.mark.parametrize('dx, dy', [(0., 0.), (.4, -.6), (-.7, .3)])
def test_map_corner_of_a_small_video(dx, dy):
    """The corner of the map is found with a part of a pixel."""
    k = 10                                                           # the picture is drawn ten times larger, then made small
    b = np.full((160 * k, 160 * k), 72, np.float32)
    x, y = round((30 + dx) * k), round((20 + dy) * k)
    X, Y = x + 106 * k, y + 109 * k
    b[y - 5 * k:y - 3 * k, x - k:X + k] = 116
    b[y - k:Y, x - k:X] = 23
    b[y - k:Y + k, X:X + k] = b[Y:Y + k, x - k:X + k] = 116
    b[y:Y, x:X] = 90
    g = cv2.resize(cv2.GaussianBlur(b, (0, 0), .7 * k), (160, 160), interpolation=cv2.INTER_AREA)
    p, q = boxes.soft_corner(g, 30, 20, .7)
    assert abs(p - 30 - dx) < .2 and abs(q - 20 - dy) < .2


def test_a_panel_that_touches_the_upper_side_of_the_video(gl):
    """Its title starts above the picture: no error, and the panel is found by its close button."""
    g = np.full((400, 400), 60, np.uint8)
    button = np.random.default_rng(3).integers(40, 220, (17, 17), np.uint8)
    places = [(20, 100), (200, 100), (20, 300)]
    for x, y in places:
        g[y - 13:y + 4, x + layout.CLOSE_X - 9:x + layout.CLOSE_X + 8] = button
    g[:15, 200 + layout.CLOSE_X - 9:200 + layout.CLOSE_X + 8] = button[2:]
    found = [('', x, y, .9) for x, y in places]
    P = layout._panels(g, gl, found, (0, 0, 0, 0))
    assert {(p['x'], p['y']) for p in P} == {*places, (200, 11)}


def test_a_container_is_no_battle_list(gl, font):
    """Bars alone are not enough: a list has a name over most of them."""
    def panel(text):
        q = np.full((200, 175, 3), 70, np.uint8)
        for y in range(40, 180, 22):
            q[y:y + 3, 26:120] = (0, 190, 0)
            if text:
                plain(q, font, text, 26, y - 4)
        return q
    box = (0, 0, 175, 200)
    assert layout._has_names([panel('Stone Golem')] * 2, box, gl)
    assert not layout._has_names([panel('')] * 2, box, gl)


def test_a_qr_code_is_no_minimap():
    """Black and white fit the colours of the map, so the share of white decides."""
    v = np.full((300, 400), 72, np.uint8)
    q = np.dstack([v] * 3)
    x, y = 200, 60
    q[y - 1:y + 110, x - 1:x + 107] = 23
    cells = np.random.default_rng(1).integers(0, 2, (28, 27), np.uint8)
    draw = lambda a, b: np.where(np.kron(cells, np.ones((4, 4), np.uint8))[:109, :106, None] == 1, a, b).astype(np.uint8)
    frame = lambda a, b: (lambda c: (c.__setitem__((slice(y, y + 109), slice(x, x + 106)), draw(a, b)), c)[1])(q.copy())
    qr, land = frame((255, 255, 255), (0, 0, 0)), frame((153, 153, 153), (0, 51, 255))
    find = lambda c: boxes.find_minimap(c.max(2), [c] * 3, thr=.2, sure=.2)
    assert find(qr) is None and find(land) is not None


def test_layout_command_without_a_game(tmp_path, monkeypatch, capsys):
    from tibia_vod_reader import pipeline, video
    from tibia_vod_reader.cli import main
    f = tmp_path / 'other.mp4'
    f.write_bytes(b'x')
    monkeypatch.setattr(video, 'probe', lambda p: None)
    monkeypatch.setattr(pipeline, 'find_layouts', lambda *a, **k: [])
    assert main(['layout', str(f)]) == 1
    assert 'no game client' in capsys.readouterr().err
    assert not (tmp_path / 'other.layout.json').exists()
