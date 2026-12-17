"""Rigid pleat model: bits are steps in the paper, gates are rings of crossing pleats."""
from __future__ import annotations
import math
from collections import Counter, deque
from dataclasses import dataclass
import numpy as np
from ... import formula as F
from ...simplify import simplify as simplify_formula
from ..base import Capabilities, ConstantFormula, FoldingModel, Reading
from . import geometry as geo
from .gates import crease
from .layout import Sheet, build
from .tree import gate_count, leaves, to_gate_tree


EXPORT_ANGLE = 60  # degrees, sharpest crease of the exported foldings


@dataclass
class Pattern:
    text: str
    expr: object
    variables: list
    sheet: Sheet

    def __post_init__(self):
        s = self.sheet
        self.twin = {(p[i - 1], p[i]): n for n, p in enumerate(s.panels) for i in range(len(p))}
        local = [geo.triangulate(s.points[p]) for p in s.panels]
        self.triangles = np.array([[p[i] for i in t] for p, ts in zip(s.panels, local) for t in ts])
        self.triangle_panel = np.array([n for n, ts in enumerate(local) for _ in ts])
        level = [n for n, t in enumerate(s.tags) if (t is None or t[0] == "centre")]
        self.base_panel = max(level, key=lambda n: geo.area(s.points[s.panels[n]]))
        n = len(s.panels)
        self.touching = np.eye(n, dtype=bool)
        for (a, b), k in self.twin.items():
            if (b, a) in self.twin:
                self.touching[k, self.twin[b, a]] = True


@dataclass
class FoldState:
    values: dict  # crease -> tan(fold/2), scaled so the largest is 1. Positive = valley.
    inputs: list  # per gate, its two input bits


