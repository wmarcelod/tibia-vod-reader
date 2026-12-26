"""Read frames of a video file with ffmpeg (must be on the PATH, or in TIBIA_VOD_FFMPEG / TIBIA_VOD_FFPROBE)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from typing import Iterator

import numpy as np

_FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def packed(*path: str) -> str | None:
    """A file of the Windows package (its folder has everything that is needed), or None when it is not there."""
    p = os.path.join(os.path.dirname(sys.executable), *path)
    return p if getattr(sys, 'frozen', False) and os.path.isfile(p) else None


def _tool(name: str) -> str:
    p = os.environ.get(f'TIBIA_VOD_{name.upper()}') or packed('ffmpeg', f'{name}.exe') or shutil.which(name)
    if not p:
        raise FileNotFoundError(f'{name} was not found. Install ffmpeg and put it on the PATH.')
    return p


@dataclass(frozen=True)
class VideoInfo:
    path: str
    width: int
    height: int
    fps: float
    duration: float
    codec: str
    bitrate: int | None

    def as_dict(self) -> dict:
        d = dict(self.__dict__)
        d['path'] = os.path.basename(self.path)
        return d


def probe(path: str) -> VideoInfo:
    r = subprocess.run([_tool('ffprobe'), '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                        'stream=width,height,avg_frame_rate,codec_name,bit_rate,duration:format=duration,bit_rate',
                        '-of', 'json', path], capture_output=True, encoding='utf-8', errors='replace', creationflags=_FLAGS)
    if r.returncode:
        raise ValueError(f'ffprobe could not read {path}: {r.stderr.strip()[-300:]}')
    j = json.loads(r.stdout)
    if not j.get('streams'):
        raise ValueError(f'no video stream in {path}')
    s, f = j['streams'][0], j.get('format', {})
    n, _, d = s.get('avg_frame_rate', '0/1').partition('/')
    fps = float(n) / float(d or 1) if float(d or 1) else 0.0
    dur = float(f.get('duration') or s.get('duration') or 0)
    br = s.get('bit_rate') or f.get('bit_rate')
    return VideoInfo(path, int(s['width']), int(s['height']), fps, dur, s.get('codec_name', '?'), int(br) if br else None)


def frame_at(info: VideoInfo, t: float, exact: bool = True) -> np.ndarray | None:
    """One BGR frame at time ``t`` (seconds), or None past the end. ``exact=False``: the key frame before it (faster)."""
    r = subprocess.run([_tool('ffmpeg'), '-nostdin', '-v', 'error', '-threads', '1', *([] if exact else ['-noaccurate_seek']),
                        '-ss', f'{t:.3f}', '-i', info.path,
                        '-frames:v', '1', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-'], capture_output=True, creationflags=_FLAGS)
    n = info.width * info.height * 3
    if len(r.stdout) < n:
        return None
    return np.frombuffer(r.stdout[:n], np.uint8).reshape(info.height, info.width, 3)


def sample(info: VideoInfo, n: int, start: float | None = None, end: float | None = None) -> list[tuple[float, np.ndarray]]:
    """``n`` frames spread evenly between ``start`` and ``end``."""
    a = 0.0 if start is None else start
    b = info.duration if end is None else min(end, info.duration)
    out = []
    for i in range(n):
        t = a + (b - a) * (i + .5) / n
        q = frame_at(info, t, exact=False)
        if q is not None:
            out.append((t, q))
    return out


def frames(info: VideoInfo, fps: float, start: float = 0.0, end: float | None = None, threads: int = 1
           ) -> Iterator[tuple[float, np.ndarray]]:
    """Frames at a constant rate: yields (t, BGR array)."""
    cmd = [_tool('ffmpeg'), '-nostdin', '-v', 'error', '-threads', str(threads)]
    if start:
        cmd += ['-ss', f'{start:.3f}']
    cmd += ['-i', info.path]
    if end is not None:
        cmd += ['-t', f'{end - start:.3f}']
    # round=up: the picture that is on the screen at i / fps.  The default (near) gives one that is up to half a step later
    cmd += ['-vf', f'fps={fps}:round=up', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-']
    n = info.width * info.height * 3
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=n, creationflags=_FLAGS)
    i = 0
    try:
        while True:
            b = p.stdout.read(n)
            if len(b) < n:
                return
            yield start + i / fps, np.frombuffer(b, np.uint8).reshape(info.height, info.width, 3)
            i += 1
    finally:
        p.stdout.close()
        p.kill()
        p.wait()
