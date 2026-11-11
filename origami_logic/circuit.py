"""Formula -> crease pattern -> folded state for a given input assignment."""

from __future__ import annotations

from dataclasses import dataclass

from .formula import (Const, Expr, evaluate, factor_shared, leaf_names, parse, to_gate_tree,
                      variables)
from .layout import JunkMask, Layout, layout
from .pattern import Arrangement, build_arrangement
from .render import Scene, SceneGadget, SceneSignal, Style, build_scene, to_fold, to_svg
from .solver import FoldProblem, Solution


@dataclass
class FoldResult:
    solution: Solution
    output: bool | None
    output_forced: bool  # no other flat-foldable assignment gives a different output
    expected: bool


class OrigamiCircuit:
    def __init__(self, text: str):
        self.text = text
        self.formula: Expr = parse(text)
        self.tree: Expr = to_gate_tree(self.formula)
        self.variables = variables(self.formula)
        # A variable used several times enters once, from the top edge, into a twist
        # whose output is a bus carrying its negation; twists tap the bus and deliver
        # the value itself to each leaf. A subformula used several times is computed
        # once ("@i") and its output goes through a twist into a bus the same way.
        self.shared, self.main = factor_shared(self.tree)
        names = leaf_names(self.main)
        self.fanout = bool(self.shared) or len(set(names)) < len(names)
        if self.fanout:
            self.stages = self.shared + [self.main]
        else:
            self.stages = [self.tree]
        self.layout: Layout = layout(self.stages, fanout=self.fanout)
        self.arrangement: Arrangement = build_arrangement(self.layout.creases, self.layout.paper)
        self.problem = FoldProblem(self.arrangement)
        for placed in self.layout.gadgets:
            g = placed.gadget
            if g.name == "X60":
                self.problem.require_equal(g.port("a_in"), g.port("a_out"))
                self.problem.require_equal(g.port("b_in"), g.port("b_out"))
        if self.problem.unsat_vertices:
            pts = [self.arrangement.vertices[v] for v in self.problem.unsat_vertices[:5]]
            raise RuntimeError(f"crease pattern has unfoldable vertices near {pts}")

    def _input_values(self, env: dict[str, bool]):
        vals = {}
        for port, leaf in self.layout.inputs:
            vals[port] = leaf.value if isinstance(leaf, Const) else env[leaf.name]
        return vals

    def fold(self, env: dict[str, bool]) -> FoldResult:
        missing = set(self.variables) - set(env)
        if missing:
            raise ValueError(f"missing values for {sorted(missing)}")
        inputs = self._input_values(env)
        sol = self.problem.solve(inputs)
        if sol is None:
            raise RuntimeError("no flat-foldable assignment for these inputs")
        outs = self.problem.output_values(inputs, [self.layout.output])
        out = self.problem.read(sol, self.layout.output)
        return FoldResult(sol, out, len(outs) == 1, evaluate(self.formula, env))

    def scene(self, result: FoldResult | None = None,
              env: dict[str, bool] | None = None) -> Scene:
        """What to draw: the generic pattern, or with `result` the folding (`env`
        gives the input values shown on the ports)."""
        ports = []
        for port, leaf in self.layout.inputs:
            val = None
            if env is not None:
                val = leaf.value if isinstance(leaf, Const) else env[leaf.name]
            ports.append((port, val))
        ports.append((self.layout.output, result.output if result else None))
        mask = self.junk_mask
        gadgets = [SceneGadget(p.gadget.name, p.gadget.center, p.radius,
                               mask.gadget_is_junk(p.gadget.center))
                   for p in self.layout.gadgets]
        signals = [SceneSignal(tuple(s.pieces), s.source, s.junk) for s in self.layout.signals]
        return build_scene(self.arrangement, self.layout.paper,
                           result.solution.state if result else None, ports, gadgets,
                           title=self.text, signals=signals, is_junk=mask.on_junk)

    @property
    def junk_mask(self) -> JunkMask:
        if not hasattr(self, "_junk_mask"):
            self._junk_mask = JunkMask(self.layout)
        return self._junk_mask

    def svg(self, result: FoldResult | None = None, env: dict[str, bool] | None = None,
            style: str | Style | None = None) -> str:
        """SVG drawing in the given style (a name from render.STYLES, or a Style)."""
        return to_svg(self.scene(result, env), style)

    def fold_file(self, result: FoldResult) -> str:
        return to_fold(self.arrangement, self.layout.paper, result.solution.state)
