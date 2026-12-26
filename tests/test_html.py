"""The page: one file that loads nothing, runs nothing and shows no text of a stranger as HTML; its charts have the numbers of ``measure``."""
import json
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

from synthetic import Hunt, write
from tibia_vod_reader import analysis, cli
from tibia_vod_reader.analysis import html, report

D, K = 'Some Druid', 'Some Knight'
OPEN = {'meta', 'br', 'hr', 'img', 'input', 'link'}                  # elements without an end
ROOT = Path(__file__).resolve().parent.parent


class Page(HTMLParser):
    """Checks the nesting and collects elements: (name, attributes, text inside)."""

    def __init__(self, s: str):
        super().__init__()
        self.stack, self.all = [], []
        self.feed(s)
        self.close()
        assert not self.stack, self.stack

    def handle_starttag(self, name, attrs):
        assert len(dict(attrs)) == len(attrs), (name, attrs)         # no attribute twice
        self.all.append([name, dict(attrs), ''])
        if name not in OPEN:
            self.stack.append(len(self.all) - 1)

    def handle_endtag(self, name):
        assert self.all[self.stack.pop()][0] == name

    def handle_data(self, s):
        for i in self.stack:
            self.all[i][2] += s

    def find(self, name, cls=None):
        return [(a, t) for n, a, t in self.all if n == name and (cls is None or cls in (a.get('class') or '').split())]


@pytest.fixture(scope='module')
def make(tmp_path_factory):
    """Hunts -> (page, its text, the readings, the numbers)."""
    d, done = tmp_path_factory.mktemp('pages'), {}

    def f(*hunts, lang='en', only=None, **k):
        key = repr((hunts, lang, only, k))
        if key not in done:
            R = [analysis.read(write(d / f'hunt{len(done)}_{i}.jsonl', h.rows()), number=i + 1, **k) for i, h in enumerate(hunts)]
            M = [analysis.measure(r, only) for r in R]
            s = html.page(R, M, lang)
            done[key] = Page(s), s, R, M
        return done[key]
    return f


def test_nothing_is_loaded_and_nothing_runs(make):
    p, s, *_ = make(Hunt())
    assert s.startswith('<!doctype html>') and s.rstrip().endswith('</html>')
    assert not {n for n, *_ in p.all} & {'script', 'link', 'img', 'iframe', 'object', 'embed', 'image', 'use'}
    assert not [a for _, a, _ in p.all for k in a if k in ('src', 'href', 'srcset', 'xlink:href') or k.startswith('on')]
    assert 'http' not in s.replace('http-equiv', '') and 'url(' not in s and '@import' not in s
    assert "default-src 'none'" in s and 'prefers-color-scheme: dark' in s and 'width=device-width' in s


def test_all_sections_and_both_languages(make):
    for lang in ('en', 'pt'):
        p, s, _, M = make(Hunt(), lang=lang)
        w = report.Words(lang)
        assert {t for _, t in p.find('h3')} == {w(k) for k in (*analysis.SECTIONS, 'h_timeline')}
        assert p.find('html')[0][0]['lang'] == {'en': 'en', 'pt': 'pt-BR'}[lang] and '{' not in p.find('main')[0][1]
    assert '36,0 M' in s and '2.400' in s


def test_every_number_of_the_text_report_is_on_the_page(make):
    p, _, _, M = make(Hunt())
    t = p.find('main')[0][1]
    for q in report.sections(M[0]):
        for v in [v for _, v in q['rows']] + [c for k in q['tables'] for r in k['rows'] for c in r] + q['notes']:
            assert v in t, v


def test_names_are_text(make):
    a, b = '<b>Some</b> "Knight" & Co', "Some O'Druid <script>alert(1)</script>"
    p, s, R, _ = make(Hunt(knight=a, druid=b))
    assert '<b>' not in s and '<script' not in s and '&lt;b&gt;Some' in s
    assert (R[0].me, R[0].leader) == (b, a) and any(b in t for _, t in p.find('th')) and any(a in t for _, t in p.find('td'))


def test_tag():
    s = html.tag('p', 'a < b', html.tag('i', '&'), cls='x "y"', aria_label=None, tab_index=0)
    assert s == '<p class="x &quot;y&quot;" tab-index="0">a &lt; b<i>&amp;</i></p>'


def test_anonymous(make):
    _, s, *_ = make(Hunt(), Hunt(minutes=5), anonymous=True)
    assert D not in s and K not in s and '.jsonl' not in s and 'reading 2' in s and 'Stone Golem' in s
    assert 'líder' not in s and 'leitura 1' in make(Hunt(), Hunt(minutes=5), anonymous=True, lang='pt')[1]


