// Runs the script of a board page without a browser: node board_check.js PAGE.html '[{"t": 4.5, "view": "map"}, ...]'
// The document and the canvas are fakes that stop at everything that a browser would not know.  Prints what the page shows at each moment.
'use strict';
const fs = require('fs'), vm = require('vm');
const html = fs.readFileSync(process.argv[2], 'utf8'), asked = JSON.parse(process.argv[3] || '[]');
const fail = s => { throw new Error(s); };

const DRAW = {clearRect: 4, fillRect: 4, strokeRect: 4, beginPath: 0, closePath: 0, moveTo: 2, lineTo: 2, arc: 5, arcTo: 5, fill: 0, stroke: 0, fillText: 3, strokeText: 3, setLineDash: 1,
  setTransform: 6, measureText: 1};
const SET = ['fillStyle', 'strokeStyle', 'lineWidth', 'lineJoin', 'font', 'textAlign', 'textBaseline', 'globalAlpha'];
let ops = [];
function context() {
  const now = {font: '10px x', globalAlpha: 1};
  return new Proxy({}, {
    get: (_, k) => SET.includes(k) ? now[k] : k in DRAW ? (...v) => {
      if (v.length !== DRAW[k]) fail(`${k} with ${v.length} values`);
      for (const n of v) if (typeof n === 'number' && !Number.isFinite(n)) fail(`${k}(${v})`);
      if (k === 'measureText') return {width: v[0].length * parseFloat(now.font.match(/([\d.]+)px/)[1]) * .55};
      ops.push([k, v, {...now}]);
    } : fail(`the canvas has no ${String(k)}`),
    set: (_, k, v) => { if (!SET.includes(k) || v === undefined || v === '' || Number.isNaN(v)) fail(`canvas.${String(k)} = ${v}`); now[k] = v; return true; },
  });
}

