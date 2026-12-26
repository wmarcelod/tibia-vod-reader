'use strict';
/* The board.  The page holds the reading as numbers (board_rows.py has the order of the fields); here it is drawn and played.
   One picture of the reading is one state: nothing is made up between two pictures.  `draw` needs only a 2D context. */

const $ = k => document.getElementById(k);
const D = JSON.parse($('data').textContent), T = D.text, F = D.frames, W = D.who;
const [TIME, LONG, RUN, PIECE, X, Y, Z, OWN, GROUPS, PARTY, HERE, JOINED] = Array(12).keys();     // of a picture
const [UID, NUMBER, KIND, NAME] = Array(4).keys();                                         // of a creature in `who`; without UID: nobody knows if the next picture has it too
const ME = 0, PLAYER = 1, MONSTER = 2, SUMMON = 3, UNKNOWN = 4;                            // kinds
// Flags of a creature in one picture.  Above them (>> 8) is the number of the other screen.
const FILLED = 1, UNSURE = 2, SINGLE = 4, PART = 8, TRACK = 16, LOST = 32, OTHER = 64;
const HX = 7, HY = 5;                                                                      // the game shows so many tiles on each side of the own character
const VIEWS = {map: {size: [23, 17], move: [4, 3]}, all: {size: [61, 45], move: [14, 10]}}; // the fixed views, and how far from their middle he may walk
const JUMP = 30;                                                                           // so many tiles without anybody: another place, or one that was read wrong
const FROM_LIST = 4, WELL = 60, HURT = 30;                                                 // flag of the own bars (8 for the mana), and the colours of a health bar
// Seconds: actions on the board and in the list, health of a list, damage per second, way, and dark tiles when there is no map.
const SHOWN = 1, LIST = 10, FRESH = 2, MEAN = 10, TRAIL = 10, AROUND = 60;
const format = digits => new Intl.NumberFormat(D.lang === 'pt' ? 'pt-BR' : 'en-US', digits && {minimumFractionDigits: digits, maximumFractionDigits: digits});
const WHOLE = format(), TENTH = format(1);                                                 // making one is slow, so not for every number
const num = (v, digits) => (digits ? TENTH : WHOLE).format(v);
const say = (key, k = {}) => T[key].replace(/\{(\w+)\}/g, (_, n) => k[n]);
const clock = (t, digits = 0) => {
  if (t < 0) return t > -.95 && !digits ? '0:00' : '−' + clock(-t, digits);
  const v = Math.floor(t * 10 + .01), s = Math.floor(v / 10), two = n => String(n).padStart(2, '0');
  return (s >= 3600 ? `${Math.floor(s / 3600)}:${two(Math.floor(s / 60) % 60)}` : Math.floor(s / 60)) + ':' + two(s % 60) + (digits ? num(.1, 1)[1] + v % 10 : '');
};
const name = n => n === null || n === undefined ? '?' : D.names[n][0];
const jobOf = n => n === null || n === undefined ? null : D.names[n][2];
const A = D.attacker.length ? [...D.acts, ...D.attacker.map(([t, u]) => [t, 'a', u])].sort((a, b) => a[0] - b[0]) : D.acts;

/* -- what is known about the whole reading -------------------------------------------------------------------------------- */

/** Number of the last item of `L` whose time is not after `t` (-1: none).  `of` gives the time of an item. */
function last(L, t, of) {
  let a = 0, b = L.length;
  while (a < b) { const m = a + b >> 1; if (of(L[m]) <= t + .002) a = m + 1; else b = m; }
  return a - 1;
}
const at = t => last(F, t, f => f[TIME]);
const actions = (a, b) => A.slice(last(A, a, k => k[0]) + 1, last(A, b, k => k[0]) + 1);     // after a, up to b
const joined = (i, j) => i >= 0 && j < F.length && F[i][RUN] === F[j][RUN] && F[i][PIECE] === F[j][PIECE] && F[i][X] !== null && F[j][X] !== null;
const tile = (x, y) => (x + 5e4) * 1e5 + y + 5e4;
const floor = f => D.map ? `${f[Z]}` : `${f[Z]} ${f[PIECE]}`;                                 // tiles can be compared only on one floor (and, without a map, in one piece)

const real = flag => !(flag & (FILLED | LOST)), sure = flag => !(flag & (FILLED | LOST | UNSURE | SINGLE));
const HUE = new Map(D.species.map((n, k) => [n, 's' + 'abcdef'[k]]));                       // a colour for each of the species that were read most
const LAST = new Map(), WALKED = new Map(), STOOD = [], HEALTH = new Map(), WAY = new Map(), BY = new Map(W.map(w => [w[UID], w])), OWNER = D.me === null ? -1 : D.me;
const at_ = (m, k, make) => { if (!m.has(k)) m.set(k, make()); return m.get(k); };
for (let i = 0; i < F.length; i++) {
  const f = F[i], H = f[HERE] || [], stood = [], health = (n, v) => {                       // health of a player: the own bar, then the party list, then the bar over him
    const L = at_(HEALTH, n, () => ({i: [], v: [], sum: [], time: []})), k = L.i.length;
    if (v === null || k && L.i[k - 1] === i) return;
    L.i.push(i); L.v.push(v); L.sum.push((k ? L.sum[k - 1] : 0) + v * f[LONG]); L.time.push((k ? L.time[k - 1] : 0) + f[LONG]);
  };
  const way = (n, x, y) => at_(WAY, n, () => []).push([i, x, y]);
  if (f[X] !== null) { stood.push(tile(f[X], f[Y])); way(OWNER, f[X], f[Y]); }
  if (f[OWN] && !(f[OWN][6] & 1)) health(OWNER, f[OWN][0]);
  for (const [n, v] of f[PARTY] || []) health(n, v);
  for (let j = 0; j < H.length; j += 5) {
    const w = W[H[j]], g = H[j + 4];
    if (real(g) && w[UID] !== null) LAST.set(w[UID], i);
    if (!sure(g)) continue;
    if (w[KIND] === PLAYER && w[NAME] !== null) { health(w[NAME], H[j + 3]); if (f[X] !== null) way(w[NAME], f[X] + H[j + 1], f[Y] + H[j + 2]); }
    if (f[X] !== null) stood.push(tile(f[X] + H[j + 1], f[Y] + H[j + 2]));
  }
  if (D.map) { const all = at_(WALKED, floor(f), () => new Set()); for (const k of stood) all.add(k); } else STOOD.push(stood);
}
for (const v of Object.values(VIEWS)) {
  let c = null;
  v.at = F.map((f, i) => {
    if (f[X] === null) c = null;
    else if (!c || floor(F[i - 1]) !== floor(f) || Math.abs(f[X] - c[0]) > v.move[0] || Math.abs(f[Y] - c[1]) > v.move[1]) c = [f[X], f[Y]];
    return c;
  });
}
const AREA = {i: -1, set: null};
/** Tiles where somebody stood.  Without the map an own place is a sum of steps and drifts, so only one minute to each side counts. */
function walked(i) {
  const f = F[i];
  if (f[X] === null) return null;
  if (D.map) return WALKED.get(floor(f));
  if (AREA.i !== i) {
    AREA.i = i; AREA.set = new Set();
    const near = j => j >= 0 && j < F.length && Math.abs(F[j][TIME] - f[TIME]) <= AROUND && F[j][PIECE] === f[PIECE], put = j => STOOD[j].forEach(k => AREA.set.add(k));
    for (let j = i; near(j); j--) put(j);
    for (let j = i + 1; near(j); j++) put(j);
  }
  return AREA.set;
}

