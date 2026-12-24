"""Make the Windows package: python packaging/build.py   (needs: pip install . yt-dlp pyinstaller)

The result is dist/tibia-vod-reader-VERSION-windows-x64.zip.  ffmpeg is a separate program (LGPL build), taken from a fixed
address and checked with its SHA-256.
"""
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from importlib import metadata

HERE = os.path.dirname(os.path.abspath(__file__))
DIST = os.path.join(os.path.dirname(HERE), 'dist')
APP = os.path.join(DIST, 'tibia-vod-reader')
FFMPEG = ('https://github.com/BtbN/FFmpeg-Builds/releases/download/autobuild-2026-11-30-12-45/ffmpeg-n8.1.3-1018-g945159fc5b-win64-lgpl-shared-8.1.zip',
          'ee25bbe9f737686b2184ff119cada3f3db3371e73d9a5839c63feaee84537d4e')
SOURCES = f"""Other programs in this folder. Their licences are in the folder "licenses".

ffmpeg (folder "ffmpeg"), GNU LGPL version 3 or later. It is a separate program: you can replace its files with your own build.
  Binary:  {FFMPEG[0]}
  Source:  https://github.com/FFmpeg/FFmpeg/tree/945159fc5b
  Scripts and libraries of the build: https://github.com/BtbN/FFmpeg-Builds/tree/autobuild-2026-11-30-12-45

In "_internal":
"""


def add_ffmpeg() -> None:
    b = urllib.request.urlopen(FFMPEG[0], timeout=300).read()
    if hashlib.sha256(b).hexdigest() != FFMPEG[1]:
        raise SystemExit('the ffmpeg file is not the expected one')
    os.makedirs(os.path.join(APP, 'ffmpeg'))
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        for n in z.namelist():
            base = n.rsplit('/', 1)[-1]
            if re.search(r'/bin/(ffmpeg\.exe|ffprobe\.exe|[\w.-]+\.dll)$', n) or base == 'LICENSE.txt':
                with open(os.path.join(APP, 'ffmpeg', base), 'wb') as f:
                    f.write(z.read(n))


def add_licences() -> None:
    folder = os.path.join(APP, 'licenses')
    text = SOURCES
    for name in ('numpy', 'opencv-python-headless', 'pillow', 'yt-dlp', 'pyinstaller'):
        d = metadata.distribution(name)
        found = [f for f in d.files if re.search(r'(^|/)(LICEN[CS]E|COPYING|UNLICENSE)[^/]*$', str(f), re.I) and '.dist-info' in str(f)]
        found = found or [f for f in d.files if re.search(r'(^|/)(LICEN[CS]E|COPYING)[^/]*$', str(f), re.I)]
        if not found:
            raise SystemExit(f'no licence file for {name}')
        for f in found:
            to = os.path.join(folder, name, '_'.join(str(f).split('.dist-info/')[-1].split('/')))
            os.makedirs(os.path.dirname(to), exist_ok=True)
            shutil.copy(d.locate_file(f), to)
        text += f'  {name} {d.version}\n'
    shutil.copy(os.path.join(sys.base_prefix, 'LICENSE.txt'), os.path.join(folder, 'python.txt'))
    tcl = [os.path.join(p, f) for p, _, fs in os.walk(os.path.join(sys.base_prefix, 'tcl')) for f in fs if f == 'license.terms']
    if not tcl:
        raise SystemExit('no licence file for Tcl/Tk')
    shutil.copy(tcl[0], os.path.join(folder, 'tcl-tk.txt'))
    text += f'  Python {sys.version.split()[0]}, with Tcl/Tk and OpenSSL\n'
    with open(os.path.join(folder, 'README.txt'), 'w', encoding='utf-8') as f:
        f.write(text)


def main() -> None:
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--distpath', DIST, '--workpath', os.path.join(DIST, 'work'),
                    os.path.join(HERE, 'tibia-vod.spec')], check=True)
    add_ffmpeg()
    add_licences()
    shutil.copy(os.path.join(HERE, 'README.txt'), APP)
    shutil.copy(os.path.join(os.path.dirname(HERE), 'LICENSE'), os.path.join(APP, 'LICENSE.txt'))
    out = os.path.join(DIST, f"tibia-vod-reader-{metadata.version('tibia-vod-reader')}-windows-x64")
    shutil.make_archive(out, 'zip', DIST, 'tibia-vod-reader')
    with open(out + '.zip', 'rb') as f:
        h = hashlib.sha256(f.read()).hexdigest()
    with open(out + '.zip.sha256', 'w', newline='\n') as f:
        f.write(f'{h}  {os.path.basename(out)}.zip\n')
    print(out + '.zip', os.path.getsize(out + '.zip') // 2**20, 'MB', h)


if __name__ == '__main__':
    main()
