/* tessera.js - propositional formula -> a tile of creases that tessellates exactly when the formula is true.
 *
 * The tile is a rectangle of paper. Upright creases carry literals: fold them if true, leave them flat if false.
 * Two creases cross the tile. They turn at every folded upright crease and run straight over the others.
 * They leave the tile at the height where they entered it if and only if the formula is true. Only then can
 * copies be laid side by side on one uncut sheet; otherwise creases stop dead at the seams, and it cannot fold.
 *
 *   const t = Tessera.compile('x & y');
 *   Tessera.tessellates(t, {x:true, y:true})          // read from the creases
 *   Tessera.svgSheet(t, a), svgTile(t, a), svgFolded(t, a), steps(t, a), toFOLD(t, a)
 *
 * Command line:  node tessera.js "x & y" x=1 y=1 [--reduced]
 */
(function (root) {
  'use strict';
  const MAX_STROKES = 400, NEAR = 0.3, FAR = 0.42;   // smallest gaps between crossing creases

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

  /* ---------- formula -> strokes ----------
   * A stroke {S, g, len}: S is a bitmask of variables. It counts g * (-1)^(number of true variables in S) * len.
   * Writing e = +1 for false and -1 for true, the strokes of a formula add up to e(formula). */
  const pop = n => { let c = 0; while (n) { n &= n - 1; c++; } return c; };
  const neg = A => A.map(s => ({ ...s, g: -s.g }));
  const scale = (A, k) => A.map(s => ({ ...s, len: s.len * k }));
  const rev = A => A.slice().reverse();
  function merge(A) {
    const out = [];
    for (const s of A) {
      const p = out[out.length - 1];
      if (p && p.S === s.S && p.g === s.g) p.len += s.len; else out.push({ ...s });
    }
    return out;
  }
  // number of surplus letters on the creases, then number of creases
  function cost(A) {
    let c = 0, S = 0, g = 1;
    for (const s of A) {
      const k = pop(S ^ s.S);
      if (k > 1) c += 100 * (k - 1);
      if (k || g !== s.g) c++;
      S = s.S; g = s.g;
    }
    return c;
  }
  function product(A, B, flip) {          // B is copied into every stroke of A, there and back
    const out = [];
    A.forEach((a, i) => {
      const inner = (i % 2 === 1) !== flip ? rev(B) : B;
      for (const b of inner) out.push({ S: a.S ^ b.S, g: a.g * b.g, len: a.len * b.len });
    });
    return out;
  }
  function guard(n) {
    if (n > MAX_STROKES) throw Error('This tile would need more than ' + MAX_STROKES + ' columns. Try the reduced tile or a shorter formula.');
  }
  function best(list) { let b = null, c = Infinity; for (const f of list) { const A = merge(f()), k = cost(A); if (k < c) { c = k; b = A; } } return b; }
  function products(A, B) {
    const o = [];
    for (const flip of [false, true]) for (const r of [false, true]) {
      o.push(() => product(r ? rev(A) : A, B, flip), () => product(r ? rev(B) : B, A, flip));
    }
    return o;
  }
  function conj(A, B) {                   // e(a and b) = (1 + A - AB + B) / 2
    guard((A.length + 1) * (B.length + 1));
    const opts = [], one = [{ S: 0, g: 1, len: 1 }];
    const big = A.length * B.length > 600;
    for (const P of products(A, B)) for (const a of big ? [A] : [A, rev(A)]) for (const b of big ? [B] : [B, rev(B)]) {
      opts.push(() => scale([...one, ...a, ...neg(P()), ...b], 0.5));
      if (big && opts.length >= 4) return best(opts);
    }
    return best(opts);
  }
  function strokes(e, ix) {
    switch (e.op) {
      case 'var': return [{ S: 1 << ix[e.name], g: 1, len: 1 }];
      case 'const': return [{ S: 0, g: e.v ? -1 : 1, len: 1 }];
      case 'not': return neg(strokes(e.a, ix));
      case 'and': return conj(strokes(e.a, ix), strokes(e.b, ix));
      case 'or': return neg(conj(neg(strokes(e.a, ix)), neg(strokes(e.b, ix))));
      case 'imp': return neg(conj(strokes(e.a, ix), neg(strokes(e.b, ix))));
      case 'xor': case 'iff': {
        const A = strokes(e.a, ix), B = strokes(e.b, ix);
        guard(A.length * B.length);
        const P = best(products(A, B));
        return e.op === 'xor' ? P : neg(P);
      }
    }
  }
  function spectrum(e, vars) {            // the same sum with like strokes gathered (Walsh-Fourier)
    const n = vars.length;
    if (n > 12) throw Error('The reduced tile is limited to 12 variables.');
    const f = new Float64Array(1 << n);
    for (let m = 0; m < f.length; m++) {
      const a = {}; vars.forEach((v, i) => a[v] = !!(m >> i & 1));
      f[m] = evaluate(e, a) ? -1 : 1;
    }
    for (let h = 1; h < f.length; h *= 2) for (let i = 0; i < f.length; i += 2 * h) for (let j = i; j < i + h; j++) {
      const p = f[j], q = f[j + h]; f[j] = p + q; f[j + h] = p - q;
    }
    let todo = [];
    f.forEach((c, S) => { if (c) todo.push({ S, g: Math.sign(c), len: Math.abs(c) / f.length }); });
    guard(todo.length);
    const out = []; let S = 0, g = 1;
    while (todo.length) {                 // nearest neighbour keeps the crease labels short
      let k = 0, c = Infinity;
      todo.forEach((s, i) => { const d = 4 * pop(S ^ s.S) + (g !== s.g) + s.S * 1e-6; if (d < c) { c = d; k = i; } });
      const [s] = todo.splice(k, 1); out.push(s); S = s.S; g = s.g;
    }
    return out;
  }

  /* ---------- the tile ----------
   * The strokes, with a constant stroke of 1 shared between both ends, add up to 0 (true) or 2 (false).
   * w(x), the running total, is also where the paper at x lands once the upright creases are folded.
   * Crossing creases: y = yA + t w(x) and y = yB - t w(x), with t the tangent of the slant. y points down. */
  function compile(src, opt = {}) {
    const ast = parse(src), vars = variables(ast), ix = Object.fromEntries(vars.map((v, i) => [v, i]));
    if (vars.length > 10) throw Error('This tile is limited to 10 variables.');
    const end = { S: 0, g: 1, len: .5 }, body = opt.reduced ? spectrum(ast, vars) : strokes(ast, ix), list = merge([end, ...body, end]);
    guard(list.length);
    const creases = []; let x = 0;
    list.forEach((s, i) => { x += s.len; const n = list[i + 1]; if (n) { const d = s.S ^ n.S, c = { x, vars: vars.filter((_, k) => d >> k & 1), flip: s.g !== n.g }; c.label = label(c); creases.push(c); } });
    let lo = 0, hi = 0;                   // range of w over all assignments: the tile must not depend on the assignment
    for (let m = 0; m < 1 << vars.length; m++) { let w = 0; for (const s of list) { w += s.g * (pop(s.S & m) % 2 ? -1 : 1) * s.len; lo = Math.min(lo, w); hi = Math.max(hi, w); } }
    const petals = opt.petals || 6, slant = Math.PI / 2 / petals, t = Math.tan(slant);
    const yA = FAR / 2 - t * lo, yB = yA + 2 * t * hi + NEAR, H = 2 * t * (hi - lo) + NEAR + FAR;
    return { src, ast, vars, strokes: list, creases, W: x, H, lo, hi, t, slant, petals, yA, yB, reduced: !!opt.reduced };
  }
  const label = c => !c.vars.length ? '•' : (c.flip ? '¬' : '') + (c.vars.length > 1 && c.flip ? '(' + c.vars.join('⊕') + ')' : c.vars.join('⊕'));
  const isFolded = (c, a) => c.vars.reduce((p, v) => p !== !!a[v], c.flip);
  /* Columns between folded upright creases, over n copies side by side: [{x0, x1, w0, w1}]. */
  function columns(T, a, n = 1) {
    const X = [0]; for (let i = 0; i < n; i++) for (const c of T.creases) if (isFolded(c, a)) X.push(i * T.W + c.x); X.push(n * T.W);
    let w = 0; return X.slice(1).map((x1, k) => { const x0 = X[k], w0 = w; w += (k % 2 ? -1 : 1) * (x1 - x0); return { x0, x1, w0, w1: w }; });
  }
  /* Where each crossing crease enters and leaves one tile. dir is its slope there. */
  function ends(T, a) { const C = columns(T, a), w = C[C.length - 1].w1, s = C.length % 2 ? 1 : -1; return [{ enter: T.yA, leave: T.yA + T.t * w, slopeIn: 1, slopeOut: s }, { enter: T.yB, leave: T.yB - T.t * w, slopeIn: -1, slopeOut: -s }]; }
  function tessellates(T, a) { return ends(T, a).every(e => Math.abs(e.enter - e.leave) < 1e-9 && e.slopeIn === e.slopeOut); }

  /* ---------- folding ----------
   * First the upright creases, as an accordion; then the crossing creases one by one, through all the layers.
   * Every fold brings the rest of the paper on top. A single tile, or a column of them, always folds. */
  function fold(T, a, n = 1, rows = T.petals) {
    if (n > 1 && !tessellates(T, a)) throw Error('These tiles do not fit side by side.');
    const C = columns(T, a, n), K = C.length, L = []; for (let r = 0; r < rows; r++) L.push({ y: r * T.H + T.yA, s: 1 }, { y: r * T.H + T.yB, s: -1 });
    const line = j => w => L[j].y + L[j].s * T.t * w, top = () => 0, bottom = () => rows * T.H, facets = [];
    const refl = L.map(l => { const d = [Math.cos(T.slant), l.s * Math.sin(T.slant)]; return p => { const x = p[0], y = p[1] - l.y, k = 2 * (x * d[0] + y * d[1]); return [k * d[0] - x, k * d[1] - y + l.y]; }; });
    for (let j = 0; j <= L.length; j++) {
      const f = j ? line(j - 1) : top, g = j < L.length ? line(j) : bottom, move = p => { for (let i = j; i--;) p = refl[i](p); return p; };
      const band = C.map((c, k) => { const q = [[c.w0, f(c.w0)], [c.w1, f(c.w1)], [c.w1, g(c.w1)], [c.w0, g(c.w0)]]; return { row: j, col: k, p: q.map(([, y], i) => [i === 1 || i === 2 ? c.x1 : c.x0, y]), q: q.map(move), front: (j + k) % 2 === 0 }; });
      facets.push(...(j % 2 ? band.reverse() : band));   // bottom layer first
    }
    return { facets, columns: C, lines: L, rows, n };
  }
  /* Creases of n x rows copies, each drawn on its own as printed on the tile. mv: V or M seen from the front. */
  function tileCreases(T, a) {
    const C = columns(T, a), out = [], L = [{ y: T.yA, s: 1 }, { y: T.yB, s: -1 }];
    C.slice(0, -1).forEach((c, k) => out.push({ kind: 'upright', mv: k % 2 ? 'M' : 'V', p: [[c.x1, 0], [c.x1, T.H]] }));
    L.forEach((l, j) => C.forEach((c, k) => out.push({ kind: 'crossing', line: j, mv: (j + k) % 2 ? 'M' : 'V', p: [[c.x0, l.y + l.s * T.t * c.w0], [c.x1, l.y + l.s * T.t * c.w1]] })));
    return out;
  }

  /* ---------- drawing ---------- */
  const PAPER = { front: '#0b3c49', back: '#fdf6e9', edge: '#06282b', seam: '#ffffff', ink: '#06282b', broken: '#ff3b2f', mountain: '#d22b1f', valley: '#1f58c7', flat: '#9aa5a8' };
  const r2 = x => +x.toFixed(2), xml = s => s.replace(/&/g, '&amp;').replace(/</g, '&lt;');
  const svg = (w, h, s) => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${r2(w)} ${r2(h)}" width="${r2(w)}" height="${r2(h)}" font-family="'Zen Kaku Gothic New',Arial,sans-serif">${s}</svg>`;
  const poly = (P, X, Y) => 'M' + P.map(p => r2(X(p[0])) + ' ' + r2(Y(p[1]))).join('L') + 'z';
  const ink = c => ({ M: `stroke="${c.mountain}" stroke-dasharray="8 2.5 1.5 2.5"`, V: `stroke="${c.valley}" stroke-dasharray="5 2.5"` });
  /* Copies of the tile side by side. o.creases: draw creases instead of the two colours the paper will show. */
  function svgSheet(T, a, o = {}) {
    const c = { ...PAPER, ...o.colors }, n = o.cols || 3, rows = o.rows || 3, pad = o.pad == null ? 8 : o.pad, k = ((o.width || 800) - 2 * pad) / (n * T.W), F = fold(T, a, 1, 1).facets, ok = tessellates(T, a), E = ends(T, a), I = ink(c); let s = '', marks = '';
    const lw = r2(Math.max(.4, Math.min(1.6, k * .022)));
    const C = tileCreases(T, a);
    for (let r = 0; r < rows; r++) for (let i = 0; i < n; i++) {
      const X = x => pad + (x + i * T.W) * k, Y = y => pad + (y + r * T.H) * k;
      if (o.creases) for (const m of C) s += `<path d="M${r2(X(m.p[0][0]))} ${r2(Y(m.p[0][1]))}L${r2(X(m.p[1][0]))} ${r2(Y(m.p[1][1]))}" ${I[m.mv]} stroke-width="${r2(lw * 1.6)}"/>`;
      else for (const f of F) { const P = poly(f.p, X, Y); s += `<path d="${P}" fill="${f.front ? c.front : c.back}" stroke="${f.front ? c.front : c.back}" stroke-width=".6"/>`; }
      if (!ok && i) for (const e of E) for (const y of [e.enter, e.leave]) marks += `<circle cx="${r2(X(0))}" cy="${r2(Y(y))}" r="${r2(Math.max(2.5, k * .075))}" fill="${c.broken}"/>`;
    }
    const w = n * T.W * k, h = rows * T.H * k; let g = '', q = '';
    if (o.seams !== false) { for (let i = 1; i < n; i++) g += `M${r2(pad + i * T.W * k)} ${pad}v${r2(h)}`; for (let r = 1; r < rows; r++) q += `M${pad} ${r2(pad + r * T.H * k)}h${r2(w)}`; }
    const dots = `stroke="${c.flat}" stroke-width="1" stroke-dasharray="2 5" fill="none"`;
    s = (o.creases ? `<rect x="${pad}" y="${pad}" width="${r2(w)}" height="${r2(h)}" fill="#fff"/>` : '') + s + `<path d="${q}" ${dots}/><path d="${g}" ${ok ? dots : `stroke="${c.broken}" stroke-width="2" fill="none"`}/>` + marks + `<rect x="${pad}" y="${pad}" width="${r2(w)}" height="${r2(h)}" fill="none" stroke="${c.edge}" stroke-width="1.6"/>`;
    return svg(w + 2 * pad, h + 2 * pad, s);
  }
  /* One tile with its labels and creases. */
  function svgTile(T, a, o = {}) {
    const c = { ...PAPER, ...o.colors }, W = o.width || 700, pad = 14, k = Math.min((W - 2 * pad) / T.W, 170), I = ink(c), X = x => pad + x * k, Y = y => 30 + y * k, E = ends(T, a), ok = tessellates(T, a); let s = `<rect x="${pad}" y="30" width="${r2(T.W * k)}" height="${r2(T.H * k)}" fill="#fff" stroke="${c.ink}" stroke-width="1.6"/>`;
    const small = Math.min(...T.strokes.map(q => q.len)) * k, fs = Math.min(16, Math.max(9, small * .75));
    for (const q of T.creases) { const on = isFolded(q, a); if (!on) s += `<path d="M${r2(X(q.x))} 30V${r2(Y(T.H))}" stroke="${c.flat}" stroke-width="1"/>`; s += `<text x="${r2(X(q.x))}" y="21" text-anchor="middle" font-size="${r2(fs)}" font-weight="${on ? 700 : 400}" fill="${c.ink}" opacity="${on ? 1 : .6}">${xml(q.label)}</text>`; }
    for (const m of tileCreases(T, a)) s += `<path d="M${r2(X(m.p[0][0]))} ${r2(Y(m.p[0][1]))}L${r2(X(m.p[1][0]))} ${r2(Y(m.p[1][1]))}" ${I[m.mv]} stroke-width="2.2"/>`;
    for (const e of E) for (const [x, y] of [[0, e.enter], [T.W, e.leave]]) s += `<circle cx="${r2(X(x))}" cy="${r2(Y(y))}" r="6" fill="${ok ? c.valley : c.broken}" stroke="#fff" stroke-width="1.5"/>`;
    return svg(T.W * k + 2 * pad, T.H * k + 44, s);
  }
  function drawFacets(F, o, extra) {
    const c = { ...PAPER, ...o.colors }; let b = [1 / 0, 1 / 0, -1 / 0, -1 / 0]; for (const f of [...F, ...(extra || [])]) for (const [x, y] of f.q) b = [Math.min(b[0], x), Math.min(b[1], y), Math.max(b[2], x), Math.max(b[3], y)];
    const pad = .15, k = Math.min((o.width || 500) / (b[2] - b[0] + 2 * pad), (o.height || 1e9) / (b[3] - b[1] + 2 * pad)), X = x => (x - b[0] + pad) * k, Y = y => (y - b[1] + pad) * k, lw = r2(Math.max(.5, Math.min(1.5, k * .014)));
    let s = ''; for (const f of F) s += `<path d="${poly(f.q, X, Y)}" fill="${f.front ? c.front : c.back}" stroke="${f.front ? '#5f8791' : c.edge}" stroke-width="${lw}" stroke-linejoin="round"/>`;
    return svg((b[2] - b[0] + 2 * pad) * k, (b[3] - b[1] + 2 * pad) * k, s);
  }
  /* The sheet folded flat. With as many rows as petals it closes into a rosette. */
  function svgFolded(T, a, o = {}) { const n = o.cols || (tessellates(T, a) ? 3 : 1); return drawFacets(fold(T, a, n, o.rows || T.petals).facets, o); }
  /* [{svg, text}] for a sheet of n x petals tiles. */
  function steps(T, a, o = {}) {
    const n = o.cols || 3, w = o.width || 260, out = [], ok = tessellates(T, a), up = T.creases.filter(c => isFolded(c, a)).length;
    out.push({ svg: svgSheet(T, a, { ...o, cols: n, rows: T.petals, width: w, creases: true }), text: `Mark ${n} × ${T.petals} copies of the tile on one sheet.` });
    if (!ok) { out[0].text += ' At the red points a crease stops dead: this sheet cannot be folded flat.'; return out; }
    const F = fold(T, a, n), all = F.facets, m = F.lines.length;
    // the accordion before any crossing fold: columns in the plane of w
    const h = T.petals * T.H, acc = F.columns.map((c, k) => ({ front: k % 2 === 0, q: [[c.w0, 0], [c.w1, 0], [c.w1, h], [c.w0, h]] }));
    out.push({ svg: drawFacets(acc, { ...o, width: w, height: w * 1.15 }), text: up ? `Fold the ${up * n} upright creases as an accordion. However wide the sheet, it becomes one narrow strip.` : 'There are no upright creases to fold.' });
    for (const j of [1, 2, 3, 4, ...(m > 6 ? [Math.round(m / 2) + 2] : []), m]) {
      const done = all.filter(f => f.row < j), rest = [], L = F.lines, end = F.rows * T.H, move = p => { for (let i = j; i--;) { const d = [Math.cos(T.slant), L[i].s * Math.sin(T.slant)], x = p[0], y = p[1] - L[i].y, k = 2 * (x * d[0] + y * d[1]); p = [k * d[0] - x, k * d[1] - y + L[i].y]; } return p; };
      const g = L[j - 1]; for (const c of (j % 2 ? F.columns.map((c, k) => [c, k]).reverse() : F.columns.map((c, k) => [c, k]))) { const [q, k] = c; rest.push({ front: (j + k) % 2 === 0, q: [[q.w0, g.y + g.s * T.t * q.w0], [q.w1, g.y + g.s * T.t * q.w1], [q.w1, end], [q.w0, end]].map(move) }); }
      out.push({ svg: drawFacets([...done, ...rest], { ...o, width: w, height: w * 1.15 }), text: j === m ? 'After the last fold, the strip has closed into a rosette.' : j === 1 ? 'Fold the strip along the first crossing crease, through all the layers.' : j === 2 ? 'Fold it back along the second, which slants the other way.' : j <= 4 ? `Fold crossing crease ${j}.` : `Go on in the same way. This is after ${j} folds.` });
    }
    return out;
  }
  function paperText(T, n = 3) { return `Tile ${r2(T.W)} × ${r2(T.H)}. A sheet of ${n} × ${T.petals} tiles measures ${r2(n * T.W)} × ${r2(T.petals * T.H)}, for instance ${r2(20)} × ${r2(20 * T.petals * T.H / n / T.W)} cm. Both slants are ${r2(T.slant * 180 / Math.PI)}°.`; }
  /* FOLD format: frame 0 crease pattern, frame 1 folded state; faces from the bottom layer up; y axis up. */
  function toFOLD(T, a, o = {}) {
    const F = fold(T, a, o.cols || (tessellates(T, a) ? 3 : 1), o.rows || T.petals).facets, V = new Map(), P = [], Q = [], E = new Map(), id = (p, q) => { const k = p.map(x => Math.round(x * 1e6)).join(); if (!V.has(k)) { V.set(k, P.length); P.push([p[0], -p[1]]); Q.push([q[0], -q[1]]); } return V.get(k); };
    const faces = F.map(f => f.p.map((p, i) => id(p, f.q[i])).reverse()); faces.forEach((f, n) => f.forEach((v, i) => { const k = [v, f[(i + 1) % f.length]].sort((x, y) => x - y).join(); if (!E.has(k)) E.set(k, []); E.get(k).push(n); }));
    const K = [...E.keys()], A = K.map(k => { const [f, g] = E.get(k); return g === undefined ? 'B' : (g > f) === F[f].front ? 'V' : 'M'; });
    return { file_spec: 1.1, file_creator: 'tessera.js', frame_title: T.src, frame_classes: ['creasePattern'], vertices_coords: P, edges_vertices: K.map(k => k.split(',').map(Number)), edges_assignment: A, edges_foldAngle: A.map(x => ({ M: -180, V: 180, B: null })[x]), faces_vertices: faces, 'tessera:faces_layer': F.map((_, i) => i), file_frames: [{ frame_classes: ['foldedForm'], frame_inherit: true, frame_parent: 0, vertices_coords: Q }] };
  }

  const api = { parse, variables, evaluate, compile, columns, ends, tessellates, fold, tileCreases, isFolded, svgSheet, svgTile, svgFolded, steps, paperText, toFOLD, PAPER };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.Tessera = api;
  if (typeof require !== 'undefined' && typeof module !== 'undefined' && require.main === module) {
    const fs = require('fs'), args = process.argv.slice(2), src = args.find(x => !x.startsWith('--') && !/^\w+=[01TF]$/i.test(x));
    if (!src) { console.log('node tessera.js "x & y" x=1 y=1 [--reduced]'); process.exit(1); }
    const a = {}; args.forEach(x => { const k = /^(\w+)=([01TF])$/i.exec(x); if (k) a[k[1]] = /[1T]/i.test(k[2]); });
    const t = compile(src, { reduced: args.includes('--reduced') }), ok = tessellates(t, a);
    fs.writeFileSync('tessera-tile.svg', svgTile(t, a)); fs.writeFileSync('tessera-sheet.svg', svgSheet(t, a)); fs.writeFileSync('tessera-pattern.svg', svgSheet(t, a, { creases: true, rows: t.petals })); fs.writeFileSync('tessera-folded.svg', svgFolded(t, a)); fs.writeFileSync('tessera.fold', JSON.stringify(toFOLD(t, a)));
    console.log(paperText(t) + `\nCreases: ${t.creases.map(c => c.label).join(' ')}\n${ok ? 'It tessellates: the formula is true.' : 'It does not tessellate: the formula is false. The folded files show a single column.'}`);
  }
})(typeof self !== 'undefined' ? self : this);
