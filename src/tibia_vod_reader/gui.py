"""A simple window for the program: ``tibia-vod gui`` or ``tibia-vod-gui``.

The window only starts the command line program in another process and shows what it says, so both always give the same result.
"""
from __future__ import annotations

import argparse
import json
import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import threading
from collections import Counter

from .analysis.texts import language
from .cli import seconds
from .fix import PARTS as FIXABLE
from .video import packed

_FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
LANGUAGES = {'en': 'English', 'pt': 'Português'}

TEXT = {
    'en': {
        'title': 'Tibia VOD reader',
        'video': 'Video', 'choose': 'Choose…', 'video_help': 'A video file, or a Twitch or YouTube address.',
        'from': 'From', 'to': 'to', 'time_help': 'For example 1:18:00. Leave empty to read the whole video.',
        'folder': 'Save in', 'me': 'Character', 'me_help': 'Only when the program does not find the name by itself.',
        'client': 'Use the Tibia installed on this computer (creature names and map)', 'jobs': 'Processes',
        'numbers': 'Floating numbers (experimental)',
        'check': 'Check the screen', 'read': 'Read the video', 'analyse': 'Analyse', 'tables': 'Tables', 'stop': 'Stop',
        'open': 'Open the folder', 'picture': 'Open the picture',
        'tab_screen': 'Screen', 'tab_result': 'Result', 'tab_log': 'Messages',
        'screen_empty': '“Check the screen” shows here what the program found.',
        'result_empty': 'The summary appears here after “Read the video”. “Analyse” makes a page with charts from the result. “Tables” writes CSV files for a spreadsheet or for your own program.',
        'ready': 'Choose a video.', 'starting': 'Starting…', 'downloading': 'Downloading the video…',
        'looking': 'Looking for the parts of the screen…', 'learning': 'Learning the names, part {0} of {1}…',
        'reading': 'Reading: {0} of {1}.', 'left': 'About {0} left.', 'analysing': 'Analysing…',
        'stopped_analyse': 'Stopped. No new report was made.', 'stopped_tables': 'Stopped. No new tables were made.',
        'writing': 'Writing the tables…', 'done_tables': 'Done. The tables are in the folder {0}',
        'done_check': 'Done. See if the coloured boxes are in the right places. Correct them if not, then read the video.',
        'done_read': 'Done. The result is in {0}', 'done_analyse': 'Done. The report is in {0}',
        'stopped': 'Stopped. The result is not complete.', 'failed': 'It did not work: {0}',
        'no_video': 'Choose a video file or give an address first.', 'no_file': 'There is no file with this name:\n{0}',
        'bad_time': 'This is not a time: {0}\nUse 95, 1:35 or 0:01:35.', 'bad_range': 'The end must be after the start.',
        'whole': 'Without an end, the program downloads the video to its end. That can be many gigabytes.\n\nGo on?',
        'replace': 'This file is already there:\n{0}\n\nReplace it?', 'quit': 'The program is still working. Stop and close?',
        'no_ffmpeg': 'ffmpeg was not found. Install it and put it on the PATH.', 'no_client': 'No game client was found in this video.',
        'no_ytdlp': 'yt-dlp was not found. Install it (pip install yt-dlp) to use an address.',
        'video_files': 'Video files', 'result_files': 'Result files', 'all_files': 'All files',
        'found': 'Found', 'missing': 'Not found',
        'wrong': 'Is a part wrong? Choose it and draw the right box on the picture:', 'absent': 'Not on the screen', 'undo': 'Undo',
        'snap': 'Find the exact border', 'fixing': 'Looking near the box…', 'fixed': 'Done: {0}. The exact place was found near your box.',
        'as_drawn': 'Done: {0}. No clear border was found, so your box is used. Look at the picture, and draw it again if it is not right.',
        'removed': 'Done: {0} is marked as not on the screen.', 'undone': 'The last correction was undone.',
        'bad_box': 'Nothing was found in this box. Draw it around the whole part ({0}).',
        'lose': 'A new check replaces your corrections. Go on?', 'hp_mana': 'health and mana',
        'no_window': 'The game window was not found, so the result has no creatures on the map. Press “Check the screen” and draw it, or try a longer range in which the character walks.',
        's_time': 'Time read', 's_me': 'Own character', 's_players': 'Players', 's_monsters': 'Monsters', 's_spells': 'Own spells',
        's_hp': 'Lowest health', 's_hidden': 'Client not visible', 's_unknown': 'not found',
        'game_window': 'game window', 'minimap': 'minimap', 'equipment': 'equipment', 'hp': 'health', 'mana': 'mana', 'action_bars': 'action bars',
        'cooldowns': 'cooldowns', 'party_list': 'party list', 'battle_list': 'battle list', 'chat': 'chat', 'panels': 'panels',
    },
    'pt': {
        'title': 'Leitor de VODs de Tibia',
        'video': 'Vídeo', 'choose': 'Escolher…', 'video_help': 'Um arquivo de vídeo, ou um endereço da Twitch ou do YouTube.',
        'from': 'De', 'to': 'até', 'time_help': 'Por exemplo 1:18:00. Deixe vazio para ler o vídeo inteiro.',
        'folder': 'Salvar em', 'me': 'Personagem', 'me_help': 'Só quando o programa não acha o nome sozinho.',
        'client': 'Usar o Tibia instalado neste computador (nomes das criaturas e mapa)', 'jobs': 'Processos',
        'numbers': 'Números flutuantes (experimental)',
        'check': 'Conferir a tela', 'read': 'Ler o vídeo', 'analyse': 'Analisar', 'tables': 'Tabelas', 'stop': 'Parar',
        'open': 'Abrir a pasta', 'picture': 'Abrir a imagem',
        'tab_screen': 'Tela', 'tab_result': 'Resultado', 'tab_log': 'Mensagens',
        'screen_empty': '“Conferir a tela” mostra aqui o que o programa achou.',
        'result_empty': 'O resumo aparece aqui depois de “Ler o vídeo”. “Analisar” faz do resultado uma página com gráficos. “Tabelas” grava arquivos CSV para uma planilha ou para o seu programa.',
        'ready': 'Escolha um vídeo.', 'starting': 'Começando…', 'downloading': 'Baixando o vídeo…',
        'looking': 'Procurando as partes da tela…', 'learning': 'Aprendendo os nomes, parte {0} de {1}…',
        'reading': 'Lendo: {0} de {1}.', 'left': 'Faltam cerca de {0}.', 'analysing': 'Analisando…',
        'stopped_analyse': 'Parado. Nenhum relatório novo foi feito.', 'stopped_tables': 'Parado. Nenhuma tabela nova foi feita.',
        'writing': 'Gravando as tabelas…', 'done_tables': 'Pronto. As tabelas estão na pasta {0}',
        'done_check': 'Pronto. Veja se as caixas coloridas estão nos lugares certos. Corrija se precisar e depois leia o vídeo.',
        'done_read': 'Pronto. O resultado está em {0}', 'done_analyse': 'Pronto. O relatório está em {0}',
        'stopped': 'Parado. O resultado não está completo.', 'failed': 'Não funcionou: {0}',
        'no_video': 'Primeiro escolha um arquivo de vídeo ou informe um endereço.', 'no_file': 'Não existe arquivo com este nome:\n{0}',
        'bad_time': 'Isto não é um tempo: {0}\nUse 95, 1:35 ou 0:01:35.', 'bad_range': 'O fim precisa ser depois do começo.',
        'whole': 'Sem o fim do trecho, o programa baixa o vídeo até o final. Podem ser muitos gigabytes.\n\nContinuar?',
        'replace': 'Este arquivo já existe:\n{0}\n\nSubstituir?', 'quit': 'O programa ainda está trabalhando. Parar e fechar?',
        'no_ffmpeg': 'O ffmpeg não foi encontrado. Instale-o e coloque-o no PATH.', 'no_client': 'Nenhum cliente do jogo foi encontrado neste vídeo.',
        'no_ytdlp': 'O yt-dlp não foi encontrado. Instale-o (pip install yt-dlp) para usar um endereço.',
        'video_files': 'Arquivos de vídeo', 'result_files': 'Arquivos de resultado', 'all_files': 'Todos os arquivos',
        'found': 'Encontrado', 'missing': 'Não encontrado',
        'wrong': 'Alguma parte está errada? Escolha qual e desenhe a caixa certa na imagem:', 'absent': 'Não está na tela', 'undo': 'Desfazer',
        'snap': 'Achar a borda exata', 'fixing': 'Procurando perto da caixa…', 'fixed': 'Pronto: {0}. O lugar exato foi achado perto da sua caixa.',
        'as_drawn': 'Pronto: {0}. Não achei uma borda clara, então vale a sua caixa. Olhe a imagem e desenhe de novo se não ficou certo.',
        'removed': 'Pronto: {0} ficou marcado como fora da tela.', 'undone': 'A última correção foi desfeita.',
        'bad_box': 'Não achei nada nessa caixa. Desenhe em volta da parte inteira ({0}).',
        'lose': 'Conferir de novo apaga as suas correções. Continuar?', 'hp_mana': 'vida e mana',
        'no_window': 'A janela do jogo não foi encontrada, então o resultado não tem as criaturas no mapa. Aperte “Conferir a tela” e desenhe onde ela está, ou tente um trecho mais longo, em que o personagem ande.',
        's_time': 'Tempo lido', 's_me': 'Personagem', 's_players': 'Jogadores', 's_monsters': 'Monstros', 's_spells': 'Magias próprias',
        's_hp': 'Menor vida', 's_hidden': 'Cliente não visível', 's_unknown': 'não encontrado',
        'game_window': 'janela do jogo', 'minimap': 'minimapa', 'equipment': 'equipamento', 'hp': 'vida', 'mana': 'mana', 'action_bars': 'barras de ação',
        'cooldowns': 'cooldowns', 'party_list': 'lista da party', 'battle_list': 'battle list', 'chat': 'chat', 'panels': 'painéis',
    },
}


