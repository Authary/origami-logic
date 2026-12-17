"""The contract every folding model implements."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Iterator

from ..errors import LayoutError  # noqa: F401  (raised by compile)
from ..formula import assignments


SCENE_STEPS = (0.125, 0.25, 0.375, 0.5, 0.625, 0.75, 0.875, 1.0)  # of the folding, from flat


@dataclass(frozen=True)
class Capabilities:
    """What a model can and cannot do, so that shared code never has to guess."""
    rigid_motion: bool        # panels stay rigid during the whole motion, not only once folded
    crossings: bool           # two signals can cross
    fan_out: bool             # one signal can feed several gates
    repeated_vars_tied: bool  # the paper itself forces the copies of a variable to agree
    fold_angle: str           # "flat" (180 degrees only) or "continuous"


@dataclass(frozen=True)
class Reading:
    """The output of a folded sheet."""
    output: bool
    expected: bool  # the formula's value
    forced: bool    # these inputs admit no folding with the other output

    @property
    def ok(self) -> bool:
        return self.output == self.expected and self.forced


class ConstantFormula(ValueError):
    """The formula's value is fixed, and the model has nothing to fold for it."""

    def __init__(self, value):
        super().__init__(f"the formula is always {int(value)}: nothing to fold")
        self.value = int(value)


class FoldingModel(ABC):
    """A pattern (what `compile` returns) is the model's own business, except for its
    attribute `variables`: the names an assignment `env` must give a value to."""

    name: str
    description: str
    capabilities: Capabilities
    output_name = "output wire"
    check_text = ""  # what `verify` establishes beyond the outputs, if anything
    forced_text = "forced by the crease pattern"  # what Reading.forced means
    styles = False  # to_svg takes `style`, a render.Style or the name of one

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
