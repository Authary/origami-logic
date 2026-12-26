/* node tessera.test.js            vectors, then random formulas
 * node tessera.test.js --write    regenerate the vectors (only after a deliberate change) */
'use strict';
const assert = require('assert'), fs = require('fs'), path = require('path'), T = require('./tessera.js');
let seed = 9; const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
const gen = d => d === 0 || rnd() < .15 ? (rnd() < .3 ? '!' : '') + 'pqrs'[Math.floor(rnd() * 4)] : (rnd() < .2 ? '!' : '') + `(${gen(d - 1)} ${['&', '&', '|', '|', '^', '->', '<->'][Math.floor(rnd() * 7)]} ${gen(d - 1)})`;
const all = v => Array.from({ length: 2 ** v.length }, (_, i) => Object.fromEntries(v.map((n, j) => [n, !(i >> (v.length - 1 - j) & 1)]))), R = x => +x.toFixed(9) + 0;
const FORMULAS = ['x', '!x', '1', 'x & y', 'x | y', 'x -> y', 'x ^ y', 'x | !x', '(x | y) & (!x | z)', '(a & b) | (b & c) | (a & c)'];
const vectors = FORMULAS.flatMap(formula => [false, true].map(reduced => { const t = T.compile(formula, { reduced }); return { formula, reduced, petals: 6, vars: t.vars, W: R(t.W), H: R(t.H), yA: R(t.yA), yB: R(t.yB), creases: t.creases.map(c => [R(c.x), c.label]), tessellates: all(t.vars).map(a => T.tessellates(t, a) ? 'T' : 'F').join('') }; }));
const file = path.join(__dirname, 'tessera-vectors.json');
if (process.argv.includes('--write')) fs.writeFileSync(file, '[\n' + vectors.map(v => JSON.stringify(v)).join(',\n') + '\n]\n');
assert.deepStrictEqual(vectors, JSON.parse(fs.readFileSync(file, 'utf8')));

const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]), area = P => P.reduce((s, a, i) => { const b = P[(i + 1) % P.length]; return s + a[0] * b[1] - b[0] * a[1]; }, 0) / 2;
/* Section of the folded sheet along a random line: the layers meeting at each point must be joined without crossing. */
function section(F, o, t) {
  const n = [Math.cos(t), Math.sin(t)], u = [-n[1], n[0]], S = [];
  F.forEach((f, rank) => { const v = f.q.map(q => (q[0] - o[0]) * n[0] + (q[1] - o[1]) * n[1]), hit = []; f.q.forEach((q, i) => { const j = (i + 1) % f.q.length, a = v[i], b = v[j]; if (a * b < 0) { const s = a / (a - b), m = (A, C) => [A[0] + s * (C[0] - A[0]), A[1] + s * (C[1] - A[1])], w = m(q, f.q[j]), p = m(f.p[i], f.p[j]); hit.push({ x: w[0] * u[0] + w[1] * u[1], id: p.map(z => Math.round(z * 1e6)).join() }); } }); if (hit.length === 2) { hit.sort((a, b) => a.x - b.x); S.push({ rank, a: hit[0], b: hit[1] }); } });
  let c = 0;
  for (const X of new Set(S.flatMap(s => [s.a.x, s.b.x]).map(x => Math.round(x * 1e7)))) {
    const x = X / 1e7, R = []; S.forEach((s, i) => { const lo = Math.abs(s.a.x - x) < 2e-7, hi = Math.abs(s.b.x - x) < 2e-7; if (s.a.x > x + 2e-7 || s.b.x < x - 2e-7) return; if (!hi) R.push([0, s.rank, lo ? s.a.id : 't' + i]); if (!lo) R.push([1, -s.rank, hi ? s.b.id : 't' + i]); });
    const k = {}; R.forEach(r => k[r[2]] = (k[r[2]] || 0) + 1); const st = [];
    for (const r of R.filter(r => k[r[2]] === 2).sort((a, b) => a[0] - b[0] || a[1] - b[1])) st.length && st[st.length - 1] === r[2] ? st.pop() : st.push(r[2]);
    assert.strictEqual(st.length, 0, 'crossing'); c++;
  }
  return c;
}
/* Could another column of copies continue this one? Read from the drawn creases only. The neighbour may slide by any
 * amount, and may also be turned by 180 degrees, turned over sideways, or turned over upwards. */
