"""Formulas folded from one sheet, with single vertices as gates and creases as signals."""

from __future__ import annotations

import cmath
import math
import random
from dataclasses import dataclass, field, replace
from xml.sax.saxutils import escape

import numpy as np

from ...errors import LayoutError
from ...logic.formula import Const, Expr, assignments, evaluate, parse, variables
from ...logic.simplify import simplify as simplify_formula
from ..base import SCENE_STEPS, Capabilities, ConstantFormula, FoldingModel, Reading
from .tree import Literal, to_gate_tree
from .layout import CENTRE, COPIES, HALF, RADIUS, SHRINK, Spot, gates, spots
from .vertex import GATES, INPUTS, crease_rotation, foldable_sets, folds

MAX_GATES = 400
# fold of the creases reaching the centre if every input is folded: the first for which the paper
# does not pass through itself, with no panel too steep to be seen from above
STRENGTHS = (40, 34, 28, 22, 17, 13, 10, 7, 5, 3)
STEEPEST = math.radians(62)

TABLE, INK = "#d3c6b0", "#3b3630"
COLOURS = {  # (output folded, output flat)
    "AND": ((38, 84, 124), (186, 201, 211)), "OR": ((205, 83, 52), (233, 203, 187)),
    "CENTRE": ((176, 122, 24), (236, 224, 196)), "BAND": ((222, 170, 62), (252, 247, 236))}
SHADOW = (0.16, -0.28, 0.0)  # per unit of height
MOUNTAIN, VALLEY = "#c8102e", "#0b4fd6"
LIGHT = np.array([-0.3, 0.75, 0.6]) / np.linalg.norm([-0.3, 0.75, 0.6])


@dataclass(frozen=True)
class Motion:
    """A rigid motion of space, applied to points of the flat sheet."""
    r: np.ndarray
    t: np.ndarray

    def __call__(self, z) -> np.ndarray:
        z = np.atleast_1d(np.asarray(z, complex))
        return np.c_[z.real, z.imag, 0 * z.real] @ self.r.T + self.t

    def then(self, r, t) -> "Motion":
        return Motion(r @ self.r, r @ self.t + t)


@dataclass(frozen=True)
class Panel:
    """A flat piece of the sheet. Pieces with the same motion belong to the same facet."""
    points: tuple[complex, ...]  # the first edge lies on a crease
    kind: str                    # AND, OR, CENTRE or BAND
    spot: int                    # -1 for the centre
    sector: int


@dataclass
class Pattern:
    text: str
    expr: Expr
    variables: list[str]
    spots: list[Spot]
    strength: list[float]        # fold given to each input when it is 1; 0 for gates
    panels: list[Panel] = field(default_factory=list)


