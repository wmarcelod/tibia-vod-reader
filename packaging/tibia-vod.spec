# PyInstaller recipe: one folder with two programs.  Run packaging/build.py, which also adds ffmpeg and the licences.
from PyInstaller.utils.hooks import collect_data_files, copy_metadata

a = Analysis(['app.py'], datas=collect_data_files('tibia_vod_reader') + copy_metadata('tibia-vod-reader'), hiddenimports=['yt_dlp'],
             excludes=['pytest', 'setuptools', 'pip', 'pyarrow', 'pandas'])       # without pyarrow the tables are CSV files
a.binaries = [b for b in a.binaries if 'opencv_videoio_ffmpeg' not in b[0]]      # not used: videos are read with ffmpeg.exe
pyz = PYZ(a.pure)
exe = [EXE(pyz, a.scripts, [], exclude_binaries=True, name=name, console=console, upx=False)
       for name, console in (('tibia-vod', True), ('tibia-vod-gui', False))]
COLLECT(*exe, a.binaries, a.datas, name='tibia-vod-reader', upx=False)
