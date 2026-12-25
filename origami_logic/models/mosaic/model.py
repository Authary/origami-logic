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
from ...logic.formula import Expr, evaluate, parse, variables
from ..javascript import Module, source_text
from ..base import Capabilities, FoldingModel, Reading, Setting
from ...output.svg import embed, frame, room_for_text, step_sheet, text, under, wrap

HERE = Path(__file__).parent
GROUND, INK, PAGE = "#ef5a3c", "#1b1a2e", "#f1ece4"
MAX_VARS = 8  # mosaic.js's own limit
MAX_STEPS = 400  # on one sheet: beyond, it is too heavy for a browser
SUBSCRIPT = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
_mosaic = Module(HERE / "mosaic.js", HERE / "bridge.js", "Mosaic")


@dataclass
class Pattern:
    text: str
    expr: Expr
    variables: list[str]
    settings: dict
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
    capabilities = Capabilities(rigid_motion=True, crossings=False, fan_out=False,
                                repeated_vars_tied=True, fold_angle="flat")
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

    def compile(self, text: str, simplify: bool = True, order="plain") -> Pattern:
        # `simplify` has no effect: the mosaic depends only on the meaning of the formula
        expr = parse(text)
        names = sorted(variables(expr))
        if len(names) > MAX_VARS:
            raise LayoutError(f"this mosaic would need 2^{len(names)} squares, one for each assignment: "
                              f"the limit is {MAX_VARS} variables")
        short = _short_names(names)
        source = source_text(expr, short)
        return Pattern(text, expr, names, {"order": order}, short, source, _mosaic("compile", source, order))

    @staticmethod
    def _legend(p: Pattern) -> str:
        return ", ".join(f"{s} = {v}" for v, s in p.names.items() if s != v.translate(SUBSCRIPT))

    @staticmethod
    def _over(p: Pattern) -> str:
        return ("before the first step, turn the strip over, top edge to bottom, so that the dark side is up"
                if p.facts["start"] else "")

    def describe(self, p: Pattern) -> list[str]:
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

    @staticmethod
    def _env(p: Pattern, env) -> dict:
        missing = set(p.variables) - set(env)
        if missing:
            raise ValueError(f"missing values for {sorted(missing)}")
        return {v: bool(env[v]) for v in p.variables}

    def read(self, p: Pattern, env) -> Reading:
        env = self._env(p, env)
        seen = p.ask("value", {p.names[v]: b for v, b in env.items()})  # None: a square of two colours
        return Reading(bool(seen), bool(evaluate(p.expr, env)), seen is not None)

    def folding_notes(self, p: Pattern, env) -> list[str]:
        dark = self.read(p, env).output
        return [f"the framed square is {'dark: the formula is true' if dark else 'white: the formula is false'} "
                "for these inputs. The paper is the same for all inputs"]

    def _title(self, p: Pattern, env=None) -> str:
        values = " ".join(f"{v}={int(b)}" for v, b in env.items()) if env else ""
        return f"{p.text}: {values}" if values else p.text

    def to_svg(self, p: Pattern, env=None) -> str:
        if env is None:
            return frame(p.ask("pattern", {"width": 900}), p.text, PAGE)
        return self._picture(p, self._env(p, env))

    def _picture(self, p: Pattern, env=None) -> str:
        """With `env`, its square is framed."""
        mark = {"mark": {p.names[v]: b for v, b in env.items()}} if env is not None else {}
        picture = p.ask("picture", {"width": 900, "height": 800, **mark})
        if self._legend(p):
            picture = under(picture, self._legend(p), INK)
        return frame(room_for_text(picture), self._title(p, env), GROUND)

    def figure(self, formula, assignment=None, state=None) -> str:
        return self._picture(self.compile(formula), assignment)

    def to_steps(self, p: Pattern, env, limit=None):
        self._env(p, env)

        def top(y):
            pattern, _, h = embed(p.ask("pattern", {"width": 876}), 12, y)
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

    def to_fold(self, p: Pattern, env=None) -> dict:
        return {**p.ask("fold"), "frame_title": p.text}