class BlossomModel(FoldingModel):
    name = "blossom"
    description = "blossom, on a single sheet"
    capabilities = Capabilities(rigid_motion=True, crossings=False, fan_out=False,
                                repeated_vars_tied=False, fold_angle="continuous")
    output_name = "centre popped"
    forced_text = "forced if the panels are perfectly rigid"
    check_text = "every vertex closes up with rigid panels and has one folding for each input"

    def compile(self, text: str, simplify: bool = True) -> Pattern:
        expr = parse(text)
        trees = [to_gate_tree(expr)] + ([to_gate_tree(simplify_formula(expr))] if simplify else [])
        for t in trees:
            if isinstance(t, Const):
                raise ConstantFormula(t.value)
        tree = min(trees, key=gates)
        if gates(tree) > MAX_GATES:
            raise LayoutError(f"this formula needs {gates(tree)} gates, more than the limit of {MAX_GATES}")
        where = spots(tree)
        p = Pattern(text, expr, variables(expr), where, [], _panels(where))
        for strength in STRENGTHS:
            p.strength = _strengths(where, math.radians(strength))
            if all(self._steepest(p, env) < STEEPEST and not self.crossings(p, env)
                   for env in _samples(p.variables)):
                return p
        raise LayoutError("the folded sheet passes through itself, even with weak folds")

    def describe(self, p: Pattern) -> list[str]:
        n = sum(not isinstance(s.node, Literal) for s in p.spots)
        used = {s.node.name for s in p.spots if isinstance(s.node, Literal)}
        lines = [f"one sheet: {COPIES} copies of a circuit of {n} gate{'s' * (n != 1)} "
                 "round a centre that pops if the formula is true",
                 "fold the crease of a tip when its label is true, keep it flat otherwise; "
                 "with perfectly rigid panels, all the other folds follow"]
        if n > 1:
            lines.append("exact geometry, but in simulations elastic paper often got stuck with "
                         "more than one gate")
        unused = [v for v in p.variables if v not in used]
        if unused:
            lines.append(f"no effect on the result, so not drawn: {', '.join(unused)}")
        return lines

    # ----- folding
    def folds(self, p: Pattern, env) -> list[tuple[float, ...]]:
        """Fold angles (absolute values for a "+" crease) round each gate, from the tips to the
        centre, then round the centre. An input is (its fold,)."""
        missing = set(p.variables) - set(env)
        if missing:
            raise ValueError(f"missing values for {sorted(missing)}")
        into: list[list[float]] = [[0.0, 0.0] for _ in p.spots]
        out: list[tuple[float, ...]] = [()] * len(p.spots)
        for i in reversed(range(len(p.spots))):  # a gate comes before those feeding it
            s = p.spots[i]
            if isinstance(s.node, Literal):
                out[i] = (p.strength[i] if bool(env[s.node.name]) == s.node.positive else 0.0,)
            else:
                out[i] = folds(s.node.op, *(0.0 if x < 1e-12 else x for x in into[i]))
            if s.parent >= 0:
                into[s.parent][s.slot] = abs(out[i][0])
        return out + [folds("CENTRE", *[abs(out[0][0])] * COPIES)]

    def read(self, p: Pattern, env) -> Reading:
        pop = min(abs(x) for x in self.folds(p, env)[-1])
        return Reading(pop > 1e-9, bool(evaluate(p.expr, env)), True)

    def folding_notes(self, p: Pattern, env) -> list[str]:
        t = [math.degrees(abs(x)) for f in self.folds(p, env) for x in f if abs(x) > 1e-12]
        return [f"fold angles from {min(t):.1f}° to {max(t):.1f}°"] if t else ["nothing is folded"]

    def verify(self, p: Pattern) -> list[str]:
        problems = super().verify(p)
        for op in GATES:
            states = [frozenset(s & set(INPUTS[op])) for s in foldable_sets(op)]
            wanted = 2 ** len(INPUTS[op]) if op != "CENTRE" else None
            if wanted and (len(states) != wanted or len(set(states)) != wanted):
                problems.append(f"the {op} has several foldings for the same inputs")
        for env, _ in zip((e for e, _ in self.readings(p)), range(64)):
            for m, q in self._facets_meet(p, env):
                if np.abs(m - q).max() > 1e-7:
                    problems.append(f"the sheet tears for {env}")
                    break
            if self.crossings(p, env):
                problems.append(f"the sheet passes through itself for {env}")
        return problems

    # ----- positions in space
    def _motions(self, p: Pattern, env) -> dict[tuple[int, int], Motion]:
        """Motion of every sector of every vertex: sector k follows crease k counterclockwise.
        Only for the first copy, and for all the sectors of the centre."""
        t = self.folds(p, env)
        flat = Motion(np.eye(3), np.zeros(3))
        out = _round(-1, "CENTRE", 0j, 0.0, t[-1], 1, flat, 0)
        # stand it upright: the three creases from the circuits symmetric about the vertical
        u = [out[-1, k](cmath.exp(1j * math.radians(60 * k)))[0] for k in (0, 2, 4)]
        n = np.cross(u[1] - u[0], u[2] - u[0])
        z = n / np.linalg.norm(n)
        x = u[0] - (u[0] @ z) * z
        x /= np.linalg.norm(x)
        up = np.array([x, np.cross(z, x), z])
        out = {k: m.then(up, np.zeros(3)) for k, m in out.items()}
        side = -1  # linked vertices pop to opposite faces
        sides = []
        for i, s in enumerate(p.spots):
            side = -1 if s.parent < 0 else -sides[s.parent]
            sides.append(side)
            if isinstance(s.node, Literal):
                continue
            # the facet on one side of the output crease is shared with the gate it feeds
            if s.parent < 0:
                shared = out[-1, 0]
            else:
                shared = out[s.parent, INPUTS[p.spots[s.parent].node.op][s.slot]]
            # counterclockwise after the crease seen from the next gate = before it seen from here
            last = len(GATES[s.node.op]) - 1
            out.update(_round(i, s.node.op, s.at, s.out, t[i], side, shared, last))
        return out

    def _panel_motion(self, p: Pattern, m, q: Panel) -> Motion:
        if q.kind != "BAND":
            return m[q.spot, q.sector]
        s = p.spots[q.spot]  # sector 0: counterclockwise after the crease, seen from the next gate
        if s.parent < 0:
            return m[-1, 0 if q.sector == 0 else len(GATES["CENTRE"]) - 1]
        k = INPUTS[p.spots[s.parent].node.op][s.slot]
        return m[s.parent, k if q.sector == 0 else k - 1]

    def _facets_meet(self, p: Pattern, env):
        """Pairs of positions of the same points of the sheet, reached through two facets."""
        m = self._motions(p, env)
        for i, s in enumerate(p.spots + [Spot(None, 0j, 0.0, 1.0, -2, 0)]):
            i, op = (-1, "CENTRE") if s.node is None else (i, getattr(s.node, "op", None))
            if op is None:
                continue
            n = len(GATES[op])
            for k, (a, _) in enumerate(GATES[op]):
                z = [s.at, s.at + s.size * cmath.exp(1j * (s.out + math.radians(a)))]
                yield m[i, (k - 1) % n](z), m[i, k](z)

    def _posed(self, p: Pattern, env) -> list[np.ndarray]:
        """Corners of the panels in space, for the first copy of the circuit and the centre."""
        if env is None:
            return [np.c_[np.real(q.points), np.imag(q.points), np.zeros(len(q.points))] for q in p.panels]
        m = self._motions(p, env)
        return [self._panel_motion(p, m, q)(q.points) for q in p.panels]

    def _whole(self, p: Pattern, env):
        """Every panel of the sheet with its corners in space, in the orientation of the drawings."""
        one = self._posed(p, env)
        for c in range(COPIES):
            r = _turn(c)
            yield from ((q, x @ r.T) for q, x in zip(p.panels, one) if q.kind != "CENTRE" or c == 0)

    def _steepest(self, p: Pattern, env) -> float:
        """Largest angle between a panel and the horizontal plane."""
        up = min(m.r[2, 2] for m in self._motions(p, env).values())
        return math.acos(max(-1.0, min(1.0, up)))

    def crossings(self, p: Pattern, env) -> int:
        """Number of places where the folded sheet passes through itself."""
        tri, owner = [], []
        for j, (q, x) in enumerate(self._whole(p, env)):
            for a, b in zip(x[1:], x[2:]):
                tri.append((x[0], a, b))
                owner.append(j)
        return _crossings(np.array(tri), np.array(owner))

    # ----- drawing
    def to_svg(self, p: Pattern, env=None, width=1000.0) -> str:
        t = self.folds(p, env) if env is not None else None
        on = [False] * (len(p.spots) + 1) if t is None else [abs(f[0]) > 1e-12 for f in t]
        shown, labels = list(self._whole(p, env)), []
        ends = list(self._label_places(p, env))
        for c in range(COPIES):
            labels += [(i, e @ _turn(c).T) for i, e in ends]
        corners = np.vstack([x for _, x in shown] + [e for _, e in labels])
        low = corners[:, 2].min()
        if env is not None:  # the shadows too
            corners = np.vstack([corners, corners + np.outer(corners[:, 2] - low + 0.12, SHADOW)])
        lo, hi = corners[:, :2].min(0), corners[:, :2].max(0)
        mid, half = (lo + hi) / 2, (hi - lo).max() / 2 * 1.04 + 0.15
        k = width / (2 * half)

        def xy(q):
            return f"{(q[0] - mid[0] + half) * k:.2f},{(half - q[1] + mid[1]) * k:.2f}"

        def poly(pts, fill, extra=""):
            return f'<polygon points="{" ".join(map(xy, pts))}" fill="{fill}"{extra}/>'

        under, over = [], []
        if env is not None:
            shown.sort(key=lambda s: s[1][:, 2].mean())
        for q, x in shown:
            base = COLOURS[q.kind][0 if on[q.spot] else 1]
            if env is None:
                under.append(poly(x, INK, f' stroke="{INK}" stroke-width="{.03 * self._size(p, q) * k:.3f}"'))
                over.append(poly(x, _hex(base, 1), f' stroke="{_hex(base, 1)}" stroke-width="{.003 * k:.3f}"'))
                continue
            n = np.cross(x[1] - x[0], x[2] - x[0])
            c = _hex(base, 1 + 0.6 * (abs(n @ LIGHT) / np.linalg.norm(n) - LIGHT[2]))
            over.append(poly(x, c, f' stroke="{c}" stroke-width="{.004 * k:.3f}"'))
            under.append(poly(x + np.outer(x[:, 2] - low + 0.12, SHADOW), INK))
        lines = self._crease_lines(p, xy, k) if env is None else []
        text = []
        for i, e in labels:
            s = p.spots[i]
            label = str(s.node)
            size = s.size * k * min(0.24, 0.8 / len(label))
            x, y = xy(e[0]).split(",")
            text.append(f'<text x="{x}" y="{float(y) + .35 * size:.2f}" font-size="{size:.3f}" '
                        f'fill="{INK}">{escape(label)}</text>')
        n = f"{width:.0f}"
        return "\n".join([
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{n}" height="{n}" viewBox="0 0 {n} {n}">',
            f"<title>{escape(p.text)}</title>", f'<rect width="{n}" height="{n}" fill="{TABLE}"/>',
            f'<g opacity="{1 if env is None else 0.2}">', *under, "</g>",
            '<g stroke-linejoin="round">', *over, *lines, "</g>",
            '<g font-family="Georgia, serif" font-style="italic" text-anchor="middle">', *text,
            "</g>", "</svg>"])

    @staticmethod
    def _size(p: Pattern, q: Panel) -> float:
        return 1.0 if q.spot < 0 else p.spots[q.spot].size

    def _label_places(self, p: Pattern, env):
        m = None if env is None else self._motions(p, env)
        for i, s in enumerate(p.spots):
            if isinstance(s.node, Literal):
                z = [s.at - 0.16 * s.size * cmath.exp(1j * s.out)]
                yield i, (np.array([[z[0].real, z[0].imag, 0.0]]) if m is None
                          else self._panel_motion(p, m, Panel((), "BAND", i, 0))(z))

    def _creases(self, p: Pattern):
        """(start, end, direction, size) of the creases of one circuit, then of the centre."""
        side: list[int] = []
        for s in p.spots:
            side.append(-1 if s.parent < 0 else -side[s.parent])
            parent = 0j if s.parent < 0 else p.spots[s.parent].at
            yield parent, s.at, -side[-1], s.size
            if not isinstance(s.node, Literal):
                for j, (a, d) in enumerate(GATES[s.node.op]):
                    if j and j not in INPUTS[s.node.op]:
                        a = math.radians(a)
                        yield (s.at, s.at + s.size * _reach(a) * cmath.exp(1j * (s.out + a)),
                               d * side[-1], s.size)
        for a, d in GATES["CENTRE"]:
            if d < 0:
                yield 0j, CENTRE * cmath.exp(1j * math.radians(a)), d, 1.0

    def _crease_lines(self, p: Pattern, xy, k) -> list[str]:
        out = []
        for c in range(COPIES):
            turn = cmath.exp(1j * (2 * math.pi * c / COPIES + math.pi / 2))
            for a, b, d, size in self._creases(p):
                a, b = a * turn, b * turn
                dash = "" if d > 0 else f' stroke-dasharray="{.05 * size * k:.3f} {.035 * size * k:.3f}"'
                out.append(f'<path d="M{xy((a.real, a.imag))}L{xy((b.real, b.imag))}" '
                           f'stroke="{MOUNTAIN if d > 0 else VALLEY}" '
                           f'stroke-width="{.014 * size * k:.3f}"{dash}/>')
        return out

    def to_fold(self, p: Pattern, env=None) -> dict:
        t = None if env is None else self.folds(p, env)
        index: dict = {}
        V, P, F, edges = [], [], [], {}
        posed = self._posed(p, env)

        def vertex(z, q):
            key = (round(z.real, 7) + 0.0, round(z.imag, 7) + 0.0)
            if key not in index:
                index[key] = len(V)
                V.append([z.real, z.imag])
                P.append(q.tolist())
            return index[key]

        for c in range(COPIES):
            w = cmath.exp(2j * math.pi * c / COPIES)
            r = np.array([[w.real, -w.imag, 0], [w.imag, w.real, 0], [0, 0, 1]])
            for q, x in zip(p.panels, posed):
                if q.kind == "CENTRE" and c:
                    continue
                f = [vertex(z * w, y) for z, y in zip(q.points, x @ r.T)]
                # triangles: some corners are along a straight edge, which simulators cannot cut
                F += [[f[0], a, b] for a, b in zip(f[1:], f[2:])]
        for f in F:
            for a, b in zip(f, f[1:] + f[:1]):
                edges[min(a, b), max(a, b)] = edges.get((min(a, b), max(a, b)), 0) + 1
        kinds = {e: ("B" if n == 1 else "F") for e, n in edges.items()}
        angles = dict.fromkeys(kinds, 0.0)
        for c in range(COPIES):
            w = cmath.exp(2j * math.pi * c / COPIES)
            for z0, z1, d, angle in self._crease_edges(p, t):
                a, b = (index[round((z * w).real, 7) + 0.0, round((z * w).imag, 7) + 0.0] for z in (z0, z1))
                e = min(a, b), max(a, b)
                kinds[e] = "M" if d > 0 else "V"
                angles[e] = -math.degrees(angle) * d
        keys = sorted(kinds)
        fold = {"file_spec": 1.1, "file_creator": "origami_logic blossom", "file_title": p.text,
                "frame_classes": ["creasePattern"], "vertices_coords": V,
                "edges_vertices": [list(e) for e in keys], "edges_assignment": [kinds[e] for e in keys],
                "faces_vertices": F}
        if env is not None:
            fold["edges_foldAngle"] = [angles[e] for e in keys]
            fold["file_frames"] = [{"frame_classes": ["foldedForm"], "frame_parent": 0,
                                    "frame_inherit": True, "vertices_coords": P,
                                    "frame_title": " ".join(f"{a}={int(b)}" for a, b in env.items())}]
        return fold

    def scene(self, p: Pattern, env) -> dict:
        t = self.folds(p, env)
        steps = [self.to_fold(replace(p, strength=[x * k for x in p.strength]), env) for k in SCENE_STEPS]
        f = steps[-1]
        creases = [i for i, kind in enumerate(f["edges_assignment"]) if kind in "MV"]
        V = np.array(f["vertices_coords"])

        def index(z):
            return int(np.argmin(np.abs(V @ (1, 1j) - z)))

        colours, labels = [], []
        for c in range(COPIES):
            w = cmath.exp(2j * math.pi * c / COPIES)
            for q in p.panels:
                if q.kind != "CENTRE" or not c:
                    on = abs(t[q.spot][0]) > 1e-12
                    colours += [COLOURS[q.kind][0 if on else 1]] * (len(q.points) - 2)
            for s in p.spots:
                if isinstance(s.node, Literal):
                    parent = 0j if s.parent < 0 else p.spots[s.parent].at
                    labels.append([str(s.node), [index(s.at * w)], [index(parent * w)]])
        return {"points": V.round(6).tolist(), "faces": f["faces_vertices"], "colours": colours,
                "creases": [f["edges_vertices"][i] for i in creases],
                "angles": [[round(g["edges_foldAngle"][i], 4) for i in creases] for g in steps],
                "labels": labels, "turn": 90}

    def _crease_edges(self, p: Pattern, t):
        """The creases cut at the corners of the panels: (ends, direction, fold angle)."""
        side: list[int] = []
        for i, s in enumerate(p.spots):
            side.append(-1 if s.parent < 0 else -side[s.parent])
            here = 0.0 if t is None else abs(t[i][0])
            parent = 0j if s.parent < 0 else p.spots[s.parent].at
            cuts = [parent, *_band_cuts(s, parent), s.at]
            for a, b in zip(cuts, cuts[1:]):
                if abs(a - b) > 1e-9:
                    yield a, b, -side[-1], here
            if not isinstance(s.node, Literal):
                for j, (a, d) in enumerate(GATES[s.node.op]):
                    if j and j not in INPUTS[s.node.op]:
                        a = math.radians(a)
                        yield (s.at, s.at + s.size * _reach(a) * cmath.exp(1j * (s.out + a)),
                               d * side[-1], 0.0 if t is None else abs(t[i][j]))
        for j, (a, d) in enumerate(GATES["CENTRE"]):
            if d < 0 and j < 2:
                yield (0j, CENTRE * cmath.exp(1j * math.radians(a)), d,
                       0.0 if t is None else abs(t[-1][j]))


