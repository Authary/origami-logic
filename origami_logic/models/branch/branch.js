/* branch.js - propositional formula -> a branch with leaves, folded flat from one uncut convex sheet.
 *
 * The formula's tree is the tree of the model. "and" is a fork, "or" is a stem with alternate shoots,
 * a literal is a cluster of leaves (their number names the variable), and a kink in its stalk negates it.
 * False clusters close; a fork closes if one of its branches is closed, a stem if all its shoots are.
 * The formula is false when the whole branch has closed into a single stick.
 *
 *   const b = Branch.compile('(x | y) & (!x | z)');
 *   const e = Branch.evaluation(b, {x:true, y:false, z:true});    // e.value, e.steps
 *   Branch.svgPlant(b, closed), svgPattern(b, closed), toFOLD(b, closed)
 * "closed" is a Set of parts (b.parts); an empty Set is the open branch.
 *
 * Command line:  node branch.js "(x | y) & (!x | z)" x=1 y=0 z=1
 */
(function (root) {
  'use strict';
  const W = 0.5, LEAF = 3.2, MAX_TIPS = 40, RAD = Math.PI / 180;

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


  /* ---------- formula -> tree ---------- */
  function normal(e, s = true) {          // negations on the variables only, constants removed, n-ary gates
    const join = (op, l) => {
      const absorb = op === 'or';
      if (l.some(x => x.op === 'const' && x.v === absorb)) return { op: 'const', v: absorb };
      const k = l.filter(x => x.op !== 'const').flatMap(x => x.op === op ? x.kids : [x]);
      return k.length === 0 ? { op: 'const', v: !absorb } : k.length === 1 ? k[0] : { op, kids: k };
    };
    const n = normal;
    switch (e.op) {
      case 'var': return { op: 'lit', name: e.name, neg: !s };
      case 'const': return { op: 'const', v: e.v === s };
      case 'not': return n(e.a, !s);
      case 'and': return join(s ? 'and' : 'or', [n(e.a, s), n(e.b, s)]);
      case 'or': return join(s ? 'or' : 'and', [n(e.a, s), n(e.b, s)]);
      case 'imp': return join(s ? 'or' : 'and', [n(e.a, !s), n(e.b, s)]);
      case 'xor': return join('or', [join('and', [n(e.a), n(e.b, !s)]), join('and', [n(e.a, false), n(e.b, s)])]);
      case 'iff': return join('or', [join('and', [n(e.a), n(e.b, s)]), join('and', [n(e.a, false), n(e.b, !s)])]);
    }
  }
  const SPREAD = { 2: [-24, 24], 3: [-42, 0, 42], 4: [-60, -21, 21, 60], 5: [-68, -35, 0, 35, 68] };
  /* Tree nodes: {parent, len, angle (turn at the parent), by (the part that opens it), kids}. Node 0 is the foot. */
  function grow(f, ix, k) {               // k: {stem, leaf, turn} scale factors
    const N = [], parts = [];
    const add = (parent, len, angle, by, more) => { const v = { id: N.length, parent, len, angle: angle * k.turn, by, kids: [], D: parent ? parent.D + len : 0, ...more }; N.push(v); if (parent) parent.kids.push(v); return v; };
    const size = g => g.op === 'lit' ? 1 : g.kids.reduce((s, x) => s + size(x), 0);
    const leaves = (at, part, i) => { const m = 2 + i % 4, short = Math.floor(i / 4) % 2; SPREAD[m].forEach((a, j) => add(at, LEAF * k.leaf * (short && j % 2 ? .62 : 1) * (1 - Math.abs(a) / 400), a, part, { leaf: true })); };
    function branch(g, parent, len, angle, by, side) {
      const part = { f: g, up: by, id: parts.length, depth: by ? by.depth + 1 : 0 }; parts.push(part); part.kids = []; if (by) by.kids.push(part);
      if (g.op === 'lit') { const v = add(parent, len * .8 + 1 + (g.neg ? 1.7 : 0), angle, by, { part, knot: g.neg }); part.node = v; leaves(v, part, ix[g.name]); return; }
      if (g.op === 'and') {
        const v = add(parent, len, angle, by, { part }), n = g.kids.length, half = Math.min(62, 22 + 12 * n); part.node = v;
        g.kids.forEach((x, i) => branch(x, v, (1.1 + .62 * size(x)) * k.stem, n === 1 ? 0 : -half + 2 * half * i / (n - 1), part));
        return;
      }
      let v = add(parent, len, angle, by, { part }); part.node = v;
      g.kids.forEach((x, i) => {
        const s = (i % 2 ? 1 : -1) * (side || 1), l = (1 + .5 * size(x)) * k.stem;
        const next = u => i + 1 < g.kids.length ? add(u, (1.25 + .3 * size(x)) * k.stem, 0, part) : add(u, 1.5, 0, part, { leaf: true, bud: true });
        const u = v; if (s < 0) { branch(x, u, l, -50, part, s); v = next(u); } else { v = next(u); branch(x, u, l, 50, part, s); }
      });
    }
    const foot = add(null, 0, 0, null);
    branch(f, foot, 2.6, 0, null);
    // stacking order of siblings is left to right
    N.forEach(v => v.kids.sort((a, b) => a.angle - b.angle));
    const tips = [foot], walk = v => { v.up = v.parent ? [...v.parent.up, v] : []; v.kids.length ? v.kids.forEach(walk) : tips.push(v); }; walk(foot);
    return { N, parts, tips, foot };
  }

  /* ---------- paper: a convex polygon with one corner per tip ----------
   * Neighbouring corners are as far apart as their tips are along the tree. */
  function dist(u, v) { let i = 0; while (i < u.up.length && i < v.up.length && u.up[i] === v.up[i]) i++; const c = i ? u.up[i - 1].D : 0; return u.D + v.D - 2 * c; }
  function polygon(tips) {
    const n = tips.length, L = tips.map((t, i) => dist(t, tips[(i + 1) % n])), big = Math.max(...L);
    const sum = R => L.reduce((s, l) => s + 2 * Math.asin(Math.min(1, l / 2 / R)), 0);
    let lo = big / 2, hi = L.reduce((a, b) => a + b);
    if (sum(lo) < 2 * Math.PI) {          // centre outside: the longest side subtends the rest
      const m = L.indexOf(big), g = R => L.reduce((s, l, i) => i === m ? s : s + 2 * Math.asin(Math.min(1, l / 2 / R)), 0) - 2 * Math.asin(Math.min(1, big / 2 / R));
      let a = big / 2, b = 1e4; for (let i = 0; i < 200; i++) { const c = (a + b) / 2; g(c) < 0 ? a = c : b = c; }
      return null;                        // such flat sheets never satisfy the tree conditions here
    }
    for (let i = 0; i < 200; i++) { const c = (lo + hi) / 2; sum(c) > 2 * Math.PI ? lo = c : hi = c; }
    const P = []; let t = Math.PI / 2 - Math.asin(L[n - 1] / 2 / lo) + Math.asin(L[0] / 2 / lo); t = Math.PI / 2;
    for (let i = 0; i < n; i++) { P.push([lo * Math.cos(t), lo * Math.sin(t)]); t += 2 * Math.asin(L[i] / 2 / lo); }
    for (let i = 0; i < n; i++) for (let j = i + 2; j < n; j++) if (Math.hypot(P[i][0] - P[j][0], P[i][1] - P[j][1]) < dist(tips[i], tips[j]) - 1e-9) return null;
    return P;
  }

  /* ---------- the base (R. J. Lang's universal molecule) ----------
   * The polygon is shrunk while the tips of the tree are trimmed to match. When two corners meet they merge;
   * when a diagonal becomes as short as its tree path the polygon splits. Each side sweeps out facets.
   * At depth h the paper stands h above the axis; it is folded up and down in rings of width W. */
  const same = (u, v) => u.e === v.e;
  function route(u, v) {                  // tree points {e: node below, s: distance from the foot} -> [[e, from, to]]
    if (same(u, v)) return [[u.e, u.s, v.s]];
    const a = u.e.up, b = v.e.up; let i = 0; while (i < a.length && i < b.length && a[i] === b[i]) i++;
    const out = [];
    if (i === a.length) out.push([u.e, u.s, u.e.D]);         // u is on the way to v
    else for (let j = a.length - 1; j >= i; j--) out.push([a[j], j === a.length - 1 ? u.s : a[j].D, a[j].parent.D]);
    if (i === b.length) out.push([v.e, v.e.D, v.s]);
    else for (let j = i; j < b.length; j++) out.push([b[j], b[j].parent.D, j === b.length - 1 ? v.s : b[j].D]);
    return out.filter(q => Math.abs(q[1] - q[2]) > 1e-10);
  }
  const length = r => r.reduce((s, q) => s + Math.abs(q[1] - q[2]), 0);
  function along(r, d) { for (const [e, a, b] of r) { const l = Math.abs(a - b); if (d <= l + 1e-10) return { e, s: a + Math.sign(b - a) * Math.min(d, l) }; d -= l; } const q = r[r.length - 1]; return { e: q[0], s: q[2] }; }
  function molecule(tips, P) {
    const F = [], EPS = 1e-7; let top = 0;
    const first = tips.map((t, i) => ({ x: P[i], t: i ? { e: t, s: t.D } : { e: t.kids[0], s: 0 } }));
    const ord0 = new Map();
    function run(V, h, ring, ord) {       // ord: tree edge -> address of this loop in the stack (compared as text, so it stays exact)
      for (let guard = 0; guard < 1000; guard++) {
        for (let i = 0; i < V.length && V.length > 1; i++) { const a = V[i], b = V[(i + 1) % V.length]; if (Math.hypot(a.x[0] - b.x[0], a.x[1] - b.x[1]) < EPS) { V.splice((i + 1) % V.length, 1); i = -1; } }
        const n = V.length; top = Math.max(top, h); if (n < 3) return;
        const R = V.map((a, i) => route(a.t, V[(i + 1) % n].t));
        // an active diagonal?
        for (let i = 0; i < n; i++) for (let j = i + 2; j < n; j++) {
          if (i === 0 && j === n - 1) continue;
          const r = route(V[i].t, V[j].t), l = length(r);
          if (Math.hypot(V[i].x[0] - V[j].x[0], V[i].x[1] - V[j].x[1]) > l + EPS * 4) continue;
          const A = V.slice(i, j + 1), B = [...V.slice(j), ...V.slice(0, i + 1)], oa = new Map(ord), ob = new Map(ord);
          for (const [e] of r) {
            const at = ord.get(e) || '';
            // which half keeps the downward run along e?
            let inA = false; for (let k = i; k < j; k++) if (R[k].some(q => q[0] === e && q[2] > q[1])) inA = true;
            (inA ? oa : ob).set(e, at + 'c'); (inA ? ob : oa).set(e, at + 'n');
          }
          run(A, h, ring, oa); run(B, h, ring, ob); return;
        }
        const cot = [], dir = V.map((a, i) => {
          const p = V[(i + n - 1) % n].x, q = V[(i + 1) % n].x, u = unit(p, a.x), v = unit(q, a.x), c = u[0] * v[0] + u[1] * v[1], s = Math.abs(u[0] * v[1] - u[1] * v[0]);
          cot[i] = (1 + c) / s; const w = unit(q, a.x), nrm = [-w[1], w[0]];
          return [nrm[0] + w[0] * cot[i], nrm[1] + w[1] * cot[i]]; // unit speed away from both sides
        });
        let step = (ring + 1) * W - h;
        for (let i = 0; i < n; i++) step = Math.min(step, length(R[i]) / (cot[i] + cot[(i + 1) % n]));
        for (let i = 0; i < n; i++) for (let j = i + 2; j < n; j++) {
          if (i === 0 && j === n - 1) continue;
          const l = length(route(V[i].t, V[j].t)), k = cot[i] + cot[j], x = V[i].x[0] - V[j].x[0], y = V[i].x[1] - V[j].x[1], p = dir[i][0] - dir[j][0], q = dir[i][1] - dir[j][1];
          const a = p * p + q * q - k * k, b = 2 * (x * p + y * q + l * k), c = x * x + y * y - l * l, D = b * b - 4 * a * c; if (D < 0) continue;
          const r = Math.sqrt(D); for (const z of Math.abs(a) < 1e-12 ? [-c / b] : [(-b - r) / 2 / a, (-b + r) / 2 / a]) if (z > 1e-12 && z < step && l - z * k >= -1e-9) step = z;
        }
        const h1 = h + step, z0 = zig(h, ring), z1 = zig(h1, ring);
        const U = V.map((a, i) => ({ x: [a.x[0] + dir[i][0] * step, a.x[1] + dir[i][1] * step], t: along(R[i], cot[i] * step) }));
        if (step > 1e-6) for (let i = 0; i < n; i++) { // hair-thin rings between coinciding events leave no facets
          const j = (i + 1) % n, L = length(R[i]), u = unit(V[j].x, V[i].x), nr = [-u[1], u[0]], a1 = cot[i] * step, b1 = L - cot[j] * step; let at = 0;
          for (const [e, s0, s1] of R[i]) {
            const l = Math.abs(s1 - s0), lo = at, hi = at + l; at = hi;
            // region between the two bisectors, cut to this tree edge; corners as [distance along the side, depth]
            let G = [[0, 0], [L, 0], [b1, step], [a1, step]]; G = clip(clip(G, q => q[0] - lo), q => hi - q[0]);
            G = G.filter((q, m) => { const o = G[(m + 1) % G.length]; return Math.hypot(q[0] - o[0], q[1] - o[1]) > 1e-8; });
            if (G.length < 3 || Math.abs(area(G)) < 1e-10) continue;
            const o = ord.get(e) || '';
            F.push({ e, ring, ord: o + (s1 > s0 ? 'a' : 'z'), h: G.map(q => h + q[1]), p: G.map(q => [V[i].x[0] + u[0] * q[0] + nr[0] * q[1], V[i].x[1] + u[1] * q[0] + nr[1] * q[1]]), q: G.map(q => [s0 + (s1 > s0 ? 1 : -1) * (q[0] - lo), z0 + (z1 - z0) * q[1] / step]) });
          }
        }
        V = U; h = h1;
        if (Math.abs(h - (ring + 1) * W) < 1e-10) { ring++; h = ring * W; ord = new Map(tipsEdges.map(e => [e, (ord.get(e) || '') + 'h'])); }
      }
      throw Error('The base did not close.');
    }
    const tipsEdges = [...new Set(tips.flatMap(t => t.up))];
    run(first, 0, 0, ord0);
    return { F, top };
  }
  const byOrder = (x, y) => x.ord < y.ord ? -1 : x.ord > y.ord ? 1 : 0;
  const zig = (h, ring) => ring % 2 ? W - (h - ring * W) : h - ring * W;
  const unit = (a, b) => { const x = a[0] - b[0], y = a[1] - b[1], l = Math.hypot(x, y); return [x / l, y / l]; };
  const area = P => P.reduce((s, a, i) => { const b = P[(i + 1) % P.length]; return s + a[0] * b[1] - b[0] * a[1]; }, 0) / 2;
  function clip(P, f) { const o = []; P.forEach((a, i) => { const b = P[(i + 1) % P.length], u = f(a), v = f(b); if (u >= 0) o.push(a); if (u * v < 0) { const t = u / (u - v); o.push(a.map((x, k) => x + t * (b[k] - x))); } }); return o; }

  /* ---------- simple folds on one flap ----------
   * Flap coordinates: [distance from the foot, height across the strip]. A flap is a stack of layers, bottom first. */
  const mirror = (l, x) => { const [p, d] = l, u = x[0] - p[0], v = x[1] - p[1], k = 2 * (u * d[0] + v * d[1]); return [p[0] + k * d[0] - u, p[1] + k * d[1] - v]; };
  const side = (l, x) => (x[0] - l[0][0]) * l[1][1] - (x[1] - l[0][1]) * l[1][0]; // positive towards the tip for lines pointing up
  function split(f, l) {                  // [part before the line, part beyond it]
    const v = f.q.map(x => { const d = side(l, x); return Math.abs(d) < 1e-9 ? 0 : d; });
    if (v.every(d => d <= 0)) return [f, null]; if (v.every(d => d >= 0)) return [null, f];
    const A = { ...f, p: [], q: [] }, B = { ...f, p: [], q: [] };
    f.q.forEach((x, i) => { const j = (i + 1) % f.q.length, a = v[i], b = v[j]; if (a <= 0) { A.p.push(f.p[i]); A.q.push(x); } if (a >= 0) { B.p.push(f.p[i]); B.q.push(x); }
      if (a * b < 0) { const t = a / (a - b), m = (P, Q) => P.map((y, k) => y + t * (Q[k] - y)), p = m(f.p[i], f.p[j]), q = m(x, f.q[j]); A.p.push(p); B.p.push(p); A.q.push(q); B.q.push(q); } });
    return [A.p.length > 2 ? A : null, B.p.length > 2 ? B : null];
  }
  const cutAll = (L, l) => { const a = [], b = []; for (const f of L) { const [x, y] = split(f, l); if (x) a.push(x); if (y) b.push(y); } return [a, b]; };
  const flip = (L, l) => L.map(f => ({ ...f, q: f.q.map(x => mirror(l, x)), odd: !f.odd })).reverse();
  function pleats(v, open) {              // lines across the flap, folded forwards one after the other
    const out = [], s = v.parent.D; let at = s;
    const turn = (from, a) => {           // two lines at angle a/2 turn the rest of the flap by a
      const g = W * Math.tan(Math.abs(a) / 2), c = from + g + .06;
      out.push([[c, 0], [0, 1]], [[c + .03 + (a > 0 ? 0 : g), 0], [Math.sin(a / 2), Math.cos(a / 2)]]); at = c + g + .05;
    };
    if (open && v.angle) turn(s, v.angle * RAD);
    if (v.knot) { const c = Math.max(at + .25, v.D - 1.75), a = (v.angle < 0 ? -1 : 1) * 44 * RAD; turn(c, a); turn(at + .3, -a); } // a kink: turn, and turn back
    return out;
  }
  /* Tips are narrowed to a point by folding them behind, across the end and then along both slopes in turn. */
  function points(v) {
    if (!v.leaf) return null; const e = v.D - .16, l = v.bud ? .75 : 1.25;
    return { end: [[e, 0], [0, 1]], slopes: [[[e - l, 0], unit([e, W / 2], [e - l, 0])], [[e, W / 2], unit([e - l, W], [e, W / 2])]] };
  }
  /* Fold the stack L of flap v. Returns the stack and the motion carried on to the flaps beyond. */
  function foldFlap(v, L, open) {
    const T = points(v);
    if (T) for (let i = -1, idle = 0; i < 14 && idle < 2; i++) {
      const l = i < 0 ? T.end : T.slopes[i % 2], [a, b] = cutAll(L, l); idle = b.length ? 0 : idle + 1; L = [...flip(b, l), ...a];
    }
    const lines = pleats(v, open); let out = [], rest = L; const done = [];
    lines.forEach((l, i) => { const [a, b] = cutAll(rest, l); out.push(...place(a, done, i)); done.push(l); rest = b; });
    out.push(...place(rest, done, lines.length));
    return { L: out, move: x => done.reduceRight((y, l) => mirror(l, y), x) };
  }
  const place = (L, done, i) => { const M = L.map(f => ({ ...f, q: f.q.map(x => done.reduceRight((y, l) => mirror(l, y), x)), odd: !!f.odd !== !!(i % 2) })); return i % 2 ? M.reverse() : M; };
  const isOpen = (part, closed) => { for (let p = part; p; p = p.up) if (closed.has(p)) return false; return true; };
  /* All flaps in place, bottom layer first. what: function giving the stack of a flap. */
  function assemble(b, closed, what) {
    const out = [];
    (function go(v, move) {
      const open = !v.by || isOpen(v.by, closed), r = foldFlap(v, what(v), open);
      for (const f of r.L) out.push({ ...f, q: f.q.map(move) });
      const next = x => move(r.move(x)); for (const c of v.kids) go(c, next);
    })(b.foot.kids[0], x => x);
    return out;
  }
  const outline = (b, v) => { // silhouette of the unfolded flap; tips are trimmed at the angle of their paper corner
    const c = b.cot.get(v) || 0, a = v.parent === b.foot ? b.cot.get(b.foot) : 0;
    return [{ e: v, p: [[0, 0], [1, 0], [1, 1], [0, 1]], q: [[v.parent.D, 0], [v.D, 0], [v.D - c * W, W], [v.parent.D + a * W, W]] }];
  };
  const facets = (b, closed) => assemble(b, closed, v => b.stacks.get(v) || []);
  const silhouettes = (b, closed) => assemble(b, closed, v => outline(b, v));
  function overlap(P, Q) { let R = P; const s = Math.sign(area(Q)) || 1; Q.forEach((a, i) => { const c = Q[(i + 1) % Q.length]; if (R.length) R = clip(R, x => s * ((c[0] - a[0]) * (x[1] - a[1]) - (c[1] - a[1]) * (x[0] - a[0]))); }); return R.length > 2 ? Math.abs(area(R)) : 0; }
  /* Flaps may cross over cousins, but never over the stem that carries them. */
  function clashes(b, closed) {
    const S = silhouettes(b, closed), box = S.map(f => [Math.min(...f.q.map(x => x[0])), Math.max(...f.q.map(x => x[0])), Math.min(...f.q.map(x => x[1])), Math.max(...f.q.map(x => x[1]))]); let bad = 0, soft = 0;
    for (let i = 0; i < S.length; i++) for (let j = 0; j < i; j++) {
      const u = S[i].e, v = S[j].e; if (u === v || box[i][0] > box[j][1] || box[j][0] > box[i][1] || box[i][2] > box[j][3] || box[j][2] > box[i][3]) continue;
      const rel = u.up.includes(v) || v.up.includes(u), a = overlap(S[i].q, S[j].q); if (a < 1e-9) continue;
      if (rel) bad += a; else if (u.by !== v.by) soft += a;
    }
    return { bad, soft };
  }

  function compile(src) {
    const ast = parse(src), vars = variables(ast), f = normal(ast), ix = Object.fromEntries(vars.map((v, i) => [v, i]));
    if (f.op === 'const') throw Error(`This formula is always ${f.v}, whatever its variables: there is no branch to grow.`);
    let best = null;
    for (let i = 0; i < 26; i++) {        // a little more stem, a little less turn, until nothing collides
      const k = { stem: 1 + .11 * (i % 13), leaf: i < 13 ? 1 : 1.25, turn: 1 - .02 * (i % 13) }, t = grow(f, ix, k);
      if (t.tips.length > MAX_TIPS) throw Error(`This branch would need ${t.tips.length} tips; the limit is ${MAX_TIPS}. Try a shorter formula.`);
      const P = polygon(t.tips); if (!P) continue;
      const b = { src, ast, vars, f, ...t, P, cot: new Map() }, n = P.length;
      t.tips.forEach((v, j) => { const a = unit(P[(j + 1) % n], P[j]), c = unit(P[(j + n - 1) % n], P[j]), d = a[0] * c[0] + a[1] * c[1]; b.cot.set(v, (1 + d) / Math.abs(a[0] * c[1] - a[1] * c[0])); });
      const c = clashes(b, new Set()); if (c.bad > 1e-9) continue;
      if (!best || c.soft < best.soft - .05) { best = b; best.soft = c.soft; } if (c.soft < .02) break;
    }
    if (!best) throw Error('No plant shape was found for this formula. Try a shorter one.');
    const m = molecule(best.tips, best.P); best.base = m.F; best.top = m.top; best.stacks = new Map();
    for (const q of m.F) { if (!best.stacks.has(q.e)) best.stacks.set(q.e, []); best.stacks.get(q.e).push(q); }
    for (const s of best.stacks.values()) s.sort(byOrder);
    return best;
  }

  /* ---------- evaluation by closing ---------- */
  function truth(f, a) { return f.op === 'lit' ? !!a[f.name] !== f.neg : f.op === 'and' ? f.kids.every(k => truth(k, a)) : f.kids.some(k => truth(k, a)); }
  function evaluation(b, a) {
    const C = new Set(), steps = [{ closed: new Set(), next: [], text: '' }], names = p => (p.f.neg ? '¬' : '') + p.f.name;
    const act = (P, text) => { if (!P.length) return; Object.assign(steps[steps.length - 1], { next: P, text }); P.forEach(p => C.add(p)); steps.push({ closed: new Set(C), next: [], text: '' }); };
    const list = l => { l = [...new Set(l)]; return l.length > 1 ? l.slice(0, -1).join(', ') + ' and ' + l[l.length - 1] : l[0]; };
    const lit = b.parts.filter(p => p.f.op === 'lit' && !truth(p.f, a)), ln = list(lit.map(names));
    act(lit, `${ln} ${new Set(lit.map(names)).size > 1 ? 'are' : 'is'} false: close ${lit.length > 1 ? 'their leaves' : 'its leaves'}.`);
    for (let d = Math.max(...b.parts.map(p => p.depth)); d >= 0; d--) {
      const g = b.parts.filter(p => p.f.op !== 'lit' && p.depth === d && !truth(p.f, a)), n = o => g.filter(p => p.f.op === o).length, w = [];
      if (n('and')) w.push(n('and') > 1 ? `${n('and')} forks have a closed branch` : 'One fork has a closed branch'); if (n('or')) w.push(n('or') > 1 ? `${n('or')} stems have only closed shoots` : 'One stem has only closed shoots');
      act(g, w.join(', and ') + `: close ${g.length > 1 ? 'them' : 'it'}.`);
    }
    const value = !C.has(b.parts[0]);
    steps[steps.length - 1].text = value ? 'The branch is still open: the formula is true.' : 'Only a closed stick is left: the formula is false.';
    return { value, steps, closed: C };
  }

  /* ---------- creases ---------- */
  function vertices() {                   // numbers paper points, treating points closer than 2e-5 as one
    const M = new Map(), P = [], S = 1e4;
    const id = p => {
      const x = Math.floor(p[0] * S), y = Math.floor(p[1] * S);
      for (let i = -1; i < 2; i++) for (let j = -1; j < 2; j++) for (const k of M.get((x + i) * 1e8 + y + j) || []) if (Math.abs(P[k][0] - p[0]) < 2e-5 && Math.abs(P[k][1] - p[1]) < 2e-5) return k;
      const c = x * 1e8 + y; if (!M.has(c)) M.set(c, []); M.get(c).push(P.length); return P.push(p) - 1;
    };
    return { id, P };
  }
  function creases(F, V = vertices()) {   // F bottom layer first
    const E = new Map(), sgn = f => Math.sign(area(f.p) * area(f.q));
    F.forEach((f, n) => { const I = f.p.map(V.id); I.forEach((a, i) => { const b = I[(i + 1) % I.length]; if (a === b) return; const k = Math.min(a, b) * 1e7 + Math.max(a, b); if (!E.has(k)) E.set(k, { v: [a, b], p: [V.P[a], V.P[b]], f: [] }); E.get(k).f.push(n); }); });
    for (const e of E.values()) { if (e.f.length < 2) { e.mv = 'B'; continue; } const [a, c] = e.f, s = sgn(F[a]); e.mv = s === sgn(F[c]) ? 'F' : (c > a) === (s > 0) ? 'V' : 'M'; }
    return [...E.values()];
  }

  /* ---------- drawing ---------- */
  const PAPER = { leaf: '#2c7a4b', leafDark: '#1d5a37', stem: '#5f8f3a', stemDark: '#46702a', closed: '#a9a05c', closedDark: '#857d40', edge: '#123a24', sheet: '#ffffff', ink: '#1c2b22', next: '#e4572e', mountain: '#c8322a', valley: '#2d62b8' };
  const r2 = x => +x.toFixed(2), xml = s => s.replace(/&/g, '&amp;').replace(/</g, '&lt;');
  const svg = (w, h, s) => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${r2(w)} ${r2(h)}" width="${r2(w)}" height="${r2(h)}" font-family="'Zen Kaku Gothic New',Arial,sans-serif">${s}</svg>`;
  function frame(b, closed) { const S = silhouettes(b, closed); let B = [1 / 0, 1 / 0, -1 / 0, -1 / 0]; for (const f of S) for (const [s, z] of f.q) B = [Math.min(B[0], z), Math.min(B[1], -s), Math.max(B[2], z), Math.max(B[3], -s)]; return B; }
  /* The folded branch, foot at the bottom. o.frame: draw at the size of the fully open branch. */
  function svgPlant(b, closed, o = {}) {
    const c = { ...PAPER, ...o.colors }, S = silhouettes(b, closed), B = frame(b, o.frame === false ? closed : new Set()), D = frame(b, closed), pad = .7;
    for (const i of [0, 1]) B[i] = Math.min(B[i], D[i]); for (const i of [2, 3]) B[i] = Math.max(B[i], D[i]);
    const k = Math.min((o.width || 700) / (B[2] - B[0] + 2 * pad), (o.height || 1e9) / (B[3] - B[1] + 2 * pad)), X = z => (z - B[0] + pad) * k, Y = s => (-s - B[1] + pad) * k, next = new Set(o.next || []);
    const hot = e => { for (let p = e.by || e.part; p; p = p.up) if (next.has(p)) return true; return e.part && next.has(e.part) && !e.part.kids.length; };
    let s = '';
    for (const f of S) {
      const shut = f.e.by && !isOpen(f.e.by, closed), q = f.q.map(([a, z]) => [X(z), Y(a)]), P = d => q.map(([x, y]) => r2(x + d) + ',' + r2(y + d * 1.3)).join(' ');
      const kind = hot(f.e) ? 'next' : shut ? 'closed' : f.e.leaf && !f.e.bud ? 'leaf' : 'stem', fill = kind === 'next' ? c.next : c[f.odd ? kind + 'Dark' : kind];
      s += `<polygon points="${P(.05 * k)}" fill="#000" opacity=".13"/><polygon points="${P(0)}" fill="${fill}" stroke="${c.edge}" stroke-width="${r2(Math.max(.35, k * .022))}" stroke-linejoin="round"/>`;
    }
    if (o.labels !== false) for (const p of b.parts) if (p.f.op === 'lit' && (!p.up || isOpen(p.up, closed))) {
      const v = p.kids.length ? null : p.node, F = S.filter(f => f.e === v || v.kids.includes(f.e)), far = F.filter(f => v.kids.includes(f.e)).flatMap(f => f.q), foot = F.filter(f => f.e === v).slice(-1)[0].q, m = P => P.reduce((a, x) => [a[0] + x[0] / P.length, a[1] + x[1] / P.length], [0, 0]), a = m(foot), e = m(far), d = unit(e, a);
      const reach = Math.max(...far.map(x => (x[0] - a[0]) * d[0] + (x[1] - a[1]) * d[1])) + .42, x = X(a[1] + d[1] * reach), y = Y(a[0] + d[0] * reach), fs = .72 * k;
      s += `<text x="${r2(x)}" y="${r2(y + fs * .35)}" text-anchor="middle" font-size="${r2(fs)}" font-weight="700" fill="${c.ink}">${xml((p.f.neg ? '¬' : '') + p.f.name)}</text>`;
    }
    return svg((B[2] - B[0] + 2 * pad) * k, (B[3] - B[1] + 2 * pad) * k, s);
  }
  function svgPattern(b, closed, o = {}) {
    const c = { ...PAPER, ...o.colors }, w = o.width || 900, xs = b.P.map(p => p[0]), ys = b.P.map(p => -p[1]), x0 = Math.min(...xs), y0 = Math.min(...ys), k = (w - 12) / (Math.max(...xs) - x0), at = p => r2((p[0] - x0) * k + 6) + ' ' + r2((-p[1] - y0) * k + 6);
    const D = { M: '', V: '' }; for (const e of o.base ? creases(b.base.slice().sort(byOrder)) : creases(facets(b, closed))) if (D[e.mv] !== undefined) D[e.mv] += `M${at(e.p[0])}L${at(e.p[1])}`;
    return svg(w, (Math.max(...ys) - y0) * k + 12, `<path d="M${b.P.map(at).join('L')}z" fill="${c.sheet}" stroke="${c.ink}" stroke-width="2" stroke-linejoin="round"/><path d="${D.M}" stroke="${c.mountain}" stroke-width=".7" fill="none"/><path d="${D.V}" stroke="${c.valley}" stroke-width=".7" fill="none"/>`);
  }
  /* The sheet with the flap each region becomes, before narrowing. */
  function svgRegions(b, o = {}) {
    const c = { ...PAPER, ...o.colors }, w = o.width || 500, xs = b.P.map(p => p[0]), ys = b.P.map(p => -p[1]), x0 = Math.min(...xs), y0 = Math.min(...ys), m = 26, k = (w - 2 * m) / (Math.max(...xs) - x0), X = p => (p[0] - x0) * k + m, Y = p => (-p[1] - y0) * k + m; let s = `<path d="M${b.P.map(p => r2(X(p)) + ' ' + r2(Y(p))).join('L')}z" fill="${c.sheet}"/>`;
    for (const f of b.base) s += `<path d="M${f.p.map(p => r2(X(p)) + ' ' + r2(Y(p))).join('L')}z" fill="${f.e.leaf && !f.e.bud ? c.leaf : c.stem}" fill-opacity="${f.e.leaf ? .85 : .25 + .12 * (f.e.up.length % 4)}" stroke="${c.sheet}" stroke-width=".4"/>`;
    s += `<path d="M${b.P.map(p => r2(X(p)) + ' ' + r2(Y(p))).join('L')}z" fill="none" stroke="${c.ink}" stroke-width="1.6"/>`;
    const n = b.P.length, cx = b.P.reduce((a, p) => a + p[0] / n, 0), cy = b.P.reduce((a, p) => a + p[1] / n, 0);
    b.parts.filter(p => p.f.op === 'lit').forEach(p => { const I = p.node.kids.map(v => b.tips.indexOf(v)), q = b.P[I[Math.floor(I.length / 2)]], z = I.length % 2 ? q : [(q[0] + b.P[I[I.length / 2 - 1]][0]) / 2, (q[1] + b.P[I[I.length / 2 - 1]][1]) / 2], u = unit(z, [cx, cy]); s += `<text x="${r2(X(z) + u[0] * 13)}" y="${r2(Y(z) - u[1] * 13 + 5)}" text-anchor="middle" font-size="15" font-weight="700" fill="${c.ink}">${xml((p.f.neg ? '¬' : '') + p.f.name)}</text>`; });
    return svg(w, (Math.max(...ys) - y0) * k + 2 * m, s);
  }
  function svgBase(b, o = {}) {           // the collapsed sheet seen from the side, before narrowing
    const c = { ...PAPER, ...o.colors }, w = o.width || 320, len = Math.max(...b.N.map(v => v.D)), k = w / Math.max(len, b.top) * .92, X = h => (w - b.top * k) / 2 + h * k, Y = s => (len - s) * k + 8; let s = '', g = '';
    const tone = f => f.e.leaf ? c.leaf : c.stem; for (const f of b.base) s += `<path d="M${f.q.map((q, i) => r2(X(f.h[i])) + ' ' + r2(Y(q[0]))).join('L')}z" fill="${tone(f)}" stroke="${tone(f)}" stroke-width=".6"/>`;
    for (let h = W; h < b.top; h += W) g += `M${r2(X(h))} ${r2(Y(len))}V${r2(Y(0))}`;
    return svg(w, len * k + 16, s + `<path d="${g}" stroke="#fff" stroke-width=".7" stroke-dasharray="4 3" opacity=".8"/>`);
  }
  function paperText(b) { const x = b.P.map(p => p[0]), y = b.P.map(p => p[1]); return `One uncut convex sheet with ${b.P.length} corners, ${(Math.max(...x) - Math.min(...x)).toFixed(1)} across. The branch is ${W} wide, and the sheet is folded into ${Math.ceil(b.top / W - 1e-6)} rings.`; }
  function making(b, o = {}) {
    const w = o.width || 320, all = new Set(b.parts), out = [{ svg: svgRegions(b, { ...o, width: w }), text: `Start with a ${b.P.length}-cornered sheet. Each corner becomes one tip: a leaf, a bud or the foot.` },
      { svg: svgBase(b, { ...o, width: w }), text: 'Collapse it so that its whole edge lies on one line. Seen from the side, all the flaps are stacked.' },
      { svg: svgPlant(b, all, { ...o, width: w, height: w * 1.1, labels: false }), text: 'Fold it up and down along the dashed rings, tucking them inside. Kink the stalks of the negated leaves and point the tips.' }];
    const D = Math.max(...b.parts.map(p => p.depth));
    for (let d = 0; d <= D; d++) out.push({ svg: svgPlant(b, new Set(b.parts.filter(p => p.depth > d)), { ...o, width: w, height: w * 1.1, labels: d === D }), text: d ? 'Open the next flaps, each with one pleat.' : 'Open the first flaps, each with one pleat.' });
    if (D > 0) out[out.length - 1].text = 'Open the last flaps. The branch is in leaf.';
    return out;
  }
  function reading(b, a, o = {}) { const w = o.width || 320; return evaluation(b, a).steps.map(s => ({ svg: svgPlant(b, s.closed, { ...o, width: w, height: w * 1.1, next: s.next }), text: s.text })); }
  function toFOLD(b, closed) {
    const F = facets(b, closed), V = vertices(), Q = [], E = creases(F, V);
    const faces = F.map(f => { const v = f.p.map((p, i) => { const k = V.id(p); Q[k] = Q[k] || [f.q[i][1], f.q[i][0]]; return k; }).filter((x, i, l) => x !== l[(i + 1) % l.length]); return area(f.p) < 0 ? v.reverse() : v; });
    return { file_spec: 1.1, file_creator: 'branch.js', frame_title: b.src, frame_classes: ['creasePattern'], vertices_coords: V.P, edges_vertices: E.map(e => e.v), edges_assignment: E.map(e => e.mv), edges_foldAngle: E.map(e => ({ M: -180, V: 180, F: 0, B: null })[e.mv]), faces_vertices: faces, 'branch:faces_layer': F.map((f, i) => i),
      file_frames: [{ frame_classes: ['foldedForm'], frame_inherit: true, frame_parent: 0, vertices_coords: Q }] };
  }

  const api = { parse, variables, evaluate, normal, compile, evaluation, facets, silhouettes, clashes, creases, svgPlant, svgPattern, svgRegions, svgBase, making, reading, paperText, toFOLD, PAPER, WIDTH: W };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.Branch = api;
  if (typeof require !== 'undefined' && typeof module !== 'undefined' && require.main === module) {
    const fs = require('fs'), args = process.argv.slice(2), src = args.find(x => !/^\w+=[01TF]$/i.test(x));
    if (!src) { console.log('node branch.js "(x | y) & (!x | z)" x=1 y=0 z=1'); process.exit(1); }
    const a = {}; args.forEach(x => { const k = /^(\w+)=([01TF])$/i.exec(x); if (k) a[k[1]] = /[1T]/i.test(k[2]); });
    const b = compile(src), e = evaluation(b, a), O = new Set();
    fs.writeFileSync('branch.svg', svgPlant(b, O)); fs.writeFileSync('branch-pattern.svg', svgPattern(b, O)); fs.writeFileSync('branch.fold', JSON.stringify(toFOLD(b, O)));
    e.steps.forEach((s, i) => fs.writeFileSync(`branch-step-${i + 1}.svg`, svgPlant(b, s.closed, { next: s.next })));
    console.log(paperText(b) + `\nThe formula is ${e.value}. Wrote branch.svg, branch-pattern.svg, branch.fold and ${e.steps.length} reading steps.`);
  }
})(typeof self !== 'undefined' ? self : this);