const BOXES = new Map();
/** The part of the floor that was seen, without the places that are far from it: {mid, size} in tiles. */
function whole(i) {
  const f = F[i], key = floor(f);
  if (f[X] === null) return null;
  const boxes = at_(BOXES, key, () => {
    const all = D.map ? WALKED.get(key) : new Set(STOOD.flatMap((L, j) => F[j][X] !== null && floor(F[j]) === key ? L : []));
    const split = (L, k) => {
      const out = [];
      L.sort((a, b) => a[k] - b[k]).forEach((q, n) => { if (!n || q[k] - L[n - 1][k] > JUMP) out.push([]); out[out.length - 1].push(q); });
      return out;
    };
    return split([...all].map(k => [Math.floor(k / 1e5) - 5e4, k % 1e5 - 5e4]), 0).flatMap(L => split(L, 1)).map(L => {
      const [x0, x1, y0, y1] = [0, 1].flatMap(k => [L.reduce((v, q) => Math.min(v, q[k]), Infinity), L.reduce((v, q) => Math.max(v, q[k]), -Infinity)]);
      const [w, h] = VIEWS.map.size;
      return {x0, x1, y0, y1, mid: [(x0 + x1) / 2, (y0 + y1) / 2], size: [Math.max(w, x1 - x0 + 3), Math.max(h, y1 - y0 + 3)]};
    });
  });
  return boxes.find(b => f[X] >= b.x0 && f[X] <= b.x1 && f[Y] >= b.y0 && f[Y] <= b.y1);
}

/** Everybody in one picture: {w: the entry of `who`, x, y: tiles from the own character, hp, flag}. */
function here(i) {
  const H = F[i][HERE] || [], out = [];
  for (let j = 0; j < H.length; j += 5) out.push({w: W[H[j]], x: H[j + 1], y: H[j + 2], hp: H[j + 3], flag: H[j + 4]});
  return out;
}
const own = f => ({w: [-1, null, ME, D.me], x: 0, y: 0, hp: f[OWN] && f[OWN][0], flag: f[OWN] && f[OWN][6] & 1 ? UNSURE : 0});
/** Seconds since this creature was really read. */
function since(uid, i) {
  for (let j = i; uid !== null && j >= 0 && F[i][TIME] - F[j][TIME] <= 30; j--) {
    const H = F[j][HERE] || [];
    for (let k = 0; k < H.length; k += 5) if (W[H[k]][UID] === uid && real(H[k + 4])) return F[i][TIME] - F[j][TIME];
  }
  return null;
}

/** Health and mana of the party members and of the own character, of each one the newest of the last 2 s: [name, health %, mana %, health points, mana points].
    The points are there for the members only when nobody knows the percentage. */
function party(i, of = PARTY) {
  const out = new Map();
  for (let j = i; j >= 0 && F[i][TIME] - F[j][TIME] <= FRESH && F[j][RUN] === F[i][RUN]; j--) {
    const o = F[j][OWN];
    for (const [n, ...v] of of === PARTY ? F[j][PARTY] || [] : o ? [[D.me, o[0], o[1], o[2], o[4]]] : []) {
      const p = at_(out, n, () => [n, null, null, null, null]);
      for (const k of [0, 1]) if (p[k + 1] === null && p[k + 3] === null) { p[k + 1] = v[k]; p[k + 3] = v[k + 2] === undefined ? null : v[k + 2]; }
    }
  }
  return [...out.values()];
}
/** Newest health of a player and the mean of all until now: {v, mean}. */
function healthOf(n, i) {
  const L = HEALTH.get(n), k = L ? last(L.i, i, j => j) : -1;
  return k < 0 ? {v: null, mean: null} : {v: F[i][TIME] - F[L.i[k]][TIME] <= FRESH && F[L.i[k]][RUN] === F[i][RUN] ? L.v[k] : null, mean: L.sum[k] / L.time[k]};
}

/** One column of the sums as [time, value], without the places where it was not read. */
function column(L, c) {
  const out = [];
  for (let k = 0; k < L.length; k += 3) if (L[k + c] !== null) out.push([L[k], L[k + c]]);
  return out;
}
const TOTALS = new Map(D.totals.map(([n, log, a, b, L]) => [n, {log, a, b, L: [column(L, 1), column(L, 2)]}]));
/** Damage (0) or healing (1) per second in the last 10 s.  A panel shows sums, so two of its values are needed; in the game log silence is a real zero. */
function rate(n, what, t) {
  const R = TOTALS.get(n);
  if (!R) return null;
  const L = R.L[what], time = q => q[0], k = last(L, t, time);
  if (R.log) return t - MEAN < R.a || t > R.b + 1 || !L.length ? null : ((k < 0 ? 0 : L[k][1]) - ((j => j < 0 ? 0 : L[j][1])(last(L, t - MEAN, time)))) / MEAN;
  const j = k < 0 ? -1 : last(L, L[k][0] - MEAN, time);
  return j < 0 || t - L[k][0] > MEAN + 1 || L[k][0] - L[j][0] > 2 * MEAN + 1 || L[k][1] < L[j][1] ? null : (L[k][1] - L[j][1]) / (L[k][0] - L[j][0]);
}
const CASTS = new Map();
for (const a of D.acts) if (a[1] === 'c' && a[2] !== null) at_(CASTS, a[2], () => []).push(a);
const COVER = new Map();
for (const [n, channel, L] of D.cover || []) at_(COVER, n, () => []).push([channel, L]);
/** Channels of a player that are in this state now: 0 out of view, 1 not read. */
function covered(n, t, state) {
  const out = [];
  for (const [channel, L] of COVER.get(n) || []) for (let a = 0, b = L.length / 3; a < b;) {
    const m = a + b >> 1;
    if (t <= L[3 * m]) b = m; else if (t > L[3 * m + 1]) a = m + 1; else { if (L[3 * m + 2] === state) out.push(channel); break; }
  }
  return out;
}
const state = (L, t) => { const k = last(L, t, q => q[0]); return k < 0 ? null : L[k][1]; };   // the target is written when it changes

/* -- the picture ---------------------------------------------------------------------------------------------------------- */

function box(c, x, y, w, h, r) {
  c.beginPath(); c.moveTo(x + r, y);
  c.arcTo(x + w, y, x + w, y + h, r); c.arcTo(x + w, y + h, x, y + h, r); c.arcTo(x, y + h, x, y, r); c.arcTo(x, y, x + w, y, r); c.closePath();
}
/** One colour and one form for each kind, so that the kind can be seen without colours. */
function shape(c, kind, x, y, r) {
  if (kind === ME || kind === PLAYER) { c.beginPath(); c.arc(x, y, r, 0, 2 * Math.PI); }
  else if (kind === SUMMON) { c.beginPath(); c.moveTo(x - r, y); for (const [a, b] of [[-.6, -1], [.6, -1], [1, 0], [.6, 1], [-.6, 1]]) 
    c.lineTo(x + a * r, y + b * r); c.closePath(); }
  else box(c, x - r, y - r, 2 * r, 2 * r, r * .2);
}
function line(c, a, b, colour, wide) { c.strokeStyle = colour; c.lineWidth = wide; c.beginPath(); c.moveTo(...a); c.lineTo(...b); c.stroke(); }
/** Text with a border in the colour of the ground, so that it can be read over everything. */
function text(c, s, x, y, colour, ground) { c.lineWidth = 3; c.lineJoin = 'round'; c.strokeStyle = ground; c.strokeText(s, x, y); c.fillStyle = colour; c.fillText(s, x, y); }

const FIT = new Map();
/** A name in one or two lines that are not wider than `w`. */
function lines(c, s, w) {
  const k = `${s} ${w | 0} ${c.font}`;
  if (FIT.has(k)) return FIT.get(k);
  const cut = q => { if (c.measureText(q).width <= w) return q; while (q.length > 1 && c.measureText(q + '…').width > w) q = q.slice(0, -1); return q + '…'; };
  const L = [];
  for (const q of s.split(' ')) if (L.length && c.measureText(L[L.length - 1] + ' ' + q).width <= w) L[L.length - 1] += ' ' + q; else L.push(q);
  const out = (L.length > 2 ? [L[0], L.slice(1).join(' ')] : L).map(cut);
  FIT.set(k, out);
  return out;
}