def _round(i, op, at, out, t, side, shared: Motion, first: int) -> dict:
    """Motions of the sectors of a vertex, one of them (`first`) being known."""
    n = len(GATES[op])
    m = {first: shared}
    for step in range(1, n):
        k = (first + step) % n
        m[k] = _cross(m[(k - 1) % n], at, out + math.radians(GATES[op][k][0]), -t[k] * side)
    return {(i, k): v for k, v in m.items()}


def _cross(m: Motion, at: complex, angle: float, t: float) -> Motion:
    """Motion of the facet after a crease, from that of the facet before it."""
    q = crease_rotation(angle, t)
    c = np.array([at.real, at.imag, 0.0])
    return Motion(m.r @ q, m.t + m.r @ (c - q @ c))


def _strengths(where: list[Spot], strongest: float) -> list[float]:
    """Folds of the inputs such that, with all of them folded, no fold is too strong: each gate
    asks its inputs for equal folds."""
    out = [0.0] * len(where)
    need = [strongest] * len(where)
    for i, s in enumerate(where):
        if s.parent >= 0:
            x = need[s.parent]
            op = where[s.parent].node.op
            need[i] = x / 2 if op == "AND" else x / 1.06
        if isinstance(s.node, Literal):
            out[i] = need[i]
    return out