# -- without a window --------------------------------------------------------------------------------------------------------

def clock(t: float) -> str:
    t = int(round(t))
    return f'{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}' if t >= 3600 else f'{t // 60}:{t % 60:02d}'


def is_address(v: str) -> bool:
    return bool(re.match(r'https?://', v))


def out_file(video: str, folder: str, start: float | None, end: float | None) -> str:
    """The result of a video file; the range is part of the name, so that two ranges do not replace each other."""
    n = os.path.splitext(os.path.basename(video))[0]
    if start or end:
        n += f'_{int(start or 0)}-{int(end) if end else "end"}'
    return os.path.join(folder, n + '.jsonl')


def arguments(cmd: str, video: str, folder: str, start: float | None = None, end: float | None = None, me: str = '', client: bool = True,
              jobs: int = 2, layout: str | None = None, numbers: bool = False) -> list[str]:
    """Arguments of the command line program. ``layout``: file of an earlier check of the same range."""
    a = ['read' if layout and cmd == 'run' else cmd, video, '--dir', folder]
    if start:
        a += ['--start', f'{start:g}']
    if end:
        a += ['--end', f'{end:g}']
    if not is_address(video) and cmd != 'fix':
        o = out_file(video, folder, start, end)
        a += ['-o', os.path.splitext(o)[0] + '.layout.json' if cmd == 'layout' else o]
    if cmd == 'run':
        a += ['-j', str(jobs)] + (['--layout', layout] if layout else []) + (['--me', me] if me else []) + ([] if client else ['--no-client'])
        a += ['--numbers'] * numbers
    return a


