"""What the drawing of the folded paper shows of the flat model: its wires, their values, and the labels."""

from __future__ import annotations

from ...logic.formula import Const
from ...output.fold import FoldedSheet
from ...output.paper import Band, Label, carry
from .geometry import WIRE_SPACING
from .layout import Layout

NEAR = 1e-3


def folded_wires(layout: Layout, sheet: FoldedSheet) -> list[Band]:
    """The faces between the two creases of each wire. They lie on the left of its mountain line,
    looking where the value goes, if the value is true, on the right if it is false. The faces where
    wires meet or cross belong to none."""
    z = [complex(*p) for p in sheet.points]
    faces = [[z[v] for v in f] for f in sheet.faces]
    wires = [(s.pieces if not s.backwards else [(b, a) for a, b in s.pieces], s.junk)
             for s in layout.signals if s.source]
    if not layout.signals:  # a single variable: no gadget, one wire from top to bottom
        port = layout.output
        wires = [([(layout.inputs[0][0].point - port.direction, port.point + port.direction)], False)]
    bands = {}
    for pieces, junk in wires:
        for a, b in pieces:
            d = (b - a) / abs(b - a)
            for n, face in enumerate(faces):
                middle = (sum(face) / len(face) - a) / d
                side = 1 if middle.imag > 0 else -1
                if 0 < middle.real < abs(b - a) and all(
                        -NEAR < side * ((q - a) / d).imag < WIRE_SPACING + NEAR for q in face):
                    bands.setdefault(n, []).append(Band(n, side > 0, junk))
    return [claims[0] for claims in bands.values() if len(claims) == 1]


def folded_labels(layout: Layout, output: bool, env: dict, sheet: FoldedSheet) -> list[Label]:
    def place(port, value, along):
        left = 0.5 * WIRE_SPACING * 1j * port.direction
        return carry(sheet, port.point + (left if value else -left) + along * port.direction)

    labels = []
    for port, leaf in layout.inputs:
        if not isinstance(leaf, Const):
            value = env[leaf.name]
            labels.append(Label(f"{leaf.name} = {int(value)}", place(port, value, -0.39), "above", value))
    labels.append(Label("true" if output else "false", place(layout.output, output, 0.39), "below", output))
    return labels
