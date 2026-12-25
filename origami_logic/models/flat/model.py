"""Flat folding with the gadgets of Hull & Zakharevich: `OrigamiCircuit` as a model."""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from .circuit import FoldResult, OrigamiCircuit
from ...logic.formula import to_text
from ..base import Capabilities, FoldingModel, Reading


@dataclass
class FlatPattern:
    circuit: OrigamiCircuit
    _last: tuple | None = field(default=None, repr=False)

    @property
    def variables(self) -> list[str]:
        return self.circuit.variables

    def fold(self, env) -> FoldResult:
        """The last folding is kept: reading it, drawing it and exporting it solve once."""
        if self._last is None or self._last[0] != env:
            self._last = (dict(env), self.circuit.fold(env))
        return self._last[1]


class FlatModel(FoldingModel):
    name = "flat"
    description = "flat folding (Hull & Zakharevich)"
    capabilities = Capabilities(rigid_motion=False, crossings=True, fan_out=True,
                                repeated_vars_tied=True, fold_angle="flat")
    styles = True

    def compile(self, text: str, simplify: bool = True) -> FlatPattern:
        return FlatPattern(OrigamiCircuit(text, simplify=simplify))

    def describe(self, p: FlatPattern) -> list[str]:
        c = p.circuit
        lines = [f"gate tree: {to_text(c.tree)}"]
        lines += [f"  computed once: @{i} = {to_text(sub)}" for i, sub in enumerate(c.shared)]
        if c.shared:
            lines.append(f"  output: {to_text(c.main)}")
        lines.append(f"pattern: {len(c.layout.inputs)} input wires, {len(c.layout.gadgets)} gadgets, "
                     f"{len(c.arrangement.vertices)} vertices, {len(c.arrangement.edges)} creases")
        return lines

    def read(self, p: FlatPattern, env) -> Reading:
        r = p.fold(env)
        return Reading(r.output, r.expected, r.output_forced)

    def to_svg(self, p: FlatPattern, env=None, style=None) -> str:
        return p.circuit.svg(None if env is None else p.fold(env), env, style=style)

    def to_fold(self, p: FlatPattern, env=None) -> dict:
        if env is None:
            raise ValueError("the flat model exports foldings only: give the input values")
        return json.loads(p.circuit.fold_file(p.fold(env)))