def test_bars_and_shades_have_the_numbers(make):
    p, s, _, M = make(Hunt())
    bars = [t for t in p.find('table') if 'exura sio' in t[1] and '2,400' in t[1] and 'Group' in t[1]]
    assert len(bars) == 1
    C = M[0]['casts']['players']
    most = max(max(v['low'], v['high']) for q in C.values() for v in q['spells'].values())
    width = {round(100 * max(v['low'], v['high']) / most, 1) for q in C.values() for v in q['spells'].values()}
    found = {float(x) for x in re.findall(r'--k:var\(--(?:attack|healing)\);width:([\d.]+)%', s)}
    assert found == width and max(width) == 100.                      # both players have the same scale
    shade = {float(x) for x in re.findall(r'--v:([\d.]+)', s)}
    assert {v for c in M[0]['choice']['players'][D]['within_3'].values() for v in c['spells'].values()} <= shade


def test_two_estimates_are_a_pale_bar():
    s = html._bar(390., 486., 'attack', 972.)
    assert 'width:50.0%' in s and f'right:{100 - 100 * 390 / 486:.1f}%' in s
    assert html._bar(None, None, 'attack', 1.) == '' == html._bar(0., 0., 'attack', 1.)
    assert 'right:0.0%' in html._bar(None, 5., 'attack', 5.)


def _path(p, cls):
    return [a['d'] for a, _ in p.find('path', cls)]


def test_timeline_marks(make):
    p, _, R, M = make(Hunt())                                         # 10 minutes: 2 rows of 5
    assert len(p.find('svg')) == 2
    attacks = [c for c in R[0].of(D) if R[0].spells[c.words].group == 'attack']
    assert sum(d.count('M') for d in _path(p, 't')) == len(attacks) == M[0]['casts']['players'][D]['groups']['attack']
    L = M[0]['boxes']['list']
    B = p.find('rect', 's')
    assert len(L) == 40 and len(B) == 41                              # one stop is in both rows
    assert sum(float(a['width']) for a, _ in B) == pytest.approx(sum(q['seconds'] for q in L), abs=.1)
    assert B[0][1].startswith('Stop 1: 0:00 to ')
    column = p.find('rect', 'c')
    assert len(column) == 120 and '0:00 to 0:05' in column[0][1] and 'Health: 80 % to 100 %' in column[0][1] and 'Own attack spells: ' in column[0][1]
    assert all(0 <= float(a['x']) and float(a['x']) + float(a['width']) <= 300 for a, _ in p.find('rect'))


def test_a_line_does_not_cross_a_hole(make):
    p, _, R, _ = make(Hunt(gap=(100., 160.)))
    assert _path(p, 'health')[0].count('M') == 2 and [(a['x'], a['width']) for a, _ in p.find('rect', 'o')] == [('100', '60')]
    x = [float(k) for k in re.findall(r'[M ](\d[\d.]*),', _path(p, 'health')[0])]
    assert not [k for k in x if 100 <= k < 160]
    assert any(t == 'client not visible' for _, t in p.find('span'))
    assert not make(Hunt())[0].find('rect', 'o')


def test_health_that_was_not_read_is_a_break(tmp_path):
    rows = Hunt(minutes=3).rows()
    for r in rows:
        if r['type'] == 'frame' and 60 <= r['t'] < 70:
            r['self'] = None
    r = analysis.read(write(tmp_path / 'x.jsonl', rows))
    p = Page(html.page([r], [analysis.measure(r)]))
    assert _path(p, 'health')[0].count('M') == 2 and 'A line breaks where the value was not read.' in p.find('main')[0][1]


