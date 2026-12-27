"""Flat folding with the gadgets of Hull & Zakharevich: `OrigamiCircuit` as a model."""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from ...logic.formula import to_text
from ...output.fold import FoldedSheet
from ...output.paper import translucent
from ..base import COLOURS, SIMPLIFY, FoldingModel, Pattern, Setting
from .circuit import FoldResult, OrigamiCircuit
from .draw import PAGES, STYLES, Style, SvgRenderer, fit_to_page, sheet
from .folded import folded_labels, folded_wires


@dataclass
class FlatPattern(Pattern):
    circuit: OrigamiCircuit
    _last: tuple | None = field(default=None, repr=False)

    def fold(self, env) -> FoldResult:
        """The last folding is kept: reading it, drawing it and exporting it solve once."""
        env = self.values(env)
        if self._last is None or self._last[0] != env:
            self._last = (env, self.circuit.fold(env))
        return self._last[1]

    @property
    def style(self) -> Style:
        s = self.settings
        return replace(STYLES[s["style"]], hide_junk=s["junk"] == "hidden", page=PAGES.get(s["page"]))


class FlatModel(FoldingModel):
    name = "flat"
    description = "flat folding (Hull & Zakharevich)"
    general = True
    settings = (
        SIMPLIFY,
        Setting("style", "Drawing style", default="default", choices=tuple(
            (s.name, f"{s.name}: {s.description}") for s in STYLES.values())),
        COLOURS,
        Setting("junk", "Junk wires", default="shown", choices=(
            ("shown", "Shown"), ("hidden", "Hidden (prettier, but no longer foldable)"))),
        Setting("page", "Printed page", default="none", choices=(
            ("none", "Any size"), *((name, f"Fit on {name.capitalize()}") for name in PAGES))),
    )

    def build(self, p: Pattern) -> FlatPattern:
        return FlatPattern(**vars(p), circuit=OrigamiCircuit(p.text, simplify=p.settings["form"] == "simplified"))

    def describe(self, p: FlatPattern) -> list[str]:
        c = p.circuit
        lines = [f"gate tree: {to_text(c.tree)}"]
        lines += [f"  computed once: @{i} = {to_text(sub)}" for i, sub in enumerate(c.shared)]
        if c.shared:
            lines.append(f"  output: {to_text(c.main)}")
        lines.append(f"pattern: {len(c.layout.inputs)} input wires, {len(c.layout.gadgets)} gadgets, "
                     f"{len(c.arrangement.vertices)} vertices, {len(c.arrangement.edges)} creases")
        if p.style.page:
            scene = c.scene()
            style, k = fit_to_page(scene, p.style)
            w, h, _ = (style.renderer or SvgRenderer)(style).page_fit(scene)
            lines.append(f"page {p.settings['page'].upper()} {'landscape' if w > h else 'portrait'}: "
                         f"1 unit = {k:.3g} mm, wires {k * 3 ** 0.5 / 2:.2g} mm apart")
        return lines

    def outcome(self, p: FlatPattern, env) -> tuple[bool, bool]:
        r = p.fold(env)
        return r.output, r.output_forced

    def figure(self, formula, assignment=None, state=None) -> str:
        if state == "paper":
            return self.to_paper(self.compile(formula, colours="values"), assignment)
        return super().figure(formula, assignment)

    def to_svg(self, p: FlatPattern, env=None) -> str:
        return p.circuit.svg(None if env is None else p.fold(env), env, style=p.style)

    def to_paper(self, p: FlatPattern, env) -> str:
        r = p.fold(env)
        s = self.sheet(p, env)
        return translucent(s, p.title(env), folded_labels(p.circuit.layout, r.output, p.values(env), s),
                           folded_wires(p.circuit.layout, s) if p.settings["colours"] == "values" else None)

    def sheet(self, p: FlatPattern, env=None) -> FoldedSheet:
        c = p.circuit
        s = sheet(c.arrangement, c.layout.paper, None if env is None else p.fold(env).solution.state)
        s.inputs = env and p.values(env)
        return s
