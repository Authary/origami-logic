"""Formula -> tree of two-input functions, one per connective: what this model's gates compute.

Unlike the AND/OR/NAND/NOR trees of the flat model, every connective (XOR and IFF included) is
one gate, and negations cost nothing.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Union
from ...logic.formula import Const, Expr, Not, Op, Var, evaluate


@dataclass(frozen=True)
class Gate:
    """A two-input function. table = (f(0,0), f(0,1), f(1,0), f(1,1))."""
    table: tuple[int, int, int, int]
    a: "Node"
    b: "Node"


Node = Union[Gate, Var, Const]


def to_gate_tree(e: Expr) -> Union[Gate, Const]:
    """One Gate per binary connective. Negations are absorbed into the tables; constants vanish.

    Returns Const only when constants in the formula fix its value.
    """
    neg, node = _normalise(e)
    if isinstance(node, Const):
        return node
    if isinstance(node, Var):  # a lone variable still needs a sheet
        return Gate((0, 1, 1, 0) if neg else (0, 0, 0, 1), node, Const(True))
    return _complement(node) if neg else node


def gate_count(n: Node) -> int:
    return 1 + gate_count(n.a) + gate_count(n.b) if isinstance(n, Gate) else 0


def leaves(n: Node) -> list[str]:
    """Names of the variables feeding the gates, with repetitions."""
    if isinstance(n, Gate):
        return leaves(n.a) + leaves(n.b)
    return [n.name] if isinstance(n, Var) else []


def _complement(g: Gate) -> Gate:
    return Gate(tuple(1 - v for v in g.table), g.a, g.b)


def _normalise(e: Expr) -> tuple[int, Node]:
    """(neg, node): the value of e is node XOR neg. The parent's table absorbs neg."""
    if isinstance(e, (Var, Const)):
        return 0, e
    if isinstance(e, Not):
        neg, node = _normalise(e.arg)
        if isinstance(node, Const):
            return 0, Const(not node.value)
        return 1 - neg, node
    (na, a), (nb, b) = _normalise(e.left), _normalise(e.right)

    def f(x, y):
        return int(evaluate(Op(e.op, Const(bool(x ^ na)), Const(bool(y ^ nb))), {}))

    def unary(g, node):  # the other input is constant
        if isinstance(node, Const):
            return 0, Const(bool(g(node.value)))
        return (0, Const(bool(g(0)))) if g(0) == g(1) else (g(0), node)

    if isinstance(a, Const):
        return unary(lambda y: f(a.value, y), b)
    if isinstance(b, Const):
        return unary(lambda x: f(x, b.value), a)
    return 0, Gate((f(0, 0), f(0, 1), f(1, 0), f(1, 1)), a, b)
