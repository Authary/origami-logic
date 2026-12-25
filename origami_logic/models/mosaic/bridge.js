// What the Python side of the mosaic model asks of mosaic.js (see origami_logic/models/javascript.py).
Mosaic => {
  const kept = new Map();  // the last mosaics compiled
  const get = (src, order) => {
    const key = order + " " + src;
    if (!kept.has(key)) {
      if (kept.size >= 4) kept.delete(kept.keys().next().value);
      kept.set(key, Mosaic.compile(src, { order }));
    }
    return kept.get(key);
  };
  return {
    compile: (src, order) => {
      const m = get(src, order);
      return { paper: Mosaic.paperText(m), start: m.start, length: m.length, folds: m.folds.length,
               rows: m.rows.length, cols: m.cols.length, dark: m.cells.filter(c => c.on).length };
    },
    value: (src, order, env) => Mosaic.value(get(src, order), env),
    picture: (src, order, options) => Mosaic.svgMosaic(get(src, order), options),
    pattern: (src, order, options) => Mosaic.svgPattern(get(src, order), options),
    texts: (src, order) => { const m = get(src, order); return Array.from({ length: m.folds.length + 1 }, (_, i) => Mosaic.stepText(m, i)); },
    step: (src, order, i, options) => Mosaic.svgStep(get(src, order), i, options),
    fold: (src, order) => Mosaic.toFOLD(get(src, order)),
  };
}
