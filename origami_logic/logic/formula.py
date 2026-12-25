"""Parsing Boolean formulas and rewriting them into AND/OR/NAND/NOR trees."""

from __future__ import annotations

import itertools
from dataclasses import dataclass

from lark import Lark, Transformer
from lark.exceptions import UnexpectedInput

from ..errors import FormulaError

GRAMMAR = r"""
?start: iff
?iff: imp (("<->" | "<=>" | "↔" | "⇔" | "≡" | "iff") imp)*         -> iff_chain
?imp: or_ (("->" | "=>" | "→" | "⇒" | "⊃" | "implies") imp)?        -> imp_chain
?or_: xor (("|" | "||" | "∨" | "or" | "+") xor)*               -> or_chain
?xor: and_ (("^" | "⊕" | "xor") and_)*                  -> xor_chain
?and_: nand_ (("&" | "&&" | "∧" | "and" | "*") nand_)*          -> and_chain
?nand_: unary (("nand" | "↑") unary)?                    -> nand_op
      | unary "nor" unary                                -> nor_op
?unary: ("~" | "!" | "¬" | "not" | "-") unary            -> neg
      | atom
?atom: "(" iff ")"
     | "[" iff "]"
     | CONST                                             -> const
     | NAME                                              -> var
CONST.2: /(?i:true|false)\b/ | "1" | "0" | "⊤" | "⊥"
NAME: /[A-Za-z_][A-Za-z_0-9]*/
%import common.WS
%ignore WS
"""


@dataclass(frozen=True)
class Var:
    name: str


@dataclass(frozen=True)
class Const:
    value: bool


@dataclass(frozen=True)
class Not:
    arg: "Expr"


@dataclass(frozen=True)
class Op:
    op: str  # AND, OR, NAND, NOR, XOR, IMP, IFF
    left: "Expr"
    right: "Expr"


Expr = Var | Const | Not | Op


class _Build(Transformer):
    def var(self, items):
        return Var(str(items[0]))

    def const(self, items):
        return Const(str(items[0]).lower() in ("true", "1", "⊤"))

    def neg(self, items):
        return Not(items[0])

    def _chain(self, op, items, right_assoc=False):
        if len(items) == 1:
            return items[0]
        if right_assoc:
            out = items[-1]
            for x in reversed(items[:-1]):
                out = Op(op, x, out)
            return out
        out = items[0]
        for x in items[1:]:
            out = Op(op, out, x)
        return out

    def iff_chain(self, items):
        return self._chain("IFF", items)

    def imp_chain(self, items):
        return self._chain("IMP", items, right_assoc=True)

    def or_chain(self, items):
        return self._chain("OR", items)

    def xor_chain(self, items):
        return self._chain("XOR", items)

    def and_chain(self, items):
        return self._chain("AND", items)

    def nand_op(self, items):
        return self._chain("NAND", items)

    def nor_op(self, items):
        return Op("NOR", items[0], items[1])


_parser = Lark(GRAMMAR, parser="lalr")


def parse(text: str) -> Expr:
    try:
        tree = _parser.parse(text)
    except UnexpectedInput as e:
        at = min(e.pos_in_stream, len(text)) if (e.pos_in_stream or 0) >= 0 else len(text)
        if getattr(getattr(e, "token", None), "type", None) == "$END":
            raise FormulaError("the formula is empty" if not text.strip()
                               else f"the formula stops too early: {text}") from None
        raise FormulaError(f"cannot read the formula at column {at + 1}:\n"
                           f"  {text}\n  {' ' * at}^") from None
    return _Build().transform(tree)


def variables(e: Expr) -> list[str]:
    seen: dict[str, None] = {}

    def walk(x):
        if isinstance(x, Var):
            seen.setdefault(x.name)
        elif isinstance(x, Not):
            walk(x.arg)
        elif isinstance(x, Op):
            walk(x.left)
            walk(x.right)

    walk(e)
    return list(seen)


def assignments(names: list[str]):
    """Every way to give the names a truth value."""
    for bits in itertools.product((False, True), repeat=len(names)):
        yield dict(zip(names, bits))


