"""Check the finished Windows package with an artificial video: python packaging/check.py FOLDER [--window PICTURE.png]

The programs run with an empty PATH, so nothing of this computer can hide a missing file.  --window also opens the window and
uses the mouse and the keyboard: only for a computer that nobody is using.
"""
import ctypes
import json
import os
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes

APP = os.path.abspath(sys.argv[1])
CLI, GUI = (os.path.join(APP, n) for n in ('tibia-vod.exe', 'tibia-vod-gui.exe'))
ENV = {k: v for k, v in os.environ.items() if not k.startswith(('PYTHON', 'TIBIA_VOD'))} | {'PATH': os.path.join(os.environ['SystemRoot'], 'System32')}
PARTS = ('game_window', 'minimap', 'equipment', 'hp', 'mana', 'action_bars', 'cooldowns', 'party_list', 'battle_list', 'chat', 'panels')


def run(*args: str, code: int = 0) -> str:
    t = time.time()
    r = subprocess.run([CLI, *args], capture_output=True, encoding='utf-8', env=ENV, timeout=240)
    print(f'{time.time() - t:6.1f} s  exit {r.returncode}  tibia-vod {" ".join(args)[:100]}', flush=True)
    if r.returncode != code:
        raise SystemExit(r.stdout[-3000:] + r.stderr[-3000:])
    return r.stdout + r.stderr


def window(video: str, picture: str) -> None:
    u = ctypes.windll.user32
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
    p = subprocess.Popen([GUI], env=ENV)
    found: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def look(h, _):
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if pid.value == p.pid and u.IsWindowVisible(h) and u.GetWindowTextLengthW(h):
            found.append(h)
        return True

    end = time.time() + 60
    while not found and time.time() < end:
        time.sleep(.5)
        u.EnumWindows(look, 0)
    if not found:
        raise SystemExit(f'the window did not open (exit {p.poll()})')
    h = found[0]
    time.sleep(2)
    u.SetWindowPos(h, 0, 0, 0, 0, 0, 0x41)                           # to the corner, same size
    u.SetForegroundWindow(h)

    def click(x: int, y: int) -> None:
        u.SetCursorPos(x, y)
        time.sleep(.3)
        u.mouse_event(2, 0, 0, 0, 0)
        u.mouse_event(4, 0, 0, 0, 0)
        time.sleep(.3)

    click(400, 57)                                                   # the field of the video
    for c in video:
        k = u.VkKeyScanW(ord(c))
        shift = k >> 8 & 1
        for key, up in [(16, 0)] * shift + [(k & 255, 0), (k & 255, 2)] + [(16, 2)] * shift:
            u.keybd_event(key, 0, up, 0)
        time.sleep(.01)
    click(69, 219)                                                   # "Check the screen"
    seen = False
    end = time.time() + 60
    while time.time() < end:
        on = 'tibia-vod.exe' in subprocess.run(['tasklist', '/FI', 'IMAGENAME eq tibia-vod.exe'], capture_output=True, text=True).stdout
        if seen and not on:
            break
        seen |= on
        time.sleep(.2)
    time.sleep(1)
    from PIL import ImageGrab
    r = wintypes.RECT()
    u.GetWindowRect(h, ctypes.byref(r))
    ImageGrab.grab((r.left, r.top, r.right, r.bottom)).save(picture)
    u.PostMessageW(h, 0x10, 0, 0)                                    # close
    code = p.wait(20)
    print(f'window: opened, started the reader: {seen}, closed with exit {code}')
    if not seen or code:
        raise SystemExit('the window did not start the reader')


def main() -> None:
    with tempfile.TemporaryDirectory() as d:
        os.chdir(d)
        video = os.path.join(d, 'test.mp4')
        subprocess.run([os.path.join(APP, 'ffmpeg', 'ffmpeg.exe'), '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=1280x720:rate=10', '-t', '6',
                        '-c:v', 'mpeg4', '-q:v', '4', video], check=True, env=ENV)
        run('--help')
        print('yt-dlp', run('-m', 'yt_dlp', '--version').strip())
        assert 'no game client was found' in run('layout', video, code=1)
        parts = {k: {'found': False, 'reason': 'test'} for k in PARTS} | {'game_window': {'found': True, 'rect': [300, 60, 960, 544], 'confidence': 1.0}}
        with open('test.layout.json', 'w') as f:
            json.dump({'layouts': [{'version': 1, 'video': {'width': 1280, 'height': 720}, 'start': 0.0, 'end': None,
                                    'scale': {'x': 1.0, 'y': 1.0, 'blur': 0.1}, 'parts': parts}]}, f)
        run('fix', video, '--layout', 'test.layout.json', '--part', 'minimap', '--box', '1100,10,1206,119', '--exact')
        with open('test.layout.json') as f:
            assert json.load(f)['layouts'][0]['parts']['minimap']['by_hand']
        run('read', video, '--layout', 'test.layout.json', '--no-client', '-j', '2', '-o', 'out.jsonl')       # two reading processes
        with open('out.jsonl', encoding='utf-8') as f:
            lines = [json.loads(s) for s in f]
        assert lines[0]['type'] == 'meta' and lines[0]['version'] != 'dev' and lines[-1]['type'] == 'summary', (lines[0], lines[-1])
        print(len(lines), 'records, version', lines[0]['version'])
        run('analyse', 'out.jsonl', '--html', 'out.report.html')     # the texts and the spell table are in the package
        with open('out.report.html', encoding='utf-8') as f:
            assert f.read().rstrip().endswith('</html>')
        run('board', 'out.jsonl', '-o', 'out.board.html')            # the script of the page is in the package
        with open('out.board.html', encoding='utf-8') as f:
            assert f.read().rstrip().endswith('</html>')
        run('tables', 'out.jsonl', '-o', 'out.tables')               # as CSV: pyarrow is not in the package
        assert {f'{n}.csv' for n in ('sources', 'people', 'frames', 'positions', 'events', 'coverage')} < set(os.listdir('out.tables'))
        if '--window' in sys.argv:
            window(video, os.path.join(START, sys.argv[sys.argv.index('--window') + 1]))
        os.chdir(START)
    print('the package works')


START = os.getcwd()
if __name__ == '__main__':
    main()
