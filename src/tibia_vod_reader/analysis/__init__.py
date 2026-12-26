"""Analysis of a reading: ``analyse(path)`` -> plain numbers.  Needs only numpy and the standard library, never the video.

Each section is a function ``Reading -> dict`` with ``measured`` (False: this part was not visible) and ``notes`` (limits and warnings as
codes; the sentences are in ``texts.py``).  Times are seconds, health is percent, distances are tiles, rates are per hour."""
from __future__ import annotations

from . import fight, members, places, roles, status, stops
from .data import Reading, load

SECTIONS = {'coverage': status.coverage, 'casts': fight.casts, 'choice': fight.choice, 'heals': fight.heals, 'members': members.totals, 'life': status.life,
            'party_health': members.health, 'supplies': status.supplies, 'xp': status.xp, 'movement': places.movement, 'party': places.party,
            'places': members.places, 'beside': members.beside, 'boxes': stops.measure, 'kills': stops.kills}
VERSION = 1                                                          # of the keys


def read(path: str, leader: str | None = None, start: float | None = None, end: float | None = None, anonymous: bool = False, number: int = 1) -> Reading:
    """Load a file and find the vocations and the leader.  ``anonymous``: every name becomes a role before anything is measured, so no
    section ever sees a name; the file is called ``reading 1``."""
    r = load(path, start, end)
    roles.assign(r, leader, not anonymous)
    if anonymous:
        r.rename(roles.labels(r))
        for c in r.casts:                                            # words that are no spell can hold a name
            c.words = c.words if c.words in r.spells else 'other'
        r.path, r.anonymous = f'reading {number}', True
    return r


def measure(r: Reading, only: list[str] | None = None) -> dict:
    """All sections, or the ones in ``only``."""
    if bad := [k for k in only or () if k not in SECTIONS]:
        raise ValueError(f"there is no section {', '.join(bad)}; the sections are: {', '.join(SECTIONS)}")
    return {'analysis': VERSION, 'file': r.path, 'me': r.me, 'leader': r.leader, 'vocations': dict(r.vocations), 'seconds': round(r.seconds, 1),
            'camera': status.camera(r),
            **{k: f(r) for k, f in SECTIONS.items() if not only or k in only}}