const tint = (C, w) => w[KIND] === ME || w[KIND] === PLAYER ? C[jobOf(w[NAME])] || C.one : w[KIND] === MONSTER && C[HUE.get(w[NAME])] || C.kinds[w[KIND]];
const level = v => v >= WELL ? 'well' : v >= HURT ? 'hurt' : 'health';                     // the colour of a health bar

/** Draws picture `i` in a field of `w` x `h`.  `o`: {view: 'me' | 'map' | 'all' | 'whole', zoom: times the size of its tiles, move: [x, y] tiles from its middle,
    labels: 'names' | 'numbers' | 'none', trails, chosen: uid, note, C: colours}.
    -> {s: size of a tile, mx, my: the tile in the middle, tile(px, py): the tile there, all from the own character}. */
function draw(c, w, h, i, o) {
  const f = F[i], C = o.C, now = f[TIME], floor_ = o.view === 'whole' && whole(i), at0 = floor_ ? floor_.mid : VIEWS[o.view] && VIEWS[o.view].at[i];
  const fixed = Boolean(at0), [zoom, move] = [o.zoom || 1, o.move || [0, 0]];
  const free = Boolean(floor_ || zoom !== 1 || move[0] || move[1]);                         // the tiles go to the edge of the canvas
  const size = floor_ ? floor_.size : fixed ? VIEWS[o.view].size : [2 * HX + 1, 2 * HY + 1], s = Math.min(w / size[0], h / size[1]) * zoom;
  const [cols, rows] = free ? [w / s, h / s] : size, left = (w - cols * s) / 2, top = (h - rows * s) / 2;
  const mx = (fixed ? at0[0] - f[X] : 0) + move[0], my = (fixed ? at0[1] - f[Y] : 0) + move[1];                            // the middle of the view
  const edge = free ? 1 : -1, hx = (cols + edge) / 2, hy = (rows + edge) / 2;               // so far from it a tile can be seen
  const px = x => w / 2 + (x - mx) * s, py = y => h / 2 + (y - my) * s;                                                    // middle of a tile
  const [x0, x1, y0, y1] = [mx - hx, mx + hx, my - hy, my + hy].map((v, k) => k % 2 ? Math.floor(v + .001) : Math.ceil(v - .001));
  const inside = (x, y) => Math.abs(x - mx) <= hx && Math.abs(y - my) <= hy;
  const font = (size, bold) => { c.font = `${bold ? '600 ' : ''}${size}px system-ui, -apple-system, "Segoe UI", sans-serif`; };
  const small = Math.max(9, Math.min(12, s * .25)), group = g => C[g] || C.other, low = y => Math.max(small * .75, y);     // text of the first row stays on the canvas
  c.clearRect(0, 0, w, h);
  c.textAlign = 'center'; c.textBaseline = 'middle';

  const ground = walked(i);                                                                // where somebody stood: a help for the eye
  c.fillStyle = C.ink; c.globalAlpha = .06;
  const dark = (x, y) => c.fillRect(px(x) - s / 2, py(y) - s / 2, s, s);
  if (ground && ground.size < cols * rows) for (const k of ground) {
    const x = Math.floor(k / 1e5) - 5e4 - f[X], y = k % 1e5 - 5e4 - f[Y];
    if (inside(x, y)) dark(x, y);
  }
  else if (ground) for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) if (ground.has(tile(f[X] + x, f[Y] + y))) dark(x, y);
  c.globalAlpha = 1;
  c.strokeStyle = C.grid; c.lineWidth = 1; c.beginPath();
  if (s >= 10) {
    for (let k = x0; k <= x1 + 1; k++) { c.moveTo(px(k) - s / 2, top); c.lineTo(px(k) - s / 2, top + rows * s); }
    for (let k = y0; k <= y1 + 1; k++) { c.moveTo(left, py(k) - s / 2); c.lineTo(left + cols * s, py(k) - s / 2); }
  }
  c.stroke();
  const H = here(i), frame = (x, y) => c.strokeRect(px(x - HX) - s / 2, py(y - HY) - s / 2, (2 * HX + 1) * s, (2 * HY + 1) * s);
  if (fixed || free) {
    c.strokeStyle = C.axis; c.lineWidth = 2; frame(0, 0);
    c.setLineDash([8, 6]); c.lineWidth = 1.5;                                              // what another screen shows
    D.screens.forEach((n, k) => { if (f[JOINED] >> k & 1) for (const q of H) if (q.w[KIND] === PLAYER && q.w[NAME] === n) frame(q.x, q.y); });
    c.setLineDash([]);
  }

  const recent = actions(now - SHOWN, now).map(a => {                                      // places of an action are from the own character at its time
    const g = F[Math.max(0, at(a[0]))], ok = g[X] !== null && f[X] !== null && floor(g) === floor(f);
    return {a, dx: ok ? g[X] - f[X] : 0, dy: ok ? g[Y] - f[Y] : 0, new: !i || a[0] > F[i - 1][TIME] + .002};
  });
  for (const {a, dx, dy, new: fresh} of recent) if (a[1] === 'c' && a[9]) {
    c.fillStyle = group(a[4]); c.globalAlpha = fresh ? .34 : .16;
    for (let k = 0; k < a[9][6].length; k += 2) {
      const x = a[9][6][k] + dx, y = a[9][6][k + 1] + dy;
      if (inside(x, y)) { box(c, px(x) - s / 2 + 1, py(y) - s / 2 + 1, s - 2, s - 2, s * .12); c.fill(); }
    }
  }
  c.globalAlpha = 1;

  if (o.trails && f[X] !== null) for (const [n, L] of WAY) {
    c.strokeStyle = C[jobOf(n < 0 ? null : n)] || C.one; c.lineWidth = Math.max(1.5, s * .07); c.lineJoin = 'round';
    for (let k = last(L, i, q => q[0]); k > 0; k--) {
      const [j, x, y] = L[k], [j0, x0, y0] = L[k - 1], old = now - F[j0][TIME];
      if (old > TRAIL || F[j0][RUN] !== f[RUN] || F[j0][PIECE] !== f[PIECE]) break;
      if (x === x0 && y === y0 || F[j][TIME] - F[j0][TIME] > 2 || !inside(x - f[X], y - f[Y]) || !inside(x0 - f[X], y0 - f[Y])) continue;
      c.globalAlpha = .5 * (1 - old / TRAIL) + .05;
      c.beginPath(); c.moveTo(px(x0 - f[X]), py(y0 - f[Y])); c.lineTo(px(x - f[X]), py(y - f[Y])); c.stroke();
    }
  }
  c.globalAlpha = 1;

  const before = new Map();
  if (joined(i - 1, i)) {
    const b = F[i - 1], dx = b[X] - f[X], dy = b[Y] - f[Y];
    for (const q of [own(b), ...here(i - 1)]) if (q.w[UID] !== null) before.set(q.w[UID], [q.x + dx, q.y + dy]);
  }
  c.globalAlpha = .55;
  for (const q of [own(f), ...H]) {                                                        // the step since the picture before
    const p = before.get(q.w[UID]);
    if (!p || p[0] === q.x && p[1] === q.y || !inside(...p) && !inside(q.x, q.y)) continue;
    line(c, [px(p[0]), py(p[1])], [px(q.x), py(q.y)], C.ink, 2);
    c.fillStyle = C.ink; c.beginPath(); c.arc(px(p[0]), py(p[1]), 2.5, 0, 2 * Math.PI); c.fill();
  }
  c.globalAlpha = 1;
  for (let j = i - 1; j >= 0 && now - F[j][TIME] <= SHOWN && joined(j, i) && joined(j, j + 1); j--)            // a creature that is in no later picture
    for (const q of here(j)) if (LAST.get(q.w[UID]) === j) {
      const x = px(q.x + F[j][X] - f[X]), y = py(q.y + F[j][Y] - f[Y]), r = s * .2;
      if (!inside(q.x + F[j][X] - f[X], q.y + F[j][Y] - f[Y])) continue;
      line(c, [x - r, y - r], [x + r, y + r], C.soft, 2); line(c, [x - r, y + r], [x + r, y - r], C.soft, 2);
    }

  const target = state(D.target, now), stack = new Map();
  const attackers = new Set(recent.filter(({a}) => a[1] === 'a').map(({a}) => a[2]));        // a moment and not a state: more than one can attack
  const aimed = new Map(recent.filter(({a, new: fresh}) => fresh && a[1] === 'c' && a[9] && a[9][8] !== null).map(({a}) => [a[9][8], group(a[4])]));
  const order = q => q.w[KIND] === ME ? 9 : q.w[KIND] === PLAYER ? 8 : real(q.flag) ? 1 : 0;
  for (const q of [...H, own(f)].sort((a, b) => order(a) - order(b))) {
    if (!inside(q.x, q.y)) continue;
    const k = tile(q.x, q.y), n = stack.get(k) || 0, kind = q.w[KIND], colour = tint(C, q.w), person = kind === ME || kind === PLAYER;
    const r = Math.max(s * .43, person ? 4.5 : 2.5);
    stack.set(k, n + 1);
    const x = px(q.x) + n * s * .12, y = py(q.y) + n * s * .12, tiny = s < 14;                                 // two on one tile: both can be seen
    if (q.flag & LOST) {                                                                   // only a pale outline: nobody knows if it is still there
      c.globalAlpha = .35; c.strokeStyle = colour; c.lineWidth = 1.5; shape(c, kind, x, y, r); c.stroke(); c.globalAlpha = 1;
      if (q.w[UID] !== null && q.w[UID] === o.chosen) { c.strokeStyle = C.ink; c.lineWidth = 2.5; shape(c, kind, x, y, r + 3); c.stroke(); }
      continue;
    }
    c.globalAlpha = q.flag & UNSURE ? .5 : 1;
    shape(c, kind, x, y, r); c.fillStyle = C.card; c.fill();
    c.fillStyle = colour; const g = c.globalAlpha; c.globalAlpha = g * (kind === ME || tiny ? .85 : .16); c.fill(); c.globalAlpha = g;
    c.strokeStyle = colour; c.lineWidth = 1.5; c.setLineDash(q.flag & FILLED ? [4, 3] : q.flag & SINGLE ? [1, 3] : []); c.stroke(); c.setLineDash([]);
    if (q.flag & OTHER) { const e = r * (person ? .72 : 1), z = s * .2; c.fillStyle = C.soft; c.beginPath(); c.moveTo(x + e, y - e);
      c.lineTo(x + e - z, y - e); c.lineTo(x + e, y - e + z); c.closePath(); c.fill(); }
    if (person && D.leader !== null && q.w[NAME] === D.leader) { c.strokeStyle = C.gold; c.lineWidth = 2; shape(c, kind, x, y, r + 2.5); c.stroke(); }
    const long = s * .8, high = Math.max(3, s * .09), by = y - r;                           // the health bar; without a fill when it was not read
    if (!tiny) {
      c.fillStyle = C.card; c.fillRect(x - long / 2 - 1, by - 1, long + 2, high + 2);
      c.fillStyle = C.grid; c.fillRect(x - long / 2, by, long, high);
      if (q.hp !== null) { c.fillStyle = C[level(q.hp)]; c.fillRect(x - long / 2, by, long * Math.min(100, q.hp) / 100, high); }
    }
    if (o.labels !== 'none') {
      const ink = kind === ME ? C.card : C.ink;
      c.fillStyle = ink;
      if (person) { if (s >= 20) {
        const v = kind === ME && q.hp === null && f[OWN] && f[OWN][2] !== null ? s >= 34 ? num(f[OWN][2]) : '' : q.hp === null ? '?' : num(Math.round(q.hp));
        font(small + (v.length > 4 ? 0 : 1), true); c.fillText(v, x, y + high / 2);         // points when nobody knows the percentage
      } }
      else if (s >= 34 && o.labels === 'names') {
        font(Math.max(9, small - 1));
        const L = q.w[NAME] === null ? ['?'] : lines(c, name(q.w[NAME]), 2 * r - 5), health = s >= 38 && q.hp !== null, y0 = y + high / 2 - (health ? small * .55 : 0);
        L.forEach((l, k) => c.fillText(l, x, y0 + (k - (L.length - 1) / 2) * (small + .5)));
        if (health) { c.fillStyle = C.soft; font(small - 1); c.fillText(num(Math.round(q.hp)) + ' %', x, y + r - small * .6); }
      } else if (s >= 24 && q.w[NUMBER] !== null) { font(small); c.fillText(q.w[NUMBER], x, y + high / 2); }
    }
    const uid = q.w[UID];
    if (uid !== null && uid === target) { c.strokeStyle = C.health; c.lineWidth = 2.5; c.strokeRect(x - s / 2 + 1.5, y - s / 2 + 1.5, s - 3, s - 3); }
    if (aimed.has(uid)) { c.strokeStyle = aimed.get(uid); c.lineWidth = 1.5; c.beginPath(); c.arc(x, y, s * .49, 0, 2 * Math.PI); c.stroke(); }
    if (uid !== null && attackers.has(uid)) {                                                            // four corners
      c.strokeStyle = C.ink; c.lineWidth = 2; c.beginPath();
      for (const [a, b] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) { const e = s / 2 - 1; c.moveTo(x + a * e, y + b * e * .6); c.lineTo(x + a * e, y + b * e);
        c.lineTo(x + a * e * .6, y + b * e); }
      c.stroke();
    }
    if (uid !== null && uid === o.chosen) { c.strokeStyle = C.ink; c.lineWidth = 2.5; shape(c, kind, x, y, r + 3); c.stroke(); }
    c.globalAlpha = 1;
  }
  if (o.labels !== 'none') for (const q of [...H.filter(q => q.w[KIND] === PLAYER), own(f)]) if (inside(q.x, q.y) && q.w[NAME] !== null) {
    font(small, true); text(c, name(q.w[NAME]), px(q.x), low(py(q.y) - s * .43 - small * .75), C.ink, C.card);
  }

  const newest = new Map(recent.filter(({a}) => a[1] === 'c').map(({a}) => [a[2], a]));       // of each person: older words would lie under the new ones
  const lift = new Map(), above = (x, y, first) => { const k = tile(x, y), n = lift.get(k) || 0; lift.set(k, n + 1); return low(py(y) + first - n * (small + 2)); };
  for (const {a, dx, dy, new: fresh} of recent) {
    c.globalAlpha = fresh ? 1 : .5;
    if (a[1] === 'c' && a[6] !== null) {
      const x = a[6] + dx, y = a[7] + dy, colour = group(a[4]), on = a[9] ? a[9][7].filter(k => k[1] !== null) : [], healing = a[4] === 'healing';
      const targets = healing && on.length ? on.map(k => [k[1] + dx, k[2] + dy]) : a[5] === null ? healing ? [[x, y]] : []
        : a[5] === D.me ? [[0, 0]] : H.filter(q => q.w[NAME] === a[5]).map(q => [q.x, q.y]);
      if (fresh) for (const to of targets) if (inside(x, y) || inside(...to)) {
        const far = Math.hypot(to[0] - x, to[1] - y), end = (k, a, b) => [px(a[0]) + (b[0] - a[0]) / far * k, py(a[1]) + (b[1] - a[1]) / far * k];
        if (far > 1) { const p = [end(s * .45, [x, y], to), end(s * .48, to, [x, y])]; line(c, ...p, C.card, 5); line(c, ...p, colour, 2.5); }      // from edge to edge
        c.strokeStyle = colour; c.lineWidth = 2.5; c.beginPath(); c.arc(px(to[0]), py(to[1]), s * .48, 0, 2 * Math.PI); c.stroke();
      }
      if (s < 14) continue;                                                                // no place for words and numbers
      font(small + 1, true);
      for (const [, x1, y1, hp0, hp1, value, by] of on) if (by) {                         // points when they were read, else the change of the health bar
        const v = value !== null ? num(value) : hp0 !== null && hp1 !== null && hp0 !== hp1 ? num(Math.abs(Math.round(hp1 - hp0))) + ' %' : null;
        if (v !== null && inside(x1 + dx, y1 + dy) && !(by === 1 && D.numbers)) text(c, (healing ? '+' : '−') + v, px(x1 + dx), above(x1 + dx, y1 + dy,
          -s * .34), colour, C.card);
      }
      if (inside(x, y) && o.labels !== 'none' && newest.get(a[2]) === a) { font(small); text(c, a[3], px(x), above(x, y - 1, s * .57 - small * 1.75 - 2), C.ink, C.card); }
    } else if (a[1] === 'n' && s >= 14 && inside(a[2] + dx, a[3] + dy)) {                              // a place with a part of a tile is the place of the text itself
      font(small + 1, true); text(c, (a[5] === 'heal' ? '+' : '') + num(a[4]), px(a[2] + dx), Number.isInteger(a[2]) && Number.isInteger(a[3])
        ? above(a[2] + dx, a[3] + dy, -s * .34) : low(py(a[3] + dy)), C[{heal: 'healing', mana: 'mana', xp: 'soft'}[a[5]] || 'attack'], C.card);
    }
  }
  c.globalAlpha = 1;
  if (o.note) {
    c.fillStyle = C.card; c.globalAlpha = .75; c.fillRect(0, 0, w, h); c.globalAlpha = 1;
    font(16, true); text(c, o.note, w / 2, h / 2, C.ink, C.card);
  }
  return {s, mx, my, tile: (x, y) => [Math.round((x - w / 2) / s + mx), Math.round((y - h / 2) / s + my)]};
}

