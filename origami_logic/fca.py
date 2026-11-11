"""Formal concept analysis: formal contexts (.cxt), the proper-premise implication
basis, and its translation into a propositional formula.

A formal context (G, M, I) is a set of objects G, a set of attributes M and an
incidence relation I ⊆ G × M. For A ⊆ M, A' is the set of objects having all the
attributes in A, and A'' the attributes shared by all of them (the closure of A);
A is an *intent* when A'' = A. An implication A → B holds when B ⊆ A''.

Proper premises (Ganter & Wille, *Formal Concept Analysis*, §2.3). For A ⊆ M let

    A• = A'' \\ (A ∪ ⋃_{a ∈ A} (A \\ {a})'').

A is a *proper premise* when A• ≠ ∅, and {A → A• | A proper premise} is a complete
implication basis: its models (the attribute sets closed under it) are exactly the
intents. It is the "canonical direct unit basis" of Bertet & Monjardet: closing a
set needs a single pass over it.

Computation (Ryssel, Distel & Borchmann, "Fast algorithms for implication bases and
attribute exploration using proper premises", Ann. Math. Artif. Intell. 70, 2014):
A ⊆ M \\ {m} is a premise of m (m ∈ A'') iff A meets M \\ g' for every object g with
m ∉ g'. Hence the proper premises of m (the minimal such A) are the minimal
transversals of the hypergraph {M \\ (g' ∪ {m}) : m ∉ g'}, of which only the edges
coming from intents g' maximal among those avoiding m (g ↙ m) are needed. A is a
proper premise iff it is a proper premise of some m, and then A• is the set of
those m.

Attribute sets are bitmasks (bit i = attribute i) throughout.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field


# --------------------------------------------------------------------------- context

@dataclass
class Context:
    objects: list[str]
    attributes: list[str]
    rows: list[int]          # rows[g] = intent of object g, as a bitmask
    name: str = ""
    _closures: dict[int, int] = field(default_factory=dict, repr=False, compare=False)

    def __post_init__(self):
        if len(self.rows) != len(self.objects):
            raise ValueError("one row per object expected")
        if len(set(self.attributes)) != len(self.attributes):
            raise ValueError("attribute names must be distinct")

    @property
    def all(self) -> int:
        return (1 << len(self.attributes)) - 1

    def closure(self, a: int) -> int:
        """A'' (all attributes when no object has every attribute of A)."""
        c = self._closures.get(a)
        if c is None:
            c = self.all
            for r in self.rows:
                if r & a == a:
                    c &= r
            self._closures[a] = c
        return c

    def is_intent(self, a: int) -> bool:
        return self.closure(a) == a

    def mask(self, names) -> int:
        idx = {m: i for i, m in enumerate(self.attributes)}
        out = 0
        for n in names:
            if n not in idx:
                raise KeyError(f"unknown attribute {n!r}")
            out |= 1 << idx[n]
        return out

    def names(self, a: int) -> list[str]:
        return [m for i, m in enumerate(self.attributes) if a >> i & 1]

    def table(self) -> str:
        w = max((len(g) for g in self.objects), default=0)
        lines = [" " * w + " | " + " ".join(self.attributes)]
        for g, r in zip(self.objects, self.rows):
            cells = ["X".center(len(m)) if r >> i & 1 else ".".center(len(m))
                     for i, m in enumerate(self.attributes)]
            lines.append(g.ljust(w) + " | " + " ".join(cells))
        return "\n".join(lines)


def parse_cxt(text: str) -> Context:
    """Burmeister's .cxt format (ConExp, ToscanaJ, Concept Explorer, conexp-clj...):

        B
        <optional context name>
        <number of objects>
        <number of attributes>
        <empty line>
        <object names, one per line>
        <attribute names, one per line>
        <one row per object: X (or x) for incidence, '.' otherwise>

    The name line is often empty; some writers omit it, which is accepted too."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if not lines or lines[0].strip() != "B":
        raise ValueError(".cxt file must start with a line 'B'")
    i = 1

    def is_int(s: str) -> bool:
        return s.strip().isdigit()

    # Optional name line: whatever precedes the two counts.
    name = ""
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i < len(lines) and not (is_int(lines[i]) and i + 1 < len(lines) and is_int(lines[i + 1])):
        name = lines[i].strip()
        i += 1
        while i < len(lines) and not lines[i].strip():
            i += 1
    try:
        n_obj, n_att = int(lines[i]), int(lines[i + 1])
    except (IndexError, ValueError):
        raise ValueError(".cxt: expected the numbers of objects and attributes") from None
    i += 2
    while i < len(lines) and not lines[i].strip():
        i += 1
    body = lines[i:]
    if len(body) < n_obj + n_att + n_obj:
        raise ValueError(f".cxt: expected {n_obj} object names, {n_att} attribute names "
                         f"and {n_obj} rows, got only {len(body)} lines")
    objects = [s.strip() for s in body[:n_obj]]
    attributes = [s.strip() for s in body[n_obj:n_obj + n_att]]
    rows = []
    for k, line in enumerate(body[n_obj + n_att:n_obj + n_att + n_obj]):
        row = line.strip()
        if len(row) != n_att or set(row) - set("Xx."):
            raise ValueError(f".cxt: row {k + 1} ({objects[k]!r}) should have {n_att} "
                             f"characters among 'X', 'x', '.': {line!r}")
        rows.append(sum(1 << j for j, c in enumerate(row) if c in "Xx"))
    rest = [s for s in body[2 * n_obj + n_att:] if s.strip()]
    if rest:
        raise ValueError(f".cxt: unexpected lines after the incidence table: {rest[0]!r}")
    return Context(objects, attributes, rows, name)