def fix_arguments(video: str, folder: str, start: float | None, end: float | None, layout: str, screen: int, part: str, box: tuple | None, snap: bool = True) -> list[str]:
    a = arguments('fix', video, folder, start, end) + ['--layout', layout, '--screen', str(screen), '--part', part]
    return a + (['--none'] if box is None else [f"--box={','.join(f'{v:.1f}' for v in box)}"] + ([] if snap else ['--exact']))


def analyse_arguments(files: list[str], lang: str) -> list[str]:
    """One result file gives its report, several give a comparison.  The page is written beside the first file."""
    page = os.path.splitext(files[0])[0] + ('.report.html' if len(files) == 1 else '.comparison.html')
    return ['analyse', *files, '--lang', lang, '--html', page]


def tables_arguments(file: str) -> list[str]:
    """CSV, because who uses the window opens them in a spreadsheet.  The folder is written beside the file."""
    return ['tables', file, '--csv']


def progress(line: str, start: float, end: float | None) -> tuple[str, tuple, float | None] | None:
    """One line of the program -> (text key, values for it, part that is done or None when it is not known)."""
    if line.startswith('downloading to '):
        return 'downloading', (), None
    if line.startswith('looking for the parts'):
        return 'looking', (), None
    if line.startswith('looking near the box'):
        return 'fixing', (), None
    m = re.match(r'part (\d+) of (\d+): ', line)
    if m:
        return 'learning', m.groups(), None
    m = re.match(r'\s*(\d+) / (\d+) s\s+\(([\d.]+) x real time\)', line)
    if m:
        t, b, v = float(m[1]), end or float(m[2]), float(m[3])
        return 'reading', (clock(t - start), clock(b - start), (b - t) / v if v else None), min(1., max(0., (t - start) / max(1., b - start)))
    return None


def error_text(lines: list[str], tr: dict) -> str:
    """The last message of the program, in the language of the window when it is a known one."""
    e = next((s for s in reversed(lines) if s.startswith('tibia-vod: ')), lines[-1] if lines else '?').removeprefix('tibia-vod: ')
    for k, v in (('was found in this video', 'no_client'), ('yt-dlp was not found', 'no_ytdlp'), ('ffmpeg was not found', 'no_ffmpeg'), ('ffprobe was not found', 'no_ffmpeg')):
        if k in e:
            return tr[v]
    return e


def summary(path: str) -> dict:
    """What the window shows about a result file."""
    r = {'time': 0., 'me': None, 'players': [], 'monsters': Counter(), 'spells': Counter(), 'hp': None, 'hidden': 0., 'missing': None}
    with open(path, encoding='utf-8') as f:
        for s in f:
            q = json.loads(s)
            k = q['type']
            if k == 'meta':
                r['time'] = q['end'] - q['start']
            elif k == 'layout':
                r['me'] = q['me'] or r['me']
                r['players'] += [n for n in q['players'] if n not in r['players'] and n != q['me']]
                lost = {n for n, v in q['available'].items() if not v}
                r['missing'] = lost if r['missing'] is None else r['missing'] & lost
            elif k == 'gap':
                r['hidden'] += q['end'] - q['t']
            elif k == 'cast' and q['who'] == r['me']:
                r['spells'][q['spell']] += 1
            elif k == 'frame':
                r['monsters'].update({c['name'] for c in q.get('creatures', []) if c['kind'] == 'monster' and c['name'] and not c.get('single')})
                h = (q.get('self') or {}).get('hp_pct')
                if h is not None and (r['hp'] is None or h < r['hp']):
                    r['hp'] = h
    r['missing'] = r['missing'] or set()
    return r