def evaluate(e: Expr, env: dict[str, bool]) -> bool:
    if isinstance(e, Var):
        return env[e.name]
    if isinstance(e, Const):
        return e.value
    if isinstance(e, Not):
        return not evaluate(e.arg, env)
    a, b = evaluate(e.left, env), evaluate(e.right, env)
    return {"AND": a and b, "OR": a or b, "NAND": not (a and b), "NOR": not (a or b),
            "XOR": a != b, "IMP": (not a) or b, "IFF": a == b}[e.op]


NEGATED = {"AND": "NAND", "OR": "NOR", "NAND": "AND", "NOR": "OR"}
DE_MORGAN = {"AND": "NOR", "OR": "NAND", "NAND": "OR", "NOR": "AND"}  # op(a,b) = D(¬a,¬b)


def to_gate_tree(e: Expr) -> Expr:
    """Rewrite into a tree whose internal nodes are AND/OR/NAND/NOR and whose leaves
    are variables or constants (each leaf becomes its own input wire)."""
    if isinstance(e, (Var, Const)):
        return e
    if isinstance(e, Not):
        a = e.arg
        if isinstance(a, Not):
            return to_gate_tree(a.arg)
        if isinstance(a, Const):
            return Const(not a.value)
        if isinstance(a, Var):
            return Op("NAND", a, a)
        t = to_gate_tree(a)
        if isinstance(t, Op):
            return Op(NEGATED[t.op], t.left, t.right)
        return to_gate_tree(Not(t))
    if e.op in NEGATED:
        # De Morgan when it saves NAND(x, x)s: AND(¬a, ¬b) = NOR(a, b), OR(¬a, G) = NAND(a, ¬G)
        # (negating a gate is free, negating a variable is not).
        def cost(negated):
            return sum(1 for x in (e.left, e.right)
                       if (isinstance(x, Var) and negated)
                       or (isinstance(x, Not) and isinstance(x.arg, Var) and not negated))
        if cost(True) < cost(False):
            return to_gate_tree(Op(DE_MORGAN[e.op], Not(e.left), Not(e.right)))
    L, R = to_gate_tree(e.left), to_gate_tree(e.right)
    if e.op in NEGATED:
        return Op(e.op, L, R)
    if e.op == "XOR":   # (a or b) and not (a and b)
        return Op("AND", Op("OR", L, R), Op("NAND", L, R))
    if e.op == "IFF":   # not ((a or b) and not (a and b))
        return Op("NAND", Op("OR", L, R), Op("NAND", L, R))
    if e.op == "IMP":
        # Negating a gate is free (its dual), negating a variable costs a NAND(x, x):
        # negate whichever side is a gate.
        if isinstance(R, Op) or not isinstance(L, Op):   # not (a and not b)
            return Op("NAND", L, to_gate_tree(Not(e.right)))
        return Op("OR", to_gate_tree(Not(e.left)), R)    # not a or b
    raise ValueError(e.op)




def leaf_names(e: Expr) -> list[str]:
    """Names of the leaves of a gate tree, with repetitions, left to right."""
    if isinstance(e, Var):
        return [e.name]
    if isinstance(e, Const):
        return ["TRUE" if e.value else "FALSE"]
    return leaf_names(e.left) + leaf_names(e.right)


def factor_shared(t: Expr) -> tuple[list[Op], Expr]:
    """Turn a gate tree into a DAG: every subtree occurring more than once is
    computed once. Returns the shared subtrees, dependencies first, and the main
    tree; in both, the i-th shared subtree is replaced by the leaf Var("@i")."""
    count: dict[Op, int] = {}

    def visit(n: Expr) -> None:
        if isinstance(n, Op):
            count[n] = count.get(n, 0) + 1
            if count[n] == 1:
                visit(n.left)
                visit(n.right)

    visit(t)
    names: dict[Op, str] = {}
    shared: list[Op] = []

    def rebuild(n: Expr) -> Expr:
        if not isinstance(n, Op):
            return n
        if n in names:
            return Var(names[n])
        new = Op(n.op, rebuild(n.left), rebuild(n.right))
        if count[n] > 1:
            names[n] = f"@{len(shared)}"
            shared.append(new)
            return Var(names[n])
        return new

    return shared, rebuild(t)


def to_text(e: Expr) -> str:
    if isinstance(e, Var):
        return e.name
    if isinstance(e, Const):
        return "1" if e.value else "0"
    if isinstance(e, Not):
        return "¬" + to_text(e.arg)
    return f"{e.op}({to_text(e.left)}, {to_text(e.right)})"
