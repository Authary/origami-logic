"""Formulas folded from one sheet, with single vertices as gates and creases as signals."""

from __future__ import annotations

import cmath
import math
import random
from dataclasses import replace

import numpy as np

from ...errors import ConstantFormula, LayoutError
from ...logic.formula import Const, assignments
from ..base import SCENE_STEPS, SIMPLIFY, FoldingModel, Pattern, versions
from . import draw
from .layout import COPIES, Spot, gates, spots
from .sheet import BlossomPattern, panels_of
from .tree import Literal, to_gate_tree
from .vertex import GATES, INPUTS, foldable_sets

MAX_GATES = 400
# fold of the creases reaching the centre if every input is folded: the first for which the paper
# does not pass through itself, with no panel too steep to be seen from above
STRENGTHS = (40, 34, 28, 22, 17, 13, 10, 7, 5, 3)
STEEPEST = math.radians(62)


class BlossomModel(FoldingModel):
    name = "blossom"
    description = "blossom, on a single sheet"
    settings = (SIMPLIFY,)
    output_name = "centre popped"
    forced_text = "forced if the panels are perfectly rigid"
    check_text = "every vertex closes up with rigid panels and has one folding for each input"

    def build(self, p: Pattern) -> BlossomPattern:
        trees = [to_gate_tree(e) for e in versions(p)]
        for t in trees:
            if isinstance(t, Const):
                raise ConstantFormula(t.value)
        tree = min(trees, key=gates)
        if gates(tree) > MAX_GATES:
            raise LayoutError(f"this formula needs {gates(tree)} gates, more than the limit of {MAX_GATES}")
        where = spots(tree)
        p = BlossomPattern(**vars(p), spots=where, strength=[], panels=panels_of(where))
        for strength in STRENGTHS:
            p.strength = _strengths(where, math.radians(strength))
            if all(p.steepest(env) < STEEPEST and not p.crossings(env) for env in _samples(p.variables)):
                return p
        raise LayoutError("the folded sheet passes through itself, even with weak folds")

    def describe(self, p: BlossomPattern) -> list[str]:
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

    def outcome(self, p: BlossomPattern, env):
        return min(abs(x) for x in p.folds(env)[-1]) > 1e-9, True

    def folding_notes(self, p: BlossomPattern, env) -> list[str]:
        t = [math.degrees(abs(x)) for f in p.folds(env) for x in f if abs(x) > 1e-12]
        return [f"fold angles from {min(t):.1f}° to {max(t):.1f}°"] if t else ["nothing is folded"]

    def verify(self, p: BlossomPattern) -> list[str]:
        problems = super().verify(p)
        for op in GATES:
            states = [frozenset(s & set(INPUTS[op])) for s in foldable_sets(op)]
            wanted = 2 ** len(INPUTS[op]) if op != "CENTRE" else None
            if wanted and (len(states) != wanted or len(set(states)) != wanted):
                problems.append(f"the {op} has several foldings for the same inputs")
        for env, _ in zip((e for e, _ in self.readings(p)), range(64)):
            for m, q in p.facets_meet(env):
                if np.abs(m - q).max() > 1e-7:
                    problems.append(f"the sheet tears for {env}")
                    break
            if p.crossings(env):
                problems.append(f"the sheet passes through itself for {env}")
        return problems

    # ----- output
    def to_svg(self, p: BlossomPattern, env=None) -> str:
        return draw.svg(p, env)

    def to_fold(self, p: BlossomPattern, env=None) -> dict:
        t = None if env is None else p.folds(env)
        index: dict = {}
        V, P, F, edges = [], [], [], {}
        posed = p.posed(env)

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
            for z0, z1, d, angle in p.crease_edges(t):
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

    def scene(self, p: BlossomPattern, env) -> dict:
        t = p.folds(env)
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
                    colours += [draw.COLOURS[q.kind][0 if on else 1]] * (len(q.points) - 2)
            for s in p.spots:
                if isinstance(s.node, Literal):
                    parent = 0j if s.parent < 0 else p.spots[s.parent].at
                    labels.append([str(s.node), [index(s.at * w)], [index(parent * w)]])
        return {"points": V.round(6).tolist(), "faces": f["faces_vertices"], "colours": colours,
                "creases": [f["edges_vertices"][i] for i in creases],
                "angles": [[round(g["edges_foldAngle"][i], 4) for i in creases] for g in steps],
                "labels": labels, "turn": 90}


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