/** Monsters in each picture, without the ones that were seen once only or not again.  null: the game window was not read. */
const counts = () => F.map(f => {
  const H = f[HERE];
  let n = 0;
  for (let j = 0; H && j < H.length; j += 5) n += W[H[j]][KIND] === MONSTER && !(H[j + 4] & (LOST | SINGLE));
  return H && n;
});
/** The whole time in one line: health of one player, monsters in view, groups, holes, cuts, and where the game window was not read. */
function strip(c, w, h, C, who = OWNER) {
  const x = t => (t - D.start) / (D.end - D.start || 1) * w;
  const N = counts(), most = N.reduce((a, b) => Math.max(a, b), 5), y = v => 7 + (h - 9) * (1 - Math.min(100, v) / 100);
  c.clearRect(0, 0, w, h);
  c.fillStyle = C.warn; c.globalAlpha = .4;
  for (const [a, b] of holes()) c.fillRect(x(a), 0, Math.max(1.5, x(b) - x(a)), h);
  c.globalAlpha = 1;
  F.forEach(f => { if (f[HERE] === null) c.fillRect(x(f[TIME]), h - 3, Math.max(.6, x(f[TIME] + f[LONG]) - x(f[TIME])), 3); });
  for (const [channel, L] of COVER.get(null) || []) for (let k = 0; k < L.length; k += 3) if (L[k + 2] === 1) {           // not read, of the whole view
    const a = Math.max(0, x(L[k])), b = Math.min(w, x(L[k + 1])), own_ = channel === 'monsters';
    c.fillStyle = own_ ? C.warn : C.axis; c.fillRect(a, own_ ? h - 3 : h - 6, Math.max(.6, b - a), own_ ? 3 : 2);
  }
  c.fillStyle = C.other; c.globalAlpha = .35;
  F.forEach((f, i) => { if (N[i]) { const k = N[i] / most * (h - 9) * .6; c.fillRect(x(f[TIME]), h - k, Math.max(.6, x(f[TIME] + f[LONG]) - x(f[TIME])), k); } });
  c.fillStyle = C.one; c.globalAlpha = .45;
  for (const m of D.marks) if (m[1] === 'g') c.fillRect(x(m[0]), 0, Math.max(1, x(m[0] + m[2]) - x(m[0]) - .5), 4);
  c.fillStyle = C.health; c.globalAlpha = 1;
  for (const m of D.marks) if (m[1] === 'h') c.fillRect(x(m[0]) - .75, 0, 1.5, 5);
  c.strokeStyle = C.health; c.lineWidth = 1.5; c.lineJoin = 'round'; c.beginPath();
  const L = HEALTH.get(who) || {i: [], v: []};
  L.i.forEach((i, k) => {
    const p = k && L.i[k - 1], f = F[i], on = k && F[p][RUN] === f[RUN] && f[TIME] - F[p][TIME] <= FRESH;
    if (on) c.lineTo(x(f[TIME]), y(L.v[k])); else c.moveTo(x(f[TIME]), y(L.v[k]));
  });
  c.stroke();
  for (const t of D.cuts) line(c, [x(t), 0], [x(t), h], C.ink, 1.5);
}
/** Times without a picture: [from, to]. */
function holes() {
  const out = [];
  F.forEach((f, i) => { const end = i + 1 < F.length ? F[i + 1][TIME] : D.end, a = f[TIME] + f[LONG]; if (i + 1 < F.length ? F[i + 1][RUN] !== f[RUN]
    : end - a > 1) out.push([a, end]); });
  if (F[0][TIME] - D.start > 1) out.unshift([D.start, F[0][TIME]]);
  return out;
}

