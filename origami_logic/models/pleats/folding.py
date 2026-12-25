"""How a sheet of pleats folds: shared by the models rigid-pleat and twist."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from ...logic.formula import Const, assignments, evaluate
from ..base import SCENE_STEPS, FoldingModel, Pattern
from . import geometry as geo
from .gates import crease
from .layout import Sheet

# colours of the panels, by the bit they carry
GROUND = (251, 246, 235)                            # panels between the pleats
PLEAT = {1: (214, 158, 46), 0: (150, 164, 172), None: (236, 226, 204)}
CENTRE = {1: (205, 83, 52), 0: (38, 84, 124), None: (236, 226, 204)}  # middle of a gate, by its value
EXPORT_ANGLE = 60  # degrees, sharpest crease of the exported foldings


class Hinges:
    """The creases as pairs of panels, in arrays, to place all the panels at once (see `pose`)."""

    def __init__(self, s: Sheet, twin: dict, base: int):
        self.creases = sorted(s.creases)
        index = {c: i for i, c in enumerate(self.creases)}
        rows, leaving = [], [[] for _ in s.panels]
        for n, panel in enumerate(s.panels):
            for a, b in zip([panel[-1], *panel], panel):
                m = twin.get((b, a))
                if m is not None:
                    leaving[n].append(len(rows))
                    rows.append((n, m, a, b, index[crease(a, b)]))
        self.start, self.end, self.a, self.b, self.crease = np.array(rows, int).reshape(-1, 5).T
        # a tree from the base panel, level by level
        self.levels, seen, front = [], {base}, [base]
        while front:
            level = []
            for n in front:
                for i in leaving[n]:
                    if rows[i][1] not in seen:
                        seen.add(rows[i][1])
                        level.append(i)
            front = [rows[i][1] for i in level]
            if level:
                self.levels.append(np.array(level))
        # corners of the panels, the last one repeated to have as many everywhere
        most = max(map(len, s.panels))
        self.ids = np.array([list(p) + [p[-1]] * (most - len(p)) for p in s.panels])
        self.corners = np.concatenate([s.points[self.ids], np.zeros((*self.ids.shape, 1))], 2)


@dataclass
class PleatPattern(Pattern):
    sheet: Sheet
    _safe: tuple | None = field(default=None, repr=False)  # see PleatModel.safe_angle

    def __post_init__(self):
        s = self.sheet
        self.twin = {(p[i - 1], p[i]): n for n, p in enumerate(s.panels) for i in range(len(p))}
        local = [geo.triangulate(s.points[p]) for p in s.panels]
        self.triangles = np.array([[p[i] for i in t] for p, ts in zip(s.panels, local) for t in ts])
        self.triangle_panel = np.array([n for n, ts in enumerate(local) for _ in ts])
        level = [n for n, t in enumerate(s.tags) if (t is None or t[0] == "centre")]
        self.base_panel = max(level, key=lambda n: geo.area(s.points[s.panels[n]]))
        self.hinges = Hinges(s, self.twin, self.base_panel)
        n = len(s.panels)
        self.touching = np.eye(n, dtype=bool)
        for (a, b), k in self.twin.items():
            if (b, a) in self.twin:
                self.touching[k, self.twin[b, a]] = True


@dataclass
class FoldState:
    values: dict  # crease -> tan(fold/2), scaled so the largest is 1. Positive = valley.
    inputs: list  # per gate, its two input bits


class PleatModel(FoldingModel):
    """The folding, its checks and its exports; the models choose the sheet and draw it."""
    check_text = "the rigid panels fit together for every input"
    forced_text = "forced once the input pleats are folded"

    def folding_notes(self, p: PleatPattern, env) -> list[str]:
        st = self.state(p, env)
        angle = self.safe_angle(p, st)
        if not angle:
            return ["the panels collide as soon as the sheet folds: no folding angles exported"]
        k = math.tan(math.radians(angle) / 2)
        least = math.degrees(2 * math.atan(k * min(map(abs, st.values.values()))))
        return [f"folded until the sharpest crease is at {angle}°, without collisions; "
                f"the shallowest is then at {least:.2g}°"]

    # ----- folding
    def state(self, p: PleatPattern, env: dict[str, int]) -> FoldState:
        """Fold values of every crease for one assignment.

        Each gate fixes only the ratios between its folds, so a gate is rescaled until the pleat it
        shares with its parent has the parent's value.
        """
        env = p.values(env)
        gates, inputs, scale = p.sheet.gates, [None] * len(p.sheet.gates), [0.0] * len(p.sheet.gates)

        def bits(i):
            g = gates[i]
            xy = []
            for k in g.variant.inputs:
                if k in g.children:
                    xy.append(bits(g.children[k]))
                else:
                    node = getattr(g.node, k)
                    xy.append(int(node.value if isinstance(node, Const) else env[node.name]))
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

    def pose(self, p: PleatPattern, st: FoldState, sharpest: float):
        """3D vertices when the sharpest crease is folded by `sharpest` degrees, and the largest
        disagreement between neighbouring panels (zero, up to rounding, for a rigid folding)."""
        s, k = p.sheet, math.tan(math.radians(sharpest) / 2)
        h = p.hinges
        values = np.array([st.values[c] for c in h.creases])
        R1, o1 = geo.hinges(s.points[h.b], s.points[h.a], 2 * np.arctan(values[h.crease] * k))
        n = len(s.panels)
        R, o = np.empty((n, 3, 3)), np.zeros((n, 3))
        R[p.base_panel] = np.eye(3)

        def across(i):  # motions of the panels reached through these hinges
            R0, o0 = R[h.start[i]], o[h.start[i]]
            return R0 @ R1[i], np.einsum("nij,nj->ni", R0, o1[i]) + o0

        for level in h.levels:
            R[h.end[level]], o[h.end[level]] = across(level)

        def corners(R, o, panels):
            return np.einsum("nij,nkj->nki", R, h.corners[panels]) + o[:, None]

        every = np.arange(len(h.end))
        gap = np.abs(corners(*across(every), h.end) - corners(R[h.end], o[h.end], h.end)).max() if len(every) else 0.0
        X = np.zeros((len(s.points), 3))
        X[h.ids] = corners(R, o, np.arange(n))
        return X, float(gap)

    def collides(self, p: PleatPattern, X) -> bool:
        return geo.triangles_collide(p.triangle_panel, p.triangles, X, p.touching)

    def safe_fold(self, p: PleatPattern, st: FoldState, limit=120, step=10) -> int:
        """Largest tested fold (degrees) reached from flat without a collision."""
        ok = 0
        for d in range(step, limit + 1, step):
            if self.collides(p, self.pose(p, st, d)[0]):
                break
            ok = d
        return ok

    def safe_angle(self, p: PleatPattern, st: FoldState) -> int:
        """safe_fold up to EXPORT_ANGLE. The last answer is kept: drawing, exporting and
        describing a folding all need it."""
        if p._safe is None or p._safe[0] != st.values:
            p._safe = (st.values, self.safe_fold(p, st, limit=EXPORT_ANGLE))
        return p._safe[1]

    # ----- reading and checking
    @staticmethod
    def bit_from_folds(p: PleatPattern, st: FoldState, end) -> int:
        """1 = valley on the pleat's right-hand crease = the paper steps up towards the ring's middle."""
        return int(st.values[crease(end.v[0], end.t[0])] > 0)

    def output_ends(self, p: PleatPattern):
        s = p.sheet
        out = s.gates[s.root].variant.data.output
        return [e for e in s.ends if e.gate == s.root and e.line == out]

    def read_output(self, p: PleatPattern, env) -> int:
        st = self.state(p, env)
        bits = {self.bit_from_folds(p, st, e) for e in self.output_ends(p)}
        assert len(bits) == 1
        return bits.pop()

    def outcome(self, p: PleatPattern, env):
        # Forced, given proper input pleats: every gate sheet has exactly one output per input
        # row (enumerate_states, run by the tests), and joined gates share their whole pleat.
        return bool(self.read_output(p, env)), True

    def verify(self, p: PleatPattern, angles=(5, 30, 60, 90), max_rows=None) -> list[str]:
        s, problems = p.sheet, []
        loop = s.points[s.outline]
        total = sum(geo.area(s.points[q]) for q in s.panels)
        if not geo.is_simple(loop) or abs(geo.area(loop) - total) > 1e-6 * total:
            problems.append("the flat sheet overlaps itself")
        for q in s.panels:
            if geo.area(s.points[q]) <= 0 or not geo.is_simple(s.points[q]):
                problems.append("a panel is not a simple polygon")
                break
        for n, env in enumerate(assignments(p.variables)):
            if max_rows is not None and n >= max_rows:
                break
            st = self.state(p, env)
            if self.read_output(p, env) != evaluate(p.expr, env):
                problems.append(f"wrong output for {env}")
            size = np.ptp(s.points)
            for a in angles:
                gap = self.pose(p, st, a)[1]
                if gap > 1e-9 * size:
                    problems.append(f"panels do not fit for {env} at {a} degrees (gap {gap:.1e})")
        return problems

    # ----- export
    def panel_colours(self, p: PleatPattern, st: FoldState | None) -> list[tuple]:
        """Colour of every panel: of the value of its gate, of the bit of its pleat, or neutral."""
        def bit(tag):
            if st is None:
                return None
            v = p.sheet.gates[tag[1]].variant
            return int(v.line_value(*st.inputs[tag[1]], v.data.output if tag[0] == "centre" else tag[2]) > 0)
        return [GROUND if t is None else (CENTRE if t[0] == "centre" else PLEAT)[bit(t)]
                for t in p.sheet.tags]

    def named_ends(self, p: PleatPattern):
        """(text, end, kind) for the free pleat ends; kind is "input" for a variable, "constant" for
        what is folded once and for all, or "output"."""
        for e in p.sheet.ends:
            g = p.sheet.gates[e.gate]
            v = g.variant
            if g.node is None:
                continue
            if e.line == v.data.output:
                if e.gate == p.sheet.root:
                    yield "OUT", e, "output"
                continue
            if e.line in v.data.constants:
                yield str(v.constant), e, "constant"
                continue
            which = "a" if v.line_of("a") == e.line else "b"
            if which not in g.children:
                node = getattr(g.node, which)
                const = isinstance(node, Const)
                yield str(int(node.value)) if const else node.name, e, "constant" if const else "input"

    def scene(self, p: PleatPattern, env) -> dict:
        st, s = self.state(p, env), p.sheet
        edges = sorted(s.creases)
        values = np.array([st.values[e] for e in edges])
        # every fold angle follows from the sharpest one: the motion is exact at each step
        k = [math.tan(math.radians(self.safe_angle(p, st) * t) / 2) for t in SCENE_STEPS]
        return {"points": s.points.round(5).tolist(), "faces": [list(map(int, f)) for f in s.panels],
                "colours": self.panel_colours(p, st), "creases": [list(map(int, e)) for e in edges],
                "angles": [np.degrees(2 * np.arctan(values * x)).round(4).tolist() for x in k],
                "labels": [[t, list(map(int, e.t)), list(map(int, e.v))]
                           for t, e, kind in self.named_ends(p) if kind == "input"], "turn": 0}

    def to_fold(self, p: PleatPattern, env=None, sharpest=None) -> dict:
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
