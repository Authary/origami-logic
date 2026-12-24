/* mosaic.js - propositional formula -> its truth table as a two-coloured mosaic, folded from one uncut strip.
 *
 * One square per assignment, coloured if the formula is true there, white if not. The two colours are the two
 * sides of the paper. The strip fills the squares one after the other; every fold lands on top of the last.
 *
 *   const m = Mosaic.compile('(x | y) & (!x | z)', { order: 'plain' });
 *   Mosaic.svgMosaic(m), svgPattern(m), svgDiagram(m), toFOLD(m)
 *   Mosaic.value(m, {x:true, y:false, z:true})        // read from the folded paper
 *
 * Command line:  node mosaic.js "(x | y) & (!x | z)" [--gray]
 */
(function (root) {
  'use strict';
  const MAX_VARS = 8;

  /* ---------- parser ---------- */
  const TOK = [
    [/^\s+/, null],
    [/^(<->|<=>|↔|≡|iff\b)/i, 'iff'], [/^(->|=>|→|⇒|implies\b)/i, 'imp'],
    [/^(¬|!|~|not\b)/i, 'not'], [/^(∧|&&?|\/\\|and\b)/i, 'and'],
    [/^(∨|\|\|?|\\\/|or\b)/i, 'or'], [/^(⊕|\^|xor\b)/i, 'xor'],
    [/^(⊤|1|true\b)/i, 'T'], [/^(⊥|0|false\b)/i, 'F'],
    [/^\(/, '('], [/^\)/, ')'], [/^[\p{L}_][\p{L}\p{N}_]*/u, 'var'],
  ];
  function parse(src) {
    const toks = []; let s = src;
    while (s) {
      let hit = false;
      for (const [re, k] of TOK) {
        const m = re.exec(s);
        if (m) { if (k) toks.push({ k, v: m[0] }); s = s.slice(m[0].length); hit = true; break; }
      }
      if (!hit) throw Error(`I can't read “${s[0]}”.`);
    }
    if (!toks.length) throw Error('Type a formula.');
    let i = 0;
    const is = k => i < toks.length && toks[i].k === k;
    const left = (op, sub) => () => { let a = sub(); while (is(op)) { i++; a = { op, a, b: sub() }; } return a; };
    function atom() {
      if (i >= toks.length) throw Error('The formula stops too early.');
      const t = toks[i++];
      if (t.k === 'not') return { op: 'not', a: atom() };
      if (t.k === 'var') return { op: 'var', name: t.v };
      if (t.k === 'T' || t.k === 'F') return { op: 'const', v: t.k === 'T' };
      if (t.k === '(') { const e = iff(); if (!is(')')) throw Error('A bracket is not closed.'); i++; return e; }
      throw Error(`Unexpected “${t.v}”.`);
    }
    const and = left('and', atom), xor = left('xor', and), or = left('or', xor);
    function imp() { const a = or(); if (is('imp')) { i++; return { op: 'imp', a, b: imp() }; } return a; }
    const iff = left('iff', imp);
    const e = iff();
    if (i < toks.length) throw Error(`Unexpected “${toks[i].v}”.`);
    return e;
  }
  function variables(e, set = new Set()) {
    if (e.op === 'var') set.add(e.name);
    if (e.a) variables(e.a, set); if (e.b) variables(e.b, set);
    return [...set].sort();
  }
  function evaluate(e, a) {
    switch (e.op) {
      case 'var': return !!a[e.name];
      case 'const': return e.v;
      case 'not': return !evaluate(e.a, a);
      case 'and': return evaluate(e.a, a) && evaluate(e.b, a);
      case 'or': return evaluate(e.a, a) || evaluate(e.b, a);
      case 'xor': return evaluate(e.a, a) !== evaluate(e.b, a);
      case 'imp': return !evaluate(e.a, a) || evaluate(e.b, a);
      case 'iff': return evaluate(e.a, a) === evaluate(e.b, a);
    }
  }


  /* ---------- filling one square ----------
   * Edges of a square: 0 left, 1 top, 2 right, 3 bottom. The strip is as wide as a square. It enters by an edge
   * and either runs straight across, or turns on a diagonal and leaves by a neighbouring edge. At an edge it may
   * be folded back into the square. A view is the visible side in the quarter next to each edge.
   * plan(entry, exit, goal, side) finds the cheapest way to leave the goal in view, by breadth-first search.
   * (Under these rules a finished square is always of one colour; both colours can always be reached.) */
  const TRUE = '1111', FALSE = '0000';
  const plans = new Map();
  function plan(entry, exit, goal, side) { // -> [plan leaving with side 0, plan leaving with side 1]; exit -1: the strip ends here
    const k = [entry, exit, goal, side].join(); if (plans.has(k)) return plans.get(k);
    const out = [null, null], seen = new Map(), queue = [[]]; // buckets by cost = passes + folds
    queue[0].push({ e: entry, s: side, v: '....', ops: [] });
    for (let c = 0; c < queue.length && c < 40; c++) for (const q of queue[c] || []) {
      const id = `${q.e}${q.s}${q.v}`; if (seen.has(id)) continue; seen.set(id, 1);
      for (const turn of [0, 1, 3]) {     // straight, or leave by edge e+1 or e+3
        const x = (q.e + (turn || 2)) % 4, s = turn ? 1 - q.s : q.s, v = [...q.v];
        if (turn) v[q.e] = v[x] = String(s); else v.fill(String(s));
        const n = { v: v.join(''), ops: [...q.ops, turn] }, cost = c + (turn ? 2 : 1);
        if (n.v === goal && (exit < 0 || x === exit) && (!out[s] || cost < out[s].cost)) out[s] = { ops: n.ops, cost };
        (queue[cost + 1] = queue[cost + 1] || []).push({ e: x, s: 1 - s, v: n.v, ops: n.ops });
      }
      if (out[0] && out[1] && c > Math.max(out[0].cost, out[1].cost)) { plans.set(k, out); return out; }
    }
    plans.set(k, out); return out;
  }

  /* ---------- compiler ---------- */
  function compile(src, opt = {}) {
    const ast = parse(src), vars = variables(ast), n = vars.length, gray = opt.order === 'gray';
    if (n > MAX_VARS) throw Error(`This mosaic would need 2^${n} squares; the limit is ${MAX_VARS} variables.`);
    const rv = vars.slice(0, n >> 1), cv = vars.slice(n >> 1), code = i => gray ? i ^ (i >> 1) : i;
    const line = V => Array.from({ length: 2 ** V.length }, (_, i) => Object.fromEntries(V.map((v, j) => [v, !(code(i) >> (V.length - 1 - j) & 1)])));
    const rows = line(rv), cols = line(cv), table = rows.map(r => cols.map(c => evaluate(ast, { ...r, ...c })));
    // the strip goes along one row and back along the next
    const cells = []; rows.forEach((_, r) => { for (let i = 0; i < cols.length; i++) cells.push({ r, c: r % 2 ? cols.length - 1 - i : i }); });
    const edge = (a, b) => b.c > a.c ? 2 : b.c < a.c ? 0 : 3;
    cells.forEach((q, i) => { const p = cells[i - 1], x = cells[i + 1]; q.entry = p ? (edge(p, q) + 2) % 4 : 0; q.exit = x ? edge(q, x) : -1; q.on = table[q.r][q.c]; q.goal = q.on ? TRUE : FALSE; });
    // shortest strip overall: dynamic programming on the side that is up between squares
    let best = [{ cost: 0, back: null }, { cost: 0, back: null }];
    for (const q of cells) {
      const next = [null, null];
      best.forEach((b, s) => { if (b) plan(q.entry, q.exit, q.goal, s).forEach((p, o) => { if (p && (!next[o] || b.cost + p.cost < next[o].cost)) next[o] = { cost: b.cost + p.cost, back: b, p, s }; }); });
      best = next;
    }
    let b = !best[1] || (best[0] && best[0].cost <= best[1].cost) ? best[0] : best[1]; const seq = []; let start = 0;
    for (; b.back; b = b.back) { seq.unshift(b.p.ops); start = b.s; }
    cells.forEach((q, i) => q.ops = seq[i]);
    return { src, ast, vars, rowVars: rv, colVars: cv, rows, cols, table, cells, start, order: gray ? 'gray' : 'plain', ...fold(cells, start) };
  }

  /* ---------- folded geometry ----------
   * Paper: t along the strip, y in [0,1] across it. Each pass through a square uses one unit of length.
   * Facets come in stacking order: every one lies on top of the earlier ones it meets. */
  const DIR = [[-1, 0], [0, -1], [1, 0], [0, 1]]; // outwards through each edge, y down
  function fold(cells, start) {
    const facets = [], folds = []; let t = 0, n = [0, start ? -1 : 1]; // the side that is up decides the handedness
    cells.forEach((q, ci) => {
      let e = q.entry, d = DIR[(e + 2) % 4]; const cx = q.c + .5, cy = q.r + .5;
      if (!ci) { n = start ? [d[1], -d[0]] : [-d[1], d[0]]; }
      q.ops.forEach((turn, i) => {
        const x = (e + (turn || 2)) % 4, t0 = t, at = (d, n) => ([a, y]) => [cx + d[0] * (a - t0 - .5) + n[0] * (y - .5), cy + d[1] * (a - t0 - .5) + n[1] * (y - .5)];
        const side = () => d[0] * n[1] - d[1] * n[0] > 0 ? 0 : 1, put = (p, f) => facets.push({ p, q: p.map(f), side: side(), cell: ci });
        if (!turn) put([[t, 0], [t + 1, 0], [t + 1, 1], [t, 1]], at(d, n));
        else {
          const d2 = DIR[x], up = (d[0] + d2[0]) * n[0] + (d[1] + d2[1]) * n[1] > 0; // crease from the near edge at y=0 or at y=1
          put(up ? [[t, 0], [t + 1, 1], [t, 1]] : [[t, 0], [t + 1, 0], [t, 1]], at(d, n));
          folds.push({ kind: 'turn', p: up ? [[t, 0], [t + 1, 1]] : [[t + 1, 0], [t, 1]], q: null, cell: ci, after: facets.length, front: side() === 0, d, d2 });
          folds[folds.length - 1].q = folds[folds.length - 1].p.map(at(d, n));
          const m = [d[0] + d2[0], d[1] + d2[1]], k = m[0] * n[0] + m[1] * n[1]; n = [m[0] * k - n[0], m[1] * k - n[1]]; d = d2;
          put(up ? [[t, 0], [t + 1, 0], [t + 1, 1]] : [[t + 1, 0], [t + 1, 1], [t, 1]], at(d, n));
        }
        t++; e = x;
        if (i < q.ops.length - 1) { const p = [[t, 0], [t, 1]]; folds.push({ kind: 'back', p, q: p.map(at(d, n)), cell: ci, after: facets.length, front: side() === 0, d, d2: [-d[0], -d[1]] }); d = [-d[0], -d[1]]; }
      });
    });
    folds.forEach(f => f.mv = f.front ? 'V' : 'M');
    return { facets, folds, length: t };
  }
  const inside = (P, x) => { let s = 0; return P.every((a, i) => { const b = P[(i + 1) % P.length], c = (b[0] - a[0]) * (x[1] - a[1]) - (b[1] - a[1]) * (x[0] - a[0]); if (Math.abs(c) < 1e-9) return true; if (!s) s = Math.sign(c); return Math.sign(c) === s; }); };
  function seen(m, x) { for (let i = m.facets.length; i--;) if (inside(m.facets[i].q, x)) return m.facets[i].side; return null; } // side visible at a point
  function value(m, a) {
    const f = (L, V) => L.findIndex(l => V.every(v => l[v] === !!a[v])), r = f(m.rows, m.rowVars), c = f(m.cols, m.colVars), g = [[.1, .45], [.45, .1], [.9, .55], [.55, .9]].map(([x, y]) => seen(m, [c + x, r + y])).join('');
    return g === TRUE ? true : g === FALSE ? false : null;
  }

  /* ---------- drawing ---------- */
  const PAPER = { front: '#ffffff', back: '#1b1a2e', edge: '#1b1a2e', seam: '#8f8a86', ink: '#1b1a2e', mark: '#ffb400', mountain: '#d22b1f', valley: '#2359c4' };
  const r2 = x => +x.toFixed(2), xml = s => s.replace(/&/g, '&amp;').replace(/</g, '&lt;');
  const svg = (w, h, s) => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${r2(w)} ${r2(h)}" width="${r2(w)}" height="${r2(h)}" font-family="'Zen Kaku Gothic New',Arial,sans-serif">${s}</svg>`;
  const shape = (f, X, Y, c, w) => `<path d="M${f.q.map(p => r2(X(p[0])) + ' ' + r2(Y(p[1]))).join('L')}z" fill="${f.side ? c.back : c.front}" stroke="${c.seam}" stroke-width="${w}" stroke-linejoin="round"/>`;
  /* o.mark: an assignment to frame. o.labels: false hides the margins. */
  function svgMosaic(m, o = {}) {
    const c = { ...PAPER, ...o.colors }, R = m.rows.length, C = m.cols.length, lab = o.labels !== false, W = o.width || 700, H = o.height || 1e9;
    const depth = V => lab && V.length ? .22 + V.length * .34 : .08, ml = depth(m.rowVars), mt = depth(m.colVars), big = Math.max(1, Math.max(R, C) / 7), k = Math.min(W / (C + ml * big + .08), H / (R + mt * big + .08)), X = x => (x + ml * big) * k, Y = y => (y + mt * big) * k, sw = r2(Math.max(.4, Math.min(1, k / 60)));
    // hidden layers are skipped: only facets that show somewhere are drawn
    const top = []; m.cells.forEach((q, i) => { const F = m.facets.filter(f => f.cell === i), need = new Set(['.1,.45', '.45,.1', '.9,.55', '.55,.9']); for (let j = F.length; j-- && need.size;) { let hit = false; for (const s of [...need]) { const [x, y] = s.split(',').map(Number); if (inside(F[j].q, [q.c + x, q.r + y])) { need.delete(s); hit = true; } } if (hit) top.unshift(F[j]); } });
    let s = `<path d="M${r2(X(0) + k * .06)} ${r2(Y(0) + k * .08)}h${r2(C * k)}v${r2(R * k)}h${r2(-C * k)}z" fill="#000" opacity=".2"/>` + top.map(f => shape(f, X, Y, c, sw)).join('') + `<path d="M${r2(X(0))} ${r2(Y(0))}h${r2(C * k)}v${r2(R * k)}h${r2(-C * k)}z" fill="none" stroke="${c.edge}" stroke-width="${r2(sw * 1.6)}"/>`;
    if (lab) {                            // one line per variable, with a bar where it is true
      const fs = .27 * big * k, runs = (L, v, draw) => { for (let i = 0; i < L.length;) { let j = i; while (j < L.length && L[j][v] === L[i][v]) j++; if (L[i][v]) draw(i, j); i = j; } };
      m.colVars.forEach((v, j) => runs(m.cols, v, (a, b) => { const y = Y(0) - (m.colVars.length - j - .35) * .34 * big * k - .06 * k; s += `<path d="M${r2(X(a + .06))} ${r2(y)}H${r2(X(b - .06))}" stroke="${c.ink}" stroke-width="${r2(Math.max(1, .03 * big * k))}"/><text x="${r2(X((a + b) / 2))}" y="${r2(y - .06 * big * k)}" text-anchor="middle" font-size="${r2(fs)}" font-weight="700" fill="${c.ink}">${xml(v)}</text>`; }));
      m.rowVars.forEach((v, j) => runs(m.rows, v, (a, b) => { const x = X(0) - (m.rowVars.length - j - .35) * .34 * big * k - .06 * k; s += `<path d="M${r2(x)} ${r2(Y(a + .06))}V${r2(Y(b - .06))}" stroke="${c.ink}" stroke-width="${r2(Math.max(1, .03 * big * k))}"/><text x="${r2(x - .06 * big * k)}" y="${r2(Y((a + b) / 2) + fs * .35)}" text-anchor="end" font-size="${r2(fs)}" font-weight="700" fill="${c.ink}">${xml(v)}</text>`; }));
    }
    if (o.mark) { const f = (L, V) => L.findIndex(l => V.every(v => l[v] === !!o.mark[v])), r = f(m.rows, m.rowVars), q = f(m.cols, m.colVars); s += `<rect x="${r2(X(q) + 2)}" y="${r2(Y(r) + 2)}" width="${r2(k - 4)}" height="${r2(k - 4)}" fill="none" stroke="${c.mark}" stroke-width="${r2(Math.max(3, k * .07))}"/>`; }
    return svg(X(C) + .08 * k, Y(R) + .1 * k, s);
  }
  /* Always drawn from the white side. If m.start is 1, turn the strip over, top edge to bottom, before the first step. */
  function svgPattern(m, o = {}) {
    const c = { ...PAPER, ...o.colors }, W = o.width || 900, k = Math.max(16, Math.min(44, (W - 4) / Math.min(m.length, 24))), per = Math.floor((W - 4) / k), n = Math.ceil(m.length / per), pitch = k * 1.45; let s = '';
    for (let i = 0; i < n; i++) { const a = i * per, b = Math.min(m.length, a + per), y = i * pitch + 2; s += `<path d="M2 ${r2(y)}h${r2((b - a) * k)}M2 ${r2(y + k)}h${r2((b - a) * k)}" stroke="${c.ink}" stroke-width="1.4"/><rect x="2" y="${r2(y)}" width="${r2((b - a) * k)}" height="${r2(k)}" fill="${c.front}"/>`; for (const e of [a === 0 ? a : null, b === m.length ? b : null]) if (e !== null) s += `<path d="M${r2((e - a) * k + 2)} ${r2(y)}v${r2(k)}" stroke="${c.ink}" stroke-width="1.8"/>`; }
    const st = { M: `stroke="${c.mountain}" stroke-dasharray="7 2.5 1.5 2.5"`, V: `stroke="${c.valley}" stroke-dasharray="4.5 2.5"` };
    for (const f of m.folds) { const t = Math.min(f.p[0][0], f.p[1][0]), row = Math.floor(t / per + 1e-9), P = r => f.p.map(([x, y]) => r2((x - r * per) * k + 2) + ' ' + r2(r * pitch + 2 + y * k)).join('L'); s += `<path d="M${P(row)}" ${st[f.mv]} stroke-width="1.7"/>`; if (f.kind === 'back' && t % per === 0) s += `<path d="M${P(row - 1)}" ${st[f.mv]} stroke-width="1.7"/>`; }
    return svg(W, n * pitch - pitch + k + 4, s);
  }
  /* i-th step, i = m.folds.length for the finished model. Every fold brings the free end over, on top. */
  function svgStep(m, i, o = {}) {
    const c = { ...PAPER, ...o.colors }, size = o.size || 200, R = m.rows.length, C = m.cols.length, f = m.folds[i], span = Math.min(4.4, Math.max(R, C) + 1.6), k = size / span;
    const q = f ? m.cells[f.cell] : { r: (R - 1) / 2, c: (C - 1) / 2 }, whole = Math.max(R, C) + 1.6 <= 4.4, ox = whole ? (span - C) / 2 : span / 2 - q.c - .5, oy = whole ? (span - R) / 2 : span / 2 - q.r - .5;
    const X = x => (x + ox) * k, Y = y => (y + oy) * k; let s = `<path d="M${r2(X(0))} ${r2(Y(0))}h${r2(C * k)}v${r2(R * k)}h${r2(-C * k)}z" fill="none" stroke="${c.ink}" stroke-dasharray="2 4" opacity=".5"/>`;
    const F = m.facets.slice(0, f ? f.after : m.facets.length), vis = p => p.q.some(z => X(z[0]) > -k && X(z[0]) < size + k && Y(z[1]) > -k && Y(z[1]) < size + k);
    F.forEach(p => { if (vis(p)) s += shape(p, X, Y, c, 1); });
    if (f) {                              // the rest of the strip still runs straight on
      const last = F[F.length - 1], used = f.kind === 'turn' ? Math.floor(Math.min(f.p[0][0], f.p[1][0]) + 1e-9) : f.p[0][0], rest = Math.min(m.length - used, 1.75 + (f.kind === 'turn' ? .5 : 0)), a = f.kind === 'turn' ? null : f.q;
      const n = [-f.d[1], f.d[0]], base = f.kind === 'turn' ? [(f.q[0][0] + f.q[1][0]) / 2 - f.d[0] * .5, (f.q[0][1] + f.q[1][1]) / 2 - f.d[1] * .5] : [(a[0][0] + a[1][0]) / 2, (a[0][1] + a[1][1]) / 2];
      const p = [[0, -.5], [rest, -.5], [rest, .5], [0, .5]].map(([u, v]) => [base[0] + f.d[0] * u + n[0] * v, base[1] + f.d[1] * u + n[1] * v]);
      s += shape({ q: p, side: f.front ? 0 : 1 }, X, Y, c, 1);
      s += `<path d="M${f.q.map(z => r2(X(z[0])) + ' ' + r2(Y(z[1]))).join('L')}" stroke="${f.front ? c.valley : '#8fc1ff'}" stroke-width="2.4" stroke-dasharray="6 3"/>`;
      const h = [(f.q[0][0] + f.q[1][0]) / 2, (f.q[0][1] + f.q[1][1]) / 2], l = .62, g = f.kind === 'turn' ? [(f.d[0] + f.d2[0]) * .7, (f.d[1] + f.d2[1]) * .7] : [n[0] * .55, n[1] * .55];
      const A = [X(h[0] + f.d[0] * l), Y(h[1] + f.d[1] * l)], B = [X(h[0] + f.d2[0] * l), Y(h[1] + f.d2[1] * l)], G = [X(h[0] + g[0]), Y(h[1] + g[1])], e = Math.atan2(B[1] - G[1], B[0] - G[0]), T = (u, v) => r2(B[0] + u * Math.cos(e) - v * Math.sin(e)) + ' ' + r2(B[1] + u * Math.sin(e) + v * Math.cos(e));
      s += `<path d="M${r2(A[0])} ${r2(A[1])}Q${r2(G[0])} ${r2(G[1])} ${T(-6, 0)}" fill="none" stroke="#fff" stroke-width="5"/><path d="M${r2(A[0])} ${r2(A[1])}Q${r2(G[0])} ${r2(G[1])} ${T(-6, 0)}" fill="none" stroke="${c.mountain}" stroke-width="2.4"/><path d="M${T(4, 0)}L${T(-8, 6)}L${T(-8, -6)}z" fill="${c.mountain}" stroke="#fff" stroke-width=".8"/>`;
    }
    return svg(size, size, s);
  }
  const NAMES = { '-1,0': 'left', '1,0': 'right', '0,-1': 'up', '0,1': 'down' };
  function stepText(m, i) {
    const f = m.folds[i]; if (!f) return 'The mosaic is finished.';
    const q = m.cells[f.cell], first = !i || m.folds[i - 1].cell !== f.cell;
    return (first ? `Row ${q.r + 1}, square ${q.c + 1}. ` : '') + (f.kind === 'back' ? 'Fold straight back.' : `Turn the strip ${NAMES[f.d2.join()]}.`);
  }
  function paperText(m) { return `One uncut strip, 1 × ${m.length}, starting ${m.start ? 'coloured' : 'white'} side up, for ${m.cells.length} square${m.cells.length > 1 ? 's' : ''}. ${m.folds.length} folds, all straight across or at 45°.`; }
  function svgDiagram(m, o = {}) {
    const W = o.width || 900, cols = 4, cell = (W - 24) / cols, size = Math.round(cell - 16), c = { ...PAPER, ...o.colors }, put = (s, x, y) => s.replace('<svg ', `<svg x="${r2(x)}" y="${r2(y)}" `), P = svgPattern(m, { ...o, width: W - 24 }), ph = +/height="([\d.]+)"/.exec(P)[1], n = m.folds.length + 1, y0 = 92 + ph, H = y0 + Math.ceil(n / cols) * (size + 44);
    let s = `<rect width="${W}" height="${r2(H)}" fill="#f1ece4"/><text x="12" y="34" font-size="24" font-weight="700" fill="${c.ink}">${xml(m.src)}</text><text x="12" y="58" font-size="13" fill="${c.ink}">${xml(paperText(m) + ` Pattern seen from the white side${m.start ? ': turn it over before step 1.' : '.'}`)}</text>` + put(P, 12, 72);
    for (let i = 0; i < n; i++) { const x = 12 + i % cols * cell, y = y0 + Math.floor(i / cols) * (size + 44); s += put(svgStep(m, i, { ...o, size }), x, y) + `<text x="${r2(x)}" y="${r2(y + size + 16)}" font-size="12.5" fill="${c.ink}">${i + 1}. ${xml(stepText(m, i))}</text>`; }
    return svg(W, H, s);
  }
  /* FOLD format: frame 0 crease pattern, frame 1 folded state. Faces are listed from the bottom layer up. */
  function toFOLD(m) {
    const P = [], Q = [], M = new Map(), E = new Map(), id = (p, q) => { const k = p.join(); if (!M.has(k)) { M.set(k, P.length); P.push([p[0], -p[1]]); Q.push([q[0], -q[1]]); } return M.get(k); };
    const F = m.facets.map(f => f.p.map((p, i) => id(p, f.q[i])).reverse()), mv = new Map(m.folds.map(f => [f.p.map(p => M.get(p.join())).sort((a, b) => a - b).join(), f.mv]));
    F.forEach(f => f.forEach((a, i) => { const k = [a, f[(i + 1) % f.length]].sort((x, y) => x - y).join(); E.set(k, (E.get(k) || 0) + 1); }));
    const K = [...E.keys()], A = K.map(k => E.get(k) === 1 ? 'B' : mv.get(k) || 'F');
    return { file_spec: 1.1, file_creator: 'mosaic.js', frame_title: m.src, frame_classes: ['creasePattern'], vertices_coords: P, edges_vertices: K.map(k => k.split(',').map(Number)), edges_assignment: A, edges_foldAngle: A.map(x => ({ M: -180, V: 180, F: 0, B: null })[x]), faces_vertices: F, 'mosaic:faces_layer': F.map((_, i) => i),
      file_frames: [{ frame_classes: ['foldedForm'], frame_inherit: true, frame_parent: 0, vertices_coords: Q }] };
  }

  const api = { parse, variables, evaluate, compile, value, seen, svgMosaic, svgPattern, svgStep, stepText, svgDiagram, paperText, toFOLD, PAPER };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.Mosaic = api;
  if (typeof require !== 'undefined' && typeof module !== 'undefined' && require.main === module) {
    const fs = require('fs'), args = process.argv.slice(2), src = args.find(x => !x.startsWith('--'));
    if (!src) { console.log('node mosaic.js "(x | y) & (!x | z)" [--gray]'); process.exit(1); }
    const m = compile(src, { order: args.includes('--gray') ? 'gray' : 'plain' });
    fs.writeFileSync('mosaic.svg', svgMosaic(m)); fs.writeFileSync('mosaic-pattern.svg', svgPattern(m)); fs.writeFileSync('mosaic-diagram.svg', svgDiagram(m)); fs.writeFileSync('mosaic.fold', JSON.stringify(toFOLD(m)));
    console.log(paperText(m) + '\nWrote mosaic.svg, mosaic-pattern.svg, mosaic-diagram.svg and mosaic.fold');
  }
})(typeof self !== 'undefined' ? self : this);
