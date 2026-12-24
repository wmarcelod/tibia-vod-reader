"""Optional data from the person's own Tibia installation: creature names and the explored minimap.

Nothing is copied: the files are read when the program runs.  Without an installation the names are learned from the
video and the map position is not available."""
from __future__ import annotations

import os
import re
from glob import glob
from pathlib import Path

MAP_FILE = re.compile(r'Minimap_Color_(\d+)_(\d+)_(\d+)\.png$')


def client_dir(path: str | None = None) -> Path | None:
    """Folder of the client package (with ``assets`` and ``minimap``).  ``-``: do not use a client."""
    if path == '-':
        return None
    home = Path.home()
    c = [path, os.environ.get('TIBIA_VOD_CLIENT')]
    if os.environ.get('LOCALAPPDATA'):
        c.append(os.path.join(os.environ['LOCALAPPDATA'], 'Tibia', 'packages', 'Tibia'))
    c += [home / '.local/share/CipSoft GmbH/Tibia/packages/Tibia',
          home / 'Library/Application Support/CipSoft GmbH/Tibia/packages/Tibia.app/Contents/Resources']
    for p in c:
        if p and (Path(p) / 'assets').is_dir():
            return Path(p)
    return None


def _varint(b: bytes, i: int) -> tuple[int, int]:
    v = s = 0
    while True:
        k = b[i]
        i += 1
        v |= (k & 127) << s
        if k < 128:
            return v, i
        s += 7


def _fields(b: bytes):
    """(number, value) of the fields of one protobuf message; only what the name list needs."""
    i = 0
    while i < len(b):
        k, i = _varint(b, i)
        t = k & 7
        if t == 0:
            v, i = _varint(b, i)
        elif t == 2:
            n, i = _varint(b, i)
            v, i = b[i:i + n], i + n
        elif t in (1, 5):
            n = 8 if t == 1 else 4
            v, i = b[i:i + n], i + n
        else:
            return
        yield k >> 3, v


def creature_names(folder: Path | None) -> list[str]:
    """Names of all creatures in the client data, in small letters."""
    out = set()
    for f in glob(str(folder / 'assets' / 'staticdata-*.dat')) if folder else []:
        b = open(f, 'rb').read()
        try:
            for n, v in _fields(b):
                if n == 1 and isinstance(v, bytes):
                    d = dict(_fields(v))
                    if isinstance(d.get(1), int) and isinstance(d.get(2), bytes):
                        out.add(d[2].decode('utf-8', 'ignore').strip().lower())
        except IndexError:
            pass
    return sorted(t for t in out if t)


def spellings(name: str) -> list[str]:
    """Ways to write the name of a creature with capital letters."""
    small = ('of', 'the', 'and', 'a', 'in', 'from', 'to', 'with', 'on', 'for')
    w = name.split(' ')
    cap = lambda s: s[:1].upper() + s[1:]
    a = ' '.join(x if i and x in small else cap(x) for i, x in enumerate(w))
    out = [a]
    if '-' in name:
        out.append(re.sub(r'-(\w)', lambda m: '-' + m[1].upper(), a))
    if any(x in small for x in w[1:]):
        out.append(' '.join(cap(x) for x in w))
    return out


def map_files(folder: Path | None) -> dict[tuple[int, int, int], str]:
    """(x, y, floor) of the corner -> file with 256 x 256 tiles."""
    out = {}
    for f in glob(str(folder / '**' / 'Minimap_Color_*.png'), recursive=True) if folder else []:
        m = MAP_FILE.search(f)
        if m:
            out[int(m[1]), int(m[2]), int(m[3])] = f
    return out
