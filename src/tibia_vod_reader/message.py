"""The status line in the middle of the bottom edge of the game window: "You are exhausted.", "Sorry, not possible." ...

The line has always the same place and only a few sentences, so whole sentences are compared.  No letter is read: another sentence is not found."""
from __future__ import annotations

import cv2
import numpy as np

from .text import Glyphs, _soften

SENTENCES = {'You are exhausted.': 'exhausted', 'Sorry, not possible.': 'not possible', 'Target lost.': 'other', 'Destination is out of range.': 'other',
             'There is not enough room.': 'other', 'There is no way.': 'other'}
SIDE, UP = 4, 4                                                      # the sentence is looked for within these columns and rows
SURE, AHEAD = .6, .12                                                # in 13 videos: right sentences from .64, other pictures up to .50


class Status:
    def __init__(self, gl: Glyphs):
        self.models = []
        for s in SENTENCES:
            ink, line = gl.font.outlined(s)
            m = _soften(np.pad(ink.astype(np.float32), 1), gl.scale)
            d = np.clip(_soften(np.pad((ink | line).astype(np.float32), 1), gl.scale), 0, 1)
            self.models.append((s, m, d))

    def read(self, G: np.ndarray) -> tuple[str, float] | None:
        """``G``: game window (BGR) at client scale.  -> (sentence, confidence)."""
        h, W = self.models[0][1].shape[0] + UP, G.shape[1]
        if G.shape[0] < 200 or W < 300:
            return None
        v = G[-h:].min(axis=2).astype(np.float32)                    # the letters are white, the ground is dark or has a colour
        found = []
        for s, m, d in self.models:
            x = (W - m.shape[1]) // 2 - SIDE
            c = cv2.matchTemplate(v[:, x:x + m.shape[1] + 2 * SIDE], m, cv2.TM_CCOEFF_NORMED, mask=d)
            found.append((float(np.nan_to_num(c, nan=0., posinf=0., neginf=0.).max()), s))
        found.sort(reverse=True)
        return (found[0][1], round(min(1., found[0][0]), 2)) if found[0][0] >= SURE and found[0][0] - found[1][0] >= AHEAD else None