def summary_text(r: dict, tr: dict) -> str:
    def some(c: Counter, n=12):
        return ', '.join(f'{k} ({v})' if c is r['spells'] else str(k) for k, v in c.most_common(n)) + (' …' if len(c) > n else '')
    L = [(tr['s_time'], clock(r['time'])), (tr['s_me'], r['me'] or tr['s_unknown'])]
    L += [(tr['s_players'], ', '.join(r['players']))] if r['players'] else []
    L += [(tr['s_monsters'], some(r['monsters']) or tr['s_unknown'])] if 'game_window' not in r['missing'] else []
    L += [(tr['s_spells'], some(r['spells']))] if r['spells'] else []
    L += [(tr['s_hp'], f"{r['hp']:.0f} %")] if r['hp'] is not None else []
    L += [(tr['s_hidden'], clock(r['hidden']))] if r['hidden'] >= 1 else []
    L += [(tr['missing'], ', '.join(tr[k] for k in TEXT['en'] if k in r['missing']))] if r['missing'] else []
    return '\n'.join(f'{a}: {b}' for a, b in L) + (f"\n\n{tr['no_window']}" if 'game_window' in r['missing'] else '')


def _program() -> list[str]:
    """The command line program.  python.exe also when the window was started with pythonw.exe: what it starts must not open a console."""
    if getattr(sys, 'frozen', False):
        return [os.path.join(os.path.dirname(sys.executable), 'tibia-vod.exe')]
    d, n = os.path.split(sys.executable)
    p = os.path.join(d, n.lower().replace('pythonw', 'python'))
    return [p if n.lower().startswith('pythonw') and os.path.isfile(p) else sys.executable, '-m', 'tibia_vod_reader']