@pytest.mark.parametrize('end, rows', [(10, 1), (300, 1), (3600, 12), (3601, 7), (3 * 3600, 12), (30 * 3600, 8)])
def test_a_long_video_has_not_more_than_12_rows(end, rows, tmp_path):
    F = [{'type': 'frame', 't': float(t), 'self': {'hp_pct': 50., 'conf': 1}, 'creatures': []} for t in range(0, end, max(1, end // 400))]
    r = analysis.read(write(tmp_path / 'x.jsonl', [{'type': 'meta', 't': 0, 'fps': 2, 'start': 0, 'end': end}, *F]))
    assert len(Page(html.page([r], [analysis.measure(r, ['life'])])).find('svg')) == rows


def test_not_measured(make, tmp_path):
    p, _, _, M = make(Hunt(place=None, format=1))
    assert not M[0]['movement']['measured'] and len(p.find('dd', 'none')) == 2 and all(t == 'not measured' for _, t in p.find('dd', 'none'))
    for i, rows in enumerate(([{'type': 'meta', 't': 0}], Hunt(minutes=.1).rows(), Hunt(minutes=1).rows()[:3])):
        r = analysis.read(write(tmp_path / f'{i}.jsonl', rows))
        assert 'not measured' in Page(html.page([r], [analysis.measure(r)])).find('main')[0][1]


def test_only_some_sections(make):
    p, _, _, M = make(Hunt(), only=['xp', 'kills'])
    assert [t for _, t in p.find('h3')] == ['Experience', 'Kills seen'] and len(p.find('dd')) >= 3 and not p.find('svg')
    assert [t for _, t in p.find('dt')][:3] == ['XP per hour', 'Raw XP per hour, as shown', 'Kills seen per hour']


def test_comparison(make):
    p, _, R, M = make(Hunt(), Hunt(stop=8., turn=2.), Hunt(minutes=5, place=None))
    assert p.find('h1')[0][1] == 'Comparison of 3 readings' and len(p.find('details', 'reading')) == 3 and len(p.find('svg')) == 5
    names, rows = report.compare(M)
    t = p.find('main')[0][1]
    assert names == [r.path for r in R] and all(v in t for _, V in rows for v in V)
    assert [n for n, _ in rows if n in t] == [n for n, _ in rows]
    limits = p.find('ul', 'limits')[0][1]
    assert limits.startswith(f'{names[2]}: Only 5 minutes')
    assert M[0]['boxes']['per_hour'] != M[1]['boxes']['per_hour'] and f"{M[1]['boxes']['per_hour']:.0f} (n = {M[1]['boxes']['n']})" in t


def test_program(tmp_path, capsys):
    a, b = write(tmp_path / 'a.jsonl', Hunt(minutes=3).rows()), write(tmp_path / 'b.jsonl', Hunt(minutes=3).rows())
    h, j = str(tmp_path / 'out é.html'), str(tmp_path / 'out.json')
    assert cli.main(['analyse', a, '--html', h, '--json', j, '--lang', 'pt']) == 0
    assert capsys.readouterr().out.splitlines() == [j, h]             # the page is the last line: the window opens it
    assert 'Análise de uma hunt gravada' in Path(h).read_text(encoding='utf-8') and json.loads(Path(j).read_text(encoding='utf-8'))['me'] == D
    assert cli.main(['analyze', a, b, '--html', h, '--anonymous']) == 0 and 'a.jsonl' not in Path(h).read_text(encoding='utf-8')
    assert cli.main(['analyse', a, '--html', str(tmp_path / 'no' / 'x.html')]) == 1 and capsys.readouterr().err.count('\n') == 1


# -- the documents ----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('readme, lang, name', [('README.md', 'en', 'my_hunt.jsonl'), ('README.pt-BR.md', 'pt', 'minha_hunt.jsonl')])
def test_the_example_of_the_readme_is_a_real_output(tmp_path, readme, lang, name):
    blocks = re.findall(r'```\n(.*?)```', (ROOT / readme).read_text(encoding='utf-8'), re.S)
    example = next(b for b in blocks if b.startswith(report.Words(lang)('report'))).splitlines()
    m = analysis.measure(analysis.read(write(tmp_path / name, Hunt(minutes=30).rows())))
    out = iter(report.text(m, lang).splitlines())
    assert len(example) > 20 and [s for s in example if s not in out] == []            # all lines, in the same order


def test_every_key_is_in_the_document(make):
    s = (ROOT / 'docs' / 'ANALYSIS.md').read_text(encoding='utf-8')
    M = make(Hunt(panel=True))[3][0]
    known = set(re.findall(r'\w+', ' '.join(re.findall(r'`([^`\n]+)`', s))))
    names = {D, K, *M['casts']['players'][D]['spells'], *M['casts']['players'][K]['spells'], 'Stone Golem', 'Cave Rat', 'great mana potion',
             *(k for p in ('supplies', 'xp') for g in ('panels', 'gain', 'shown') for a, b in M[p].get(g, {}).items() for k in (a, *b))}
    lost = set()

    def look(v, path):
        for k, q in v.items() if isinstance(v, dict) else [(None, q) for q in v] if isinstance(v, list) else ():
            if k is not None and k not in names and not re.fullmatch(r'[\d+-]+', k) and k not in known:
                lost.add(f'{path}.{k}')
            look(q, path if k is None else f'{path}.{k}')
    look(M, '')
    assert sorted(lost) == []
