"""Cheap, always-safe simplification of a formula before it becomes a gate tree.

The formula is put in a normal form where AND, OR and XOR are n-ary and their
operands are sets (so commutativity, associativity and idempotence come for free),
then these rewritings are applied bottom-up:

  constants      x ∧ 1 = x, x ∧ 0 = 0, x ⊕ 1 = ¬x, ...
  complements    x ∧ ¬x = 0, x ∨ ¬x = 1, x ⊕ x = 0
  absorption     x ∧ (x ∨ y) = x, (x ∨ y) ∧ (x ∨ y ∨ z) = x ∨ y
  reduction      x ∧ (¬x ∨ y) = x ∧ y
  negations      ¬(x ∨ y) inside an AND is flattened to ¬x, ¬y; negations are
                 pulled out of XOR operands; NAND/NOR/IMP/IFF become ¬ AND/OR/XOR.

None of them can enlarge the formula, but flattening and reordering can, rarely,
break a sharing of subformulas that the formula as written had: `best_gate_tree`
keeps whichever of the two gate trees needs fewer gates. The result is written back as a binary tree
with the operands in a canonical order, so that equal subformulas written
differently (b & a vs a & b) are recognised as shared, and with the negated
variables of an AND (OR) grouped under a single NOR (NAND), where they cost no
negation gate."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from .formula import Const, Expr, Not, Op, Var, factor_shared, to_gate_tree

DUAL = {"AND": "OR", "OR": "AND"}


@dataclass(frozen=True)
class _NAry:
    op: str  # AND, OR, XOR
    items: frozenset


def _neg(x):
    if isinstance(x, Const):
        return Const(not x.value)
    if isinstance(x, Not):
        return x.arg
    return Not(x)


@lru_cache(maxsize=None)
def _key(x) -> str:
    """Canonical text of a normal form: literals first, then by size and text."""
    if isinstance(x, Var):
        return "0" + x.name
    if isinstance(x, Const):
        return "0" + str(int(x.value))
    if isinstance(x, Not):
        return "1" + _key(x.arg)[1:] if isinstance(x.arg, Var) else "2~" + _key(x.arg)
    body = ",".join(sorted(_key(i) for i in x.items))
    return f"2{len(body):06d}{x.op}({body})"


def _mk_andor(op: str, items) -> object:
    absorbing, identity = Const(op == "OR"), Const(op == "AND")
    flat: set = set()
    stack = list(items)
    while stack:
        x = stack.pop()
        if isinstance(x, _NAry) and x.op == op:
            stack.extend(x.items)
        elif isinstance(x, Not) and isinstance(x.arg, _NAry) and x.arg.op == DUAL[op]:
            stack.extend(_neg(i) for i in x.arg.items)        # De Morgan
        elif x == absorbing:
            return absorbing
        elif x != identity:
            flat.add(x)
    if any(_neg(x) in flat for x in flat):
        return absorbing
    changed = True
    while changed:
        changed = False
        for c in list(flat):
            if not (isinstance(c, _NAry) and c.op == DUAL[op]):
                continue
            others = flat - {c}
            if c.items & others:                                # absorption
                flat.discard(c)
                changed = True
                break
            if any(isinstance(d, _NAry) and d.op == c.op and d.items < c.items for d in others):
                flat.discard(c)
                changed = True
                break
            keep = [i for i in c.items if _neg(i) not in others]    # reduction
            if len(keep) < len(c.items):
                return _mk_andor(op, list(others) + [_mk_andor(c.op, keep)])
    if not flat:
        return identity
    if len(flat) == 1:
        return next(iter(flat))
    return _NAry(op, frozenset(flat))


def _mk_xor(items) -> object:
    odd: set = set()
    parity = False
    stack = list(items)
    while stack:
        x = stack.pop()
        if isinstance(x, Not):
            parity = not parity
            x = x.arg
        if isinstance(x, Const):
            parity ^= x.value
        elif isinstance(x, _NAry) and x.op == "XOR":
            stack.extend(x.items)
        else:
            odd ^= {x}                                           # x ⊕ x = 0
    if not odd:
        out = Const(False)
    elif len(odd) == 1:
        out = next(iter(odd))
    else:
        out = _NAry("XOR", frozenset(odd))
    return _neg(out) if parity else out


def _norm(e: Expr):
    if isinstance(e, (Var, Const)):
        return e
    if isinstance(e, Not):
        return _neg(_norm(e.arg))
    a, b = _norm(e.left), _norm(e.right)
    if e.op in ("AND", "OR"):
        return _mk_andor(e.op, [a, b])
    if e.op == "NAND":
        return _neg(_mk_andor("AND", [a, b]))
    if e.op == "NOR":
        return _neg(_mk_andor("OR", [a, b]))
    if e.op == "IMP":
        return _mk_andor("OR", [_neg(a), b])
    if e.op == "XOR":
        return _mk_xor([a, b])
    if e.op == "IFF":
        return _neg(_mk_xor([a, b]))
    raise ValueError(e.op)


def _chain(op: str, xs: list[Expr]) -> Expr:
    """Balanced binary tree (a long left comb makes the layout deeper)."""
    if len(xs) == 1:
        return xs[0]
    h = len(xs) // 2
    return Op(op, _chain(op, xs[:h]), _chain(op, xs[h:]))


def _out(x) -> Expr:
    if isinstance(x, (Var, Const)):
        return x
    if isinstance(x, Not):
        return Not(_out(x.arg))
    items = sorted(x.items, key=_key)
    if x.op == "XOR":
        return _chain("XOR", [_out(i) for i in items])
    if x.op == "OR" and any(isinstance(i, Not) for i in items):
        # ¬p ∨ ¬q ∨ C (an implication) is written ¬(p ∧ q ∧ ¬C): conjunctions of
        # variables keep the same polarity everywhere, so a premise occurring in
        # several places stays shared (and costs the same as the OR form).
        return Not(_out(_NAry("AND", frozenset(_neg(i) for i in items))))
    pos = [i for i in items if isinstance(i, Var)]
    negs = [i.arg for i in items if isinstance(i, Not) and isinstance(i.arg, Var)]
    rest = [_out(i) for i in items if not (isinstance(i, Var) or
                                           (isinstance(i, Not) and isinstance(i.arg, Var)))]
    parts = []
    if pos:
        parts.append(_chain(x.op, pos))
    if negs:   # ¬a ∧ ¬b ∧ ... = ¬(a ∨ b ∨ ...): one NOR/NAND tree, no negation gate
        parts.append(Not(_chain(DUAL[x.op], negs)))
    return _chain(x.op, parts + rest)


def simplify(e: Expr) -> Expr:
    return _out(_norm(e))


def gate_count(tree: Expr) -> int:
    """Gates of a gate tree once its shared subtrees are computed once."""
    def gates(t):
        return 1 + gates(t.left) + gates(t.right) if isinstance(t, Op) else 0
    shared, main = factor_shared(tree)
    return sum(map(gates, shared)) + gates(main)


def best_gate_tree(e: Expr) -> Expr:
    """The gate tree of the simplified formula if it needs fewer gates, else of e as written."""
    plain, simple = to_gate_tree(e), to_gate_tree(simplify(e))
    return simple if gate_count(simple) < gate_count(plain) else plain
