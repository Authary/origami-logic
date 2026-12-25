"""Rigid pleat model: bits are steps in the paper, gates are rings of crossing pleats."""

from __future__ import annotations

import math
from collections import Counter

import numpy as np

from ...errors import ConstantFormula
from ...logic.formula import Const
from ..base import SIMPLIFY, Pattern, versions
from .folding import PleatModel, PleatPattern
from .layout import build
from .tree import gate_count, leaves, to_gate_tree


class RigidPleatModel(PleatModel):
    name = "rigid-pleat"
    description = "rigid folding, rings of pleats"
    output_name = "output pleat"
    settings = (SIMPLIFY,)

    def build(self, p: Pattern) -> PleatPattern:
        tree = min((to_gate_tree(e) for e in versions(p)), key=gate_count)  # simplified only if it saves gates
        if isinstance(tree, Const):
            raise ConstantFormula(tree.value)
        return PleatPattern(**vars(p), sheet=build(tree))

    def describe(self, p: PleatPattern) -> list[str]:
        s = p.sheet
        kinds = Counter(g.variant.sheet for g in s.gates)
        used = Counter(leaves(s.gates[s.root].node))
        lines = [f"pattern: {len(s.gates)} gates ({', '.join(f'{n} {k}' for k, n in sorted(kinds.items()))}), "
                 f"{len(s.points)} vertices, {len(s.creases)} creases, {len(s.panels)} panels"]
        repeated = [f"{v} ({n} pleats)" for v, n in used.items() if n > 1]
        if repeated:
            lines.append(f"fold all the pleats of a variable the same way, the paper does not force it: "
                         f"{', '.join(repeated)}")
        unused = [v for v in p.variables if v not in used]
        if unused:
            lines.append(f"no effect on the result, so no pleat: {', '.join(unused)}")
        return lines

    def labels(self, p: PleatPattern):
        """(text, (x, y)) for every free pleat end: variable names, constants and OUT."""
        s = p.sheet
        for text, e, _ in self.named_ends(p):
            w = 1 if e.side == "A" else -1
            mid = (s.points[e.t[0]] + s.points[e.t[1]]) / 2
            yield text, tuple(mid + 0.9 * w * np.array([math.cos(e.angle), math.sin(e.angle)]))

    def figure(self, formula, assignment=None, state=None) -> str:
        return self.to_svg(self.compile(formula), assignment, scale=20.0, coloured=True)

    def to_svg(self, p: PleatPattern, env=None, scale=10.0, coloured=False) -> str:
        """`coloured`: the panels in the colours of the 3D view."""
        s, pad = p.sheet, 2.5
        lo, hi = s.points.min(0) - pad, s.points.max(0) + pad
        w, h = (hi - lo) * scale
        xy = lambda q: f"{(q[0] - lo[0]) * scale:.3f},{(hi[1] - q[1]) * scale:.3f}"
        st = self.state(p, env) if env is not None else None
        out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.1f}" height="{h:.1f}" viewBox="0 0 {w:.1f} {h:.1f}">',
               f'<polygon points="{" ".join(xy(s.points[v]) for v in s.outline)}" fill="#f4f4f0" stroke="#111"/>']
        if coloured:
            out += [f'<polygon points="{" ".join(xy(s.points[v]) for v in q)}" fill="rgb{c}"/>'
                    for q, c in zip(s.panels, self.panel_colours(p, st))]
        for a, b in s.creases:
            colour = "#111" if st is None else "#0b4fd6" if st.values[a, b] > 0 else "#c8102e"
            out.append(f'<path d="M{xy(s.points[a])}L{xy(s.points[b])}" stroke="{colour}" fill="none"/>')
        for text, q in self.labels(p):
            x, y = xy(q).split(",")
            out.append(f'<text x="{x}" y="{y}" font-family="sans-serif" font-size="{scale:.0f}" '
                       f'text-anchor="middle" dominant-baseline="central">{text}</text>')
        return "\n".join(out + ["</svg>"])
