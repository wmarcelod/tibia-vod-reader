"""The table of spells: words, cooldown, group and vocations.  Nothing here needs a picture, so it starts fast."""
from __future__ import annotations

from importlib import resources
from typing import NamedTuple

GROUP_COOLDOWN = {'attack': 2., 'healing': 1., 'support': 2.}


class Spell(NamedTuple):
    cooldown: float                                                  # seconds until the same spell is ready again
    group: str                                                       # attack, healing or support
    group_cooldown: float                                            # seconds until another spell of the group is possible
    vocations: tuple[str, ...]                                       # empty: not known


def _group(words: str) -> str:
    """For lines with only words and cooldown."""
    return 'attack' if words.startswith(('exori', 'exevo')) else 'healing' if words.startswith('exura') else 'support'


def spell_table(path: str | None = None) -> dict[str, Spell]:
    t = open(path, encoding='utf-8').read() if path else resources.files(__package__).joinpath('data/spells.txt').read_text('utf-8')
    out = {}
    for l in t.splitlines():
        if l.strip() and not l.startswith('#'):
            w, c, g, gc, v = ([p.strip() for p in l.split('\t')] + [''] * 5)[:5]
            g = g or _group(w)
            out[w] = Spell(float(c or 2), g, float(gc or GROUP_COOLDOWN.get(g, 2.)), tuple(k for k in v.split(',') if k))
    return out


def spell_book(path: str | None = None) -> dict[str, float]:
    """Spell words -> cooldown in seconds."""
    return {w: s.cooldown for w, s in spell_table(path).items()}


def parts(text: str) -> tuple[str, str | None]:
    """``exura sio "Some Knight"`` -> (words, target)."""
    w, _, n = text.partition('"')
    return w.strip(), n.strip().removesuffix('"').strip() or None
