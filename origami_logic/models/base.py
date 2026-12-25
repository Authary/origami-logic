"""The contract every folding model implements."""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Iterator

from ..errors import LayoutError  # noqa: F401  (raised by compile)
from ..logic.formula import assignments


SCENE_STEPS = (0.125, 0.25, 0.375, 0.5, 0.625, 0.75, 0.875, 1.0)  # of the folding, from flat


@dataclass(frozen=True)
class Capabilities:
    """What a model can and cannot do, so that shared code never has to guess."""
    rigid_motion: bool        # panels stay rigid during the whole motion, not only once folded
    crossings: bool           # two signals can cross
    fan_out: bool             # one signal can feed several gates
    repeated_vars_tied: bool  # the paper itself forces the copies of a variable to agree
    fold_angle: str           # "flat" (180 degrees only) "right" (walls at 90 degrees too) or "continuous"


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
    view: bool = False  # it only changes the drawings: pattern.settings can be updated afterwards

    def read(self, value):
        """The value given as text or number, checked. Raises ValueError."""
        if self.choices:
            if value not in [v for v, _ in self.choices]:
                raise ValueError(f"{self.name} must be one of {', '.join(v for v, _ in self.choices)}")
            return value
        try:
            x = float(value)
        except ValueError:
            x = math.nan
        if not self.low <= x <= self.high:
            raise ValueError(f"{self.name} must be a number from {self.low:g} to {self.high:g}")
        return x


class ConstantFormula(ValueError):
    """The formula's value is fixed, and the model has nothing to fold for it."""

    def __init__(self, value):
        super().__init__(f"the formula is always {int(value)}: nothing to fold")
        self.value = int(value)


class FoldingModel(ABC):
    """A pattern (what `compile` returns) is the model's own business, except for its
    attribute `variables`: the names an assignment `env` must give a value to, and, if the
    model has settings, `settings`: the dictionary of their values."""

    name: str
    description: str
    capabilities: Capabilities
    output_name = "output wire"
    check_text = ""  # what `verify` establishes beyond the outputs, if anything
    forced_text = "forced by the crease pattern"  # what Reading.forced means
    styles = False  # to_svg takes `style`, a render.Style or the name of one
    settings: tuple[Setting, ...] = ()  # keyword arguments of compile, all optional
    examples: tuple[tuple[str, str], ...] = ()  # (name, formula) worth trying with this model
    scroll = False  # the drawings have a natural size: when the page is small, scroll them

    @abstractmethod
    def compile(self, text: str, simplify: bool = True):
        """Formula -> pattern. Raises FormulaError, ConstantFormula or LayoutError.
        With `simplify`, the pattern may come from an equivalent, smaller formula."""

    @abstractmethod
    def describe(self, pattern) -> list[str]:
        """What was built, and what the user has to know to fold it: lines of text."""

    @abstractmethod
    def read(self, pattern, env) -> Reading:
        """Output of the paper folded for the inputs `env`, read from its folds."""

    @abstractmethod
    def to_svg(self, pattern, env=None) -> str:
        """Drawing of the crease pattern; with `env`, of the folding for these inputs."""

    @abstractmethod
    def to_fold(self, pattern, env=None) -> dict:
        """The same in the FOLD format."""

    def to_steps(self, pattern, env, limit: int | None = None) -> tuple[str, int] | None:
        """How to fold it, step by step: a drawing of the first `limit` steps (None: all, or as
        many as a sheet can hold), and the number of steps there are. None for a model without step-by-step diagrams."""
        return None

    def figure(self, formula: str, assignment: dict | None = None, state: str | None = None) -> str:
        """A picture for the explanations of the model, whatever the inputs of the user. `state`, for
        a model that is folded in stages: "standing", "open" or "final"."""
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
