"""The contract every folding model implements."""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Iterator

from ..errors import ConstantFormula, SettingError  # noqa: F401  (raised by compile)
from ..logic.formula import Expr, assignments, evaluate, parse, variables
from ..logic.simplify import simplify
from ..output.fold import FoldedSheet


SCENE_STEPS = (0.125, 0.25, 0.375, 0.5, 0.625, 0.75, 0.875, 1.0)  # of the folding, from flat


@dataclass
class Pattern:
    """What `compile` returns. Each model adds its own attributes."""
    text: str
    expr: Expr
    variables: list[str]  # the names an assignment `env` must give a value to
    settings: dict        # the value of every setting of the model, those it chose itself included

    def values(self, env) -> dict[str, bool]:
        """The assignment, checked, with nothing but the variables of the formula."""
        missing = set(self.variables) - set(env)
        if missing:
            raise ValueError(f"missing values for {sorted(missing)}")
        return {v: bool(env[v]) for v in self.variables}

    def title(self, env=None) -> str:
        values = " ".join(f"{v}={int(b)}" for v, b in self.values(env).items()) if env else ""
        return f"{self.text}: {values}" if values else self.text


@dataclass(frozen=True)
class Reading:
    """The output of a folded sheet."""
    output: bool
    expected: bool  # the formula's value
    forced: bool    # these inputs admit no folding with the other output

    @property
    def ok(self) -> bool:
        return self.output == self.expected and self.forced


@dataclass(frozen=True)
class Setting:
    """Something the user can choose about a model's patterns, beyond the formula: one of
    `choices`, or a number from `low` to `high`."""
    name: str
    label: str
    default: str | float | None = None  # None: the model finds a value that suits the formula
    choices: tuple[tuple[str, str], ...] = ()  # (value, description)
    low: float = 0
    high: float = 0
    unit: str = ""
    view: bool = False  # it only changes the drawing of the folding: pattern.settings can be updated afterwards
    paper: bool = False  # it only concerns the drawing of the folded paper

    def read(self, value):
        """The value given as text or number, checked."""
        if self.choices:
            if value not in [v for v, _ in self.choices]:
                raise SettingError(f"{self.name} must be one of {', '.join(v for v, _ in self.choices)}")
            return value
        try:
            x = float(value)
        except ValueError:
            x = math.nan
        if not self.low <= x <= self.high:
            raise SettingError(f"{self.name} must be a number from {self.low:g} to {self.high:g}")
        return x


# For the models with a choice of circuits. A model with a setting "form" has the value "written".
SIMPLIFY = Setting("form", "Formula", default="simplified", choices=(
    ("simplified", "Simplified first"), ("written", "As written")))


# For the models that draw their folded paper.
COLOURS = Setting("colours", "Folded paper", default="none", view=True, paper=True, choices=(
    ("none", "Paper only"), ("values", "Coloured: orange true, violet false")))


def versions(p: Pattern) -> list[Expr]:
    """The formula as written and, if the settings allow it, simplified."""
    return [p.expr] + ([simplify(p.expr)] if p.settings["form"] == "simplified" else [])


class FoldingModel(ABC):
    name: str
    description: str
    output_name = "output wire"
    check_text = ""  # what `verify` establishes beyond the outputs, if anything
    forced_text = "forced by the crease pattern"  # what Reading.forced means
    settings: tuple[Setting, ...] = ()  # keyword arguments of compile
    examples: tuple[tuple[str, str], ...] = ()  # (name, formula) worth trying with this model
    unfolded_name = "Crease pattern"  # of the drawings of to_svg, beside "Folded paper" in the page
    scroll = False  # the drawings have a natural size: when the page is small, scroll them
    page: tuple[str, str] | None = None  # a page of its own on the web site: text of the button, address from web/
    general = False  # the page first shows the creases for all inputs, not those for the current ones
    in_javascript = False  # it needs Node.js outside the web page

    def compile(self, text: str, **settings) -> Pattern:
        """Formula -> pattern. Raises FormulaError, SettingError, ConstantFormula or LayoutError."""
        expr = parse(text)
        chosen = {s.name: s.default for s in self.settings} | self.read_settings(settings)
        return self.build(Pattern(text, expr, variables(expr), chosen))

    def read_settings(self, given: dict) -> dict:
        """The values given for some of the settings, checked."""
        known = {s.name: s for s in self.settings}
        for name in given:
            if name not in known:
                raise SettingError(f"--model {self.name} has no setting {name!r}"
                                   + (f": it has {', '.join(known)}" if known else ""))
        return {k: known[k].read(v) for k, v in given.items() if v is not None}

    @abstractmethod
    def build(self, p: Pattern) -> Pattern:
        """The model's own pattern (use `vars(p)` for the common attributes)."""

    @abstractmethod
    def describe(self, pattern) -> list[str]:
        """What was built, and what the user has to know to fold it: lines of text."""

    @abstractmethod
    def outcome(self, pattern, env) -> tuple[bool, bool]:
        """The value read from the folds of the paper folded for the inputs `env`, and whether these
        inputs admit no folding with the other value."""

    def read(self, pattern, env) -> Reading:
        """Output of the paper folded for the inputs `env`, beside the formula's value."""
        env = pattern.values(env)
        output, forced = self.outcome(pattern, env)
        return Reading(output, evaluate(pattern.expr, env), forced)

    @abstractmethod
    def to_svg(self, pattern, env=None) -> str:
        """Drawing of the crease pattern; with `env`, of the folding for these inputs."""

    @abstractmethod
    def sheet(self, pattern, env=None) -> FoldedSheet:
        """The sheet with its creases; with `env`, folded for these inputs."""

    def to_fold(self, pattern, env=None) -> dict:
        """The sheet in the FOLD format."""
        return self.sheet(pattern, env).to_fold(f"origami_logic {self.name}", pattern.text)

    def to_steps(self, pattern, env, limit: int | None = None) -> tuple[str, int] | None:
        """How to fold it, step by step: a drawing of the first `limit` steps (None: all, or as
        many as a sheet can hold), and the number of steps there are. None for a model without step-by-step diagrams."""
        return None

    def to_paper(self, pattern, env) -> str | None:
        """Drawing of the folded paper seen from above, or None for a model without one."""
        return None

    def figure(self, formula: str, assignment: dict | None = None, state: str | None = None) -> str:
        """A picture for the explanations of the model, whatever the inputs of the user. `state`, for
        a model that is folded in stages: "standing", "open" or "final"; "paper": the folded paper."""
        return self.to_svg(self.compile(formula), assignment)

    def scene(self, pattern, env) -> dict | None:
        """What a 3D view needs, or None for a model without one. The viewer places the panels:

        points: the flat sheet; faces: its panels, counterclockwise; colours: theirs, as RGB;
        creases: pairs of points; angles: for each of SCENE_STEPS, the angle of every crease in
        degrees, positive for valleys; labels: (text, points at the tip, points behind it);
        turn: angle in degrees by which the drawings are turned."""
        return None

    def folding_notes(self, pattern, env) -> list[str]:
        """Remarks on the folding for these inputs."""
        return []

    def readings(self, pattern) -> Iterator[tuple[dict, Reading]]:
        """Every assignment of the inputs, with its reading."""
        for env in assignments(pattern.variables):
            yield env, self.read(pattern, env)

    def verify(self, pattern) -> list[str]:
        """Problems found when checking the pattern on every assignment. Empty: passed."""
        return [f"wrong output for {env}" if r.output != r.expected
                else f"output not forced for {env}"
                for env, r in self.readings(pattern) if not r.ok]
