// What the Python side of the branch model asks of branch.js (see origami_logic/models/javascript.py).
Branch => {
  const kept = new Map();  // the last formulas compiled
  const get = src => {
    if (!kept.has(src)) {
      if (kept.size >= 4) kept.delete(kept.keys().next().value);
      kept.set(src, Branch.compile(src));
    }
    return kept.get(src);
  };
  // the closed parts to show: those of the false literals, or all those closed in the end
  const closed = (b, env, show) => {
    if (!env) return new Set();
    const e = Branch.evaluation(b, env);
    return show === "left" ? e.closed : new Set(e.steps[0].next);
  };
  return {
    compile: src => { const b = get(src); return { tips: b.tips.length, paper: Branch.paperText(b) }; },
    value: (src, env) => { const b = get(src), e = Branch.evaluation(b, env); return { value: e.value, closed: e.closed.size, parts: b.parts.length }; },
    problems: (src, env) => Branch.evaluation(get(src), env).steps.map(s => Branch.clashes(get(src), s.closed).bad),
    plant: (src, env, show, options) => { const b = get(src); return Branch.svgPlant(b, closed(b, env, show), options); },
    pattern: (src, options) => Branch.svgPattern(get(src), new Set(), options),
    regions: (src, options) => Branch.svgRegions(get(src), options),
    making: (src, options) => Branch.making(get(src), options),
    reading: (src, env, options) => Branch.reading(get(src), env, options),
    fold: (src, env, show) => { const b = get(src); return Branch.toFOLD(b, closed(b, env, show)); },
  };
}