function continues(t, a) {
  const C = T.tileCreases(t, a).filter(c => c.kind === 'crossing'), at = x => C.filter(c => c.p.some(p => Math.abs(p[0] - x) < 1e-9)).map(c => ({ y: c.p.find(p => Math.abs(p[0] - x) < 1e-9)[1], s: (c.p[1][1] - c.p[0][1]) / (c.p[1][0] - c.p[0][0]), mv: c.mv }));
  const left = at(0), right = at(t.W), swap = m => m === 'V' ? 'M' : 'V', mod = x => ((x % t.H) + t.H) % t.H, near = x => Math.min(mod(x), t.H - mod(x)) < 1e-7;
  const sides = { slid: left, turned: right.map(c => ({ y: -c.y, s: c.s, mv: c.mv })), overSide: right.map(c => ({ y: c.y, s: -c.s, mv: swap(c.mv) })), overUp: left.map(c => ({ y: -c.y, s: -c.s, mv: swap(c.mv) })) }, out = {};
  assert(left.length === 2 && right.length === 2);
  for (const k in sides) out[k] = sides[k].some(c => { const d = right[0].y - c.y; return right.every(r => sides[k].some(q => near(q.y + d - r.y) && Math.abs(q.s - r.s) < 1e-9 && q.mv === r.mv)); });
  return out;
}
function handed(D) {                      // the exported pattern folds by its mountains and valleys into the exported shape
  const E = new Map(), k = (a, b) => Math.min(a, b) + ',' + Math.max(a, b), Q = D.file_frames[0].vertices_coords; let n = 0;
  D.faces_vertices.forEach((f, i) => f.forEach((v, j) => { const x = k(v, f[(j + 1) % f.length]); if (!E.has(x)) E.set(x, []); E.get(x).push(i); }));
  const up = D.faces_vertices.map(f => area(f.map(i => D.vertices_coords[i])) * area(f.map(i => Q[i])) > 0);
  D.edges_vertices.forEach((e, i) => { const [f, g] = E.get(k(...e)), mv = D.edges_assignment[i]; if (mv === 'B') return; assert.strictEqual(up[f] === (g > f) ? 'V' : 'M', mv, 'mirror image'); n++; });
  return n;
}
let tiles = 0, sheets = 0, points = 0, folds = 0, rescued = 0;
const list = [...FORMULAS]; for (let i = 0; i < 200; i++) list.push(gen(1 + i % 3));
for (const f of list) for (const reduced of [false, true]) {
  let t; try { t = T.compile(f, { reduced, petals: 3 + Math.floor(rnd() * 8) }); } catch (e) { assert(/more than/.test(e.message), e); continue; }
  for (const a of all(t.vars)) {
    const v = T.evaluate(t.ast, a), c = continues(t, a); tiles++;
    assert.strictEqual(T.tessellates(t, a), v, f); assert.strictEqual(c.slid, v, 'slid ' + f); if (!v && (c.turned || c.overSide || c.overUp)) rescued++;
    for (const q of T.tileCreases(t, a)) for (const p of q.p) assert(p[1] > -1e-9 && p[1] < t.H + 1e-9, 'leaves the tile');
    if (rnd() > .25) continue;
    const n = v ? 3 : 1, rows = 2 + Math.floor(rnd() * 3), F = T.fold(t, a, n, rows).facets, at = new Map(); let A = 0; sheets++;
    for (const g of F) { A += Math.abs(area(g.p)); g.p.forEach((p, i) => { for (let j = 0; j < i; j++) assert(Math.abs(dist(p, g.p[j]) - dist(g.q[i], g.q[j])) < 1e-9, 'stretched'); const k = p.map(x => Math.round(x * 1e6)).join(); if (at.has(k)) assert(dist(at.get(k), g.q[i]) < 1e-7, 'torn'); else at.set(k, g.q[i]); }); assert.strictEqual(g.front, area(g.p) * area(g.q) > 0); }
    assert(Math.abs(A - n * t.W * rows * t.H) < 1e-6, 'area');
    // the folded sheet really is n x rows copies of the printed tile
    const D = T.toFOLD(t, a, { cols: n, rows }), want = new Set(), key = (p, q, m) => [p, q].map(z => z.map(x => Math.round(x * 1e4)).join()).sort().join('|') + m; folds += handed(D);
    const seamless = []; for (let r = 0; r < rows; r++) for (let i = 0; i < n; i++) for (const q of T.tileCreases(t, a)) seamless.push(q.p.map(([x, y]) => [x + i * t.W, y + r * t.H]).concat(q.mv));
    const on = (p, u, w) => Math.abs(dist(u, p) + dist(p, w) - dist(u, w)) < 1e-6;
    D.edges_vertices.forEach((e, i) => { const mv = D.edges_assignment[i]; if (mv === 'B') return; const [u, w] = e.map(j => [D.vertices_coords[j][0], -D.vertices_coords[j][1]]), m = [(u[0] + w[0]) / 2 + (w[0] - u[0]) * .013, (u[1] + w[1]) / 2 + (w[1] - u[1]) * .013]; assert(seamless.some(q => q[2] === mv && on(m, q[0], q[1])), 'not the printed creases'); });
    if (F.length < 260) for (let i = 0; i < 6; i++) { const g = F[Math.floor(rnd() * F.length)], o = g.q.reduce((s, q) => [s[0] + q[0] / 4, s[1] + q[1] / 4], [0, 0]); points += section(F, o, rnd() * Math.PI); }
  }
}
for (const bad of ['', '(x', 'x &', 'x y']) assert.throws(() => T.compile(bad));
{ const t = T.compile('x & y'); assert.throws(() => T.fold(t, { x: true }, 2)); }
console.log(`ok: ${vectors.length} vectors, ${tiles} tiles, ${sheets} folded sheets, ${points} section points, ${folds} folds with the right handedness; ${rescued} false tiles continued by turning or flipping`);