def read_cxt(path: str) -> Context:
    with open(path, encoding="utf-8-sig") as f:
        return parse_cxt(f.read())


def to_cxt(ctx: Context) -> str:
    n = len(ctx.attributes)
    out = ["B", ctx.name, str(len(ctx.objects)), str(n), ""]
    out += ctx.objects + ctx.attributes
    out += ["".join("X" if r >> j & 1 else "." for j in range(n)) for r in ctx.rows]
    return "\n".join(out) + "\n"


# ----------------------------------------------------------------- minimal transversals

def _minimize(sets: list[int]) -> list[int]:
    """The inclusion-minimal elements, without duplicates."""
    out: list[int] = []
    for s in sorted(set(sets), key=lambda x: x.bit_count()):
        if not any(t & s == t for t in out):
            out.append(s)
    return out


def _maximize(sets: list[int]) -> list[int]:
    out: list[int] = []
    for s in sorted(set(sets), key=lambda x: -x.bit_count()):
        if not any(t & s == s for t in out):
            out.append(s)
    return out


def minimal_transversals(edges: list[int]) -> list[int]:
    """Minimal hitting sets of a hypergraph (Berge's multiplication, with the
    transversals already hitting a new edge kept as they are). An empty edge
    has no transversal; no edge at all has the empty set as only transversal."""
    edges = _minimize(edges)
    if edges and edges[0] == 0:
        return []
    trans = [0]
    for e in edges:
        hit = [t for t in trans if t & e]
        new = list(hit)
        for t in trans:
            if t & e:
                continue
            x = e
            while x:
                b = x & -x
                x ^= b
                c = t | b
                # c is minimal among the new candidates unless an old transversal
                # already hitting e is contained in it.
                if not any(h & c == h for h in hit):
                    new.append(c)
        trans = _minimize(new)
    return trans


# ------------------------------------------------------------------- implications

@dataclass(frozen=True)
class Implication:
    premise: int
    conclusion: int


def proper_premises_of(ctx: Context, m: int) -> list[int]:
    """The proper premises of attribute m: minimal A ⊆ M \\ {m} with m ∈ A''."""
    bit = 1 << m
    avoid = _maximize([r for r in ctx.rows if not r & bit])   # g ↙ m, up to duplicates
    return minimal_transversals([ctx.all & ~r & ~bit for r in avoid])