class Element {
  constructor(tag) {
    Object.assign(this, {tagName: tag.toUpperCase(), children: [], style: {}, attributes: {}, className: '', hidden: false, value: '', clientWidth: 810, clientHeight: 594, width: 0, height: 0});
    this.classList = {add: k => { this.className += ' ' + k; }};
  }
  get textContent() { return this.children.map(k => typeof k === 'string' ? k : k.textContent).join(''); }
  set textContent(s) { this.children = [String(s)]; }
  append(...k) { for (const e of k) { if (e === undefined || e === null) fail('append of nothing'); this.children.push(e instanceof Element ? e : String(e)); } }
  replaceChildren(...k) { this.children = []; this.append(...k); }
  setAttribute(k, v) { this.attributes[k] = v; }
  setPointerCapture() {}
  getContext(k) { if (k !== '2d') fail(k); return this.context = this.context || context(); }
}
const byId = {};
for (const [, tag, a] of html.split('<script')[0].matchAll(/<([a-z0-9]+)((?: [^<>]*)?)>/g)) {
  const id = (a.match(/ id="([^"]*)"/) || [])[1];
  if (id) byId[id] = Object.assign(new Element(tag), {hidden: / hidden=/.test(a), value: (a.match(/ value="([^"]*)"/) || [, ''])[1]});
}
for (const [, id, inner] of html.matchAll(/<select id="(\w+)">(.*?)<\/select>/g)) byId[id].value = inner.match(/value="([^"]*)" selected/)[1];
const blocks = [...html.matchAll(/<script([^>]*)>([\s\S]*?)<\/script>/g)];
byId.data = new Element('script');
byId.data.textContent = blocks[0][2];

let frames = [], clock = 0;
const film = Object.assign(byId.film, {paused: true, currentTime: 0, duration: 600, videoWidth: 1920, videoHeight: 1080, playbackRate: 1, seeking: false,
  play() { this.paused = false; if (this.onplay) this.onplay(); return Promise.resolve(); }, pause() { this.paused = true; if (this.onpause) this.onpause(); }});
const page = asked.find(q => q.hash !== undefined), listeners = {}, dark = asked.some(q => q.dark), colours = {};
for (const [, k, v] of html.matchAll(/--([a-z]+): ?(#[0-9a-f]{3,6})/g)) if (dark || !(k in colours)) colours[k] = v;
const world = {
  document: {getElementById: k => byId[k] || fail(`there is no element ${k}`), createElement: k => new Element(k), documentElement: new Element('html'), body: new Element('body')},
  window: {location: {hash: page ? page.hash : ''}, devicePixelRatio: 2, addEventListener: (k, f) => { listeners[k] = f; }, matchMedia: () => ({addEventListener() {}})},
  getComputedStyle: () => ({getPropertyValue: k => colours[k.slice(2)] || fail(`the page has no colour ${k}`)}),
  requestAnimationFrame: f => frames.push(f), performance: {now: () => clock}, URL: {createObjectURL: () => 'blob:x', revokeObjectURL() {}}, console,
};
const begin = process.hrtime.bigint();
vm.runInNewContext(blocks[1][2] + '\n;globalThis.INNER = {F, D, draw, holes, counts};', world, {filename: 'board.js'});
const opened = Number(process.hrtime.bigint() - begin) / 1e6, {F, D} = world.INNER, first = byId.time.textContent;

const texts = L => L.filter(o => o[0] === 'fillText').map(o => String(o[1][0]));
const cells = e => e.children.map(k => k.textContent);
const look = () => ({texts: texts(ops), kinds: ops.reduce((n, o) => { n[o[0]] = (n[o[0]] || 0) + 1; return n; }, {}), dashed: ops.filter(o => o[0] === 'setLineDash' && o[1][0].length).map(o => o[1][0].length + ':' + o[1][0][0]),
  own: cells(byId.own), party: byId.party.children.map(cells), species: byId.species.textContent, marks: byId.marks.children.map(e => [e.className, e.textContent]), links: byId.marks.children.map(e => e.children && e.children[0] && e.children[0].href), link: byId.link.href,
  acts: byId.acts.children.map(e => [e.className, e.textContent]), unread: byId.unread.textContent, dots: byId.species.children.filter(k => k instanceof Element).map(k => k.style.background), all: byId.all.children.map(cells), time: byId.time.textContent, count: byId.count.textContent,
  ...(asked.some(q => q.ops) ? {ops: [...ops]} : {})});
const seek = t => { byId.slider.value = t; byId.slider.oninput(); };
const film_ = q => { byId.file.files = [{}]; byId.file.onchange(); film.onloadedmetadata(); byId.offset.value = String(q.film); byId.offset.onchange(); seek(q.t); };
const shown = asked.map(q => {
  for (const k of ['view', 'labels', 'trails', 'lines']) if (q[k]) { byId[k].value = q[k]; byId[k].onchange(); }
  if (q.t > D.start) seek(D.start); else seek(D.end);
  ops = [];
  seek(q.t);
  const at = v => ({offsetX: v[0], offsetY: v[1], pointerId: v[2] || 1, preventDefault() {}});
  if (q.mouse) {                                                                           // [what, x, y, number of the pointer or turn of the wheel]
    for (const [what, x, y, n] of q.mouse) {
      const e = at([x, y, n]), painted = ops;
      ops = [];
      if (what === 'wheel') byId.board.onwheel({...e, deltaY: n}); else if (what === 'click') byId.board.onclick(e); else byId.board['onpointer' + what](e);
      if (!ops.length) ops = painted;
    }
    const s = look();
    byId.zoom_reset.onclick();
    return s;
  }
  if (q.press) { ops = []; byId[q.press].onclick(); const s = look(); byId.zoom_reset.onclick(); return s; }
  if (q.goto) { ops = []; world.window.location.hash = q.goto; listeners.hashchange(); return look(); }
  if (q.tip) { byId.board.onpointermove({offsetX: q.tip[0], offsetY: q.tip[1]}); return {...look(), tip: byId.tip.hidden ? null : cells(byId.tip)}; }
  if (q.film !== undefined) { film_(q); return {...look(), film: film.currentTime}; }
  return look();
});

// 120 pictures and more in every view: nothing may stop, and how long it takes
let most = 0, sum = 0, n = 0;
for (const view of ['me', 'map', 'all', 'whole']) for (const labels of ['names', 'numbers', 'none']) {
  byId.view.value = view; byId.labels.value = labels;
  for (let i = 0; i < F.length; i += Math.max(1, Math.floor(F.length / 120))) { ops = []; const a = process.hrtime.bigint(); seek(F[i][0]); const b = Number(process.hrtime.bigint() - a) / 1e6; most = Math.max(most, b); sum += b; n++; }
}
listeners.resize();

// play for 10 s, first alone and then with a video
byId.offset.value = '0';
const run = s => { for (let k = 0; k < s * 60; k++) { clock += 1000 / 60; if (!film.paused) film.currentTime += film.playbackRate / 60; const f = frames; frames = []; f.forEach(g => g(clock)); } };
const at = () => byId.time.textContent;
seek(D.start); byId.play.onclick(); run(10); const alone = at(); byId.play.onclick(); run(2); const paused = at();
byId.next.onclick(); const next = at(); byId.back.onclick(); byId.back.onclick(); const back = at();
byId.speed.value = '2'; byId.speed.onchange();
byId.file.files = [{}]; byId.file.onchange(); film.onloadedmetadata(); const there = film.currentTime;
byId.offset.value = '30'; byId.offset.onchange(); const later = film.currentTime;
film.play(); run(5); const both = [at(), film.currentTime, byId.play.textContent]; film.pause(); const stopped = byId.play.textContent;
film.currentTime = 32; film.onseeked(); const sought = at();
console.log(JSON.stringify({opened, first, mean: sum / n, most, frames: F.length, holes: world.INNER.holes(), strip: world.INNER.counts(), shown, play: {alone, paused, next, back, there, later, both, stopped, sought}, note: byId.film_note.textContent}));
