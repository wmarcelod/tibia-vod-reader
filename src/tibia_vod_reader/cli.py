"""Command line: ``tibia-vod run VIDEO`` and the single steps ``layout`` and ``read``."""
from __future__ import annotations

import argparse
import os
import re
import sys

import cv2


def seconds(t: str) -> float:
    """``95``, ``1:35`` or ``0:01:35`` -> seconds."""
    if not re.fullmatch(r'\d+(:\d\d?){0,2}(\.\d+)?', t):
        raise argparse.ArgumentTypeError(f'{t!r} is not a time (use 95, 1:35 or 0:01:35)')
    v = 0.
    for p in t.split(':'):
        v = v * 60 + float(p)
    return v


def corners(t: str) -> tuple[float, ...]:
    v = t.split(',')
    if len(v) != 4 or not all(re.fullmatch(r'\s*-?\d+(\.\d+)?\s*', p) for p in v):
        raise argparse.ArgumentTypeError(f'{t!r} is not a box (use LEFT,TOP,RIGHT,BOTTOM)')
    return tuple(float(p) for p in v)


def _low_priority() -> None:
    try:
        if os.name == 'nt':
            import ctypes
            ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
        else:
            os.nice(5)
    except (OSError, AttributeError):
        pass


def _source(a, say) -> tuple[str, dict | None, float, float | None]:
    """-> (file, address and first moment of the download or None, start and end inside the file)."""
    if not re.match(r'https?://', a.video):
        return a.video, None, a.start or 0., a.end
    from .fetch import fetch
    p = fetch(a.video, a.dir, a.start, a.end, a.height, say)
    return p, {'address': a.video, 'start': a.start or 0.}, 0., None                                      # only the asked part was downloaded


def _picture(info, lay, out: str, n: int) -> None:
    """The picture beside the layout file, with every part drawn on it."""
    from . import layout as lo, video
    q = video.frame_at(info, (lay.start + (lay.end or info.duration)) / 2)
    ok, b = cv2.imencode('.png', lo.preview(q, lay)) if q is not None else (False, None)
    if ok:
        b.tofile(f'{os.path.splitext(out)[0]}{n}.png')


