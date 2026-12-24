"""Start of the two programs of the Windows package: tibia-vod.exe (command line) and tibia-vod-gui.exe (window)."""
import multiprocessing
import os
import sys


def start() -> int:
    if os.path.basename(sys.executable).lower().startswith('tibia-vod-gui'):
        from tibia_vod_reader.gui import main
        return main()
    if sys.argv[1:3] == ['-m', 'yt_dlp']:                            # the downloader runs as another process of the same program
        import yt_dlp
        yt_dlp.main(sys.argv[3:])
        return 0
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
    from tibia_vod_reader.cli import main
    return main()


if __name__ == '__main__':
    multiprocessing.freeze_support()
    sys.exit(start())