/* -- text ----------------------------------------------------------------------------------------------------------------- */

const points = v => v === null ? null : num(v);
const creature = uid => { const w = BY.get(uid); return w ? `${name(w[NAME])}${w[NUMBER] === null ? '' : ' ' + w[NUMBER]}` : '?'; };
/** One action as [who, what, more]. */
function told(a) {
  if (a[1] === 'c') {
    const [,, who, words, group, target,,, how, r] = a, more = [];
    let aim = target !== null ? ' → ' + name(target) : '';
    if (r) {
      const [dir,, area, struck, damage, shared,, on, middle] = r;
      if (group === 'healing') {
        for (const [, , , hp0, hp1, value, , whom] of on) {
          const v = [hp0 !== null && hp1 !== null ? say('health_to', {a: num(Math.round(hp0)), b: num(Math.round(hp1))}) : null, value !== null
            ? '+' + num(value) : null].filter(Boolean).join(', ');
          if (v) more.push((on.length > 1 && whom !== null ? name(whom) + ': ' : '') + v);
        }
      } else {
        if (area !== null) more.push(struck !== null ? say('struck_of', {of: num(area), n: num(struck)}) : say('struck_none', {of: num(area)}));
        else if (struck !== null) more.push(say('struck', {n: num(struck)}));
        more.push(damage !== null ? say('damage', {v: num(damage)}) : struck ? say('no_damage') : null);
        if (middle !== null && target === null) aim = ' → ' + creature(middle);
        if (dir) more.push(say('towards', {dir: T['dir_' + dir] || dir}));
      }
      if (shared) more.push(say('shared'));
    }
    const from = ['unsure', null, 'from_chat', 'from_screen', 'from_log'][how];
    if (from) more.push(T[from]);
    return [name(who), words + aim, more.filter(Boolean).join('; ')];
  }
  if (a[1] === 'u') return [name(a[5]), say('uses', {item: a[2]}), a[3] === null ? '' : say('left', {n: num(a[3])})];
  if (a[1] === 'e') return [name(a[5]), say(a[4] ? 'takes_off' : a[3] ? 'puts_on' : 'changes', {slot: T['slot_' + a[2]] || a[2]}), ''];
  if (a[1] === 'a') return [creature(a[2]), say('attacks', {who: D.me === null ? T.me : name(D.me)}), ''];
  if (a[1] === 'l') {
    const [,, kind, who, by, sum, unit, n, item, made] = a, v = (kind === 'loot' || kind === 'effect' ? item : points(sum)) || '?';
    return [name(kind === 'hit' || kind === 'heal' ? by : who), say('log_' + kind, {who: name(who), v}), [unit === 'mana' && kind !== 'mana'
      ? T.mana.toLowerCase() : null, n > 1 && kind !== 'loot' ? say('times', {n: num(n)}) : null, made ? T.made_up : null].filter(Boolean).join('; ')];
  }
  if (a[1] === 'm') return [T.message, a[2], ''];
  return null;                                                                             // numbers are only on the board
}
const colour = a => a[1] === 'c' ? a[4] : a[1] === 'l' ? {hit: 'health', heal: 'healing', mana: 'mana'}[a[2]] || 'other' : 'other';

