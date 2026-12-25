"""Walled garden: nested courts folded in relief from one uncut rectangle, after C. S. Peirce's
existential graphs; a port of the "garden" handoff (docs/walled-garden.md). Side by side means "and", a wall around
something means "not", low beds are the variables. Pressed flat by simple rules, a true formula
leaves a bare sheet."""

from __future__ import annotations

from dataclasses import dataclass, field

from ...output.fold import FoldedSheet
from ..base import FoldingModel, Pattern, Setting
from . import draw
from .fold import sheet
from .plan import Garden


@dataclass
class GardenPattern(Pattern):
    garden: Garden
    _creases: draw.CreasePattern | None = field(default=None, repr=False)

    @property
    def creases(self) -> draw.CreasePattern:
        if self._creases is None:
            self._creases = draw.CreasePattern(self.garden, self.garden.everything)
        return self._creases


class GardenModel(FoldingModel):
    name = "walled-garden"
    description = "Walled garden: goes flat when true"
    output_name = "the garden can be pressed flat"
    forced_text = "decided by the rules for pressing it flat, not by the paper"
    settings = (
        Setting("show", "Garden", default="inputs", view=True, choices=(
            ("inputs", "Ready to read: true beds flat"), ("left", "What is left in the end"))),
        Setting("turn", "Turn", low=-180, high=180, unit="°", default=28, view=True),
        Setting("tilt", "Viewer's height", low=25, high=90, unit="°", default=48, view=True),
    )
    scroll = True

    def build(self, p: Pattern) -> GardenPattern:
        # always as written: the garden shows the formula itself
        names = sorted(p.variables)
        return GardenPattern(p.text, p.expr, names, p.settings, Garden(p.expr, names))

    def describe(self, p: GardenPattern) -> list[str]:
        g = p.garden
        courts, beds = sum(r.kind == "court" for r in g.rects), sum(r.innermost for r in g.rects)
        return [f"{courts} court{'s' * (courts != 1)} and {beds} bed{'s' * (beds != 1)}; {self._paper(p)}",
                "side by side means “and”, a wall around something means “not”; the low beds are the variables",
                "press the beds of the true variables flat; then, from the inside out, every court that still "
                "holds something standing. The formula is true if nothing is left"]

    @staticmethod
    def _paper(p: GardenPattern) -> str:
        X, Y = p.garden.X, p.garden.Y
        return (f"one uncut rectangle of {X.paper:.4g} × {Y.paper:.4g} for walls of height 1, "
                f"folded to {X.ground:.4g} × {Y.ground:.4g}")

    def _state(self, p: GardenPattern, env):
        """What stands in the folding shown for these inputs."""
        if env is None:
            return p.garden.everything
        env = p.values(env)
        if p.settings["show"] == "left":
            return p.garden.reading(env)[-1].state
        return frozenset(r for r in p.garden.rects if r.kind == "court" or not env[r.name])

    def outcome(self, p: GardenPattern, env):
        return not p.garden.reading(env)[-1].state, True

    def folding_notes(self, p: GardenPattern, env) -> list[str]:
        left = p.garden.reading(p.values(env))[-1].state
        if not left:
            return ["everything can be pressed flat: the formula is true"]
        courts = sum(r.kind == "court" for r in left)
        beds = sum(r.innermost for r in left)
        what = " and ".join(f"{n} {word}{'s' * (n > 1)}" for n, word in ((courts, "empty court"), (beds, "bed")) if n)
        return [f"{what} left standing in the end: the formula is false"]

    def to_svg(self, p: GardenPattern, env=None) -> str:
        if env is None:
            return p.creases.svg(p.text)
        return draw.relief(p.garden, self._state(p, env), p.title(env), p.settings["turn"], p.settings["tilt"])

    def figure(self, formula, assignment=None, state="standing") -> str:
        p = self.compile(formula, show="left")
        return draw.relief(p.garden, self._state(p, None if state == "standing" else assignment),
                           p.title(assignment), p.settings["turn"], p.settings["tilt"])

    def to_steps(self, p: GardenPattern, env, limit=None):
        paper = self._paper(p)
        return draw.steps(p.garden, p.values(env), p.creases, p.text, [paper[0].upper() + paper[1:] + "."],
                          p.settings["turn"], p.settings["tilt"], limit)

    def sheet(self, p: GardenPattern, env=None) -> FoldedSheet:
        s = sheet(p.garden, self._state(p, env))
        s.inputs = env and p.values(env)
        return s
