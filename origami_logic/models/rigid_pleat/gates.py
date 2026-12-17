"""The gate library: four sheets that cover every function depending on both inputs."""
from __future__ import annotations
import json
from dataclasses import dataclass
from pathlib import Path

_RAW = json.loads((Path(__file__).parent / "gates.json").read_text())


def crease(a: int, b: int) -> tuple[int, int]:
    return (a, b) if a < b else (b, a)


@dataclass(frozen=True)
class GateSheet:
    name: str
    vertices: list
    panels: list
    panel_line: list
    line_angle: list
    output: int
    input_x: int
    input_y: int
    constants: list
    ends: dict      # line -> "A"/"B" -> {"v": [right, left], "t": [right, left]}
    values: dict    # (x, y) -> crease -> tan(fold / 2), constants at 1


def _load(name, g) -> GateSheet:
    values = {(int(k[0]), int(k[1])): {tuple(map(int, c.split("_"))): v for c, v in state.items()}
              for k, state in g["crease_values"].items()}
    return GateSheet(name, g["vertices"], g["panels"], g["panel_line"], g["line_angle"], g["output"],
                     g["input_x"], g["input_y"], g["constants"], {int(k): e for k, e in g["ends"].items()}, values)


SHEETS = {name: _load(name, g) for name, g in _RAW.items() if not name.startswith("_")}


@dataclass(frozen=True)
class Variant:
    """A way to use a sheet. constant=0 turns every bit over; swap exchanges the two inputs."""
    sheet: str
    constant: int
    swap: int
    mirror: int = 0  # mirror image: same function, opposite pleat ends

    inputs = ("a", "b")  # keys of the inputs, in Placed.children and in the node

    @property
    def data(self) -> GateSheet:
        return SHEETS[self.sheet]

    def line_of(self, which: str) -> int:
        return self.data.input_x if (which == "a") != bool(self.swap) else self.data.input_y

    def value(self, x: int, y: int, c) -> float:
        """tan(fold/2) on crease c when input a = x and input b = y (up to a common factor)."""
        p, q = (y, x) if self.swap else (x, y)
        return self.data.values[p, q][c] if self.constant else -self.data.values[1 - p, 1 - q][c]

    def line_value(self, x: int, y: int, line: int) -> float:
        """Value on a pleat's right-hand crease. Its sign is the pleat's bit."""
        e = self.data.ends[line]["A"]
        return self.value(x, y, crease(e["v"][0], e["t"][0]))

    @property
    def table(self) -> tuple:
        return tuple(int(self.line_value(x, y, self.data.output) > 0) for x in (0, 1) for y in (0, 1))


VARIANTS = [Variant(s, c, w) for s in SHEETS for c in (1, 0) for w in (0, 1)]


def variants_for(table) -> list[Variant]:
    return [Variant(v.sheet, v.constant, v.swap, m) for v in VARIANTS if v.table == tuple(table) for m in (0, 1)]