function how(q, i) {
  const old = real(q.flag) ? null : since(q.w[UID], i), s = old === null ? '?' : num(old, 1);
  const L = [q.flag & LOST ? say('lost', {s}) : q.flag & FILLED ? `${T.filled}, ${say('since', {s})}` : q.flag & SINGLE ? T.single : q.flag & UNSURE ? T.unsure : T.seen];
  if (q.flag & OTHER) L.push(say('other_screen', {who: name(D.screens[q.flag >> 8])}));
  if (q.flag & PART) L.push(T.name_part);
  if (q.flag & TRACK) L.push(T.name_track);
  return L.join('; ');
}
const kindOf = q => [T.kinds[q.w[KIND]], q.w[NAME] !== null && D.names[q.w[NAME]][1]].filter(Boolean).join(', ');
const health = v => v === null ? T.none : num(Math.round(v)) + ' %';
/** Percentage and points of a bar, as far as they were read. */
const amount = (pct, v, full = null, list = 0) => pct === null ? v === null || v === undefined ? T.none : say('points', {v: num(v)})
  : health(pct) + (list ? ` (${T.by_list})` + (v === null ? '' : ', ' + say('points', {v: num(v)})) : v === null || v === undefined ? ''
    : ` (${num(v)}${full !== null ? ' / ' + num(full) : ''})`);
const call = c => T['ch_' + c] || c.replace(/_total(?= |$)/, '').replace(/_/g, ' ');       // a channel of the coverage
/** Health of somebody as text: the own bar can have points without a percentage. */
const healthText = (q, i) => q.w[KIND] === ME && F[i][OWN] ? amount(F[i][OWN][0], F[i][OWN][0] === null ? F[i][OWN][2] : null) : health(q.hp);
const signed = v => (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v);
const place = (f, x = 0, y = 0) => f[X] === null ? T.none : `${f[X] + x}, ${f[Y] + y}` + (f[Z] === null ? '' : `, ${f[Z]}`);

/** Everybody as rows of the table: players first, then the members that only the party list shows. */
function everybody(i) {
  const f = F[i], blind = f[HERE] === null ? [{uid: null, kind: null, cells: ['', T.no_window, '', '', '', '', '']}]
    : [], P = new Map(party(i).map(p => [p[0], p])), H = here(i);
  const or = (p, k) => p && (p[k] !== null || p[k + 2] !== null) ? amount(p[k], p[k] === null ? p[k + 2] : null) : '', mana = q => or(P.get(q.w[NAME]), 2);
  const row = q => ({uid: q.w[UID], kind: q.w[KIND], cells: [q.w[NUMBER] === null ? '' : String(q.w[NUMBER]), name(q.w[NAME]), kindOf(q),
    `${signed(q.x)}, ${signed(q.y)}`, health(q.hp), mana(q), how(q, i)]});
  const me = own(f), seen = new Set([D.me, ...H.filter(q => q.w[KIND] === PLAYER).map(q => q.w[NAME])]);
  const mine = {...row(me), cells: ['', D.me === null ? T.me : name(D.me), [T.me, D.me !== null && D.names[D.me][1]].filter(Boolean).join(', '), '0, 0',
    healthText(me, i), or(f[OWN] && [null, f[OWN][0], f[OWN][1], f[OWN][2], f[OWN][4]], 2), f[OWN] ? how(me, i) : T.none]};
  const away = [...P.values()].filter(p => !seen.has(p[0])).map(p => ({uid: null, kind: PLAYER, cells: ['', name(p[0]), [T.kinds[PLAYER],
    D.names[p[0]][1]].filter(Boolean).join(', '), T.away, or(p, 1) || T.none, or(p, 2), T.from_party]}));
  const rank = q => [PLAYER, SUMMON, MONSTER, UNKNOWN].indexOf(q.w[KIND]);
  return [mine, ...blind, ...H.filter(q => q.w[KIND] === PLAYER).map(row), ...away, ...H.filter(q => q.w[KIND] !== PLAYER).sort((a, b) => rank(a) - rank(b)
    || a.w[NUMBER] - b.w[NUMBER]).map(row)];
}

/** The members of the party as rows of the table: health, mean, mana, damage and healing per second, last spell, and what is not known at this moment. */
function members(i) {
  const t = F[i][TIME], P = new Map([...party(i), ...party(i, OWN)].map(p => [p[0], p])), not = (n, c) => (D.absent[n] || []).includes(c) ? T.no_data : T.none;
  return D.members.map(n => {
    const {v, mean} = healthOf(n, i), [,, mana, hp1, mana1] = P.get(n) || [n, null, null, null, null], points = v === null && hp1 !== null;
    const L = CASTS.get(n) || [], k = last(L, t, a => a[0]), old = k < 0 ? null : t - L[k][0];
    const per = what => { const r = rate(n, what, t); return r !== null ? num(Math.round(r)) : TOTALS.has(n) && TOTALS.get(n).L[what].length ? T.none : T.no_data; };
    const none = D.absent[n] || [], there = {hp: v !== null || points, mana: mana !== null || mana1 !== null}, open = c => !none.includes(c) && !there[c];
    const state = D.cover === null ? [] : [['not_read_now', covered(n, t, 1).filter(open)], ['not_seen_now', covered(n, t, 0).filter(open)], ['not_there', none]];
    return {n, health: v, cells: [name(n) + (n === D.leader ? ` (${T.leader})` : ''), points ? amount(null, hp1) : v === null ? not(n, 'hp') : health(v),
      mean === null ? '' : health(mean), there.mana ? amount(mana, mana === null ? mana1 : null) : not(n, 'mana'), per(0), per(1),
      old === null || old > 60 ? '' : say('ago', {spell: L[k][3], s: num(old, 1)}),
      state.filter(q => q[1].length).map(([key, L]) => say(key, {what: L.map(call).join(', ')})).join('; ')]};
  });
}
/** Monsters of a picture by name: [[name, how many], ...]. */
function species(i) {
  const n = new Map();
  for (const q of here(i)) if (q.w[KIND] === MONSTER && !(q.flag & LOST)) n.set(q.w[NAME], (n.get(q.w[NAME]) || 0) + 1);
  return [...n].sort((a, b) => b[1] - a[1]);
}
const moment = m => m[1] === 'g' ? say('m_group', {n: num(m[3]), s: num(m[2], 1)}) : m[1] === 'h' ? say('m_low', {who: name(m[2]), v: num(Math.round(m[3]))})
  : m[1] === 'x' ? say('m_hole', {s: num(m[2], 1)}) : T.m_cut;

/* -- the page ------------------------------------------------------------------------------------------------------------- */

/** Every text goes in as text, never as HTML. */
function el(tag, cls, ...inner) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  for (const k of inner) e.append(k);
  return e;
}

