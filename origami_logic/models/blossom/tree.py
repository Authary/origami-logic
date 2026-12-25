"""Formula -> tree of two-input ANDs and ORs whose leaves are literals, as shallow as possible.

Negations are pushed down to the inputs, where they cost nothing: the crease of a literal ¬a is
folded when a is 0. So no gate has to invert anything.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Union

from ...logic.formula import Const, Expr, Not, Op, Var


@dataclass(frozen=True)
class Literal:
    name: str
    positive: bool = True

    depth = 0

    def __str__(self):
        return ("" if self.positive else "¬") + self.name


@dataclass(frozen=True)
class Gate:
    op: str  # "AND" or "OR"
    a: "Node"  # the deeper input
    b: "Node"
    depth: int


Node = Union[Gate, Literal]
DUAL = {"AND": "OR", "OR": "AND"}


def to_gate_tree(e: Expr) -> Union[Node, Const]:
    n = _nary(e, False)
    return n if isinstance(n, Const) else _balance(n)


@lru_cache(maxsize=None)
def _nary(e: Expr, neg: bool):
    """Negation normal form: Const, Literal or (op, operands), nested operators merged."""
    if isinstance(e, Const):
        return Const(e.value != neg)
    if isinstance(e, Var):
        return Literal(e.name, not neg)
    if isinstance(e, Not):
        return _nary(e.arg, not neg)
    if e.op in ("NAND", "NOR"):
        return _nary(Op({"NAND": "AND", "NOR": "OR"}[e.op], e.left, e.right), not neg)
    if e.op == "IMP":
        return _nary(Op("OR", Not(e.left), e.right), neg)
    if e.op in ("XOR", "IFF"):  # one input but not both; or, for IFF, both or none
        a, b = e.left, e.right
        if (e.op == "XOR") != neg:
            return _join("OR", [_join("AND", [_nary(a, False), _nary(b, True)]),
                                _join("AND", [_nary(a, True), _nary(b, False)])])
        return _join("OR", [_join("AND", [_nary(a, False), _nary(b, False)]),
                            _join("AND", [_nary(a, True), _nary(b, True)])])
    return _join(DUAL[e.op] if neg else e.op, [_nary(e.left, neg), _nary(e.right, neg)])


def _join(op: str, items):
    out: dict = {}
    for x in items:
        if isinstance(x, Const):
            if x.value == (op == "OR"):
                return x
        elif isinstance(x, tuple) and x[0] == op:
            out.update(dict.fromkeys(x[1]))
        else:
            out[x] = None
    if not out:
        return Const(op == "AND")
    return next(iter(out)) if len(out) == 1 else (op, tuple(out))


def _balance(n) -> Node:
    """Pair the shallowest operands first, which gives the shallowest binary tree."""
    if isinstance(n, Literal):
        return n
    op, items = n
    nodes = [_balance(x) for x in items]
    while len(nodes) > 1:
        nodes.sort(key=lambda x: x.depth)  # stable: equal depths keep the formula's order
        a, b = nodes[:2]
        if b.depth > a.depth:
            a, b = b, a
        nodes = nodes[2:] + [Gate(op, a, b, a.depth + 1)]
    return nodes[0]


def gates(n: Node) -> list[Gate]:
    """The distinct gates, inputs before outputs."""
    seen: dict[Gate, None] = {}

    def walk(x):
        if isinstance(x, Gate) and x not in seen:
            walk(x.a)
            walk(x.b)
            seen[x] = None

    walk(n)
    return list(seen)