def _fix(a, path: str, say) -> bool:
    from . import fix, layout as lo, video
    L = lo.load(a.layout)
    if not 1 <= a.screen <= len(L):
        raise ValueError(f'the file has {len(L)} layouts, there is no number {a.screen}')
    k, info = L[a.screen - 1], video.probe(path)
    if (info.width, info.height) != (k.width, k.height):
        raise ValueError(f'the layout is for a video of {k.width}x{k.height}, this one has {info.width}x{info.height}')
    F = []
    if a.box:
        say('looking near the box ...')
        F = [q for _, q in video.sample(info, 24 if a.part == 'game_window' else 10, k.start, k.end)]
        F = [q for q in F if lo.check(q, k) >= .45] or F               # without other scenes
        if not F:
            raise ValueError('no frame could be read in this time range')
    ok = fix.correct(k, F, a.part, a.box, a.exact)
    lo.save(L, a.out or a.layout)
    _picture(info, k, a.out or a.layout, a.screen)
    return ok


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog='tibia-vod', description='Read recorded Tibia videos: layout, creatures, health, mana, spells, items, position.')
    s = p.add_subparsers(dest='cmd', required=True)

    def common(q, out_help):
        q.add_argument('video', help='video file, or a Twitch / YouTube address (needs yt-dlp)')
        q.add_argument('-o', '--out', help=out_help)
        q.add_argument('--start', type=seconds, help='first moment to read, for example 1:18:47')
        q.add_argument('--end', type=seconds, help='last moment to read')
        q.add_argument('--dir', default='.', help='folder for downloads (default: this folder)')
        q.add_argument('--height', type=int, default=1080, help='highest video height to download')
        q.add_argument('-q', '--quiet', action='store_true')

    def reading(q):
        q.add_argument('--fps', type=float, default=2., help='frames to read per second (default 2)')
        q.add_argument('-j', '--jobs', type=int, default=max(1, min(4, (os.cpu_count() or 2) // 2)), help='processes')
        q.add_argument('--client', help='folder of the Tibia client; default: the usual place. Gives creature names and the map')
        q.add_argument('--no-client', action='store_true', help='do not use an installed client')
        q.add_argument('--me', help='name of the character of the video, when it is not found')
        q.add_argument('--names', default='', help='names of players, separated by commas')
        q.add_argument('--full-speed', action='store_true', help='normal process priority (default: below normal)')

    q = s.add_parser('run', help='find the layout and read the video (one command for everything)')
    common(q, 'output file (default: VIDEO.jsonl)')
    reading(q)
    q = s.add_parser('layout', help='only find the parts of the screen; writes a JSON file that you can correct, and a picture')
    common(q, 'output file (default: VIDEO.layout.json)')
    q = s.add_parser('fix', help='correct one part of a layout file: give a box near the part, the exact place is found there')
    common(q, 'output file (default: the layout file itself)')
    q.add_argument('--layout', required=True)
    q.add_argument('--part', required=True, help='game_window, minimap, equipment, hp (with the mana), action_bars, cooldowns, party_list, battle_list or chat')
    q.add_argument('--box', type=corners, help='LEFT,TOP,RIGHT,BOTTOM in video pixels')
    q.add_argument('--none', action='store_true', help='the part is not on the screen')
    q.add_argument('--exact', action='store_true', help='use the box as it is')
    q.add_argument('--screen', type=int, default=1, help='number of the layout in the file (default 1)')
    q = s.add_parser('read', help='read a video with a layout file')
    common(q, 'output file (default: VIDEO.jsonl)')
    q.add_argument('--layout', required=True)
    reading(q)
    s.add_parser('gui', help='open a simple window for all of this')
    return p


def main(argv: list[str] | None = None) -> int:
    a = _parser().parse_args(argv)
    if a.cmd == 'gui':
        from .gui import main as window
        return window()
    say = (lambda *_: None) if a.quiet else (lambda *k: print(*k, file=sys.stderr, flush=True))
    for k in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
        os.environ.setdefault(k, '1')                                # for the processes that are started later: one thread each
    from . import layout as lo, pipeline, video
    cv2.setNumThreads(1)
    try:
        path, url, start, end = _source(a, say)
        if not os.path.isfile(path):
            raise FileNotFoundError(f'{path}: there is no such file')
        base = os.path.splitext(path)[0]
        if a.cmd == 'layout':
            info = video.probe(path)
            say('looking for the parts of the screen ...')
            L = pipeline.find_layouts(info, start, end, say=say)
            out = a.out or base + '.layout.json'
            if L:
                lo.save(L, out)
            for i, k in enumerate(L):
                _picture(info, k, out, i + 1)
                say(f'{k.start:.0f}-{k.end or info.duration:.0f} s:')
                for n in lo.PARTS:
                    v = k.parts.get(n, {})
                    say(f"  {n:14} {'found' if v.get('found') else 'not available: ' + v.get('reason', '')}"
                        + (f"  {v['confidence']:.2f}" if v.get('found') and 'confidence' in v else ''))
            if not L:
                print('tibia-vod: no game client was found in this video', file=sys.stderr)
                return 1
            print(out)
            return 0
        if a.cmd == 'fix':
            if bool(a.box) == a.none:
                raise ValueError('give --box or --none')
            fixed = _fix(a, path, say)
            say(f"{a.part}: {'done' if a.none else 'the exact place was found near the box' if fixed else 'the box is used as it was given'}")
            print(a.out or a.layout)
            return 0
        if not a.full_speed:
            _low_priority()
        o = pipeline.Options(fps=a.fps, start=start, end=end, jobs=max(1, a.jobs), client='-' if a.no_client else a.client, me=a.me,
                             names=[n.strip() for n in a.names.split(',') if n.strip()])
        out = a.out or base + '.jsonl'
        r = pipeline.run(path, out, o, lo.load(a.layout) if a.cmd == 'read' else None, url, say)
        say(f"{r['records']} in {r['seconds']} s ({r['speed']} x real time)")
        print(out)
        return 0
    except (ValueError, FileNotFoundError, RuntimeError) as e:
        print(f'tibia-vod: {e}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
