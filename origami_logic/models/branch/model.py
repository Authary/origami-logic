"""Branch: a formula as a branch in leaf, folded flat from one uncut convex sheet by the tree method
of origami design; the "logic in leaf" handoff (docs/branch.md). False leaves close, closing spreads down the
branch, and the formula is true exactly when the branch is still open at the end.

The model is the designer's own JavaScript, branch.js, unchanged. This file adapts it to the
interface of the models; the formulas are read here, and handed over as text."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from ...errors import FormulaError, LayoutError
from ...formula import Const, Expr, Not, Var, evaluate, parse, variables
from ...javascript import Module
from ..base import Capabilities, ConstantFormula, FoldingModel, Reading, Setting
from ..svg import embed, frame, room_for_text, step_sheet, text, wrap

HERE = Path(__file__).parent
GROUND, INK = "#f6b8a0", "#1c2b22"
MAX_TIPS = 40  # branch.js's own limit
_branch = Module(HERE / "branch.js", HERE / "bridge.js", "Branch")
_WORDS = re.compile(r"(?i)(iff|implies|not|and|or|xor|true|false)$")


def _source(e: Expr) -> str:
    """The formula in the syntax of branch.js, with all its brackets."""
    if isinstance(e, Var):
        if _WORDS.match(e.name):
            raise FormulaError(f"{e.name!r} cannot be the name of a variable in this model")
        return e.name
    if isinstance(e, Const):
        return "1" if e.value else "0"
    if isinstance(e, Not):
        return "!" + _source(e.arg)
    sign = {"AND": "&", "NAND": "&", "OR": "|", "NOR": "|", "XOR": "^", "IMP": "->", "IFF": "<->"}[e.op]
    inner = f"({_source(e.left)} {sign} {_source(e.right)})"
    return "!" + inner if e.op in ("NAND", "NOR") else inner


def _join(a, b, absorbing: bool):
    if a is absorbing or b is absorbing:
        return absorbing
    return b if isinstance(a, bool) else a if isinstance(b, bool) else a + b


def _literals(e: Expr):
    """Number of literals once the negations are pushed to the variables, for the formula and for
    its negation, or its value if constants decide it. Known before growing anything, since ^
    and <-> can make it exponential."""
    if isinstance(e, Var):
        return 1, 1
    if isinstance(e, Const):
        return e.value, not e.value
    if isinstance(e, Not):
        return _literals(e.arg)[::-1]
    (a, na), (b, nb) = _literals(e.left), _literals(e.right)
    both, either = (lambda x, y: _join(x, y, False)), (lambda x, y: _join(x, y, True))
    if e.op in ("XOR", "IFF"):
        out = either(both(a, nb), both(na, b)), either(both(a, b), both(na, nb))
        return out if e.op == "XOR" else out[::-1]
    if e.op == "IMP":
        return either(na, b), both(a, nb)
    out = (both(a, b), either(na, nb)) if e.op in ("AND", "NAND") else (either(a, b), both(na, nb))
    return out if e.op in ("AND", "OR") else out[::-1]


@dataclass
class Pattern:
    text: str
    expr: Expr
    variables: list[str]
    settings: dict
    source: str  # the formula, for branch.js
    tips: int
    paper: str


class BranchModel(FoldingModel):
    name = "branch"
    description = "Branch in leaf: stays open when true"
    capabilities = Capabilities(rigid_motion=False, crossings=False, fan_out=False,
                                repeated_vars_tied=False, fold_angle="flat")
    output_name = "the branch stays open"
    forced_text = "decided by the rules for closing it, not by the paper"
    check_text = "no flap covers the stem that carries it, at any step of the evaluation"
    settings = (
        Setting("show", "Branch", default="left", view=True, choices=(
            ("left", "Evaluated: closed if false"), ("inputs", "Only the false leaves closed"))),
    )
    scroll = True

    def compile(self, text: str, simplify: bool = True, show="left") -> Pattern:
        # `simplify` has no effect: the branch is always that of the formula with its negations
        # pushed to the variables
        expr = parse(text)
        literals = _literals(expr)[0]
        if isinstance(literals, bool):
            raise ConstantFormula(literals)
        if 2 * literals + 1 > MAX_TIPS:  # a literal has at least two leaves, and there is the foot
            raise LayoutError(f"this branch would need more than {MAX_TIPS} tips: try a shorter formula")
        source = _source(expr)
        r = _branch("compile", source)
        return Pattern(text, expr, sorted(variables(expr)), {"show": show}, source, r["tips"], r["paper"])

    def describe(self, p: Pattern) -> list[str]:
        kinds = [f"{v}: {2 + i % 4}{' uneven' * (i // 4 % 2)}" for i, v in enumerate(p.variables)]
        return [f"{p.paper[0].lower()}{p.paper[1:].rstrip('.')}",
                "a cluster of leaves is a variable, told by their number (" + ", ".join(kinds) + "); a kink in "
                "its stalk means “not”, a fork means “and”, a stem with alternate shoots means “or”",
                "close the false leaves; then, towards the foot, every fork with a closed branch and every stem "
                "with only closed shoots. The formula is true if the branch is still open"]

    @staticmethod
    def _env(p: Pattern, env) -> dict:
        missing = set(p.variables) - set(env)
        if missing:
            raise ValueError(f"missing values for {sorted(missing)}")
        return {v: bool(env[v]) for v in p.variables}

    def read(self, p: Pattern, env) -> Reading:
        env = self._env(p, env)
        return Reading(_branch("value", p.source, env)["value"], bool(evaluate(p.expr, env)), True)

    def verify(self, p: Pattern) -> list[str]:
        out = super().verify(p)
        for env, _ in self.readings(p):
            if max(_branch("problems", p.source, env)) > 1e-9:
                out.append(f"a flap covers its own stem for {env}")
        return out

    def folding_notes(self, p: Pattern, env) -> list[str]:
        r = _branch("value", p.source, self._env(p, env))
        if r["value"]:
            return [f"{r['closed']} of the {r['parts']} parts closed, the branch still open: the formula is true"]
        return ["the whole branch closes into a single stick: the formula is false"]

    def _title(self, p: Pattern, env=None) -> str:
        values = " ".join(f"{v}={int(bool(env[v]))}" for v in p.variables) if env is not None else ""
        return f"{p.text}: {values}" if values else p.text

    def to_svg(self, p: Pattern, env=None) -> str:
        if env is None:
            return frame(_branch("pattern", p.source, {"width": 900}), p.text, "#fff")
        plant = _branch("plant", p.source, self._env(p, env), p.settings["show"], {"width": 900, "height": 820})
        return frame(room_for_text(plant), self._title(p, env), GROUND)

    def to_steps(self, p: Pattern, env, limit=None):
        env = self._env(p, env)

        def top(y):
            pattern, w, h = embed(_branch("pattern", p.source, {"width": 580}), 12, y)
            regions, _, h2 = embed(room_for_text(_branch("regions", p.source, {"width": 270})), 612, y)
            note = ("The sheet, coloured by what each region becomes: leaves dark green, stems pale. On the left, all "
                    "the creases of the open branch: mountains red, valleys blue.")
            lines = [text(618, y + h2 + 20 + 16 * i, 12.5, l, INK) for i, l in enumerate(wrap(note, 40, 8))]
            return [pattern, regions, *lines], max(h, h2 + 20 + 16 * len(lines))

        def cells(steps):
            return [(lambda s=s: embed(room_for_text(s["svg"]), 6, 0)[::2], s["text"]) for s in steps]
        values = ", ".join(f"{v} = {'T' if b else 'F'}" for v, b in env.items())
        size = {"width": 272}
        return step_sheet(p.text, [p.paper], top, [
            ("Folding the branch", cells(_branch("making", p.source, size))),
            (f"Reading it for {values}", cells(_branch("reading", p.source, env, size)))], limit, INK, GROUND)

    def to_fold(self, p: Pattern, env=None) -> dict:
        env = None if env is None else self._env(p, env)
        return {**_branch("fold", p.source, env, p.settings["show"]), "frame_title": self._title(p, env)}
