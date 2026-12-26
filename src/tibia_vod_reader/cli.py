"""Command line: ``tibia-vod run VIDEO``, the single steps ``layout`` and ``read``, and ``analyse``, ``tables`` and ``board`` for the result."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys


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
    import cv2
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


def _outputs(files: list[str], outs: list[str]) -> None:
    """An output must not be an input or the other output: writing it would destroy the reading."""
    full = lambda p: os.path.normcase(os.path.realpath(p))           # Windows: a name in other letters is the same file
    same = lambda p, q: full(p) == full(q) or os.path.exists(p) and os.path.exists(q) and os.path.samefile(p, q)
    for i, p in enumerate(outs):
        if any(same(p, q) for q in files):
            raise ValueError(f'{p} is the reading itself; give another name for the output')
        if any(same(p, q) for q in outs[:i]):
            raise ValueError(f'{p} is given for two outputs')


def _write(path: str, text: str) -> None:
    """All or nothing: an old file stays when the new one can not be written."""
    path = os.path.realpath(path)
    if os.path.exists(path) and not os.path.isfile(path):            # a pipe or a device
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
        return
    part = f'{path}.part{os.getpid()}'
    try:
        with open(part, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
        os.replace(part, path)
    finally:
        if os.path.exists(part):
            os.remove(part)


def _analyse(a) -> int:
    """Needs no picture work, so it starts without OpenCV."""
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(errors='replace')                     # a console that can not show a letter must not stop the report
    from . import analysis
    from .analysis import report, texts
    only = [k.strip() for k in a.only.split(',') if k.strip()] if a.only else None
    lang = a.lang or texts.language()
    try:
        outs = [p for p in (a.json, a.html) if p]
        _outputs(a.files, outs)
        R = [analysis.read(p, a.leader, a.start, a.end, a.anonymous, i + 1) for i, p in enumerate(a.files)]
        M = [analysis.measure(r, only) for r in R]
        done = {}
        if a.json:
            done[a.json] = json.dumps(M[0] if len(M) == 1 else {'analysis': analysis.VERSION, 'readings': M}, ensure_ascii=False, indent=1)
        if a.html:
            from .analysis import html
            done[a.html] = html.page(R, M, lang)
        for p, text in done.items():
            _write(p, text)
            print(p)
        if done:
            return 0
    except (ValueError, OSError) as e:
        print(f'tibia-vod: {e}', file=sys.stderr)
        return 1
    print(report.text(M[0], lang) if len(M) == 1 else report.comparison(M, lang), end='')
    return 0


def minutes(t: str) -> tuple[float, float]:
    """``10-25`` or ``2.5-4`` -> (from, to) in minutes."""
    m = re.fullmatch(r'(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)', t)
    if not m or float(m[1]) >= float(m[2]):
        raise argparse.ArgumentTypeError(f'{t!r} is not a part of the hunt (use FROM-TO in minutes, for example 10-25)')
    return float(m[1]), float(m[2])


def _board(a) -> int:
    """One page for one hunt, or a folder with a page for each and a list."""
    from . import board
    from .analysis import texts
    say, lang = lambda e: print(f'tibia-vod: {e}', file=sys.stderr), a.lang or texts.language()
    try:
        if a.minutes and (a.start is not None or a.end is not None):
            raise ValueError('give --minutes, or --start and --end')
        L, many = board.hunts(a.files)
        make = lambda p: board.build(p, a.start, a.end, a.anonymous, lang, a.screen, a.minutes)
        if not many:
            p = L[0][0]
            out = a.out or board.default_name(p, a.anonymous)
            _outputs([p], [out])
            _write(out, board.page(make(p)))
            print(out)
            return 0
        if not a.out:
            raise ValueError(f'{len(L)} hunts: give a folder for the pages with -o FOLDER')
        if os.path.isfile(a.out) or board.folder_of_a_hunt(a.out):
            raise ValueError(f'{a.out} is a file or a hunt; for {len(L)} hunts give another folder')
    except (ValueError, OSError) as e:
        say(e)
        return 1
    os.makedirs(a.out, exist_ok=True)
    done, taken = [], {'index'}
    for i, (p, base) in enumerate(L, 1):
        base = f'hunt-{i}' if a.anonymous else base
        name = next(n for n in (base, *(f'{base}-{k}' for k in range(2, len(L) + 3))) if n.lower() not in taken)
        taken.add(name.lower())
        try:
            d = make(p)
            if a.anonymous:
                d['file'] = name
            out, page = os.path.join(a.out, name + '.html'), board.page(d, 'index.html')
            try:
                _outputs([q for q, _ in L], [out])
                _write(out, page)
            except (ValueError, OSError) as e:
                raise board.refuse('not_written', str(e)) from None
            done.append((name, board.summary(d), ''))
            print(out)
        except (ValueError, OSError) as e:                           # one hunt that can not be shown does not stop the others
            say(e)
            done.append((name, None, board.reason(e, lang)))
    try:
        _write(out := os.path.join(a.out, 'index.html'), board.index(done, lang))
    except OSError as e:
        say(e)
        return 1
    print(out)
    return int(any(s is None for _, s, _ in done))


def shift(t: str) -> float:
    """``12.5``, ``-3`` or ``-0:01:35`` -> seconds."""
    return -seconds(t[1:]) if t.startswith('-') else seconds(t)


def _tables(a) -> int:
    """Needs no picture work either."""
    from .tables import check, hunt, share, store
    say = lambda *k: print(*k, file=sys.stderr)
    try:
        roles = {}
        for r in a.role:
            n, _, v = r.rpartition('=')
            if not n:
                raise ValueError(f'--role {r}: write NAME=VOCATION')
            roles[n.strip()] = v.strip().lower()
        out = a.out or os.path.splitext(a.files[0].rstrip('/\\'))[0] + ('.shared' if a.anonymous else '.tables')
        kind = 'csv' if a.csv else None
        if os.path.isdir(a.files[0]):
            if len(a.files) > 1 or not a.anonymous:
                raise ValueError(f'{a.files[0]} is a folder: with --anonymous it is copied without names, for anything else give the reading')
            share.export(a.files[0], out, kind=kind)
            print(out)
            return 0
        book = hunt.read_people(a.people) if a.people else None
        t, info = hunt.convert(a.files, a.offset, roles, book, say, not a.anonymous)
        notes = check.hunt(t)
        if a.anonymous:
            t, info, lost = share.share(t, info)
            gone = ', '.join(f'{n:,} rows of {k}' for k, n in lost.items() if n)
            say(f"left out: {gone or 'no rows'}, and all names, levels, points of health, clocks and chat")
        store.write(out, t, info, kind)
        if a.people:
            hunt.write_people(a.people, book)
        P = t['people']
        say('people: ' + ', '.join(f'{e} {p}' for e, p in zip(P['entity'], P['person'])))
        say('rows: ' + ', '.join(f'{n} {store.size(x):,}' for n, x in t.items()))
        for n in [*notes, *(f'{v:,} {k}: not in the tables' for k, v in info.get('left_out', {}).items())]:
            say(f'note: {n}')
        if not kind and not store.parquet():
            say('note: these are CSV files, because pyarrow is not installed (pip install pyarrow gives smaller and faster Parquet files)')
        print(out)
        return 0
    except (ValueError, OSError) as e:
        print(f'tibia-vod: {e}', file=sys.stderr)
        return 1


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
        q.add_argument('--vocabulary', metavar='FILE',
                       help='use exactly the names in this file and learn none: JSON with "me", "players" and "monsters", or another output file (.jsonl)')
        q.add_argument('--official', choices=('yes', 'no'), help='is this the official game? It is only written into the result (meta.official)')
        q.add_argument('--numbers', action='store_true', help='experimental: read also the floating numbers (damage, healing, mana, experience), but not the red ones; slower')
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
    q = s.add_parser('analyse', aliases=['analyze'], help='numbers about the hunt from one or more output files; several files are compared')
    q.add_argument('files', nargs='+', help='output files of this program (.jsonl)')
    q.add_argument('--leader', help='name or vocation of the player that the party follows (default: the knight, else the player that gets most of the heals)')
    q.add_argument('--html', help='write a report with charts to this file, instead of the text; open it with a browser')
    q.add_argument('--json', help='write the numbers to this file, instead of the text')
    q.add_argument('--lang', choices=('en', 'pt'), help='language of the report (default: the one of the system)')
    q.add_argument('--anonymous', action='store_true', help='roles instead of the names of players and files; monsters keep their names')
    q.add_argument('--start', type=seconds, help='first moment of the video to use, for example 1:18:47')
    q.add_argument('--end', type=seconds, help='last moment to use')
    q.add_argument('--only', help='only these sections, separated by commas: coverage, casts, choice, heals, members, life, party_health, supplies, xp, '
                                  'movement, party, places, beside, boxes, kills')
    q = s.add_parser('board', help='a page that plays an output file or a hunt folder tile by tile, beside the video when you choose it there')
    q.add_argument('files', nargs='+', help='output file of this program (.jsonl or .jsonl.gz), folder made by "tables", or a folder that holds several of them')
    q.add_argument('-o', '--out', help='page to write (default: FILE.board.html); open it with a browser. '
                                      'For several hunts: a folder, with a page for each and index.html')
    q.add_argument('--screen', help='only for a hunt folder: show the screen of this person alone, for example druid-1 (default: all screens together)')
    q.add_argument('--lang', choices=('en', 'pt'), help='language of the page (default: the one of the system)')
    q.add_argument('--anonymous', action='store_true', help='roles instead of the names of players and files; monsters keep their names')
    q.add_argument('--start', type=seconds, help='first moment of the video to use, for example 1:18:47')
    q.add_argument('--end', type=seconds, help='last moment to use')
    q.add_argument('--minutes', type=minutes, metavar='FROM-TO', help='only these minutes, counted from the first picture, for example 10-25')
    q = s.add_parser('tables', help='tables of a hunt (Parquet or CSV) from its output file: for a spreadsheet, for pandas, or to train a model')
    q.add_argument('files', nargs='+', help='output file of this program (.jsonl), or two of the same hunt from two screens')
    q.add_argument('-o', '--out', help='folder for the tables (default: FILE.tables)')
    q.add_argument('--offset', type=shift, metavar='TIME', help='seconds (-12.5) or time (=-0:01:35) to add to the times of the second file, so that '
                                                                      'they fit the first one (default: from the chat clocks)')
    q.add_argument('--csv', action='store_true', help='CSV files also when pyarrow is installed')
    q.add_argument('--anonymous', action='store_true', help='only what can be shown to others: pseudonyms, no levels, no chat, no clock')
    q.add_argument('--role', action='append', default=[], metavar='NAME=VOCATION', help='vocation of a player whose spells do not tell it; can be repeated')
    q.add_argument('--people', metavar='FILE', help='file with the pseudonyms of all your hunts, so that a person has the same one in each; '
                                                         'made when it is missing. Keep it private')
    s.add_parser('gui', help='open a simple window for all of this')
    return p


def main(argv: list[str] | None = None) -> int:
    a = _parser().parse_args(argv)
    if a.cmd == 'gui':
        from .gui import main as window
        return window()
    if a.cmd in ('analyse', 'analyze'):
        return _analyse(a)
    if a.cmd == 'board':
        return _board(a)
    if a.cmd == 'tables':
        return _tables(a)
    import cv2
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
        o = pipeline.Options(fps=a.fps, start=start, end=end, jobs=max(1, a.jobs), client='-' if a.no_client else a.client, me=a.me, numbers=a.numbers,
                             names=[n.strip() for n in a.names.split(',') if n.strip()], vocabulary=pipeline.names_file(a.vocabulary) if a.vocabulary else None,
                             official=None if a.official is None else a.official == 'yes')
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
