// What the Python side of the tessellation asks of tessera.js (see origami_logic/models/javascript.py).
Tessera => {
  const kept = new Map();  // the last tiles compiled
  const get = (src, reduced, petals) => {
    const key = [reduced, petals, src].join(" ");
    if (!kept.has(key)) {
      if (kept.size >= 4) kept.delete(kept.keys().next().value);
      kept.set(key, Tessera.compile(src, { reduced, petals }));
    }
    return kept.get(key);
  };
  // Every way the crossing creases can go, over all the assignments: [x0, x1, w0, w1], w being the
  // running total of tessera.js. They cross the tile at yA + t w and yB - t w.
  const paths = t => {
    const found = new Map(), n = t.vars.length;
    for (let m = 0; m < 1 << n; m++) {
      const a = {}; t.vars.forEach((v, i) => a[v] = !!(m >> i & 1));
      let x = 0, w = 0, up = 1;
      t.strokes.forEach((s, i) => {
        const w1 = w + up * s.len;
        found.set([i, up, w.toFixed(6)].join(), [x, x + s.len, w, w1]);
        x += s.len; w = w1;
        if (i < t.creases.length && Tessera.isFolded(t.creases[i], a)) up = -up;
      });
    }
    return [...found.values()];
  };
  const on = f => (src, reduced, petals, ...args) => f(get(src, reduced, petals), ...args);
  return {
    compile: on(t => ({ W: t.W, H: t.H, yA: t.yA, yB: t.yB, t: t.t, paper: Tessera.paperText(t),
                        creases: t.creases.map(c => ({ x: c.x, label: c.label })),
                        thinnest: Math.min(...t.strokes.map(s => s.len)) })),
    paths: on(paths),
    value: on(Tessera.tessellates),
    folded: on((t, a) => t.creases.filter(c => Tessera.isFolded(c, a)).length),
    sheet: on(Tessera.svgSheet),
    tile: on(Tessera.svgTile),
    paper: on(Tessera.svgFolded),
    steps: on(Tessera.steps),
    fold: on(Tessera.toFOLD),
  };
}
