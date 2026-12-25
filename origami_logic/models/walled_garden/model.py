"""Walled garden: nested courts folded in relief from one uncut rectangle, after C. S. Peirce's
existential graphs; a port of the "garden" handoff (docs/walled-garden.md). Side by side means "and", a wall around
something means "not", low beds are the variables. Pressed flat by simple rules, a true formula
leaves a bare sheet."""

from __future__ import annotations

from dataclasses import dataclass, field

from ...logic.formula import Expr, evaluate, parse, variables
from ..base import Capabilities, FoldingModel, Reading, Setting
from . import draw
from .fold import to_fold
from .plan import Garden


@dataclass
class Pattern:
    text: str
    expr: Expr
    variables: list[str]
    garden: Garden
    settings: dict
    _creases: draw.CreasePattern | None = field(default=None, repr=False)

    @property
    def creases(self) -> draw.CreasePattern:
        if self._creases is None:
            self._creases = draw.CreasePattern(self.garden, self.garden.everything)
        return self._creases


class GardenModel(FoldingModel):
    name = "walled-garden"
    description = "Walled garden: goes flat when true"
    capabilities = Capabilities(rigid_motion=False, crossings=False, fan_out=False,
                                repeated_vars_tied=False, fold_angle="right")
    output_name = "the garden can be pressed flat"
    forced_text = "decided by the rules for pressing it flat, not by the paper"
    settings = (
        Setting("show", "Garden", default="inputs", view=True, choices=(
            ("inputs", "Ready to read: true beds flat"), ("left", "What is left in the end"))),
        Setting("turn", "Turn", low=-180, high=180, unit="°", default=28, view=True),
        Setting("tilt", "Viewer's height", low=25, high=90, unit="°", default=48, view=True),
    )
    scroll = True

    def compile(self, text: str, simplify: bool = True, show="inputs", turn=28, tilt=48) -> Pattern:
        # as written: the garden shows the formula itself, so `simplify` has no effect
        expr = parse(text)
        names = sorted(variables(expr))
        return Pattern(text, expr, names, Garden(expr, names), {"show": show, "turn": turn, "tilt": tilt})

    def describe(self, p: Pattern) -> list[str]:
        g = p.garden
        courts, beds = sum(r.kind == "court" for r in g.rects), sum(r.innermost for r in g.rects)
        return [f"{courts} court{'s' * (courts != 1)} and {beds} bed{'s' * (beds != 1)}; {self._paper(p)}",
                "side by side means “and”, a wall around something means “not”; the low beds are the variables",
                "press the beds of the true variables flat; then, from the inside out, every court that still "
                "holds something standing. The formula is true if nothing is left"]

    @staticmethod
    def _paper(p: Pattern) -> str:
        X, Y = p.garden.X, p.garden.Y
        return (f"one uncut rectangle of {X.paper:.4g} × {Y.paper:.4g} for walls of height 1, "
                f"folded to {X.ground:.4g} × {Y.ground:.4g}")

    @staticmethod
    def _env(p: Pattern, env) -> dict:
        missing = set(p.variables) - set(env)
        if missing:
            raise ValueError(f"missing values for {sorted(missing)}")
        return {v: bool(env[v]) for v in p.variables}

    def _state(self, p: Pattern, env):
        """What stands in the folding shown for these inputs."""
        if env is None:
            return p.garden.everything
        env = self._env(p, env)
        if p.settings["show"] == "left":
            return p.garden.reading(env)[-1].state
        return frozenset(r for r in p.garden.rects if r.kind == "court" or not env[r.name])

    def read(self, p: Pattern, env) -> Reading:
        env = self._env(p, env)
        return Reading(not p.garden.reading(env)[-1].state, bool(evaluate(p.expr, env)), True)

    def folding_notes(self, p: Pattern, env) -> list[str]:
        left = p.garden.reading(self._env(p, env))[-1].state
        if not left:
            return ["everything can be pressed flat: the formula is true"]
        courts = sum(r.kind == "court" for r in left)
        beds = sum(r.innermost for r in left)
        what = " and ".join(f"{n} {word}{'s' * (n > 1)}" for n, word in ((courts, "empty court"), (beds, "bed")) if n)
        return [f"{what} left standing in the end: the formula is false"]

    def _title(self, p: Pattern, env=None) -> str:
        values = " ".join(f"{v}={int(bool(env[v]))}" for v in p.variables) if env is not None else ""
        return f"{p.text}: {values}" if values else p.text

    def to_svg(self, p: Pattern, env=None) -> str:
        if env is None:
            return p.creases.svg(p.text)
        return draw.relief(p.garden, self._state(p, env), self._title(p, env), p.settings["turn"], p.settings["tilt"])

    def figure(self, formula, assignment=None, state="standing") -> str:
        p = self.compile(formula, show="left")
        return draw.relief(p.garden, self._state(p, None if state == "standing" else assignment),
                           self._title(p, assignment), p.settings["turn"], p.settings["tilt"])

    def to_steps(self, p: Pattern, env, limit=None):
        paper = self._paper(p)
        return draw.steps(p.garden, self._env(p, env), p.creases, p.text, [paper[0].upper() + paper[1:] + "."],
                          p.settings["turn"], p.settings["tilt"], limit)

    def to_fold(self, p: Pattern, env=None) -> dict:
        return {**to_fold(p.garden, self._state(p, env)), "file_title": self._title(p, env)}
