"""The board: one page that plays a reading or a hunt folder tile by tile, picture by picture, beside the video if the person has it.

``build`` puts the data into short rows of numbers (``board_rows`` for a reading, ``board_hunt`` for the tables of a hunt), ``page`` writes them into one
HTML file together with ``data/board.js``, which draws them.  The page is there to look at the reader, so everything that was read is on it, also what the
analysis leaves out: a low confidence, a sighting that nothing confirmed.  Each of them looks different.  The page loads nothing and can send nothing; a video
is opened by the browser from the disk of the person."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
from collections import Counter
from importlib import resources
from urllib.parse import quote

from . import board_rows
from .analysis.html import CSS, Markup, tag
from .analysis.report import Words
from .analysis.stats import clock as positive
from .board_rows import CALM, CROWD, FILLED, LOST, LOW, MONSTER, NEAR, PLAYER, SINGLE, UNSURE
from .board_text import STYLE, TEXT, refuse

JOBS = 'knight', 'paladin', 'druid', 'sorcerer', 'monk'
ENDS = '.jsonl', '.jsonl.gz'                                         # files that are taken from a folder with several hunts


def clock(t: float) -> str:
    return '−' + positive(-t) if t <= -1 else positive(max(0, t))


def folder_of_a_hunt(path: str) -> bool:
    return os.path.isdir(path) and os.path.exists(os.path.join(path, 'hunt.json'))


def _inside(folder: str) -> list[str]:
    """Readings, hunts and other folders in this one, with 2 before 10."""
    names = sorted(os.listdir(folder), key=lambda n: [int(k) if k.isdigit() else k for k in re.split(r'(\d+)', n.lower())])
    return [q for n in names if os.path.isdir(q := os.path.join(folder, n)) or q.lower().endswith(ENDS)]


def hunts(paths: list[str]) -> tuple[list[tuple[str, str]], bool]:
    """The hunts in what was given -> ([(reading or hunt folder, name of its page)], more than one was asked for).  A folder that is no hunt itself holds them,
    or it holds folders with the readings of one hunt each: then the name of that folder comes first (``h01-screen-1``)."""
    out, many = [], len(paths) > 1
    one = lambda p: not os.path.isdir(p) or folder_of_a_hunt(p)
    for p in paths:
        if one(p):
            out.append((p, stem(p)))
            continue
        first = stem(p) + '-' if len(paths) > 1 else ''
        inner = [(q, first + stem(q)) for q in _inside(p) if one(q)]
        inner += [(r, f'{first}{stem(q)}-{stem(r)}') for q in _inside(p) if not one(q) for r in _inside(q) if one(r)]
        if not inner:
            raise ValueError(f'{p}: in this folder is no hunt (a folder with hunt.json) and no reading (.jsonl)')
        out, many = out + inner, True
    return out, many


def reason(e: Exception, lang: str) -> str:
    """Why there is no page, for the list of all hunts.  Never the message itself: it can have a path with a name in it."""
    return TEXT[lang]['why_' + getattr(e, 'why', 'damaged')]


def build(path: str, start: float | None = None, end: float | None = None, anonymous: bool = False, lang: str = 'en', screen: str | None = None,
          minutes: tuple[float, float] | None = None) -> dict:
    """Read a file of ``tibia-vod run`` or a hunt folder -> everything that the page needs.  ``start`` and ``end`` are times of the video or of the hunt,
    ``minutes`` count from the first picture.  ``screen`` is only for a hunt folder: the person whose screen is shown alone."""
    if not os.path.isdir(path):
        if screen:
            raise ValueError(f'{path}: a reading has one screen; --screen is for the folder of a hunt')
        if minutes:
            t = next((q['t'] for q in board_rows.rows(path) if q['type'] == 'frame'), 0.)
            start, end = t + 60 * minutes[0], t + 60 * minutes[1]
        return board_rows.build(path, start, end, anonymous, lang)
    from . import board_hunt                                         # needs numpy
    from .tables import store
    if minutes:
        info = store.info(path)                                      # says it when this is no complete hunt
        t = first_picture(path, screen) if info else 0.
        start, end = t + 60 * minutes[0], t + 60 * minutes[1]
    return board_hunt.build(path, start, end, anonymous, lang, screen)


def first_picture(folder: str, screen: str | None = None) -> float:
    from . import board_hunt
    from .tables import store
    t = {n: store.read(folder, n) for n in ('sources', 'frames', 'people')}
    person = dict(zip(t['people']['entity'].tolist(), t['people']['person'].tolist()))
    Z = [z for z in board_hunt.screens(t) if screen is None or person.get(z[1]) == screen] or board_hunt.screens(t)
    F = t['frames']
    return float(F['t_ms'][(F['source'] == Z[0][0]) & F['client']].min()) / 1000 if Z else 0.


# -- the page ---------------------------------------------------------------------------------------------------------------

def _keys(t: dict, others: bool, species: list[str], more: bool) -> Markup:
    """``species``: names that have a colour of their own.  ``more``: there are monsters without one."""
    key = lambda cls, colour, text: tag('span', tag('i', '×' if cls == 'cross' else '', cls=cls, style=f'--k:var(--{colour})'), text)
    kinds = t['kinds']
    return tag('p', key('fill round', 'one', kinds[0]), key('edge round', 'one', kinds[1]), *(key('fill round small', k, k) for k in JOBS),
               key('edge round two', 'gold', t['k_leader']), *(key('edge', 's' + 'abcdef'[k], n) for k, n in enumerate(species)),
               *([key('edge', 'monster', t['k_more'] if species else kinds[2])] if more or not species else []), key('fill six', 'summon', kinds[3]),
               key('edge', 'other', kinds[4]),
               key('edge dash', 'soft', t['k_filled']), key('edge faint', 'soft', t['k_lost']), key('edge dots', 'soft', t['k_single']),
               key('cross', 'soft', t['k_gone']),
               *([key('edge corner', 'soft', t['k_other'])] if others else []), key('rule', 'ink', t['k_step']), key('rule faint', 'one', t['k_trail']),
               key('fill pale', 'attack', t['k_attack']), key('rule', 'healing', t['k_heal']), key('edge', 'health', t['k_target']),
               key('edge', 'ink', t['k_attacker']),
               tag('span', *(tag('i', '', cls='fill', style=f'--k:var(--{k})') for k in ('well', 'hurt', 'health')), t['k_health']), cls='keys')


def _head(lang: str, title: str, rule: str, style: str = '') -> str:
    meta = ('<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta http-equiv="Content-Security-Policy" content="{rule}">')
    return f'<!doctype html>\n<html lang="{"pt-BR" if lang == "pt" else lang}"><head>{meta}{tag("title", title)}<style>{CSS}{style}</style></head>\n<body>'


def page(d: dict, back: str | None = None) -> str:
    """``d``: the result of ``build``.  ``back``: address of the list of all hunts, beside this page."""
    lang = d['lang']
    t, w = TEXT[lang], Words(lang)
    script = '\n' + resources.files(__package__).joinpath('data/board.js').read_text('utf-8')
    not_there = 'notes', 'made', 'title', 'read', 'no_script', 'help', 'index', 'no_areas'            # texts that the script does not need
    shown = {k: v for k, v in t.items() if k not in not_there and not k.startswith(('i_', 'k_', 'screen_', 'why_', 'offset'))}
    left_out = 'file', 'fps', 'seconds', 'source', 'sentences', 'hunt'
    body = json.dumps({**{k: v for k, v in d.items() if k not in left_out}, 'text': shown}, ensure_ascii=False, separators=(',', ':'))
    body = body.replace('<', '\\u003c').replace('\u2028', '\\u2028').replace('\u2029', '\\u2029')       # a name must not end the element
    choose = lambda key, options: tag('label', t[key], tag('select', *(tag('option', s, value=v, selected='' if on else None) for v, s, on in options), id=key))
    button = lambda key, text: tag('button', text, id=key, type='button')
    card = lambda key, *inner: tag('section', *inner, cls=f'card a-{key}')
    void = lambda s: Markup(s)                                       # elements without an end
    line = f"{d['file']}: " + t['read'].format(minutes=w.num(d['seconds'] / 60, 1), start=clock(d['start']), end=clock(d['end']), fps=w.num(d['fps']))
    head = tag('header', *([tag('p', tag('a', '‹ ' + t['back_to'], href=back), cls='sub')] if back else []), tag('h1', t['title']), tag('p', line, cls='sub'),
               *(tag('p', s, cls='sub') for s in d['sentences']))
    species = [d['names'][n][0] for n in d['species']]
    board = card('board', tag('div', tag('canvas', id='board', role='img', aria_label=t['title']), tag('div', id='tip', hidden=''), cls='stage'),
                 _keys(t, bool(d['screens']), species, any(k[2] == MONSTER and k[3] not in d['species'] for k in d['who'])))
    film = card('film', tag('video', id='film', controls='', playsinline='', hidden=''), tag('h2', t['choose']), tag('p', t['choose_why'], cls='sub'),
                void(f'<input type="file" id="file" accept="video/*,.mkv" aria-label="{t["choose"]}">'),
                tag('label', t['offset_hunt' if d['hunt'] else 'offset'] + ' ', void(f'<input type="number" id="offset" value="{d["film"] or 0}" step="0.05">'),
                    *([' ', t['film_start'].format(s=w.num(d['source']))] if d['source'] else [])),
                tag('p', id='film_note', cls='warn', role='status'))
    unread = any(n is None and c != 'monsters' and 1 in L[2::3] for n, c, L in d['cover'] or ())
    signs = (('rule', 'health', 'health'), ('fill pale', 'other', 'k_monsters'), ('fill pale', 'warn', 'k_hole'), ('fill', 'warn', 'k_blind'),
             *([('fill', 'axis', 'k_unread')] if unread else []), ('rise', 'ink', 'k_cut'),
             ('fill pale', 'one', 'k_group'), ('fill', 'health', 'k_low'))
    play = card('play', tag('div', tag('canvas', id='strip', aria_hidden='true'), tag('div', id='now'), cls='line'),
                void(f'<input type="range" id="slider" aria-label="{t["time"]}">'),
                tag('div', button('back', t['back']), button('play', t['play']), button('next', t['next']), tag('span', id='time'),
                    tag('span', id='count', cls='sub'), tag('a', t['link'], id='link'),
                    choose('speed', [(v, w.num(v) + ' x', v == 1) for v in (.25, .5, 1, 2, 4, 8, 16, 64)]),
                    choose('view', [('me', t['view_me'], True), ('map', t['view_map'], False), ('all', t['view_all'], False), ('whole', t['view_whole'], False)]),
                    tag('span', *(tag('button', s, id=k, type='button', aria_label=t[k], title=t[k])
                                  for k, s in (('zoom_out', '−'), ('zoom_in', '+'), ('zoom_reset', '1:1')))),
                    choose('labels', [('names', t['names'], True), ('numbers', t['numbers'], False), ('none', t['no_labels'], False)]),
                    choose('trails', [('yes', t['yes'], True), ('no', t['no'], False)]),
                    *([choose('lines', [('yes', t['yes'], True), ('no', t['no'], False)])] if d['logged'] else []), cls='bar-of'),
                tag('p', *(tag('span', tag('i', cls=c, style=f'--k:var(--{k})'), t[s]) for c, k, s in signs), t['keys'], cls='keys'))
    top = lambda titles, right: tag('thead', tag('tr', *(tag('th', k, scope='col', cls='r' if i in right else None) for i, k in enumerate(titles))))
    table = lambda key, titles, right: tag('div', tag('table', top(titles, right), tag('tbody', id=key)), cls='scroll', tabindex=0)
    party = card('party', tag('h2', t['party']), tag('p', t['party_why'] + ' ' + t['rate_why'], cls='sub'),
                 table('party', (t['member'], t['health'], t['mean'], t['mana'], t['dps'], t['hps'], t['last'], t['state']), (2, 3, 4, 5)))
    every = card('all', tag('h2', t['all']), tag('p', id='species', cls='sub'), tag('p', id='unread', cls='sub'),
                 table('all', ('', t['name'], t['kind'], t['tile'], t['health'], t['mana'], t['how']), (0, 4, 5)))
    why = t['moments_why'].format(crowd=CROWD, near=NEAR, calm=w.num(CALM), low=LOW)
    moments = card('marks', tag('h2', t['moments']), tag('p', why, cls='sub'), 
                   tag('div', button('before', t['m_before']), button('after', t['m_next']), cls='bar-of'), tag('ol', id='marks'))
    text = tag('main', head, tag('noscript', t['no_script']),
               tag('div', board, film, card('own', tag('h2', t['own']), tag('div', id='own')),
                   card('acts', tag('h2', t['acts']), tag('p', t['acts_why'], cls='sub'), tag('ol', id='acts')),
                   play, party, moments, every, tag('details', tag('summary', t['help']), tag('ul', *(tag('li', k) for k in t['notes']), cls='notes'),
                                                    cls='card a-help'), cls='desk'),
               tag('footer', t['made'].format(version=_version())))
    mark = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    # only this script runs, and nothing is loaded
    rule = f"default-src 'none'; style-src 'unsafe-inline'; script-src 'sha256-{mark}'; media-src blob:; base-uri 'none'; form-action 'none'"
    return (f'{_head(lang, t["title"] + ": " + d["file"], rule, STYLE)}{text}\n'
            f'<script type="application/json" id="data">{body}</script>\n<script>{script}</script></body></html>\n')


# -- several hunts ----------------------------------------------------------------------------------------------------------

def summary(d: dict) -> dict:
    """What the list of all hunts says about one: seconds, screens, who is seen in which share of the pictures, monsters, groups."""
    F, who = d['frames'], d['who']
    people, monsters = Counter(), Counter()
    for f in F:
        good = [who[f[10][k]] for k in range(0, len(f[10] or ()), 5) if not f[10][k + 4] & (FILLED | UNSURE | SINGLE | LOST)]
        people.update({n[3] for n in good if n[2] == PLAYER and n[3] is not None})
        monsters.update(n[3] for n in good if n[2] == MONSTER)
    monsters.pop(None, None)
    return {'file': d['file'], 'seconds': d['seconds'], 'screens': [d['me'], *d['screens']], 'names': d['names'], 'pictures': len(F),
            'people': people.most_common(),
            'monsters': monsters.most_common(3), 'rows': sum(monsters.values()), 'groups': sum(m[1] == 'g' for m in d['marks'])}


def index(R: list[tuple[str, dict | None, str]], lang: str) -> str:
    """The list of all hunts: ``R`` has (name of the page beside this one, ``summary`` or None, why there is no page)."""
    t, w = TEXT[lang], Words(lang)
    L = []
    for page_, s, why in R:
        if s is None:
            L.append(tag('tr', tag('th', page_, scope='row'), tag('td', t['i_failed'].format(why=why), colspan=5)))
            continue
        name = lambda n: '?' if n is None else s['names'][n][0]
        seen = [(name(n), 100 * k / s['pictures']) for n, k in s['people'] if n not in s['screens'][:1]]
        most = ', '.join(f'{name(n)} {w.percent(100 * k / s["rows"])}' for n, k in s['monsters'])
        more = [tag('small', ' ' + s['file'])] if stem(s['file']) != page_ else []
        L.append(tag('tr', tag('th', tag('a', page_, href=quote(page_ + '.html')), *more, scope='row'),
                     tag('td', t['i_min'].format(n=w.num(s['seconds'] / 60, 1)), cls='r'),
                     tag('td', ', '.join(name(n) if n is not None else t['me'] for n in s['screens'])),
                     tag('td', ', '.join(f'{n} {w.percent(p)}' for n, p in seen) or t['none']),
                     tag('td', w.num(s['groups']), cls='r'), tag('td', most or t['none'])))
    titles = t['i_hunt'], t['i_long'], t['i_screens'], t['i_who'], t['i_groups'], t['i_monsters']
    table = tag('table', tag('thead', tag('tr', *(tag('th', k, scope='col', cls='r' if i in (1, 4) else None) for i, k in enumerate(titles)))), tag('tbody', *L))
    rule = "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"
    body = tag('main', tag('h1', t['index']), tag('section', tag('div', table, cls='scroll', tabindex=0), cls='card'), tag('p', t['i_note'], cls='notes'),
               tag('footer', t['made'].format(version=_version())))
    return f"{_head(lang, t['index'], rule)}{body}</body></html>\n"


def _version() -> str:
    from importlib import metadata
    try:
        return metadata.version('tibia-vod-reader')
    except metadata.PackageNotFoundError:
        return 'dev'


def stem(path: str) -> str:
    """Name of a reading without its end, or of a folder."""
    n = os.path.basename(os.path.normpath(path))
    if os.path.isdir(path):
        return n
    return os.path.splitext(n[:-3] if n.lower().endswith('.gz') else n)[0]


def default_name(path: str, anonymous: bool = False) -> str:
    """Beside the reading.  Its name can have a name in it, so a page without names is ``reading.board.html``, with a number when that is already there."""
    folder = os.path.dirname(os.path.normpath(path))
    if not anonymous:
        return os.path.join(folder, stem(path) + '.board.html')
    names = (os.path.join(folder, f'reading{n}.board.html') for n in ('', *(f'-{k}' for k in range(2, 10_000))))
    return next(n for n in names if not os.path.exists(n))
