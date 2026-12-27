"""Loom: a formula woven from threads, on one uncut sheet that folds flat only when it is true.

Designed by the "origami loom" handoff (see docs/loom.md). A thread is a pleat; its bit is the
side its upper scale lies on. Every crease is mandatory and none is prescribed mountain or
valley, so the folded outline is the same for every input: only the order of the layers
changes. The tiles tie threads together or say of three of them that they are not all equal,
and the sheet's flat-folded states are exactly the choices of a state for each tile that agree
along the threads (the designer's gluing theorem, resting on a finite computer check).
With the rest thread r held at 0, the sheet folds flat exactly for the inputs that make the
formula true, and does not fold flat at all for the others.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from xml.sax.saxutils import escape

import numpy as np

from ...errors import ConstantFormula, LayoutError
from ...logic.formula import Const
from ...logic.simplify import simplify
from ...output.fold import FoldedSheet, flat_angles
from ...output.paper import Band, Label, nothing, opaque
from ...output.svg import SERIF, document
from ..base import COLOURS, SIMPLIFY, FoldingModel, Pattern, versions
from .geometry import S, Sheet, weave
from .layers import Layers
from .logic import Weaving

MAX_TILES = 3000  # beyond, the layer order takes minutes to solve
MARGIN = 60.0     # round the sheet, for the labels, in pixels

PAGE, INK, MUTED = "#f7f3ea", "#2b2622", "#7d7266"
MOUNTAIN, VALLEY = "#b8371f", "#1d4e79"
STRIP, CORE = "#dccdb2", "#c9973f"
SCALES = ["#f4e9d3", "#efe2ca", "#f1e6d6", "#ede0c6", "#f3e8cf", "#efe4d2"]


@dataclass
class LoomPattern(Pattern):
    weaving: Weaving
    sheet: Sheet
    _layers: Layers | None = None
    _states: dict = field(default_factory=dict)


class LoomModel(FoldingModel):
    name = "loom"
    description = "Loom: woven threads, folds flat only when true"
    page = ("How it was designed", "loom-design/")
    settings = (SIMPLIFY, COLOURS)
    output_name = "folds flat"
    forced_text = "decided by the crease pattern alone: every crease is folded, none is prescribed"

    def build(self, p: Pattern) -> LoomPattern:
        simple = simplify(p.expr)
        if isinstance(simple, Const):
            raise ConstantFormula(simple.value)
        weaving = min((Weaving(e, p.variables) for e in versions(p)), key=lambda w: len(w.rows) * len(w.rows[0]))
        tiles = len(weaving.rows) * len(weaving.rows[0])
        if tiles > MAX_TILES:
            raise LayoutError(f"this formula needs {tiles} tiles, more than the limit of {MAX_TILES}")
        return LoomPattern(**vars(p), weaving=weaving, sheet=weave(weaving.rows))

    def describe(self, p: LoomPattern) -> list[str]:
        w, s = p.weaving, p.sheet
        hidden = len(w.threads) - len(p.variables) - 1
        return [f"one sheet woven from {len(w.rows)} x {len(w.rows[0])} tiles: {len(p.variables)} "
                f"input thread{'s' * (len(p.variables) != 1)}, the rest thread r, {hidden} hidden "
                f"thread{'s' * (hidden != 1)} and {len(w.laws)} law{'s' * (len(w.laws) != 1)}; "
                f"{len(s.vertices)} vertices, {len(s.edges)} edges, {len(s.faces)} faces",
                "every crease is folded and none is prescribed mountain or valley; the threads "
                "enter on the left, read eastwards: 1 when the upper scale lies on top "
                "(upper crease a mountain), 0 when the lower one does",
                "hold r at 0: the sheet then folds flat exactly for the inputs that make the "
                "formula true, and not at all for the others"]

    # ----- folding
    def layers(self, p: LoomPattern) -> Layers:
        if p._layers is None:
            p._layers = Layers(p.sheet)
        return p._layers

    def state(self, p: LoomPattern, env):
        """The true literals of a flat folding with these inputs and r at 0, or None."""
        bits = tuple(p.values(env).values())
        if bits not in p._states:
            L = self.layers(p)
            lits = [L.mountain(p.sheet.ports["W%d" % i][0]) for i in range(len(bits) + 1)]
            p._states[bits] = L.solve([x if b else -x for x, b in zip(lits, bits + (False,))])
        return p._states[bits]

    def outcome(self, p: LoomPattern, env):
        return self.state(p, env) is not None, True

    def folding_notes(self, p: LoomPattern, env) -> list[str]:
        st = self.state(p, env)
        if st is None:
            return ["with these inputs and r at 0 the sheet has no flat folding: the formula is false"]
        m = sum(self.layers(p).mountain(k) in st for k, (_, _, t) in enumerate(p.sheet.edges) if t != "B")
        return [f"a flat folding with r at 0: {m} mountains and "
                f"{sum(t != 'B' for _, _, t in p.sheet.edges) - m} valleys, seen from the front"]

    def _assignment(self, p: LoomPattern, env):
        """M, V or B for every edge, or U for the creases if there is no flat folding."""
        st = None if env is None else self.state(p, env)
        if st is None:
            return [t for _, _, t in p.sheet.edges]
        L = self.layers(p)
        return ["B" if t == "B" else "M" if L.mountain(k) in st else "V"
                for k, (_, _, t) in enumerate(p.sheet.edges)]

    # ----- output
    def sheet(self, p: LoomPattern, env=None) -> FoldedSheet:
        s, st = p.sheet, None if env is None else self.state(p, env)
        out = FoldedSheet(s.vertices.tolist(), [[a, b] for a, b, _ in s.edges], self._assignment(p, env), s.faces)
        out.extra = {"logic:tiles": p.weaving.rows,
                     "logic:ports": {n: {"direction": "in", "left_edge": s.ports["W%d" % i][0],
                                         "right_edge": s.ports["W%d" % i][1]}
                                     for i, n in enumerate(p.variables + ["r"])},
                     "logic:reading": "bit = 1 iff left_edge is M (the left-hand scale on top), "
                                      "seen from the front; r is held at 0"}
        if env is None:
            return out
        out.inputs = p.values(env)
        out.extra["logic:folds_flat"] = st is not None
        if st is None:
            return out
        out.angles = flat_angles(out.marks)
        L = self.layers(p)
        folded = np.zeros_like(s.vertices)
        for f, vs in enumerate(s.faces):
            folded[vs] = L.folded[f]
        out.folded, out.orders = folded.tolist(), []
        for (i, j), x in L.var.items():
            top, under = (i, j) if x in st else (j, i)
            out.orders.append([top, under, 1 if L.up[under] else -1])
        return out

    def to_paper(self, p: LoomPattern, env) -> str:
        if self.state(p, env) is None:
            return nothing(p.title(env), ["No folded paper to show: the formula is false for these inputs,",
                                          "and this sheet then cannot be folded flat."])
        s = self.sheet(p, env)
        labels = []
        for i, name in enumerate(p.variables + ["r"]):
            ends = [complex(*s.folded[v]) for k in p.sheet.ports[f"W{i}"] for v in s.edges[k]]
            value = name != "r" and bool(env[name])
            labels.append(Label(f"{name} = {int(value)}", sum(ends) / len(ends), "left", value))
        return opaque(s, p.title(env), labels,
                      _threads(p.sheet, s) if p.settings["colours"] == "values" else None)

    def figure(self, formula, assignment=None, state=None) -> str:
        return self.to_svg(self.compile(formula), assignment, width=400.0)  # small, with large letters

    def to_svg(self, p: LoomPattern, env=None, width=1000.0) -> str:
        s = p.sheet
        W, H = s.size
        k = (width - 2 * MARGIN) / W  # pixels per unit
        margin = MARGIN / k  # in sheet units
        height = H * k + 2 * MARGIN

        def xy(q):
            return f"{(q[0] + margin) * k:.2f},{(margin - q[1]) * k:.2f}"

        cores = {frozenset(ids) for *_, ids in s.knots}
        body = []
        for vs in s.faces:
            key = frozenset(vs)
            if key in cores:
                fill = CORE
            elif key in s.strips:
                fill = STRIP
            else:
                c = s.vertices[vs].mean(0)
                fill = SCALES[(int(c[0] // S) + 2 * int(-c[1] // S)) % len(SCALES)]
            body.append(f'<polygon points="{" ".join(xy(s.vertices[v]) for v in vs)}" fill="{fill}"/>')
        asg = self._assignment(p, env)
        thin = max(0.12 * k, 0.5)  # pixels
        for (a, b, t), x in zip(s.edges, asg):
            if t == "B":
                continue
            style = {"M": f'stroke="{MOUNTAIN}"',
                     "V": f'stroke="{VALLEY}" stroke-dasharray="{3 * thin:.2f} {2 * thin:.2f}"'
                     }.get(x, f'stroke="{MUTED}"')
            body.append(f'<path d="M{xy(s.vertices[a])}L{xy(s.vertices[b])}" {style}/>')
        body.append(f'<rect x="{margin * k:.2f}" y="{margin * k:.2f}" width="{W * k:.2f}" '
                    f'height="{H * k:.2f}" fill="none" stroke="{INK}" stroke-width="{2 * thin:.2f}"/>')
        st = None if env is None else self.state(p, env)
        labels = []
        size = min(0.45 * MARGIN, 0.5 * S * k)  # of the labels, in pixels
        for i, name in enumerate(p.variables + ["r"]):
            a, b, _ = s.edges[s.ports["W%d" % i][0]]
            y = (s.vertices[a][1] + s.vertices[b][1]) / 2
            bit = 0 if name == "r" else None if env is None else int(bool(env[name]))
            if bit is not None:  # the half on top is dark
                labels.append(_glyph(-0.3 * margin, y, 0.4 * size / k, bit, xy, k))
            x, yy = xy((-0.72 * margin, y)).split(",")
            labels.append(f'<text x="{x}" y="{float(yy) + .35 * size:.2f}" font-size="{size:.2f}">'
                          f'{escape(name)}</text>')
        title = p.title(env) + (" (no flat folding)" if env is not None and st is None else "")
        out = [               f'<g stroke-width="{thin:.3f}" stroke-linecap="round">', *body, "</g>",
               f'<g fill="{INK}" font-style="italic" text-anchor="middle">',
               *labels, "</g>"]
        if env is not None and st is None:
            out.append(f'<text x="{width / 2:.0f}" y="{margin * k * 0.6:.1f}" fill="{MOUNTAIN}" '
                       f'font-size="{min(size, width / 30):.2f}" text-anchor="middle">'
                       "no flat folding: the formula is false for these inputs</text>")
        return document(width, height, out, title, PAGE, SERIF)


def _threads(sheet: Sheet, s: FoldedSheet) -> list[Band]:
    """The faces inside the pleats. A thread says 1 if its crease on the left is a mountain, rows
    being read eastwards and columns southwards: tied threads then have the same value."""
    marks = {frozenset(e): mark for e, mark in zip(s.edges, s.marks)}
    z = [complex(*p) for p in s.points]
    bands = []
    for n, face in enumerate(s.faces):
        if frozenset(face) not in sheet.strips:
            continue
        sides = sorted(zip(face, face[1:] + face[:1]), key=lambda e: -abs(z[e[1]] - z[e[0]]))[:2]
        d = z[sides[0][1]] - z[sides[0][0]]
        row = abs(d.real) > abs(d.imag) - 1e-6
        left = max(sides, key=lambda e: (z[e[0]] + z[e[1]]).imag if row else (z[e[0]] + z[e[1]]).real)
        bands.append(Band(n, marks[frozenset(left)] == "M"))
    return bands


def _glyph(x, y, r, bit, xy, k) -> str:
    """A half-filled circle; the dark half on the side of the scale that lies on top."""
    cx, cy = map(float, xy((x, y)).split(","))
    rk = r * k
    sweep = 1 if bit else 0  # the upper half for 1, the lower half for 0
    return (f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{rk:.2f}" fill="{PAGE}" stroke="{INK}" '
            f'stroke-width="{0.05 * rk:.2f}"/>'
            f'<path d="M{cx - rk:.2f},{cy:.2f}A{rk:.2f},{rk:.2f} 0 0 {sweep} {cx + rk:.2f},{cy:.2f}Z" '
            f'fill="{INK}"/>')
