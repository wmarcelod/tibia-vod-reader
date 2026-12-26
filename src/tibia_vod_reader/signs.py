"""Signs about the video itself: the clock of the client, a change of the floor, and cuts, where the video jumps to another moment."""
from __future__ import annotations

import re

CLOCK = re.compile(r'(\d\d):(\d\d)(?::(\d\d))?')
DAY = 86400
SLACK = 3.                                                           # seconds that chat, picture and stream may differ


def _seconds(text: str | None) -> tuple[int, int] | None:
    """``17:02`` -> (first second of this minute, 60), ``17:02:05`` -> (that second, 1)."""
    m = CLOCK.fullmatch(text or '')
    if not m or int(m[1]) > 23 or int(m[2]) > 59 or int(m[3] or 0) > 59:
        return None
    return 3600 * int(m[1]) + 60 * int(m[2]) + int(m[3] or 0), 1 if m[3] else 60


def clocks(lines: list[tuple[float, float, str | None]]) -> tuple[list[dict], list[dict]]:
    """``lines``: (picture with this new chat line, picture before it, clock of the line).

    -> (records when the minute changes, jumps [{'after', 't', 'known', 'seconds'}]).

    Clock minus video time stays the same while the video runs.  Every line gives a range for it, and all ranges together a narrow one.  A
    line outside is an old one (the chat was scrolled back), a wrong reading, or the first one after a jump: a jump needs more lines that
    agree with it, and to go back in time it needs more of them, for ten seconds."""
    out, jumps = [], []
    lo = hi = minute = last = None
    odd: list[tuple[float, float, float, int]] = []
    for t, before, text in lines:
        s = _seconds(text)
        if s is None:
            continue
        if lo is None:
            a, b = s[0] - t, s[0] + s[1] - before
        else:                                                        # the day that is the nearest one
            day = DAY * round(((lo + hi) / 2 + t - s[0]) / DAY)
            a, b = s[0] + day - t, s[0] + s[1] + day - before
        m = s[0] // 60 % 1440
        if lo is None or a <= hi + SLACK and b >= lo - SLACK:
            lo, hi = (a, b) if lo is None else (max(lo, min(a, hi)), min(hi, max(b, lo)))
            odd, last = [], t
            if m != minute:
                minute = m
                out.append({'t': round(t, 2), 'client': f'{m // 60:02}:{m % 60:02}'})
            continue
        odd = [o for o in odd if a <= o[1] + SLACK and b >= o[0] - SLACK] + [(a, b, t, m)]
        T = sorted({o[2] for o in odd})
        if len(odd) >= 2 and a > hi if a > hi else len(T) >= 3 and T[-1] - T[0] >= 10:
            jumps.append({'after': last, 't': T[0], 'known': t, 'seconds': round((max(o[0] for o in odd) + min(o[1] for o in odd)) / 2 - (lo + hi) / 2)})
            lo, hi, minute, last = max(o[0] for o in odd), min(o[1] for o in odd), None, t
            lo, hi = min(lo, hi), max(lo, hi)
            for _, _, u, k in odd:
                if k != minute:
                    minute = k
                    out.append({'t': round(u, 2), 'client': f'{k // 60:02}:{k % 60:02}', **({'known': round(t, 2)} if t > u else {})})
            odd = []
    return out, jumps


def _place(f: dict) -> tuple | None:
    return f['pos'] if f.get('pos') and f['pos'][3] >= .5 else None


def floors(frames: list[dict]) -> set[int]:
    """``id`` of the raw frames in which the floor is another one than the last time that it was read.  It needs the minimap."""
    out, last = set(), None
    for f in frames:
        p = _place(f)
        z = p[2] if p else f['floor'][0] if f.get('floor') and f['floor'][1] >= .5 else None
        if z is None:
            continue
        if last is not None and z != last:
            out.add(id(f))
        last = z
    return out


WEIGHT = {'clock': .95, 'place': .6, 'picture': .3, 'creatures': .25}     # without clock and place it stays below .5: a fast run can look like this


def _far(p: tuple, q: tuple, dt: float) -> bool:
    """Farther than anybody walks in this time.  Another floor alone is a staircase."""
    return max(abs(p[0] - q[0]), abs(p[1] - q[1])) > 3 + 6 * dt


def cuts(frames: list[dict], tracks: list[list[dict]], jumps: list[dict]) -> list[dict]:
    """Where the video jumps to another moment.  ``frames``: raw frames with the game window, ``tracks``: their creatures from :func:`tracks.follow`,
    ``jumps``: of the chat clock.

    * place: the own place on the map is far away, and the next picture is there too
    * picture: no own step explains the new picture, neither from the one before nor from the one before that (a big spell hides one picture only)
    * creatures: nearly none of those that were seen before is still there
    One of the last two alone is not enough, and nothing counts when the map says that the place is the same.
    A teleport and a cut look the same here; only the clock tells them apart.  Each cut is decided with the next picture."""
    out = []
    good, when = _place(frames[0]) if frames else None, frames[0]['t'] if frames else 0.                    # last place that is not a wrong reading
    for i in range(1, len(frames) - 1):
        a, b, c = frames[i - 1:i + 2]
        why = []
        q, n = _place(b), _place(c)
        if q and good and b['t'] - when <= 3:
            far = _far(good, q, b['t'] - when)
            if far and (not n or _far(q, n, c['t'] - b['t'])):
                continue
            good, when = q, b['t']
            if not far:
                continue
            why.append('place')
        elif q:
            good, when = q, b['t']
        ab, bc = b.get('pair'), c.get('pair')
        if ab and bc and ab.dx is not None and bc.dx is not None and ab.conf < .5 <= bc.conf and c.get('skip', 1.) < .5 and ab.inside > .3:
            why.append('picture')
        A, B = ({k['id'] for k in tracks[j] if k['seen']} for j in (i - 1, i))
        if min(len(A), len(B)) >= 3 and len(A & B) <= .2 * min(len(A), len(B)):
            why.append('creatures')
        left = 1.
        for w in why:
            left *= 1 - WEIGHT[w]
        if left < .55:
            out.append({'t': round(b['t'], 2), 'after': round(a['t'], 2), 'conf': round(1 - left, 2), 'why': why, 'known': round(c['t'], 2)})
    for j in jumps:                                                  # a line can come late: the picture knows the moment better
        k = next((o for o in out if o['why'] != ['clock'] and j['after'] < o['t'] <= j['t'] + .01), None)
        k = k or {'t': round(j['t'], 2), 'after': round(j['after'], 2), 'known': 0.}
        out.append({'t': k['t'], 'after': k['after'], 'conf': WEIGHT['clock'], 'why': ['clock'], 'seconds': j['seconds'],
                    'known': round(max(j['known'], k['known']), 2)})
    return sorted(out, key=lambda o: (o['t'], o['known']))
