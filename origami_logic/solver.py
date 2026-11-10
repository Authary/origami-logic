"""Choose which optional creases are active, given input wire values, with a SAT solver.

Constraints are local: every interior vertex must be flat-foldable (Kawasaki, Maekawa
and the crimp/big-little-big conditions, see vertex.py). Global layer ordering is not
checked here; export to FOLD and use a global checker for that.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass

from pysat.solvers import Cadical153

from .geometry import angle_of
from .pattern import VALLEY, Arrangement, Port
from .vertex import vertex_foldable

MAX_OPTIONAL_PER_VERTEX = 14


@dataclass
class Solution:
    state: list[int]  # per arrangement edge: 0 (inactive), MOUNTAIN or VALLEY


class FoldProblem:
    def __init__(self, arr: Arrangement):
        self.arr = arr
        self.var: dict[tuple[int, int], int] = {}  # (edge, mv) -> SAT variable
        self.clauses: list[list[int]] = []
        for e, (_, _, allowed, opt) in enumerate(arr.edges):
            if opt:
                for mv in allowed:
                    self.var[e, mv] = len(self.var) + 1
                if len(allowed) == 2:
                    self.clauses.append([-self.var[e, allowed[0]], -self.var[e, allowed[1]]])
        self.unsat_vertices: list[int] = []
        self._vertex_constraints()

    def _vertex_constraints(self):
        arr = self.arr
        for v, inc in enumerate(arr.incident):
            if v in arr.boundary:
                continue
            z = arr.vertices[v]
            fixed, free = [], []
            for e in inc:
                a, b, allowed, opt = arr.edges[e]
                d = angle_of(arr.vertices[b if a == v else a] - z)
                if opt:
                    free.append((d, e, allowed))
                else:
                    fixed.append((d, allowed[0]))
            if len(free) > MAX_OPTIONAL_PER_VERTEX:
                raise ValueError(f"vertex {z:.3f} has {len(free)} optional creases")
            any_ok = False
            for states in itertools.product(*[(0,) + allowed for _, _, allowed in free]):
                act = fixed + [(d, mv) for (d, _, _), mv in zip(free, states) if mv]
                if vertex_foldable([d for d, _ in act], [mv for _, mv in act]):
                    any_ok = True
                    continue
                # forbid this combination of edge states
                clause = []
                for (_, e, allowed), mv in zip(free, states):
                    if mv:
                        clause.append(-self.var[e, mv])
                    else:
                        clause += [self.var[e, m] for m in allowed]
                self.clauses.append(clause)
            if not any_ok:
                self.unsat_vertices.append(v)

    # --- ports -------------------------------------------------------------
    def port_edges(self, port: Port) -> tuple[int, int]:
        """(TRUE valley edge, FALSE valley edge) of a wire end."""
        t, f = port.valley_points()
        et, ef = self.arr.edge_at(t), self.arr.edge_at(f)
        if et is None or ef is None:
            raise ValueError(f"port {port.name}: no valley crease at {port.point:.3f}")
        for e in (et, ef):
            if not self.arr.edges[e][3] or VALLEY not in self.arr.edges[e][2]:
                raise ValueError(f"port {port.name}: wire valley is not an optional valley")
        return et, ef

    def value_assumptions(self, port: Port, value: bool) -> list[int]:
        et, ef = self.port_edges(port)
        on, off = (et, ef) if value else (ef, et)
        return [self.var[on, VALLEY], -self.var[off, VALLEY]]

    def require_equal(self, p: Port, q: Port) -> None:
        """Force two wire ends to carry the same value. Used for intersectors: local
        conditions admit a spurious folding that only the global layer-ordering
        argument of the paper (Lemma 17) rules out."""
        for e1, e2 in zip(self.port_edges(p), self.port_edges(q)):
            x, y = self.var[e1, VALLEY], self.var[e2, VALLEY]
            self.clauses += [[-x, y], [x, -y]]

    def read(self, sol: Solution, port: Port) -> bool | None:
        et, ef = self.port_edges(port)
        t, f = sol.state[et] == VALLEY, sol.state[ef] == VALLEY
        return t if t != f else None  # None: malformed wire (0 or 2 active valleys)

    # --- solving -----------------------------------------------------------
    def _decode(self, model: list[int]) -> Solution:
        pos = {l for l in model if l > 0}
        state = []
        for e, (_, _, allowed, opt) in enumerate(self.arr.edges):
            if not opt:
                state.append(allowed[0])
            else:
                state.append(next((mv for mv in allowed if self.var[e, mv] in pos), 0))
        return Solution(state)

    def _assumptions(self, inputs: dict[Port, bool] | None) -> list[int]:
        out = []
        for p, val in (inputs or {}).items():
            out += self.value_assumptions(p, val)
        return out

    def solve(self, inputs: dict[Port, bool] | None = None) -> Solution | None:
        with Cadical153(bootstrap_with=self.clauses) as s:
            if not s.solve(assumptions=self._assumptions(inputs)):
                return None
            return self._decode(s.get_model())

    def output_values(self, inputs: dict[Port, bool], outputs: list[Port]) -> set[tuple]:
        """All combinations of output values compatible with the inputs."""
        found = set()
        with Cadical153(bootstrap_with=self.clauses) as s:
            while s.solve(assumptions=self._assumptions(inputs)):
                sol = self._decode(s.get_model())
                found.add(tuple(self.read(sol, p) for p in outputs))
                block = []
                for p in outputs:
                    for e in self.port_edges(p):
                        x = self.var[e, VALLEY]
                        block.append(-x if sol.state[e] == VALLEY else x)
                s.add_clause(block)
        return found

    def count_solutions(self, inputs: dict[Port, bool] | None = None, limit: int = 1000) -> int:
        n = 0
        with Cadical153(bootstrap_with=self.clauses) as s:
            while n < limit and s.solve(assumptions=self._assumptions(inputs)):
                n += 1
                s.add_clause([-l for l in s.get_model() if abs(l) <= len(self.var)])
        return n
