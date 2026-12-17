"""Twist mandala: one uncut sheet, identical copies of a circuit round a central twist.

The circuit is a sheet of the rigid pleat model. Its output pleat runs into the centre, a ring of
pleats which folds when they all carry the same bit (see tools/design_twist.py). The copies get
the same inputs, so they agree, and the middle of the sheet goes up for 1 and down for 0.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, replace
from pathlib import Path
from xml.sax.saxutils import escape

import numpy as np

from ...errors import LayoutError
from ...formula import Const, parse, variables
from ...simplify import simplify as simplify_formula
from ..base import ConstantFormula
from ..rigid_pleat import geometry as geo
from ..rigid_pleat.gates import GateSheet, crease
from ..rigid_pleat.layout import End, Placed, Sheet, join, outline
from ..rigid_pleat.layout import _build as build_circuit
from ..rigid_pleat.model import Pattern, RigidPleatModel
from ..rigid_pleat.tree import gate_count, to_gate_tree

LINKS = [1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 18, 22, 27, 33, 40, 50, 62, 77, 96, 120, 150, 190, 240, 300, 380, 480, 600]
SIX_ARMS_UP_TO = 8  # gates in the circuit; beyond, 4 arms keep the pattern legible
MAX_GATES = 200     # copies included

TABLE, INK = "#ddd2bf", "#3b3630"
GROUND = (251, 246, 235)                            # panels between the pleats
PLEAT = {1: (214, 158, 46), 0: (150, 164, 172), None: (236, 226, 204)}
CENTRE = {1: (205, 83, 52), 0: (38, 84, 124), None: (236, 226, 204)}  # middle of a gate, by its value
LIGHT = np.array([-0.45, 0.7, 0.55]) / np.linalg.norm([-0.45, 0.7, 0.55])


def _load(g: dict) -> GateSheet:
    values = {tuple(map(int, c.split("_"))): v for c, v in g["crease_values"].items()}
    return GateSheet("TWIST", g["vertices"], g["panels"], g["panel_line"], g["line_angle"], 0, 0, 0, [],
                     {int(k): e for k, e in g["ends"].items()}, {1: values})


TWISTS = {int(n): _load(g) for n, g in
          json.loads((Path(__file__).parent / "twists.json").read_text()).items()}


@dataclass(frozen=True)
class Twist:
    """The central ring, seen as a gate whose inputs are the copies of the circuit."""
    arms: int
    sheet = "TWIST"

    @property
    def inputs(self):
        return range(self.arms)

    @property
    def data(self) -> GateSheet:
        return TWISTS[self.arms]

    def line_of(self, k: int) -> int:
        return k

    def value(self, *args) -> float:
        *bits, c = args
        if len(set(bits)) != 1:
            raise AssertionError("the copies of the circuit disagree")
        return self.data.values[1][c] * (1 if bits[0] else -1)

    def line_value(self, *args) -> float:
        *bits, line = args
        e = self.data.ends[line]["A"]
        return self.value(*bits, crease(e["v"][0], e["t"][0]))


def _centre(arms: int) -> Sheet:
    g = TWISTS[arms]
    tags = [("pleat", 0, line) if line >= 0 else None for line in g.panel_line]
    tags[-1] = ("centre", 0)
    ends = [End(0, line, s, tuple(e[s]["v"]), tuple(e[s]["t"]), g.line_angle[line])
            for line, e in g.ends.items() for s in "AB"]
    panels = [list(p) for p in g.panels]
    s = Sheet(np.array(g.vertices, float), panels, tags, {c: (0, c) for c in g.values[1]},
              [Placed(Twist(arms), None, {})], ends, 0)
    s.outline = outline(panels)
    return s


def _surround(arms: int, circuit: Sheet) -> Sheet:
    """Attach a copy to every pleat of the centre, all with the same link, as close as possible."""
    out = circuit.gates[circuit.root].variant.data.output
    best = None
    for side in "AB":
        ce = next(e for e in circuit.ends if (e.gate, e.line) == (circuit.root, out) and e.side != side)
        for link in LINKS:
            s = _centre(arms)
            for line in range(arms):
                pe = next(e for e in s.ends if (e.gate, e.line, e.side) == (0, line, side))
                at = len(s.gates) + circuit.root
                s = join(s, pe, circuit, ce, link)
                if s is None:
                    break
                s.gates[0] = replace(s.gates[0], children={**s.gates[0].children, line: at})
            if s is not None:
                size = np.linalg.norm(s.points, axis=1).max()
                if best is None or size < best[0]:
                    best = size, s
                break
    if best is None:
        raise LayoutError("no mandala without overlaps was found for this formula")
    return best[1]


class TwistModel(RigidPleatModel):
    name = "twist"
    description = "twist mandala, on a single sheet"
    output_name = "centre of the sheet"

    def compile(self, text: str, simplify: bool = True) -> Pattern:
        expr = parse(text)
        trees = [to_gate_tree(expr)] + ([to_gate_tree(simplify_formula(expr))] if simplify else [])
        for t in trees:
            if isinstance(t, Const):
                raise ConstantFormula(t.value)
        trees.sort(key=gate_count)  # stable: the formula as written, unless simplifying saves gates
        n = gate_count(trees[0])
        arms = 6 if n <= SIX_ARMS_UP_TO else 4
        if arms * n > MAX_GATES:
            raise LayoutError(f"this formula needs {arms * n} gates on one sheet, "
                              f"more than the limit of {MAX_GATES}")
        # a circuit can be fine alone but not fit round the centre: try looser ones
        for tree in dict.fromkeys(trees):
            for start in (0, 4, 7, 10):
                try:
                    sheet = _surround(arms, build_circuit(tree, start))
                except LayoutError:
                    continue
                return Pattern(text, expr, variables(expr), sheet)
        raise LayoutError("no mandala without overlaps was found for this formula")

    def describe(self, p: Pattern) -> list[str]:
        s = p.sheet
        arms = s.gates[0].variant.arms
        return [f"one sheet: {arms} copies of a circuit of {(len(s.gates) - 1) // arms} gates round a twist; "
                f"{len(s.points)} vertices, {len(s.creases)} creases, {len(s.panels)} panels",
                "fold all the pleats of a variable the same way, in every copy"]

    # ----- drawing
    def to_svg(self, p: Pattern, env=None, width=1000.0) -> str:
        s = p.sheet
        if env is None:
            X, gate_bits = np.c_[s.points, np.zeros(len(s.points))], None
        else:
            st = self.state(p, env)
            X, _ = self.pose(p, st, self.safe_angle(p, st))
            gate_bits = [int(g.variant.line_value(*xy, g.variant.data.output) > 0)
                         for g, xy in zip(s.gates, st.inputs)]
        half = np.abs(X[:, :2]).max() + 2.2
        k = width / (2 * half)

        def xy(q):
            return f"{(q[0] + half) * k:.2f},{(half - q[1]) * k:.2f}"

        def bit(tag):  # of the pleat or the gate a panel belongs to
            if tag is None or env is None:
                return None
            if tag[0] == "centre":
                return gate_bits[tag[1]]
            return int(s.gates[tag[1]].variant.line_value(*st.inputs[tag[1]], tag[2]) > 0)

        body = []
        if env is not None:  # shadow of the sheet
            rim = " ".join(xy(X[v] + (0.35, -0.5, 0)) for v in s.outline)
            body.append(f'<polygon points="{rim}" fill="{INK}" fill-opacity="0.28"/>')
        for n in sorted(range(len(s.panels)), key=lambda n: X[s.panels[n], 2].mean()):
            q, tag = X[s.panels[n]], s.tags[n]
            base = GROUND if tag is None else (CENTRE if tag[0] == "centre" else PLEAT)[bit(tag)]
            shade = 1.0
            if env is not None:
                normal = sum(np.cross(q[i] - q[0], q[i + 1] - q[0]) for i in range(1, len(q) - 1))
                shade = 1 + 0.8 * (abs(normal @ LIGHT) / np.linalg.norm(normal) - LIGHT[2])  # 1 if level
            c = "#" + "".join(f"{min(255, round(v * shade)):02x}" for v in base)
            body.append(f'<polygon points="{" ".join(map(xy, q))}" fill="{c}" stroke="{c}"/>')
        if env is None:
            rim = " ".join(xy(X[v]) for v in s.outline)
            body.append(f'<polygon points="{rim}" fill="none" stroke="{INK}" stroke-width="{.07 * k:.3f}"/>')
            body += [f'<path d="M{xy(X[a])}L{xy(X[b])}" stroke="{INK}" stroke-width="{.05 * k:.3f}"/>'
                     for a, b in s.creases]
        labels = []
        for text, e, by_hand in self._input_ends(p):
            if env is not None and not by_hand:
                continue  # a finished folding needs no reminder of the constants
            tip = (X[e.t[0]] + X[e.t[1]]) / 2
            away = tip - (X[e.v[0]] + X[e.v[1]]) / 2
            q = tip + 0.75 * away / np.linalg.norm(away)
            x, y = xy(q).split(",")
            size = k * min(1.1, 4 / len(text))
            labels.append(f'<text x="{x}" y="{float(y) + .35 * size:.2f}" font-size="{size:.2f}">{escape(text)}</text>')
        n = f"{width:.0f}"
        return "\n".join([
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{n}" height="{n}" viewBox="0 0 {n} {n}">',
            f"<title>{escape(p.text)}</title>", f'<rect width="{n}" height="{n}" fill="{TABLE}"/>',
            f'<g stroke-width="{.02 * k:.3f}" stroke-linejoin="round">', *body, "</g>",
            f'<g fill="{INK}" font-family="Georgia, serif" font-style="italic" text-anchor="middle">',
            *labels, "</g>", "</svg>"])

    def _input_ends(self, p: Pattern):
        """(text, end, is it a variable) for every pleat end that is folded by hand."""
        for e in p.sheet.ends:
            g = p.sheet.gates[e.gate]
            v = g.variant
            if isinstance(v, Twist) or e.line == v.data.output:
                continue
            if e.line in v.data.constants:
                yield str(v.constant), e, False
                continue
            which = "a" if v.line_of("a") == e.line else "b"
            if which not in g.children:
                node = getattr(g.node, which)
                const = isinstance(node, Const)
                yield str(int(node.value)) if const else node.name, e, not const

    def labels(self, p: Pattern):
        return [(t, tuple(p.sheet.points[e.t[0]])) for t, e, _ in self._input_ends(p)]
