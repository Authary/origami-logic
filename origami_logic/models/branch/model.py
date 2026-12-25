"""Branch: a formula as a branch in leaf, folded flat from one uncut convex sheet by the tree method
of origami design; the "logic in leaf" handoff (docs/branch.md). False leaves close, closing spreads down the
branch, and the formula is true exactly when the branch is still open at the end.

The model is the designer's own JavaScript, branch.js, unchanged. This file adapts it to the
interface of the models; the formulas are read here, and handed over as text."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ...errors import ConstantFormula, LayoutError
from ...logic.formula import Const, Expr, Not, Var
from ...output.fold import FoldedSheet
from ...output.svg import embed, frame, room_for_text, step_sheet, text, wrap
from ..base import FoldingModel, Pattern, Setting
from ..javascript import COLOURS, Module, sheet_of, source_text

HERE = Path(__file__).parent
GROUND, INK = "#f6b8a0", "#1c2b22"
MAX_TIPS = 40  # branch.js's own limit
_branch = Module(HERE / "branch.js", HERE / "bridge.js", "Branch")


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
class BranchPattern(Pattern):
    source: str  # the formula, for branch.js
    tips: int
    paper: str


class BranchModel(FoldingModel):
    name = "branch"
    description = "Branch in leaf: stays open when true"
    output_name = "the branch stays open"
    forced_text = "decided by the rules for closing it, not by the paper"
    check_text = "no flap covers the stem that carries it, at any step of the evaluation"
    settings = (
        Setting("show", "Branch", default="left", view=True, choices=(
            ("left", "Evaluated: closed if false"), ("inputs", "Only the false leaves closed"))),
    )
    scroll = True
    in_javascript = True

    def build(self, p: Pattern) -> BranchPattern:
        # there is only one branch: that of the formula with its negations pushed to the variables
        literals = _literals(p.expr)[0]
        if isinstance(literals, bool):
            raise ConstantFormula(literals)
        if 2 * literals + 1 > MAX_TIPS:  # a literal has at least two leaves, and there is the foot
            raise LayoutError(f"this branch would need more than {MAX_TIPS} tips: try a shorter formula")
        source = source_text(p.expr)
        r = _branch("compile", source)
        return BranchPattern(p.text, p.expr, sorted(p.variables), p.settings, source, r["tips"], r["paper"])

    def describe(self, p: BranchPattern) -> list[str]:
        kinds = [f"{v}: {2 + i % 4}{' uneven' * (i // 4 % 2)}" for i, v in enumerate(p.variables)]
        return [f"{p.paper[0].lower()}{p.paper[1:].rstrip('.')}",
                "a cluster of leaves is a variable, told by their number (" + ", ".join(kinds) + "); a kink in "
                "its stalk means “not”, a fork means “and”, a stem with alternate shoots means “or”",
                "close the false leaves; then, towards the foot, every fork with a closed branch and every stem "
                "with only closed shoots. The formula is true if the branch is still open"]

    def outcome(self, p: BranchPattern, env):
        return _branch("value", p.source, env)["value"], True

    def verify(self, p: BranchPattern) -> list[str]:
        out = super().verify(p)
        for env, _ in self.readings(p):
            if max(_branch("problems", p.source, env)) > 1e-9:
                out.append(f"a flap covers its own stem for {env}")
        return out

    def folding_notes(self, p: BranchPattern, env) -> list[str]:
        r = _branch("value", p.source, p.values(env))
        if r["value"]:
            return [f"{r['closed']} of the {r['parts']} parts closed, the branch still open: the formula is true"]
        return ["the whole branch closes into a single stick: the formula is false"]

    def to_svg(self, p: BranchPattern, env=None) -> str:
        if env is None:
            return frame(_branch("pattern", p.source, {"width": 900, "colors": COLOURS}), p.text, "#fff")
        return self._plant(p, p.values(env))

    def _plant(self, p: BranchPattern, env) -> str:
        """Fully open if `env` is None."""
        plant = _branch("plant", p.source, env, p.settings["show"], {"width": 900, "height": 820})
        return frame(room_for_text(plant), p.title(env), GROUND)

    def figure(self, formula, assignment=None, state="open") -> str:
        p = self.compile(formula, show="left")
        return self._plant(p, None if state == "open" else p.values(assignment))

    def to_steps(self, p: BranchPattern, env, limit=None):
        env = p.values(env)

        def top(y):
            pattern, w, h = embed(_branch("pattern", p.source, {"width": 580, "colors": COLOURS}), 12, y)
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

    def sheet(self, p: BranchPattern, env=None) -> FoldedSheet:
        env = None if env is None else p.values(env)
        s = sheet_of(_branch("fold", p.source, env, p.settings["show"]), "branch:faces_layer", env)
        # branch.js lists the layers as its drawing of the branch shows them, but its mountains and
        # valleys fold the paper into the mirror image of this drawing: the last layer is at the bottom
        s.layers.reverse()
        return s
