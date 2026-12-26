"""Download a part of an online video with yt-dlp (a separate program that the person installs)."""
from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone

from .video import packed

_FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def _clock(t: float) -> str:
    return f'{int(t // 3600):02d}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}'


def _command() -> list[str]:
    p = os.environ.get('TIBIA_VOD_YTDLP') or packed('yt-dlp.exe') or shutil.which('yt-dlp')
    if p:
        return [p]
    if importlib.util.find_spec('yt_dlp'):
        return [sys.executable, '-m', 'yt_dlp']
    raise RuntimeError('yt-dlp was not found. Install it (pip install yt-dlp) or download the video yourself.')


ADDRESSES = (('youtube', r'(?:youtube\.com/(?:watch\?(?:.*&)?v=|live/|shorts/|embed/)|youtu\.be/)([\w-]{6,})'),
             ('twitch', r'twitch\.tv/(?:videos/|\w+/v(?:ideo)?/)(\d+)'),
             ('twitch', r'(?:clips\.twitch\.tv/|twitch\.tv/\w+/clip/)([\w-]+)'))
ABOUT = 'extractor_key', 'id', 'timestamp', 'release_timestamp', 'upload_date'
BESIDE = '.source.json'                                              # what the page said about the video, beside the download


def origin(address: str | None, path: str) -> dict:
    """Where a video comes from: {platform, id, published, start_utc}, for the ``meta`` record.  Nothing is asked in the network: platform and
    number are in the address, and the times are in the small file that :func:`fetch` left beside the download.

    ``start_utc`` is the time at second 0 of the file, only for a live stream that was recorded.  (A highlight that somebody cut from a stream looks
    like a recorded stream there, and its time is the one when it was made.)"""
    o: dict = {'platform': 'other' if address else 'file', 'id': None, 'published': None, 'start_utc': None}
    try:
        with open(path + BESIDE, encoding='utf-8') as f:
            i = json.load(f)
        kind, day = str(i.get('extractor_key') or 'other').lower(), str(i.get('upload_date') or '')
        begin = i.get('release_timestamp') or (i.get('timestamp') if kind == 'twitchvod' else None)
        kind = next((k for k in ('youtube', 'twitch') if kind.startswith(k)), kind)
        o.update(platform=kind, id=str(i['id']).removeprefix('v') if kind == 'twitch' else i['id'])
        o['published'] = f'{day[:4]}-{day[4:6]}-{day[6:]}' if re.fullmatch(r'\d{8}', day) else None
        o['start_utc'] = f"{datetime.fromtimestamp(begin + i['start'], timezone.utc):%Y-%m-%dT%H:%M:%SZ}" if begin else None
    except (OSError, ValueError, KeyError, TypeError):
        pass
    for name, pattern in ADDRESSES if address else ():
        if m := re.search(pattern, address):
            o.update(platform=name, id=m[1])
            break
    return o


def fetch(url: str, folder: str = '.', start: float | None = None, end: float | None = None, height: int = 1080, say=print) -> str:
    """-> path of the file.  A file that is already there is not downloaded again."""
    if not re.match(r'https?://[\w.-]+/', url):
        raise ValueError(f'{url!r} is not a web address')
    a, b = start or 0., end
    name = re.sub(r'[^\w-]+', '_', url.split('://', 1)[1])[-60:].strip('_') + (f'_{int(a)}-{int(b) if b else "end"}' if start or end else '') + f'_{height}p.mp4'
    path = os.path.join(folder, name)
    if os.path.isfile(path):
        say(f'using {path}')
        return path
    os.makedirs(folder, exist_ok=True)
    cmd = _command() + ['--no-playlist', '--no-warnings', '--no-progress', '-f', f'best[height<={height}]/bestvideo[height<={height}]+bestaudio/best',
                        '-S', f'res:{height}', '--merge-output-format', 'mp4', '-o', path.replace('%', '%%'),
                        '--print', f"after_move:%(.{{{','.join(ABOUT)}}})j"]
    if start or end:
        cmd += ['--download-sections', f'*{_clock(a)}-{_clock(b) if b else "inf"}']
    ffmpeg = packed('ffmpeg', 'ffmpeg.exe')
    if ffmpeg:
        cmd += ['--ffmpeg-location', os.path.dirname(ffmpeg)]
    say(f'downloading to {path} ...')
    r = subprocess.run(cmd + ['--', url], capture_output=True, encoding='utf-8', errors='replace', creationflags=_FLAGS)
    if r.returncode or not os.path.isfile(path):
        raise RuntimeError('yt-dlp could not download the video: ' + (r.stderr.strip()[-400:] or 'no message'))
    try:
        about = json.loads(r.stdout.strip().splitlines()[-1])
        with open(path + BESIDE, 'w', encoding='utf-8') as f:
            json.dump({**{k: about.get(k) for k in ABOUT}, 'start': a}, f)
    except (ValueError, IndexError, AttributeError, OSError):
        pass                                                         # the video is there, only these facts are missing
    return path