class RigidPleatModel(FoldingModel):
    name = "rigid-pleat"
    output_name = "output pleat"
    check_text = "the rigid panels fit together for every input"
    forced_text = "forced once the input pleats are folded"
    description = "rigid folding, rings of pleats"
    capabilities = Capabilities(rigid_motion=True, crossings=False, fan_out=False,
                                repeated_vars_tied=False, fold_angle="continuous")

    def compile(self, text: str, simplify: bool = True) -> Pattern:
        expr = F.parse(text)
        tree = to_gate_tree(expr)
        if simplify:  # kept only if it saves gates
            tree = min(tree, to_gate_tree(simplify_formula(expr)), key=gate_count)
        if isinstance(tree, F.Const):
            raise ConstantFormula(tree.value)
        return Pattern(text, expr, F.variables(expr), build(tree))

    def describe(self, p: Pattern) -> list[str]:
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

    def folding_notes(self, p: Pattern, env) -> list[str]:
        st = self.state(p, env)
        angle = self.safe_angle(p, st)
        if not angle:
            return ["the panels collide as soon as the sheet folds: no folding angles exported"]
        k = math.tan(math.radians(angle) / 2)
        least = math.degrees(2 * math.atan(k * min(map(abs, st.values.values()))))
        return [f"folded until the sharpest crease is at {angle}°, without collisions; "
                f"the shallowest is then at {least:.2g}°"]

    # ----- folding
    def state(self, p: Pattern, env: dict[str, int]) -> FoldState:
        """Fold values of every crease for one assignment.

        Each gate fixes only the ratios between its folds, so a gate is rescaled until the pleat it
        shares with its parent has the parent's value.
        """
        missing = set(p.variables) - set(env)
        if missing:
            raise ValueError(f"missing values for {sorted(missing)}")
        gates, inputs, scale = p.sheet.gates, [None] * len(p.sheet.gates), [0.0] * len(p.sheet.gates)

        def bits(i):
            g = gates[i]
            xy = []
            for k in g.variant.inputs:
                if k in g.children:
                    xy.append(bits(g.children[k]))
                else:
                    node = getattr(g.node, k)
                    xy.append(int(node.value if isinstance(node, F.Const) else env[node.name]))
            inputs[i] = tuple(xy)
            return int(g.variant.line_value(*xy, g.variant.data.output) > 0)

        def rescale(i, s):
            scale[i] = s
            for k, j in gates[i].children.items():
                child = gates[j].variant
                r = s * gates[i].variant.line_value(*inputs[i], gates[i].variant.line_of(k)) \
                    / child.line_value(*inputs[j], child.data.output)
                assert r > 0, "a shared pleat has opposite bits in its two gates"
                rescale(j, r)

        bits(p.sheet.root)
        rescale(p.sheet.root, 1.0)
        v = {c: scale[g] * gates[g].variant.value(*inputs[g], src) for c, (g, src) in p.sheet.creases.items()}
        top = max(map(abs, v.values()))
        return FoldState({c: x / top for c, x in v.items()}, inputs)

    def pose(self, p: Pattern, st: FoldState, sharpest: float):
        """3D vertices when the sharpest crease is folded by `sharpest` degrees, and the largest
        disagreement between neighbouring panels (zero, up to rounding, for a rigid folding)."""
        s, k = p.sheet, math.tan(math.radians(sharpest) / 2)
        place = {p.base_panel: (np.eye(3), np.zeros(3))}
        queue, gap = deque([p.base_panel]), 0.0
        while queue:
            n = queue.popleft()
            R0, o0 = place[n]
            panel = s.panels[n]
            for i in range(len(panel)):
                a, b = panel[i - 1], panel[i]
                m = p.twin.get((b, a))
                if m is None:
                    continue
                R, o = geo.hinge(s.points[b], s.points[a], 2 * math.atan(st.values[crease(a, b)] * k))
                R, o = R0 @ R, R0 @ o + o0
                if m in place:
                    q = np.c_[s.points[s.panels[m]], np.zeros(len(s.panels[m]))]
                    gap = max(gap, np.abs(q @ R.T + o - q @ place[m][0].T - place[m][1]).max())
                else:
                    place[m] = (R, o)
                    queue.append(m)
        X = np.zeros((len(s.points), 3))
        for n, (R, o) in place.items():
            q = np.c_[s.points[s.panels[n]], np.zeros(len(s.panels[n]))]
            X[s.panels[n]] = q @ R.T + o
        return X, gap

    def collides(self, p: Pattern, X) -> bool:
        return geo.triangles_collide(p.triangle_panel, p.triangles, X, p.touching)

    def safe_fold(self, p: Pattern, st: FoldState, limit=120, step=10) -> int:
        """Largest tested fold (degrees) reached from flat without a collision."""
        ok = 0
        for d in range(step, limit + 1, step):
            if self.collides(p, self.pose(p, st, d)[0]):
                break
            ok = d
        return ok

    def safe_angle(self, p: Pattern, st: FoldState) -> int:
        """safe_fold up to EXPORT_ANGLE. The last answer is kept: drawing, exporting and
        describing a folding all need it."""
        last = getattr(p, "_safe", None)
        if last is None or last[0] != st.values:
            last = p._safe = (st.values, self.safe_fold(p, st, limit=EXPORT_ANGLE))
        return last[1]

    # ----- reading and checking
    @staticmethod
    def bit_from_folds(p: Pattern, st: FoldState, end) -> int:
        """1 = valley on the pleat's right-hand crease = the paper steps up towards the ring's middle."""
        return int(st.values[crease(end.v[0], end.t[0])] > 0)

    def output_ends(self, p: Pattern):
        s = p.sheet
        out = s.gates[s.root].variant.data.output
        return [e for e in s.ends if e.gate == s.root and e.line == out]

    def read_output(self, p: Pattern, env) -> int:
        st = self.state(p, env)
        bits = {self.bit_from_folds(p, st, e) for e in self.output_ends(p)}
        assert len(bits) == 1
        return bits.pop()

    def read(self, p: Pattern, env) -> Reading:
        # Forced, given proper input pleats: every gate sheet has exactly one output per input
        # row (enumerate_states, run by the tests), and joined gates share their whole pleat.
        return Reading(bool(self.read_output(p, env)), bool(F.evaluate(p.expr, env)), True)

    def verify(self, p: Pattern, angles=(5, 30, 60, 90), max_rows=None) -> list[str]:
        s, problems = p.sheet, []
        loop = s.points[s.outline]
        total = sum(geo.area(s.points[q]) for q in s.panels)
        if not geo.is_simple(loop) or abs(geo.area(loop) - total) > 1e-6 * total:
            problems.append("the flat sheet overlaps itself")
        for q in s.panels:
            if geo.area(s.points[q]) <= 0 or not geo.is_simple(s.points[q]):
                problems.append("a panel is not a simple polygon")
                break
        for n, env in enumerate(F.assignments(p.variables)):
            if max_rows is not None and n >= max_rows:
                break
            st = self.state(p, env)
            if self.read_output(p, env) != F.evaluate(p.expr, env):
                problems.append(f"wrong output for {env}")
            size = np.ptp(s.points)
            for a in angles:
                gap = self.pose(p, st, a)[1]
                if gap > 1e-9 * size:
                    problems.append(f"panels do not fit for {env} at {a} degrees (gap {gap:.1e})")
        return problems

    # ----- export
    def labels(self, p: Pattern):
        """(text, (x, y)) for every free pleat end: variable names, constants and OUT."""
        s, out = p.sheet, []
        for e in s.ends:
            g = s.gates[e.gate]
            d = g.variant.data
            if e.line == d.output:
                if e.gate != s.root:
                    continue
                text = "OUT"
            elif e.line in d.constants:
                text = str(g.variant.constant)
            else:
                which = "a" if g.variant.line_of("a") == e.line else "b"
                if which in g.children:
                    continue
                node = getattr(g.node, which)
                text = str(int(node.value)) if isinstance(node, F.Const) else node.name
            w = 1 if e.side == "A" else -1
            mid = (s.points[e.t[0]] + s.points[e.t[1]]) / 2
            out.append((text, tuple(mid + 0.9 * w * np.array([math.cos(e.angle), math.sin(e.angle)]))))
        return out

    def to_fold(self, p: Pattern, env=None, sharpest=None) -> dict:
        """By default, folded as far as EXPORT_ANGLE, or less if the panels would collide."""
        s = p.sheet
        border = {crease(a, b) for (a, b) in p.twin if (b, a) not in p.twin}
        edges = sorted(border | set(s.creases))
        fold = {"file_spec": 1.1, "file_creator": "origami_logic rigid-pleat", "file_title": p.text,
                "frame_classes": ["creasePattern"], "vertices_coords": s.points.tolist(),
                "edges_vertices": [list(e) for e in edges], "faces_vertices": s.panels,
                "edges_assignment": ["B" if e in border else "U" for e in edges]}
        if env is not None:
            st = self.state(p, env)
            if sharpest is None:
                sharpest = self.safe_angle(p, st)
            k = math.tan(math.radians(sharpest) / 2)
            fold["edges_assignment"] = ["B" if e in border else "V" if st.values[e] > 0 else "M" for e in edges]
            fold["edges_foldAngle"] = [0.0 if e in border else math.degrees(2 * math.atan(st.values[e] * k))
                                       for e in edges]
            fold["file_frames"] = [{"frame_title": " ".join(f"{a}={int(b)}" for a, b in env.items()),
                                    "frame_classes": ["foldedForm"], "frame_parent": 0, "frame_inherit": True,
                                    "vertices_coords": self.pose(p, st, sharpest)[0].tolist()}]
        return fold

    def to_svg(self, p: Pattern, env=None, scale=10.0) -> str:
        s, pad = p.sheet, 2.5
        lo, hi = s.points.min(0) - pad, s.points.max(0) + pad
        w, h = (hi - lo) * scale
        xy = lambda q: f"{(q[0] - lo[0]) * scale:.3f},{(hi[1] - q[1]) * scale:.3f}"
        st = self.state(p, env) if env is not None else None
        out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.1f}" height="{h:.1f}" viewBox="0 0 {w:.1f} {h:.1f}">',
               f'<polygon points="{" ".join(xy(s.points[v]) for v in s.outline)}" fill="#f4f4f0" stroke="#111"/>']
        for a, b in s.creases:
            colour = "#111" if st is None else "#0b4fd6" if st.values[a, b] > 0 else "#c8102e"
            out.append(f'<path d="M{xy(s.points[a])}L{xy(s.points[b])}" stroke="{colour}" fill="none"/>')
        for text, q in self.labels(p):
            x, y = xy(q).split(",")
            out.append(f'<text x="{x}" y="{y}" font-family="sans-serif" font-size="{scale:.0f}" '
                       f'text-anchor="middle" dominant-baseline="central">{text}</text>')
        return "\n".join(out + ["</svg>"])