def _reach(angle: float) -> float:
    """Distance from the vertex to the edge of a gate's paper, an octagon of which the corners
    are at multiples of 45 degrees from the output."""
    half = math.pi / 8
    return RADIUS * math.cos(half) / math.cos((angle % (2 * half)) - half)


def _band_cuts(s: Spot, parent: complex) -> list[complex]:
    """Where the band between s and the gate it feeds leaves the paper of each."""
    d = s.at - parent
    u = d / abs(d)
    near = CENTRE if s.parent < 0 else RADIUS * _parent_size(s)
    far = 0.0 if isinstance(s.node, Literal) else RADIUS * s.size
    return [parent + near * u, s.at - far * u] if far else [parent + near * u]


def _parent_size(s: Spot) -> float:
    return s.size if isinstance(s.node, Literal) or s.parent < 0 else s.size / SHRINK


def _panels(where: list[Spot]) -> list[Panel]:
    out = []
    # the width of the bands, measured along the edge of the paper they leave
    e = HALF / math.cos(math.pi / 8)
    e6 = HALF / math.cos(math.pi / 6)
    for i, s in enumerate([Spot(None, 0j, 0.0, 1.0, -2, 0)] + where, -1):
        if isinstance(s.node, Literal):
            continue
        op = "CENTRE" if i < 0 else s.node.op
        n, r, cut = (6, CENTRE, e6) if i < 0 else (8, RADIUS, e)
        corner = [r * cmath.exp(2j * math.pi * k / n) for k in range(n)]
        wires = [GATES[op][k][0] for k in INPUTS[op]] + ([0] if i >= 0 else [])
        edge = {round(360 * k / n, 6): c for k, c in enumerate(corner)}
        for a in wires:
            c = round(a * n / 360)
            for q in (corner[(c + 1) % n], corner[c - 1]):
                z = corner[c] + cut * (q - corner[c]) / abs(q - corner[c])
                edge[math.degrees(cmath.phase(z)) % 360] = z
        for a, _ in GATES[op]:
            if round(a, 6) not in edge:
                edge[a] = _reach(math.radians(a)) * cmath.exp(1j * math.radians(a))
        angles = [a for a, _ in GATES[op]]
        for k, (a, b) in enumerate(zip(angles, angles[1:] + [360])):
            pts = [edge[x] for x in sorted(edge) if a - 1e-6 <= x <= b + 1e-6]
            if b == 360:
                pts.append(edge[0.0])
            turn = s.size * cmath.exp(1j * s.out)
            out.append(Panel((s.at, *(s.at + turn * z for z in pts)), op, i, k))
    for i, s in enumerate(where):
        parent = 0j if s.parent < 0 else where[s.parent].at
        u = (s.at - parent) / abs(s.at - parent)
        size = _parent_size(s)
        a, *b = _band_cuts(s, parent)
        for sector, left in ((0, 1j), (1, -1j)):
            slope = cmath.exp(-1j * math.pi / 6 if s.parent < 0 else -1j * math.pi / 8)
            slope = slope if sector else slope.conjugate()
            first = a + (e6 if s.parent < 0 else e * size) * u * left * slope
            if b:
                last = [b[0], b[0] + e * s.size * u * left * slope_out(sector)]
            else:
                last = [s.at, s.at + HALF * s.size * u * left]
            pts = [a, last[0], last[1], first] if sector == 0 else [last[0], a, first, last[1]]
            out.append(Panel(tuple(pts), "BAND", i, sector))
    return out


