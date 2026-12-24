/* node branch.test.js [n]        vectors, then n random formulas (default 12): every state is an isometric image
 *                                of one convex sheet and no layer passes through another.
 * node branch.test.js --write    regenerate the vectors (only after a deliberate change) */
'use strict';
const assert = require('assert'), fs = require('fs'), path = require('path'), B = require('./branch.js');
let seed = 5; const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
const gen = d => d === 0 || rnd() < .2 ? (rnd() < .3 ? '!' : '') + 'pqrst'[Math.floor(rnd() * 5)] : (rnd() < .2 ? '!' : '') + `(${gen(d - 1)} ${['&', '&', '|', '|', '^', '->', '<->'][Math.floor(rnd() * 7)]} ${gen(d - 1)})`;
const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]), area = P => P.reduce((s, a, i) => { const b = P[(i + 1) % P.length]; return s + a[0] * b[1] - b[0] * a[1]; }, 0) / 2;
const onEdge = (P, a) => P.some((p, i) => { const q = P[(i + 1) % P.length]; return Math.abs(dist(p, a) + dist(a, q) - dist(p, q)) < 1e-7; });
function isometry(b, F) {
  const P = b.P; P.forEach((p, i) => { const q = P[(i + 1) % P.length], r = P[(i + 2) % P.length]; assert((q[0] - p[0]) * (r[1] - q[1]) - (q[1] - p[1]) * (r[0] - q[0]) > 0, 'not convex'); });
  let A = 0; const at = new Map();
  for (const f of F) {
    A += Math.abs(area(f.p));
    f.p.forEach((p, i) => { for (let j = 0; j < i; j++) assert(Math.abs(dist(p, f.p[j]) - dist(f.q[i], f.q[j])) < 1e-6, 'stretched');  });
  }
  assert(Math.abs(A - area(P)) < 1e-5 * area(P), 'area ' + A + ' ' + area(P));
  // neighbours along a crease must agree on where it goes
  const where = (f, a) => { let best = [1e9]; f.p.forEach((p, i) => { const d = dist(p, a); if (d < best[0]) best = [d, f.q[i]]; }); return best[1]; };
  let loose = 0; for (const e of B.creases(F)) { if (e.f.length > 2) { if (dist(...e.p) > .01) loose++; } else if (e.f.length === 2) for (const p of e.p) assert(dist(where(F[e.f[0]], p), where(F[e.f[1]], p)) < 1e-4, 'torn'); if (e.mv === 'B' && !(onEdge(P, e.p[0]) && onEdge(P, e.p[1])) && dist(...e.p) > 1e-4) loose++; }
  assert.strictEqual(loose, 0, 'mesh ' + b.src);
}
/* Cut the folded sheet along a random line. At each point of the section, the layers that arrive from the left and
 * from the right must be joined in a non-crossing way, given the stacking order. */
function section(F, o, t) {
  const n = [Math.cos(t), Math.sin(t)], u = [-n[1], n[0]], S = [];
  F.forEach((f, rank) => {
    const v = f.q.map(q => (q[0] - o[0]) * n[0] + (q[1] - o[1]) * n[1]); if (v.every(x => x > 0) || v.every(x => x < 0)) return; const hit = [];
    f.q.forEach((q, i) => { const j = (i + 1) % f.q.length, a = v[i], b = v[j]; if (a * b < 0) { const s = a / (a - b), m = (A, C) => [A[0] + s * (C[0] - A[0]), A[1] + s * (C[1] - A[1])], w = m(q, f.q[j]), p = m(f.p[i], f.p[j]); hit.push({ x: w[0] * u[0] + w[1] * u[1], p }); } });
    if (hit.length !== 2) return; hit.sort((a, b) => a.x - b.x); if (hit[1].x - hit[0].x < 1e-7) return; S.push({ rank, a: hit[0], b: hit[1] });
  });
  // ends of neighbouring layers lie on the same point of the paper
  const E = S.flatMap(s => [s.a, s.b]).sort((a, b) => a.p[0] - b.p[0]); let ids = 0;
  E.forEach((e, i) => { if (e.id === undefined) e.id = 'e' + ids++; for (let j = i + 1; j < E.length && E[j].p[0] - e.p[0] < 1e-5; j++) if (E[j].id === undefined && Math.abs(E[j].p[1] - e.p[1]) < 1e-5) { E[j].id = e.id; break; } });
  const xs = [...new Set(S.flatMap(s => [s.a.x, s.b.x]).map(x => Math.round(x * 1e6)))]; let checked = 0;
  for (const X of xs) {
    const x = X / 1e6, rays = [];
    S.forEach((s, i) => { const lo = Math.abs(s.a.x - x) < 1.1e-6, hi = Math.abs(s.b.x - x) < 1.1e-6; if ((lo && hi) || s.a.x > x + 1.1e-6 || s.b.x < x - 1.1e-6) return; if (!hi) rays.push([0, s.rank, lo ? s.a.id : 't' + i]); if (!lo) rays.push([1, -s.rank, hi ? s.b.id : 't' + i]); });
    const c = {}; rays.forEach(r => c[r[2]] = (c[r[2]] || 0) + 1);
    const st = []; for (const r of rays.filter(r => c[r[2]] === 2).sort((a, b) => a[0] - b[0] || a[1] - b[1])) st.length && st[st.length - 1] === r[2] ? st.pop() : st.push(r[2]);
    if (st.length) throw new assert.AssertionError({ message: 'crossing' }); checked++;
  }
  return checked;
}
/* reference vectors */
const FORMULAS = ['x', '!x', 'x & y', 'x | y', 'x -> y', 'x ^ y', '!(x & y)', '(x & 1) | (y & 0)', '(x | y) & (!x | z)', '(a & b) | (c & d)',
  'a | b | !c | d | e', '(p | q | r) & (!p | !q) & (!q | !r)'];
