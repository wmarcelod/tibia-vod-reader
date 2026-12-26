import numpy as np
import pytest

from conftest import noise, outlined
from tibia_vod_reader.message import SENTENCES, Status

WHITE = (240, 240, 240)


@pytest.mark.parametrize('text', list(SENTENCES))
def test_status_line(font, gl, text):
    a = noise(500, 700)
    outlined(a, font, text, 350, 495, WHITE)
    r = Status(gl).read(a)
    assert r and r[0] == text and r[1] > .8


def test_other_text_is_no_status_line(font, gl):
    S = Status(gl)
    a = noise(500, 700)
    assert S.read(a) is None
    outlined(a, font, 'You see a wooden chair.', 350, 495, WHITE)
    assert S.read(a) is None
    b = noise(500, 700)
    outlined(b, font, 'You are exhausted.', 200, 495, WHITE)         # words of the stream at another place
    outlined(b, font, 'You are exhausted.', 350, 300, WHITE)
    assert S.read(b) is None
