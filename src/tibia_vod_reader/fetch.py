"""Download a part of an online video with yt-dlp (a separate program that the person installs)."""
from __future__ import annotations

import importlib.util
import os
import re
import shutil
import subprocess
import sys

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
                        '-S', f'res:{height}', '--merge-output-format', 'mp4', '-o', path.replace('%', '%%')]
    if start or end:
        cmd += ['--download-sections', f'*{_clock(a)}-{_clock(b) if b else "inf"}']
    ffmpeg = packed('ffmpeg', 'ffmpeg.exe')
    if ffmpeg:
        cmd += ['--ffmpeg-location', os.path.dirname(ffmpeg)]
    say(f'downloading to {path} ...')
    r = subprocess.run(cmd + ['--', url], capture_output=True, encoding='utf-8', errors='replace', creationflags=_FLAGS)
    if r.returncode or not os.path.isfile(path):
        raise RuntimeError('yt-dlp could not download the video: ' + (r.stderr.strip()[-400:] or 'no message'))
    return path