def slope_out(sector: int) -> complex:
    a = math.pi / 8
    return cmath.exp(1j * (a if sector else -a))


def _turn(copy: int) -> np.ndarray:
    a = 2 * math.pi * copy / COPIES + math.pi / 2
    return np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])


def _samples(names: list[str]):
    """Assignments on which to look for crossings: all of them, or a few when there are many."""
    if len(names) <= 5:
        yield from assignments(names)
        return
    rng = random.Random(0)
    yield dict.fromkeys(names, True)
    yield dict.fromkeys(names, False)
    for _ in range(30):
        yield {n: rng.random() < 0.5 for n in names}


def _crossings(tri: np.ndarray, owner: np.ndarray) -> int:
    """Edges of a triangle passing through the inside of another one, of another panel."""
    lo, hi = tri.min(1), tri.max(1)
    apart = np.zeros((len(tri), len(tri)), bool)
    for k in range(3):
        apart |= lo[:, None, k] > hi[None, :, k] - 1e-9
    i, j = np.nonzero(~(apart | apart.T) & (owner[:, None] != owner[None]))
    a, e1, e2 = tri[j, 0], tri[j, 1] - tri[j, 0], tri[j, 2] - tri[j, 0]
    found = np.zeros(len(i), bool)
    for k in range(3):  # Moller-Trumbore
        o, d = tri[i, k], tri[i, (k + 1) % 3] - tri[i, k]
        h = np.cross(d, e2)
        det = (e1 * h).sum(1)
        ok = np.abs(det) > 1e-9
        f = np.where(ok, 1 / np.where(ok, det, 1), 0)
        u = f * ((o - a) * h).sum(1)
        q = np.cross(o - a, e1)
        v, t = f * (d * q).sum(1), f * (e2 * q).sum(1)
        found |= ok & (np.minimum.reduce([u, v, 1 - u - v, t, 1 - t]) > 1e-6)
    return int(found.sum())


def _hex(rgb, shade: float) -> str:
    return "#" + "".join(f"{min(255, max(0, round(c * shade))):02x}" for c in rgb)
