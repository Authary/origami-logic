/* node mosaic.test.js            vectors, then random formulas in both orders
 * node mosaic.test.js --write    regenerate the vectors (only after a deliberate change) */
'use strict';
const assert = require('assert'), fs = require('fs'), path = require('path'), M = require('./mosaic.js');
let seed = 3; const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
const gen = d => d === 0 || rnd() < .15 ? (rnd() < .3 ? '!' : '') + 'pqrstu'[Math.floor(rnd() * 6)] : (rnd() < .2 ? '!' : '') + `(${gen(d - 1)} ${['&', '&', '|', '|', '^', '->', '<->'][Math.floor(rnd() * 7)]} ${gen(d - 1)})`;
const OPT = [{ order: 'plain' }, { order: 'gray' }];
/* vectors */
const FORMULAS = ['x', '1', 'x & y', 'x | y', 'x ^ y', 'x -> y', '(x | y) & (!x | z)', '(a & b) | (b & c) | (a & c)', '(a & b) ^ (c & d)', '!((a & d) | (b & e) | (c & f))'];
const vectors = FORMULAS.flatMap(f => OPT.map(o => { const m = M.compile(f, o); return { formula: f, ...o, vars: m.vars, rows: m.rowVars, table: m.table.map(r => r.map(v => v ? 'T' : 'F').join('')), start: m.start, length: m.length, folds: m.folds.length, ops: m.cells.map(c => c.ops.join('')).join(' ') }; }));
const file = path.join(__dirname, 'mosaic-vectors.json');
if (process.argv.includes('--write')) fs.writeFileSync(file, '[\n' + vectors.map(v => JSON.stringify(v)).join(',\n') + '\n]\n');
assert.deepStrictEqual(vectors, JSON.parse(fs.readFileSync(file, 'utf8')));

const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]), area = P => P.reduce((s, a, i) => { const b = P[(i + 1) % P.length]; return s + a[0] * b[1] - b[0] * a[1]; }, 0) / 2;
/* Section of the folded strip along a random line: the layers meeting at each point must be joined without crossing. */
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
let mosaics = 0, squares = 0, points = 0, worst = 0;
const list = [...FORMULAS]; for (let i = 0; i < 250; i++) list.push(gen(1 + i % 4));
for (const f of list) for (const o of OPT) {
  const m = M.compile(f, o), at = new Map(); mosaics++; worst = Math.max(worst, m.length / m.cells.length);
  let A = 0; for (const g of m.facets) { A += Math.abs(area(g.p)); g.p.forEach((p, i) => { for (let j = 0; j < i; j++) assert(Math.abs(dist(p, g.p[j]) - dist(g.q[i], g.q[j])) < 1e-9, 'stretched'); const k = p.join(); if (at.has(k)) assert(dist(at.get(k), g.q[i]) < 1e-9, 'torn'); else at.set(k, g.q[i]); });
    assert.strictEqual(g.side, Math.sign(area(g.p)) === Math.sign(area(g.q)) ? 0 : 1, 'wrong side'); g.q.forEach(q => assert(q[0] > -1e-9 && q[0] < m.cols.length + 1e-9 && q[1] > -1e-9 && q[1] < m.rows.length + 1e-9, 'outside')); }
  assert(Math.abs(A - m.length) < 1e-9, 'area');
  for (let i = 0; i < 2 ** m.vars.length; i++) { const a = Object.fromEntries(m.vars.map((v, j) => [v, !!(i >> j & 1)])); assert.strictEqual(M.value(m, a), M.evaluate(m.ast, a), f); squares++; }
  // the pattern is seen from the white side: a facet folded onto the next one closes white on white at a valley
  m.folds.forEach((f, i) => assert.strictEqual(f.mv, m.facets[f.after - 1].side === 0 ? 'V' : 'M', 'mountain or valley'));
  const F = M.toFOLD(m); assert.strictEqual(F.edges_assignment.filter(x => x === 'M' || x === 'V').length, m.folds.length);
  if (m.cells.length <= 16) for (let i = 0; i < 6; i++) points += section(m.facets, [rnd() * m.cols.length, rnd() * m.rows.length], rnd() * Math.PI);
}
for (const bad of ['', '(x', 'x &', 'x y', 'a&b&c&d&e&f&g&h&i']) assert.throws(() => M.compile(bad));
console.log(`ok: ${vectors.length} vectors, ${mosaics} mosaics, ${squares} squares read from the paper, ${points} section points, at most ${worst.toFixed(2)} strip units per square`);