class Job:
    """The command line program in another process. ``lines`` gives its messages, then its exit code (a number)."""

    def __init__(self, args: list[str]):
        self.lines: queue.Queue = queue.Queue()
        self.p = subprocess.Popen([*_program(), *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, encoding='utf-8', errors='replace', env={**os.environ, 'PYTHONUTF8': '1', 'PYTHONUNBUFFERED': '1'},
                                  creationflags=_FLAGS, start_new_session=os.name != 'nt')
        threading.Thread(target=self._listen, daemon=True).start()

    def _listen(self) -> None:
        for s in self.p.stdout:
            self.lines.put(s.rstrip())
        self.lines.put(self.p.wait())

    def stop(self) -> None:
        """End the program and everything that it started (reading processes, ffmpeg, yt-dlp)."""
        if self.p.poll() is not None:
            return
        if os.name == 'nt':
            subprocess.run(['taskkill', '/PID', str(self.p.pid), '/T', '/F'], capture_output=True, creationflags=_FLAGS)
        else:
            os.killpg(self.p.pid, signal.SIGTERM)


def show_folder(path: str) -> None:
    """Open the folder of a file, or a file, with the program that the system uses for it."""
    if os.name == 'nt':
        os.startfile(path)                                           # noqa: S606
    else:
        subprocess.Popen(['open' if sys.platform == 'darwin' else 'xdg-open', path])


# -- the window --------------------------------------------------------------------------------------------------------------

class App:
    def __init__(self, root, lang: str | None = None):
        import tkinter as tk
        from tkinter import ttk
        self.tk, self.root = tk, root
        self.lang = lang or language()
        self.texts: list[tuple] = []                                 # (widget, key): changed when the language changes
        self.job: Job | None = None
        self.checked: tuple | None = None                            # (what was asked, layout file) of the last check
        self.log: list[str] = []
        self.pictures: list[str] = []
        self.at = 0
        self.before: list[tuple] = []                                # (layout file, its text, picture file, its bytes) before each correction
        self.pen: tuple | None = None
        self.result: str | None = None
        self.asked: tuple | None = None                              # the fields of the last job
        self.result_of: tuple | None = None                          # the fields that gave ``result``
        self.status: tuple = ('ready', ())
        v = next((p for p in (os.path.join(os.path.expanduser('~'), n) for n in ('Videos', 'Movies', '')) if os.path.isdir(p)), '.')
        self.v_video, self.v_from, self.v_to, self.v_me = (tk.StringVar() for _ in range(4))
        self.v_folder = tk.StringVar(value=os.path.normpath(v))
        self.v_client, self.v_numbers = tk.BooleanVar(value=True), tk.BooleanVar(value=False)
        cpu = os.cpu_count() or 2
        self.v_jobs = tk.IntVar(value=max(1, min(4, cpu // 2)))

        root.minsize(780, 620)
        m = ttk.Frame(root, padding=12)
        m.pack(fill='both', expand=True)
        m.columnconfigure(1, weight=1)
        m.rowconfigure(9, weight=1)
        grey = {'foreground': '#666666'}

        def label(key, row, **k):
            w = ttk.Label(m, **k)
            w.grid(row=row, column=0, sticky='w', padx=(0, 10), pady=3)
            self.texts.append((w, key))

        def keyed(w, key):
            self.texts.append((w, key))
            return w

        label('video', 0)
        self.e_video = ttk.Entry(m, textvariable=self.v_video)
        self.e_video.grid(row=0, column=1, sticky='ew', pady=3)
        keyed(ttk.Button(m, command=self.choose_video), 'choose').grid(row=0, column=2, padx=(8, 0))
        keyed(ttk.Label(m, **grey), 'video_help').grid(row=1, column=1, sticky='w')

        label('from', 2)
        f = ttk.Frame(m)
        f.grid(row=2, column=1, columnspan=2, sticky='ew', pady=3)
        ttk.Entry(f, textvariable=self.v_from, width=9).pack(side='left')
        keyed(ttk.Label(f), 'to').pack(side='left', padx=8)
        ttk.Entry(f, textvariable=self.v_to, width=9).pack(side='left')
        keyed(ttk.Label(f, **grey), 'time_help').pack(side='left', padx=10)

        label('folder', 3)
        ttk.Entry(m, textvariable=self.v_folder).grid(row=3, column=1, sticky='ew', pady=3)
        keyed(ttk.Button(m, command=self.choose_folder), 'choose').grid(row=3, column=2, padx=(8, 0))

        label('me', 4)
        f = ttk.Frame(m)
        f.grid(row=4, column=1, columnspan=2, sticky='ew', pady=3)
        ttk.Entry(f, textvariable=self.v_me, width=24).pack(side='left')
        keyed(ttk.Label(f, **grey), 'me_help').pack(side='left', padx=10)

        f = ttk.Frame(m)
        f.grid(row=5, column=1, columnspan=2, sticky='ew', pady=3)
        keyed(ttk.Checkbutton(f, variable=self.v_client), 'client').pack(side='left')
        keyed(ttk.Checkbutton(f, variable=self.v_numbers), 'numbers').pack(side='left', padx=12)
        ttk.Spinbox(f, from_=1, to=cpu, textvariable=self.v_jobs, width=4).pack(side='right')
        keyed(ttk.Label(f), 'jobs').pack(side='right', padx=6)

        f = ttk.Frame(m)
        f.grid(row=6, column=0, columnspan=3, sticky='ew', pady=(10, 6))
        self.b_check = keyed(ttk.Button(f, command=lambda: self.start('layout')), 'check')
        self.b_read = keyed(ttk.Button(f, command=lambda: self.start('run')), 'read')
        self.b_analyse = keyed(ttk.Button(f, command=self.analyse), 'analyse')
        self.b_tables = keyed(ttk.Button(f, command=self.tables), 'tables')
        self.b_stop = keyed(ttk.Button(f, command=self.stop, state='disabled'), 'stop')
        for b in (self.b_check, self.b_read, self.b_analyse, self.b_tables, self.b_stop):
            b.pack(side='left', padx=(0, 8), ipadx=6)
        self.c_lang = ttk.Combobox(f, values=list(LANGUAGES.values()), state='readonly', width=10)
        self.c_lang.set(LANGUAGES[self.lang])
        self.c_lang.bind('<<ComboboxSelected>>', lambda _: self.set_language(list(LANGUAGES)[self.c_lang.current()]))
        self.c_lang.pack(side='right')
        keyed(ttk.Button(f, command=self.open_folder), 'open').pack(side='right', padx=8)

        self.bar = ttk.Progressbar(m, maximum=1.)
        self.bar.grid(row=7, column=0, columnspan=3, sticky='ew')
        self.l_status = ttk.Label(m, wraplength=690)
        self.l_status.grid(row=8, column=0, columnspan=3, sticky='w', pady=(4, 8))

        self.tabs = ttk.Notebook(m)
        self.tabs.grid(row=9, column=0, columnspan=3, sticky='nsew')
        self.t_screen, self.t_result, self.t_log = (ttk.Frame(self.tabs, padding=6) for _ in range(3))
        for t in (self.t_screen, self.t_result, self.t_log):
            self.tabs.add(t)
        f = ttk.Frame(self.t_screen)
        f.pack(side='bottom', fill='x')
        self.b_picture = keyed(ttk.Button(f, command=lambda: show_folder(self.pictures[self.at])), 'picture')
        self.b_next = ttk.Button(f, text='>', width=3, command=lambda: self.turn(1))
        self.b_back = ttk.Button(f, text='<', width=3, command=lambda: self.turn(-1))
        self.l_parts = ttk.Label(f, wraplength=600, justify='left')
        self.l_parts.pack(side='left', pady=(6, 0))
        self.f_fix = ttk.Frame(self.t_screen)
        keyed(ttk.Label(self.f_fix), 'wrong').pack(side='top', anchor='w', pady=(6, 2))
        self.c_part = ttk.Combobox(self.f_fix, state='readonly', width=20)
        self.c_part.pack(side='left')
        self.b_absent = keyed(ttk.Button(self.f_fix, command=lambda: self.fix(None)), 'absent')
        self.b_undo = keyed(ttk.Button(self.f_fix, command=self.undo, state='disabled'), 'undo')
        for w in (self.b_absent, self.b_undo):
            w.pack(side='left', padx=(8, 0))
        self.v_snap = tk.BooleanVar(value=True)
        keyed(ttk.Checkbutton(self.f_fix, variable=self.v_snap), 'snap').pack(side='left', padx=12)
        self.canvas = tk.Canvas(self.t_screen, bg='#202020', highlightthickness=0, height=120)
        self.canvas.pack(fill='both', expand=True)
        self.canvas.bind('<Configure>', lambda _: self.draw())
        self.canvas.bind('<ButtonPress-1>', self.pen_down)
        self.canvas.bind('<B1-Motion>', self.pen_move)
        self.canvas.bind('<ButtonRelease-1>', self.pen_up)
        self.w_result, self.w_log = (tk.Text(t, wrap='word', height=8, relief='flat', state='disabled', font='TkDefaultFont') for t in (self.t_result, self.t_log))
        for w in (self.w_result, self.w_log):
            s = ttk.Scrollbar(w.master, command=w.yview)
            w.configure(yscrollcommand=s.set)
            s.pack(side='right', fill='y')
            w.pack(side='left', fill='both', expand=True)
        root.bind('<Configure>', lambda e: e.widget is root and self.l_status.configure(wraplength=max(300, e.width - 30)))
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.set_language(self.lang)
        if not (shutil.which('ffmpeg') or os.environ.get('TIBIA_VOD_FFMPEG') or packed('ffmpeg', 'ffmpeg.exe')):
            self.say('no_ffmpeg')

    # -- texts

    @property
    def tr(self) -> dict:
        return TEXT[self.lang]

    def set_language(self, lang: str) -> None:
        self.lang = lang
        self.root.title(self.tr['title'])
        for w, k in self.texts:
            w.configure(text=self.tr[k])
        for t, k in ((self.t_screen, 'tab_screen'), (self.t_result, 'tab_result'), (self.t_log, 'tab_log')):
            self.tabs.tab(t, text=self.tr[k])
        i = self.c_part.current()
        self.c_part.configure(values=[self.part_name(k) for k in FIXABLE])
        self.c_part.current(i if i >= 0 else FIXABLE.index('minimap'))
        self.say(*self.status)
        self.draw()
        self.show_result()

    def part_name(self, part: str) -> str:
        return self.tr['hp_mana' if part == 'hp' else part]

    def say(self, key: str, values: tuple = ()) -> None:
        self.status = (key, values)
        if key in ('fixed', 'as_drawn', 'removed', 'bad_box'):
            values = (self.part_name(values[0]),)
        if key == 'reading':
            s = self.tr[key].format(*values[:2]) + (' ' + self.tr['left'].format(clock(values[2])) if values[2] else '')
        elif key == 'failed':
            s = self.tr[key].format(error_text(self.log, self.tr))
        else:
            s = self.tr[key].format(*values)
        self.l_status.configure(text=s)

    def _write(self, w, text: str, add: bool = False) -> None:
        w.configure(state='normal')
        if not add:
            w.delete('1.0', 'end')
        w.insert('end', text)
        w.see('end' if add else '1.0')
        w.configure(state='disabled')

    # -- buttons

    def choose_video(self) -> None:
        from tkinter import filedialog
        p = filedialog.askopenfilename(filetypes=[(self.tr['video_files'], '*.mp4 *.mkv *.webm *.mov *.avi *.ts *.flv'), (self.tr['all_files'], '*')])
        if p:
            self.v_video.set(os.path.normpath(p))
            self.v_folder.set(os.path.dirname(os.path.normpath(p)))

    def choose_folder(self) -> None:
        from tkinter import filedialog
        p = filedialog.askdirectory(initialdir=self.v_folder.get())
        if p:
            self.v_folder.set(os.path.normpath(p))

    def open_folder(self) -> None:
        p = os.path.dirname(self.result) if self.result else self.v_folder.get()
        if os.path.isdir(p):
            show_folder(p)

    def fields(self) -> tuple:
        """(video, folder, start, end).  ValueError: the key of a message and its value."""
        video = self.v_video.get().strip().strip('"')
        if not video:
            raise ValueError('no_video')
        t = []
        for v in (self.v_from, self.v_to):
            s = v.get().strip()
            try:
                t.append(seconds(s) if s else None)
            except argparse.ArgumentTypeError:
                raise ValueError('bad_time', s) from None
        if t[1] is not None and t[1] <= (t[0] or 0):
            raise ValueError('bad_range')
        return video, os.path.normpath(self.v_folder.get().strip() or '.'), *t

    def ask(self) -> tuple | None:
        """The fields, or None after a message when something is wrong."""
        from tkinter import messagebox
        try:
            q = self.fields()
            if not is_address(q[0]) and not os.path.isfile(q[0]):
                raise ValueError('no_file', q[0])
            return q
        except ValueError as e:
            key, *v = e.args
            messagebox.showwarning(self.tr['title'], self.tr[key].format(*v))
            return None

    def results(self, several: bool = True) -> list[str]:
        """The result file of the fields when there is one, or else the files (or the one file) that the person chooses."""
        from tkinter import filedialog
        try:
            q = self.fields()
            p = self.result if q == self.result_of else None if is_address(q[0]) else out_file(*q)
            if p and os.path.isfile(p):
                return [p]
        except ValueError:
            pass
        kinds = [(self.tr['result_files'], '*.jsonl'), (self.tr['all_files'], '*')]
        ask = filedialog.askopenfilenames if several else lambda **k: [filedialog.askopenfilename(**k)]
        return [os.path.normpath(p) for p in ask(initialdir=self.v_folder.get(), filetypes=kinds) if p]

    def analyse(self) -> None:
        files = [] if self.job else self.results()
        if files:
            self.launch('analyse', analyse_arguments(files, self.lang))

    def tables(self) -> None:
        for p in [] if self.job else self.results(several=False):
            self.launch('tables', tables_arguments(p))

    def start(self, cmd: str) -> None:
        from tkinter import messagebox
        q = self.ask()
        if q is None or self.job:
            return
        video, folder, a, b = q
        same = self.checked and self.checked[0] == q and os.path.isfile(self.checked[1])
        if is_address(video) and not b and not same and not messagebox.askyesno(self.tr['title'], self.tr['whole']):
            return
        out = out_file(video, folder, a, b)
        if cmd == 'run' and not is_address(video) and os.path.exists(out) and not messagebox.askyesno(self.tr['title'], self.tr['replace'].format(out)):
            return
        if cmd == 'layout' and self.before and same and not messagebox.askyesno(self.tr['title'], self.tr['lose']):
            return
        try:
            jobs = max(1, self.v_jobs.get())
        except self.tk.TclError:
            jobs = 1
        os.makedirs(folder, exist_ok=True)
        self.asked = q
        self.launch(cmd, arguments(cmd, video, folder, a, b, self.v_me.get().strip(), self.v_client.get(), jobs, self.checked[1] if same else None,
                                   self.v_numbers.get()))

    def launch(self, cmd: str, args: list[str]) -> None:
        self.cmd, self.range = cmd, (0., None) if cmd in ('analyse', 'tables') else (self.asked[2] or 0., self.asked[3])
        self.log = []
        self._write(self.w_log, '')
        self.job = Job(args)
        self.b_stop.configure(state='normal')
        for w in (self.b_check, self.b_read, self.b_analyse, self.b_tables, self.b_absent, self.b_undo):
            w.configure(state='disabled')
        self.waiting(True)
        self.say({'analyse': 'analysing', 'tables': 'writing'}.get(cmd, 'starting'))
        self.root.after(100, self.listen)

    def stop(self) -> None:
        if self.job:
            self.stopping = True
            self.job.stop()

    def close(self) -> None:
        from tkinter import messagebox
        if self.job and not messagebox.askyesno(self.tr['title'], self.tr['quit']):
            return
        if self.job:
            self.job.stop()
        self.root.destroy()

    # -- while the program works

    stopping = False

    def waiting(self, on: bool) -> None:
        """A bar that moves without a value, for the steps of unknown length."""
        self.bar.stop()
        self.bar.configure(mode='indeterminate' if on else 'determinate', value=0)
        if on:
            self.bar.start(15)

    def listen(self) -> None:
        end = None
        try:
            while end is None:
                s = self.job.lines.get_nowait()
                if isinstance(s, int):
                    end = s
                    break
                self.log.append(s)
                self._write(self.w_log, s + '\n', add=True)
                m = re.match(r'video: .* (\d+) s$', s)
                if m:
                    a, b = (0., None) if is_address(self.asked[0]) else self.range                       # a download has only the asked part
                    self.range = a, min(b or float(m[1]), float(m[1]))
                p = progress(s, *self.range)
                if p:
                    if p[2] is None:
                        self.waiting(True)
                    else:
                        self.waiting(False)
                        self.bar.configure(value=p[2])
                    self.say(p[0], p[1])
        except queue.Empty:
            pass
        if end is None:
            self.root.after(100, self.listen)
        else:
            self.finish(end)

    def finish(self, code: int) -> None:
        self.job = None
        self.waiting(False)
        self.b_stop.configure(state='disabled')
        for w in (self.b_check, self.b_read, self.b_analyse, self.b_tables, self.b_absent):
            w.configure(state='normal')
        stopped, self.stopping = self.stopping, False
        out = self.log[-1] if self.log else ''
        if self.cmd == 'fix':
            return self.fix_done(code, stopped)
        self.b_undo.configure(state='normal' if self.before else 'disabled')
        if stopped:
            return self.say({'analyse': 'stopped_analyse', 'tables': 'stopped_tables'}.get(self.cmd, 'stopped'))
        if code or not os.path.exists(out):
            self.tabs.select(self.t_log)
            return self.say('failed')
        self.bar.configure(value=1.)
        if self.cmd == 'layout':
            self.checked = (self.asked, out)
            self.before = []
            self.b_undo.configure(state='disabled')
            self.at = 0
            self.load()
            self.f_fix.pack(side='bottom', fill='x', before=self.canvas)
            self.tabs.select(self.t_screen)
            self.say('done_check')
        elif self.cmd == 'analyse':
            self.say('done_analyse', (out,))
            show_folder(out)                                         # in the browser
        elif self.cmd == 'tables':
            self.say('done_tables', (out,))
            show_folder(out)
        else:
            self.result, self.result_of, self.read = out, self.asked, summary(out)
            self.show_result()
            self.tabs.select(self.t_result)
            self.say('done_read', (out,))

    # -- corrections

    def pen_down(self, e) -> None:
        if self.image is not None and not self.job:
            self.pen = (e.x, e.y)
            self.canvas.delete('pen')
            self.canvas.create_rectangle(e.x, e.y, e.x, e.y, outline='#ffffff', width=2, dash=(4, 3), tags='pen')

    def pen_move(self, e) -> None:
        if self.pen:
            self.canvas.coords('pen', *self.pen, e.x, e.y)

    def pen_up(self, e) -> None:
        if not self.pen:
            return
        (a, b), self.pen = self.pen, None
        x0, y0, z = self.place
        if min(abs(e.x - a), abs(e.y - b)) < 4:                      # only a click
            return self.canvas.delete('pen')
        x = sorted((v - x0) / z for v in (a, e.x))
        y = sorted((v - y0) / z for v in (b, e.y))
        self.fix((x[0], y[0], x[1], y[1]))

    def fix(self, box: tuple | None) -> None:
        """Correct the part that is chosen in the list. ``box`` in video pixels; None: the part is not on the screen."""
        if self.job or not self.checked:
            return
        self.asked, layout = self.checked
        self.part = FIXABLE[self.c_part.current()]
        with open(layout, encoding='utf-8') as f:
            old = f.read()
        p = self.pictures[self.at]
        self.kept = layout, old, p, open(p, 'rb').read() if os.path.isfile(p) else b'', self.at
        self.absent = box is None
        self.launch('fix', fix_arguments(*self.asked, layout, self.at + 1, self.part, box, self.v_snap.get()))

    def fix_done(self, code: int, stopped: bool) -> None:
        self.canvas.delete('pen')
        if code or stopped:
            self.put_back(self.kept)
            self.say('undone' if stopped else 'bad_box' if any('in this box' in s or 'too small' in s for s in self.log) else 'failed', (self.part,))
        else:
            self.before.append(self.kept)
            self.load()
            self.say('removed' if self.absent else 'fixed' if any('found near the box' in s for s in self.log) else 'as_drawn', (self.part,))
        self.b_undo.configure(state='normal' if self.before else 'disabled')

    def put_back(self, kept: tuple) -> None:
        layout, old, p, picture, self.at = kept
        with open(layout, 'w', encoding='utf-8') as f:
            f.write(old)
        with open(p, 'wb') as f:
            f.write(picture)
        self.load()

    def undo(self) -> None:
        if self.before and not self.job:
            self.put_back(self.before.pop())
            self.b_undo.configure(state='normal' if self.before else 'disabled')
            self.say('undone')

    # -- what was found

    def load(self) -> None:
        """Read the layout file of the last check again."""
        out = self.checked[1]
        with open(out, encoding='utf-8') as f:
            self.found = [{k: bool(v.get('found')) for k, v in p['parts'].items()} for p in json.load(f)['layouts']]
        self.pictures = [f'{os.path.splitext(out)[0]}{i + 1}.png' for i in range(len(self.found))]
        self.turn(0)

    def turn(self, n: int) -> None:
        self.at = (self.at + n) % max(1, len(self.pictures))
        import cv2
        import numpy as np
        p = self.pictures[self.at]
        self.image = cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_COLOR) if os.path.isfile(p) else None
        self.turned += 1
        self.b_picture.pack(side='right', pady=(6, 0))
        if len(self.pictures) > 1:
            self.b_next.pack(side='right')
            self.b_back.pack(side='right')
        else:
            self.b_next.pack_forget()
            self.b_back.pack_forget()
        self.draw()

    image = None
    drawn = None
    turned = 0

    place = (0., 0., 1.)                                             # left, top and size of the picture on the canvas

    def draw(self) -> None:
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        if self.image is None:
            self.canvas.delete('all')
            self.canvas.create_text(w / 2, h / 2, text=self.tr['screen_empty'], fill='#dddddd', width=max(100, w - 40))
            return
        f = self.found[self.at]
        s = '\n'.join(f"{self.tr[k]}: {', '.join(self.tr[n] for n in TEXT['en'] if f.get(n) is v)}" for k, v in (('found', True), ('missing', False)) if v in f.values())
        self.l_parts.configure(text=s + (f'  ({self.at + 1} / {len(self.pictures)})' if len(self.pictures) > 1 else ''))
        if w < 50 or h < 50 or self.drawn == (w, h, self.turned):
            return
        import cv2
        self.drawn = (w, h, self.turned)
        H, W = self.image.shape[:2]
        z = min(w / W, h / H, 1.)
        q = cv2.resize(self.image, None, fx=z, fy=z, interpolation=cv2.INTER_AREA) if z < 1 else self.image
        self.photo = self.tk.PhotoImage(data=cv2.imencode('.png', q)[1].tobytes())
        self.place = ((w - q.shape[1]) // 2, (h - q.shape[0]) // 2, z)
        self.canvas.delete('all')
        self.canvas.create_image(*self.place[:2], image=self.photo, anchor='nw')

    def show_result(self) -> None:
        self._write(self.w_result, summary_text(self.read, self.tr) if self.result else self.tr['result_empty'])


def main() -> int:
    try:
        import tkinter as tk
    except ImportError:
        print('tibia-vod: tkinter was not found. On Linux, install the package python3-tk.', file=sys.stderr)
        return 1
    if os.name == 'nt':
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)           # sharp text on scaled screens
        except (OSError, AttributeError):
            pass
    root = tk.Tk()
    root.geometry(f'{min(1040, root.winfo_screenwidth() - 80)}x{min(860, root.winfo_screenheight() - 120)}')      # room for the picture
    App(root)
    root.mainloop()
    return 0


if __name__ == '__main__':
    sys.exit(main())
