"""Mosaic: the truth table of a formula as a picture, folded from one uncut strip with two
colours; the "truth table mosaic" handoff (docs/mosaic.md). One square per assignment, dark where the
formula is true. Equivalent formulas over the same variables give the same mosaic.

The model is the designer's own JavaScript, mosaic.js, unchanged. This file adapts it to the
interface of the models; the formulas are read here, and handed over as text."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from ...errors import LayoutError
from ...output.fold import FoldedSheet
from ...output.svg import embed, frame, room_for_text, step_sheet, text, under, wrap
from ..base import FoldingModel, Pattern, Setting
from ..javascript import COLOURS, Module, sheet_of, source_text

HERE = Path(__file__).parent
GROUND, INK, PAGE = "#ef5a3c", "#1b1a2e", "#f1ece4"
MAX_VARS = 8  # mosaic.js's own limit
MAX_STEPS = 400  # on one sheet: beyond, it is too heavy for a browser
SUBSCRIPT = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
_mosaic = Module(HERE / "mosaic.js", HERE / "bridge.js", "Mosaic")


@dataclass
class MosaicPattern(Pattern):
    names: dict[str, str]  # as written on the drawings
    source: str  # the formula, for mosaic.js
    facts: dict

    def ask(self, function: str, *args):
        return _mosaic(function, self.source, self.settings["order"], *args)


def _short_names(names: list[str]) -> dict[str, str]:
    """What to write beside the grid, where there is room for one letter and an index. Both ways keep
    the alphabetical order, hence the places of the squares."""
    if all(re.fullmatch(r"[^\W\d][0-9]?", v) for v in names):
        return {v: v.translate(SUBSCRIPT) for v in names}
    return dict(zip(names, "αβγδεζηθ"))


class MosaicModel(FoldingModel):
    name = "mosaic"
    description = "Mosaic: the truth table as a picture"
    output_name = "the square for these inputs is dark"
    forced_text = "read from the folded paper"
    settings = (
        Setting("order", "Squares", default="plain", choices=(
            ("plain", "Counting order"), ("gray", "As in a Karnaugh map"))),
    )
    examples = (
        ("Sierpinski’s triangle", "~((a & d) | (b & e) | (c & f))"),
        ("Hadamard matrix", "(a & d) ^ (b & e) ^ (c & f)"),
        ("Thue–Morse pattern", "a ^ b ^ c ^ d ^ e ^ f"),
        ("Diagonal", "(a <-> d) & (b <-> e) & (c <-> f)"),
        ("Staircase", "(~a & d) | ((a <-> d) & ((~b & e) | ((b <-> e) & ~c & f)))"),
        ("Frame", "((a <-> b) & (b <-> c)) | ((d <-> e) & (e <-> f))"),
    )
    scroll = True
    in_javascript = True

    def build(self, p: Pattern) -> MosaicPattern:
        names = sorted(p.variables)
        if len(names) > MAX_VARS:
            raise LayoutError(f"this mosaic would need 2^{len(names)} squares, one for each assignment: "
                              f"the limit is {MAX_VARS} variables")
        short = _short_names(names)
        source = source_text(p.expr, short)
        facts = _mosaic("compile", source, p.settings["order"])
        return MosaicPattern(p.text, p.expr, names, p.settings, short, source, facts)

    @staticmethod
    def _legend(p: MosaicPattern) -> str:
        return ", ".join(f"{s} = {v}" for v, s in p.names.items() if s != v.translate(SUBSCRIPT))

    @staticmethod
    def _over(p: MosaicPattern) -> str:
        return ("before the first step, turn the strip over, top edge to bottom, so that the dark side is up"
                if p.facts["start"] else "")

    def describe(self, p: MosaicPattern) -> list[str]:
        f = p.facts
        n = f["rows"] * f["cols"]
        out = [f"{f['paper'][0].lower()}{f['paper'][1:].rstrip('.')}",
               f"one square for each assignment: {f['dark']} of {n} {'is' if n == 1 else 'are'} dark, where the formula is true"]
        if p.variables:
            out.append("the bars beside the grid show in which rows and columns a variable is true")
        if self._legend(p):
            out.append(f"on the drawing, {self._legend(p)}")
        if self._over(p):
            out.append(f"the crease pattern is seen from the white side; {self._over(p)}")
        return out

    def outcome(self, p: MosaicPattern, env):
        seen = p.ask("value", {p.names[v]: b for v, b in env.items()})  # None: a square of two colours
        return bool(seen), seen is not None

    def folding_notes(self, p: MosaicPattern, env) -> list[str]:
        dark, _ = self.outcome(p, p.values(env))
        return [f"the framed square is {'dark: the formula is true' if dark else 'white: the formula is false'} "
                "for these inputs. The paper is the same for all inputs"]

    def to_svg(self, p: MosaicPattern, env=None) -> str:
        if env is None:
            return frame(p.ask("pattern", {"width": 900, "colors": COLOURS}), p.text, PAGE)
        return self._picture(p, p.values(env))

    def _picture(self, p: MosaicPattern, env=None) -> str:
        """With `env`, its square is framed."""
        mark = {"mark": {p.names[v]: b for v, b in env.items()}} if env is not None else {}
        picture = p.ask("picture", {"width": 900, "height": 800, **mark})
        if self._legend(p):
            picture = under(picture, self._legend(p), INK)
        return frame(room_for_text(picture), p.title(env), GROUND)

    def figure(self, formula, assignment=None, state=None) -> str:
        return self._picture(self.compile(formula), assignment)

    def to_steps(self, p: MosaicPattern, env, limit=None):
        p.values(env)

        def top(y):
            pattern, _, h = embed(p.ask("pattern", {"width": 876, "colors": COLOURS}), 12, y)
            over = self._over(p)
            note = ("Seen from the white side; mountains are dash-dot red, valleys dashed blue."
                    + (f" {over[0].upper()}{over[1:]}: the left end stays on the left." if over else ""))
            lines = wrap(note, 125, 4)
            clip = '<clipPath id="tile"><rect x="6" y="6" width="272" height="272"/></clipPath>'
            return [clip, pattern, *(text(12, y + h + 20 + 17 * i, 13, l, INK) for i, l in enumerate(lines))], h + 10 + 17 * len(lines)

        def draw(i):
            step, _, h = embed(p.ask("step", i, {"size": 272}), 6, 6)
            return f'<g clip-path="url(#tile)">{step}</g>', h + 12

        steps = [(lambda i=i: draw(i), words)
                 for i, words in enumerate(p.ask("texts"))]
        return step_sheet(p.text, [p.facts["paper"]], top, [("Folding the mosaic", steps)],
                          min(limit or MAX_STEPS, MAX_STEPS), INK, GROUND)

    def sheet(self, p: MosaicPattern, env=None) -> FoldedSheet:
        return sheet_of(p.ask("fold"), "mosaic:faces_layer")
