"""Ribbon and curtain: a formula folded from one strip of paper, after the "tanzaku" handoff
(docs/ribbon.md). The free end of the ribbon falls on a line T if the formula is true, F if it is
false. The curtain is the whole truth table on one uncut strip."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from ...errors import LayoutError
from ...logic.formula import Expr, assignments, evaluate, parse, variables
from ..base import Capabilities, FoldingModel, Reading, Setting
from . import draw
from .geometry import Curtain, Ribbon
from .strip import Strip, build

MAX_CURTAIN = 6  # variables


@dataclass
class Pattern:
    text: str
    expr: Expr
    variables: list[str]
    settings: dict  # the values used, the automatic ones included
    strip: Strip
    curtain: Curtain | None = None
    _fold: dict | None = field(default=None, repr=False)  # the curtain's FOLD file


class _TanzakuModel(FoldingModel):
    capabilities = Capabilities(rigid_motion=True, crossings=False, fan_out=False,
                                repeated_vars_tied=False, fold_angle="flat")
    forced_text = "decided by which creases are folded"
    check_text = "every folded strip checked: not stretched, not torn, and ending on T or F"
    settings = (
        Setting("form", "Ribbon", default="written", choices=(
            ("written", "As written"),
            ("reduced", "Reduced"))),
        Setting("slant", "Slant", low=20, high=60, unit="°"),
        Setting("width", "Strip width", low=40, high=180, unit="%", default=100),
    )
    scroll = True
    is_curtain = False

    def compile(self, text: str, simplify: bool = True, form="written", slant=None, width=100) -> Pattern:
        # `simplify` has no effect: "written" is what the user asked for, "reduced" goes further
        expr = parse(text)
        names = sorted(variables(expr))
        if self.is_curtain and len(names) > MAX_CURTAIN:
            raise LayoutError(f"a curtain is limited to {MAX_CURTAIN} variables, one ribbon for each "
                              "of their assignments: try a single ribbon")
        reduced = form == "reduced"
        if slant is None:  # the curtain hangs like the ribbon
            slant = round(math.degrees(build(expr, names, reduced).theta))
        strip = build(expr, names, reduced, slant, width / 100, both_ends=self.is_curtain)
        return Pattern(text, expr, names, {"form": form, "slant": slant, "width": width}, strip,
                       Curtain(strip) if self.is_curtain else None)

    def _env(self, p: Pattern, env) -> dict:
        missing = set(p.variables) - set(env)
        if missing:
            raise ValueError(f"missing values for {sorted(missing)}")
        return {v: bool(env[v]) for v in p.variables}

    @staticmethod
    def _title(p: Pattern, env=None) -> str:
        values = " ".join(f"{v}={int(b)}" for v, b in (env or {}).items())
        return f"{p.text}: {values}" if values else p.text

    @staticmethod
    def _cut(p: Pattern) -> str:
        return f"white side up, ends cut at {90 - p.settings['slant']:g}°"


class RibbonModel(_TanzakuModel):
    name = "ribbon"
    description = "Ribbon: one strip, ends on T or F"
    output_name = "the strip ends on T"

    def _ribbon(self, p: Pattern, env) -> Ribbon:
        return Ribbon(p.strip, self._env(p, env))

    def _paper(self, p: Pattern) -> str:
        s = p.strip
        return (f"a strip of 1 × {s.length / math.cos(s.theta) / s.width:.1f}, {self._cut(p)}; "
                f"the creases sit on {round(s.length / s.grid)} equal divisions")

    def describe(self, p: Pattern) -> list[str]:
        n = len(p.strip.creases)
        return [f"{self._paper(p)}; {n} crease{'s' * (n != 1)}",
                "fold each crease whose label is true, leave the others flat (x⊕y: true when an odd "
                "number of them are; •: always folded)",
                "white falls left, towards F, and blue falls right, towards T; every fold reverses the strip"]

    def read(self, p: Pattern, env) -> Reading:
        r = self._ribbon(p, env)
        return Reading(r.value, bool(evaluate(p.expr, r.env)), not r.problems())

    def verify(self, p: Pattern) -> list[str]:
        return [f"{x} for {env}" for env in assignments(p.variables) for x in Ribbon(p.strip, env).problems()]

    def folding_notes(self, p: Pattern, env) -> list[str]:
        r = self._ribbon(p, env)
        return [f"{len(r.folds)} of the {len(r.marks)} creases folded; the end hangs on "
                f"{'T: the formula is true' if r.value else 'F: the formula is false'}"]

    def to_svg(self, p: Pattern, env=None) -> str:
        if env is None:
            return draw.pattern(self._ribbon(p, dict.fromkeys(p.variables, False)), p.text, unassigned=True)
        r = self._ribbon(p, env)
        return draw.folded_ribbon(r, self._title(p, r.env))

    def to_steps(self, p: Pattern, env, limit=None):
        r = self._ribbon(p, env)
        values = ", ".join(f"{v} = {'T' if b else 'F'}" for v, b in r.env.items())
        paper = self._paper(p)
        return (draw.steps(r, p.text, [values, paper[0].upper() + paper[1:] + "."], limit),
                len(r.folds) + 1)

    def to_fold(self, p: Pattern, env=None) -> dict:
        r = self._ribbon(p, dict.fromkeys(p.variables, False) if env is None else env)
        f = {**r.to_fold(), "file_title": self._title(p, None if env is None else r.env)}
        if env is None:  # which creases to fold is not known yet
            f["edges_assignment"] = ["B" if k == "B" else "U" for k in f["edges_assignment"]]
            del f["edges_foldAngle"], f["file_frames"]
        return f


class CurtainModel(_TanzakuModel):
    name = "curtain"
    description = "Curtain: truth table on one strip"
    output_name = "the ribbon for these inputs ends on T"
    is_curtain = True

    def _paper(self, p: Pattern) -> str:
        return f"one uncut strip of 1 × {p.curtain.length / p.strip.width:.0f}, {self._cut(p)}"

    def describe(self, p: Pattern) -> list[str]:
        c = p.curtain
        n, true = len(c.columns), sum(q.value for q in c.columns)
        return [f"{self._paper(p)}; {len(c.folds)} folds",
                f"{n} ribbon{'s' * (n != 1)}, one for each assignment; the formula is true for {true} of them",
                "the strip runs down a ribbon, along a bar, up the next one, and so on; each ribbon meets "
                "the bottom bar at T or at F"]

    def read(self, p: Pattern, env) -> Reading:
        env = self._env(p, env)
        return Reading(p.curtain.column(env).value, bool(evaluate(p.expr, env)), True)

    def verify(self, p: Pattern) -> list[str]:
        return p.curtain.problems()

    def folding_notes(self, p: Pattern, env) -> list[str]:
        if not p.variables:
            return []
        c = p.curtain.column(self._env(p, env))
        return [f"the inputs choose the ribbon on the light ground, {c.name}: it lands on "
                f"{'T' if c.value else 'F'}. The paper is the same for all inputs"]

    def figure(self, formula, assignment=None, state=None) -> str:
        p = self.compile(formula)
        return draw.folded_curtain(p.curtain, p.text, assignment, k=28)  # small, with letters large enough

    def to_svg(self, p: Pattern, env=None) -> str:
        if env is None:
            return draw.pattern(p.curtain, p.text)
        env = self._env(p, env)
        return draw.folded_curtain(p.curtain, self._title(p, env), env if env else None)

    def to_steps(self, p: Pattern, env, limit=None):
        paper = self._paper(p)
        n = len(p.curtain.columns)
        return (draw.steps(p.curtain, p.text, [f"Uncut curtain, all {n} assignments",
                                               paper[0].upper() + paper[1:] + "."], limit),
                len(p.curtain.folds) + 1)

    def to_fold(self, p: Pattern, env=None) -> dict:
        if p._fold is None:
            p._fold = {**p.curtain.to_fold(), "file_title": p.text}
        return p._fold