function start() {
  const canvas = $('board'), film = $('film'), tip = $('tip'), slider = $('slider');
  const S = {i: -2, hole: null, time: D.start, playing: false, before: 0, chosen: null, C: null, G: null, film: false, mark: -1, zoom: 1, move: [0, 0]};
  const css = getComputedStyle(document.documentElement), get = k => css.getPropertyValue('--' + k).trim();

  function colours() {
    S.C = {kinds: ['one', 'one', 'monster', 'summon', 'other'].map(get)};
    for (const k of ['ink', 'soft', 'card', 'grid', 'axis', 'warn', 'well', 'hurt', ...HUE.values(), 'health', 'mana', 'attack', 'healing', 'support', 'other',
      'one', 'gold', 'knight', 'paladin', 'druid', 'sorcerer', 'monk']) S.C[k] = get(k);
  }
  function fit(e) {                                                                        // sharp on screens with small pixels
    const k = window.devicePixelRatio || 1, w = e.clientWidth, h = e.clientHeight, c = e.getContext('2d');
    if (e.width !== Math.round(w * k) || e.height !== Math.round(h * k)) { e.width = Math.round(w * k); e.height = Math.round(h * k); }
    c.setTransform(k, 0, 0, k, 0, 0);
    return [c, w, h];
  }
  function paint() {
    S.G = draw(...fit(canvas), Math.max(0, S.i), {view: $('view').value, labels: $('labels').value, trails: $('trails').value === 'yes', chosen: S.chosen,
      zoom: S.zoom, move: S.move, note: S.hole || (F[Math.max(0, S.i)][HERE] === null ? T.no_window : null), C: S.C});
  }
  const player = () => { const w = S.chosen === null ? null : BY.get(S.chosen); return w && w[KIND] === PLAYER && w[NAME] !== null ? w[NAME] : OWNER; };
  const timeline = () => strip(...fit($('strip')), S.C, player());
  function every() { colours(); timeline(); paint(); }

  function meter(label, kind, pct, v, full, unsure, list) {
    const fill = el('i'), text = amount(pct, v, full, list) + (unsure ? `, ${T.unsure}` : '');
    fill.style.width = `${Math.min(100, pct || 0)}%`; fill.style.background = `var(--${kind === 'health' ? level(pct) : kind})`;
    return el('div', 'meter', el('span', '', label), el('b', '', fill), el('span', 'v', text));
  }
  /** The small mark before a name, in the colour that it has on the board. */
  function dot(kind, n, cls = '') {
    const e = el('i', `k k${kind}${kind === PLAYER && jobOf(n) ? ' k-' + jobOf(n) : ''}${cls}`);
    if (kind === MONSTER && HUE.has(n)) e.style.background = `var(--${HUE.get(n)})`;
    return e;
  }
  function lists() {
    const f = F[S.i], o = f[OWN] || [null, null, null, null, null, null, 0], g = f[GROUPS];
    $('own').replaceChildren(meter(T.health, 'health', o[0], o[2], o[3], o[6] & 1, o[6] & FROM_LIST), meter(T.mana, 'mana', o[1], o[4], o[5], o[6] & 2,
      o[6] & 2 * FROM_LIST),
      el('p', 'sub', `${D.map ? T.place_map : T.place_track}: ${place(f)}`),
      el('p', 'sub', T.cooldowns + ': ', ...(g === null ? [T.none] : ['attack', 'healing', 'support'].map((k, n) => el('span', g >> n & 1 ? `chip ${k}`
        : 'chip', T['group_' + k])))));
    const lines = !D.logged || $('lines').value === 'yes';
    const L = actions(f[TIME] - LIST, f[TIME]).filter(a => (lines || a[1] !== 'l') && told(a)).reverse().map(a => {
      const [who, what, more] = told(a), turn = a[1] === 'c' && a[4] === 'healing' ? 1 : 2, b = el('button', '', clock(a[0], 1));
      b.type = 'button'; b.onclick = () => { stop(); go(F[Math.max(0, at(a[0]))][TIME]); };
      const e = el('li', a[0] > f[TIME] - turn + .002 ? 'now' : '', b, el('i', `k ${colour(a)}`), el('span', '', el('b', '', who), ' ', what, more
        ? el('small', '', ' ' + more) : ''));
      return e;
    });
    $('acts').replaceChildren(...(L.length ? L : [el('li', 'sub', T.no_acts)]));
    $('all').replaceChildren(...everybody(S.i).map(r => {
      const e = el('tr', r.uid !== null && r.uid === S.chosen ? 'chosen' : '', ...r.cells.map((v, k) => k === 1 ? el('th', '', dot(r.kind, r.name), v)
        : el('td', k === 0 || k > 3 && k < 6 ? 'r' : '', v)));
      if (r.uid !== null) e.onclick = () => choose(r.uid);
      return e;
    }));
    const N = species(S.i);
    $('species').replaceChildren(...(f[HERE] === null ? [T.no_window] : [say('monsters_now', {n: num(N.reduce((a, b) => a + b[1], 0))}),
      ...N.flatMap(([n, k], j) => [j ? ', ' : '. ', dot(MONSTER, n), `${num(k)} ${name(n)}`])]));
    const unread = covered(null, f[TIME], 1);
    $('unread').textContent = unread.length ? say('unread', {what: unread.map(call).join(', ')}) : '';
    $('party').replaceChildren(...members(S.i).map(r => {
      const bar = el('i'), uid = UIDS.get(r.n);
      bar.style.width = `${Math.min(100, r.health || 0)}%`; bar.style.background = `var(--${level(r.health)})`;
      const e = el('tr', uid !== undefined && uid === S.chosen ? 'chosen' : '', ...r.cells.map((v, k) => k === 0
        ? el('th', '', dot(PLAYER, r.n, r.n === D.leader ? ' lead' : ''), v) : k === 1 ? el('td', 'n', el('span', 'mini', bar), v) : el('td', k < 6 ? 'r' : '', v)));
      if (uid !== undefined) e.onclick = () => choose(uid);
      return e;
    }));
    const m = last(D.marks, S.time, q => q[0]);
    if (m !== S.mark) { for (const [k, c] of [[S.mark, ''], [m, 'now']]) if (k >= 0 && D.marks.length) $('marks').children[k].className = c; S.mark = m; }
  }
  const UIDS = new Map(W.filter(w => w[KIND] === PLAYER && w[NAME] !== null && w[UID] !== null).map(w => [w[NAME], w[UID]]));
  const choose = uid => { S.chosen = S.chosen === uid ? null : uid; paint(); lists(); timeline(); };
  const jump = n => { stop(); const k = n < 0 ? last(D.marks, S.time - .1, q => q[0]) : last(D.marks, S.time + .05, q => q[0]) + 1;
    if (k >= 0 && k < D.marks.length) go(D.marks[k][0]); };

  function show(t) {
    S.time = t;
    const i = at(t), f = F[Math.max(0, i)], past = i >= 0 && t > f[TIME] + f[LONG] + .05;
    const hole = i < 0 || past ? t > D.end + .05 || t < D.start - .05 ? T.outside : T.hole : null;
    $('time').textContent = `${clock(t, 1)} / ${clock(D.end)}`;
    slider.value = t; slider.setAttribute('aria-valuetext', clock(t, 1)); $('link').href = here_(t);
    $('now').style.left = `${100 * Math.min(1, Math.max(0, (t - D.start) / (D.end - D.start || 1)))}%`;
    if (Math.max(0, i) === S.i && hole === S.hole) return;
    S.i = Math.max(0, i); S.hole = hole;
    $('count').textContent = say('picture', {n: num(S.i + 1), of: num(F.length)});
    paint(); lists();
  }
  const here_ = t => `#t=${Math.round(t * 100) / 100}`;                                     // an address inside this page
  const wanted = () => { const m = /^#t=(\d+(?:\.\d+)?)$/.exec(window.location.hash); return m ? Number(m[1]) : null; };
  const late = () => Number($('offset').value) || 0;                                       // the reading begins so many seconds later in the chosen video
  function go(t) {
    t = Math.min(D.end, Math.max(D.start, t));
    if (S.film) film.currentTime = Math.max(0, t + late() + .001);
    show(t);
  }
  const button = () => { $('play').textContent = S.playing ? T.pause : T.play; };
  function play() {
    if (S.playing) return;
    if (S.time >= D.end - .05) go(D.start);
    S.playing = true; S.before = performance.now(); button();
    if (S.film && film.paused) film.play().catch(stop);
    requestAnimationFrame(tick);
  }
  function stop() { S.playing = false; button(); if (S.film && !film.paused) film.pause(); }
  function tick(now) {
    if (!S.playing) return;
    const t = S.film ? film.currentTime - late() : S.time + Math.min(250, now - S.before) / 1000 * Number($('speed').value);
    S.before = now;
    show(S.film ? t : Math.min(D.end, t));
    if (!S.film && t >= D.end) return stop();
    requestAnimationFrame(tick);
  }
  /** One picture further or back.  Inside a hole, "back" goes to the last picture before it. */
  function step(n) { stop(); const i = at(S.time); go(F[Math.min(F.length - 1, Math.max(0, i + n + (n < 0 && S.hole && i >= 0 ? 1 : 0)))][TIME]); }

  $('play').onclick = () => S.playing ? stop() : play();
  $('back').onclick = () => step(-1);
  $('next').onclick = () => step(1);
  slider.oninput = () => go(Number(slider.value));
  $('strip').onclick = e => go(D.start + e.offsetX / $('strip').clientWidth * (D.end - D.start));
  $('strip').onpointermove = e => { $('strip').title = clock(D.start + e.offsetX / $('strip').clientWidth * (D.end - D.start)); };
  const fast = () => { film.playbackRate = Math.min(16, Number($('speed').value)); };        // a browser plays no video faster
  $('speed').onchange = fast;
  $('labels').onchange = $('trails').onchange = paint;
  const reset = () => { S.zoom = 1; S.move = [0, 0]; paint(); };
  $('view').onchange = $('zoom_reset').onclick = reset;
  /** Larger or smaller tiles.  What is at (x, y) stays there. */
  function zoom(k, x = canvas.clientWidth / 2, y = canvas.clientHeight / 2) {
    const {s} = S.G, to = Math.min(canvas.clientHeight / 5, Math.max(2, s * k)), dx = x - canvas.clientWidth / 2, dy = y - canvas.clientHeight / 2;
    S.zoom *= to / s; S.move = [S.move[0] + dx / s - dx / to, S.move[1] + dy / s - dy / to];
    paint();
  }
  $('zoom_in').onclick = () => zoom(1.25); $('zoom_out').onclick = () => zoom(.8);
  canvas.onwheel = e => { e.preventDefault(); zoom(e.deltaY < 0 ? 1.15 : 1 / 1.15, e.offsetX, e.offsetY); };
  if (D.logged) $('lines').onchange = lists;
  $('before').onclick = () => jump(-1); $('after').onclick = () => jump(1);
  document.onkeydown = e => {
    const on = e.target.tagName;                                                           // these have their own keys
    if (e.ctrlKey || e.metaKey || e.altKey || /^(INPUT|SELECT|VIDEO)$/.test(on) || e.key === ' ' && /^(BUTTON|SUMMARY)$/.test(on)) return;
    const f = {' ': () => S.playing ? stop() : play(), ArrowLeft: () => e.shiftKey ? go(S.time - 5) : step(-1),
      ArrowRight: () => e.shiftKey ? go(S.time + 5) : step(1), '+': () => zoom(1.25), '=': () => zoom(1.25), '-': () => zoom(.8), 0: reset}[e.key];
    if (f) { e.preventDefault(); f(); }
  };

  const under = e => S.G ? S.G.tile(e.offsetX, e.offsetY) : [99, 99];
  const on = (x, y) => S.hole ? [] : [own(F[S.i]), ...here(S.i)].filter(q => q.x === x && q.y === y);
  const DOWN = new Map();                                                                  // pointers that are pressed: one moves the view, two change the size
  let dragged = false;
  canvas.onpointerdown = e => { if (!DOWN.size) dragged = false; DOWN.set(e.pointerId, [e.offsetX, e.offsetY]); canvas.setPointerCapture(e.pointerId); };
  canvas.onpointerup = canvas.onpointercancel = e => { DOWN.delete(e.pointerId); };
  function drag(e) {
    const p = DOWN.get(e.pointerId), q = [e.offsetX, e.offsetY], other = [...DOWN].find(([k]) => k !== e.pointerId);
    if (!dragged && !other && Math.hypot(q[0] - p[0], q[1] - p[1]) < 4) return;              // a click with an unsteady hand
    const mid = v => other ? [(v[0] + other[1][0]) / 2, (v[1] + other[1][1]) / 2] : v, a = mid(p), b = mid(q);
    const far = v => Math.hypot(v[0] - other[1][0], v[1] - other[1][1]) || 1;
    dragged = true; tip.hidden = true;
    S.move = [S.move[0] - (b[0] - a[0]) / S.G.s, S.move[1] - (b[1] - a[1]) / S.G.s];
    DOWN.set(e.pointerId, q);
    if (other) zoom(far(q) / far(p), ...b); else paint();
  }
  canvas.onpointermove = e => {
    if (DOWN.has(e.pointerId)) return drag(e);
    const [x, y] = under(e), L = on(x, y);
    tip.hidden = !L.length;
    if (tip.hidden) return;
    tip.replaceChildren(...L.map(q => el('p', '', el('b', '', q.w[KIND] === ME && D.me === null ? T.me : name(q.w[NAME])), el('span', '',
      `${kindOf(q)}${q.w[NUMBER] === null ? '' : `, ${T.number} ${q.w[NUMBER]}`}`),
      el('span', '', `${T.health}: ${healthText(q, S.i)}`), el('span', '', how(q, S.i)))), el('p', '', `${T.tile} ${signed(x)}, ${signed(y)}` + (F[S.i][X] === null
        ? '' : ` (${place(F[S.i], x, y)})`)));
    tip.style.left = `${Math.min(e.offsetX + 14, Math.max(0, canvas.clientWidth - 230))}px`; tip.style.top = `${e.offsetY + 14}px`;
  };
  canvas.onpointerleave = () => { tip.hidden = true; };
  canvas.onclick = e => { if (dragged) return; const L = on(...under(e)); choose(L.length ? L[L.length - 1].w[UID] : S.chosen); };

  let address = null;
  $('file').onchange = () => {                                                             // the file stays on this computer: the page may not open any address
    const f = $('file').files[0];
    if (!f) return;
    stop();
    if (address) URL.revokeObjectURL(address);
    address = URL.createObjectURL(f);
    S.film = false; $('film_note').textContent = ''; film.hidden = false; film.src = address; document.body.classList.add('film');
    requestAnimationFrame(every);
  };
  film.onloadedmetadata = () => {
    S.film = true; fast();
    const size = (t, w, h) => [t ? clock(t) : null, w ? `${w} x ${h}` : null].filter(Boolean).join(', ') || '?';
    const v = D.video, other = v.duration && Math.abs(film.duration - v.duration) > 2 || v.width && film.videoWidth
      && Math.abs(film.videoWidth / film.videoHeight - v.width / v.height) > .02;
    $('film_note').textContent = !film.videoWidth ? T.film_no_picture : other ? say('film_other', {a: size(film.duration, film.videoWidth, film.videoHeight),
      b: size(v.duration, v.width, v.height)}) : '';
    go(S.time);
  };
  film.onerror = () => { if (film.src) { S.film = false; $('film_note').textContent = T.film_error; } };
  film.onplay = () => { if (S.film) play(); };
  film.onpause = () => { if (S.film && S.playing && !film.seeking) stop(); };
  film.onended = stop;
  film.onseeking = film.onseeked = () => { if (S.film && !S.playing) show(film.currentTime - late()); };
  $('offset').onchange = () => go(S.time);

  if (D.screens.length) $('view').value = 'map';
  if (!VIEWS.map.at.some(Boolean)) { $('view').value = 'me'; $('view').disabled = true; $('view').title = T.no_place; }
  slider.min = D.start; slider.max = D.end; slider.step = D.step;
  window.addEventListener('resize', every);
  window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', every);
  window.addEventListener('hashchange', () => { const t = wanted(); if (t !== null) { stop(); go(t); } });
  $('marks').replaceChildren(...(D.marks.length ? D.marks.map(m => {
    const b = el('a', '', clock(m[0], 1));
    b.href = here_(m[0]); b.onclick = () => { stop(); go(m[0]); };                          // also when the address is this one already
    return el('li', '', b, el('i', `k ${{h: 'health', g: 'k1'}[m[1]] || 'other'}`), moment(m)); }) : [el('li', 'sub', T.m_none)]));
  button(); colours(); show(wanted() === null ? F[0][TIME] : Math.min(D.end, Math.max(D.start, wanted()))); every();
}
start();