const R = x => +x.toFixed(6) + 0, show = f => f.op === 'lit' ? (f.neg ? '!' : '') + f.name : [f.op, ...f.kids.map(show)];
const vectors = FORMULAS.map(formula => {
  const b = B.compile(formula), runs = Array.from({ length: 2 ** b.vars.length }, (_, i) => B.evaluation(b, Object.fromEntries(b.vars.map((v, j) => [v, !(i >> (b.vars.length - 1 - j) & 1)]))));
  return { formula, vars: b.vars, normal: show(b.f), values: runs.map(e => e.value ? 'T' : 'F').join(''), steps: runs.map(e => e.steps.length), closed: runs.map(e => [...e.closed].map(p => p.id).sort((x, y) => x - y)),
    nodes: b.N.map(v => [v.parent ? v.parent.id : -1, R(v.len), R(v.angle), v.bud ? 'bud' : v.leaf ? 'leaf' : v.knot ? 'kink' : '']), tips: b.tips.map(v => v.id), corners: b.P.map(p => p.map(R)), depth: R(b.top),
    silhouette: B.silhouettes(b, new Set()).filter(f => !f.odd && f.e.leaf).map(f => [f.e.id, f.q.map(q => q.map(x => +x.toFixed(4) + 0))]).filter((x, i, l) => l.findLastIndex(y => y[0] === x[0]) === i) };
});
const file = path.join(__dirname, 'branch-vectors.json');
if (process.argv.includes('--write')) fs.writeFileSync(file, '[\n' + vectors.map(v => JSON.stringify(v)).join(',\n') + '\n]\n');
assert.deepStrictEqual(vectors, JSON.parse(fs.readFileSync(file, 'utf8')));

let states = 0, points = 0, values = 0, skipped = 0, formulas = 0;
function verify(b, closed, cuts) {
  const F = B.facets(b, closed); isometry(b, F); assert(B.clashes(b, closed).bad < 1e-9, 'clash'); states++;
  const c = F.filter(f => Math.abs(area(f.q)) > 1e-6);
  for (let i = 0; i < cuts; i++) { const f = c[Math.floor(rnd() * c.length)], w = f.q.map(() => rnd()), s = w.reduce((a, x) => a + x), o = f.q.reduce((a, q, k) => [a[0] + q[0] * w[k] / s, a[1] + q[1] * w[k] / s], [0, 0]); points += section(F, o, rnd() * Math.PI); }
}
const N = +process.argv[2] || 12;
const list = ['x', '!x', 'x & y', 'x | y', '(x | y) & (!x | z)', '(a & b) | (c & d)', 'a & b & c & d', 'a | b | c | d | e', 'x ^ y', '((p -> q) -> p) & r']; for (let i = 0; i < N; i++) list.push(gen(1 + i % 3));
for (const f of list) {
  let b; try { b = B.compile(f); } catch (e) { assert(/always|limit|No plant/.test(e.message), f + ' ' + e.stack); if (/No plant/.test(e.message)) console.log('no shape:', f); skipped++; continue; } formulas++;
  for (let i = 0; i < 2 ** b.vars.length; i++) {
    const a = Object.fromEntries(b.vars.map((v, j) => [v, !!(i >> j & 1)])), e = B.evaluation(b, a); assert.strictEqual(e.value, B.evaluate(b.ast, a), f); values++;
    for (const s of e.steps) assert(B.clashes(b, s.closed).bad < 1e-9, 'clash ' + f);
    if (rnd() < 3 / 2 ** b.vars.length) for (const s of e.steps) verify(b, s.closed, 12);
  }
  verify(b, new Set(), 25);
}
for (const bad of ['', '(x', 'x &', 'x y', 'x # y', 'x & 0', '1']) assert.throws(() => B.compile(bad));
console.log(`ok: ${vectors.length} vectors, ${formulas} formulas (${skipped} skipped), ${values} evaluations, ${states} folded states, ${points} section points`);