def proper_premise_basis(ctx: Context) -> list[Implication]:
    """{A → A• | A proper premise}, sorted by premise size then attribute order."""
    conclusions: dict[int, int] = {}
    for m in range(len(ctx.attributes)):
        for p in proper_premises_of(ctx, m):
            conclusions[p] = conclusions.get(p, 0) | 1 << m
    return [Implication(p, c) for p, c in
            sorted(conclusions.items(), key=lambda pc: (pc[0].bit_count(), _order(pc[0])))]


def _order(a: int) -> list[int]:
    return [i for i in range(a.bit_length()) if a >> i & 1]


def close(a: int, basis: list[Implication]) -> int:
    """Closure of a under a set of implications (iterated to a fixpoint, so that
    it works for any basis, not only direct ones)."""
    changed = True
    while changed:
        changed = False
        for imp in basis:
            if imp.premise & a == imp.premise and imp.conclusion & ~a:
                a |= imp.conclusion
                changed = True
    return a


def format_implication(ctx: Context, imp: Implication) -> str:
    p = ", ".join(ctx.names(imp.premise)) or "∅"
    return f"{{{p}}} → {{{', '.join(ctx.names(imp.conclusion))}}}"


# --------------------------------------------------------------- propositional formula

RESERVED = {"and", "or", "not", "xor", "nand", "nor", "implies", "iff", "true", "false"}


def identifiers(names: list[str]) -> list[str]:
    """Formula variable names for attribute names: accents dropped, other characters
    not allowed in identifiers replaced by '_', keywords and clashes suffixed."""
    out: list[str] = []
    used: set[str] = set()
    for n in names:
        s = unicodedata.normalize("NFKD", n).encode("ascii", "ignore").decode()
        s = re.sub(r"[^A-Za-z0-9_]+", "_", s).strip("_") or "m"
        if s[0].isdigit():
            s = "m_" + s
        if s.lower() in RESERVED:
            s += "_"
        base, k = s, 2
        while s.lower() in used:
            s = f"{base}_{k}"
            k += 1
        used.add(s.lower())
        out.append(s)
    return out


def _conj(xs: list[str]) -> str:
    """Balanced conjunction (keeps the gate tree shallow)."""
    if len(xs) == 1:
        return xs[0]
    h = len(xs) // 2
    l, r = _conj(xs[:h]), _conj(xs[h:])
    return f"({l} & {r})" if len(xs) > 2 else f"{l} & {r}"


def _wrap(s: str) -> str:
    return s if " " not in s or (s.startswith("(") and s.endswith(")") and _balanced(s[1:-1])) \
        else f"({s})"


def _balanced(s: str) -> bool:
    d = 0
    for c in s:
        d += c == "("
        d -= c == ")"
        if d < 0:
            return False
    return d == 0


def basis_formula(ctx: Context, basis: list[Implication],
                  names: list[str] | None = None) -> str:
    """Conjunction of the implications of the basis, as a formula over the attribute
    variables. Its models are the sets closed under the basis, i.e. for a complete
    basis such as the proper-premise one, exactly the intents of the context.

    A → B becomes `(a1 & a2 ...) -> (b1 & b2 ...)`; with an empty premise, just
    `b1 & b2 ...`. An empty basis (every attribute set is an intent) is `1`."""
    names = names or identifiers(ctx.attributes)
    parts = []
    for imp in basis:
        concl = _conj([names[i] for i in _order(imp.conclusion)])
        if imp.premise == 0:
            parts.append(concl)
        else:
            prem = _conj([names[i] for i in _order(imp.premise)])
            parts.append(f"{_wrap(prem)} -> {_wrap(concl)}")
    if not parts:
        return "1"
    if len(parts) == 1:
        return parts[0]

    def conj(ps: list[str]) -> str:
        if len(ps) == 1:
            return _wrap(ps[0])
        h = len(ps) // 2
        return f"({conj(ps[:h])} & {conj(ps[h:])})"

    out = conj(parts)
    return out[1:-1]
