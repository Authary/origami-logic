"""From a formula to the grid of tiles of the loom.

1. Clauses, by the Tseitin transformation with polarities (Plaisted-Greenbaum): a hidden thread
   for every connective, constrained only in the directions in which it is used. The formula
   holds for given inputs iff the hidden threads can be given values satisfying the clauses,
   which is all the sheet needs: it folds iff some state of its hidden threads folds.
2. Laws: with the rest thread r held false, a clause l1 | ... | lk says that l1, ..., lk, r are
   not all equal. Each clause becomes laws "not all equal" (NAE) on three signed threads.
3. The grid (the designer's compiler): one row per thread, one row and three columns per law.

Threads are numbered from 1: the formula's variables, then r, then the hidden threads.
A literal is +i or -i.
"""

from __future__ import annotations

from ...logic.formula import Const, Expr, Not, Op, Var


class Weaving:
    def __init__(self, expr: Expr, names: list[str]):
        self.threads = list(names) + ["r"]
        self.index = {n: i + 1 for i, n in enumerate(self.threads)}
        self.rest = self.index["r"]
        self.clauses: list[tuple[int, ...]] = []
        self._gates: dict = {}
        self._assert(expr)
        self.laws = self._laws()
        self.rows = compile_grid(len(self.threads), self.laws)

    def _new(self) -> int:
        self.threads.append(f"h{len(self.threads) - self.index['r'] + 1}")
        return len(self.threads)

    def _clause(self, lits):
        lits = tuple(dict.fromkeys(lits))
        if -self.rest in lits or any(-x in lits for x in lits):
            return  # always true with r at rest
        lits = tuple(x for x in lits if x != self.rest)  # always false
        if lits not in self.clauses:
            self.clauses.append(lits)

    # ----- 1. clauses
    def _assert(self, e: Expr, positive=True):
        """Clauses that hold iff e is true (false if not positive), for some hidden threads."""
        if isinstance(e, Not):
            return self._assert(e.arg, not positive)
        if isinstance(e, Op):
            op, a, b = _shape(e, positive)
            if op == "AND":
                self._assert(a)
                self._assert(b)
            elif op == "OR":
                self._clause(self._lit(x, 1) if p else -self._lit(x, -1)
                             for x, p in _disjuncts(a) + _disjuncts(b))
            else:
                x, y = self._lit(a, 0), self._lit(b, 0)
                self._clause((x, y))
                self._clause((-x, -y))
            return
        x = self._lit(e, 0)
        self._clause((x if positive else -x,))

    def _lit(self, e: Expr, polarity: int) -> int:
        """A literal g whose clauses say: g implies e (polarity 1), e implies g (-1), or both (0)."""
        if isinstance(e, Var):
            return self.index[e.name]
        if isinstance(e, Const):
            return -self.rest if e.value else self.rest
        if isinstance(e, Not):
            return -self._lit(e.arg, -polarity)
        if (e, polarity) in self._gates:
            return self._gates[e, polarity]
        op, a, b = _shape(e, True)
        if op == "XOR":
            x, y = self._lit(a, 0), self._lit(b, 0)
        else:
            x, y = self._lit(a, polarity), self._lit(b, polarity)
        g = self._new()
        if op == "AND":
            if polarity >= 0:
                self._clause((-g, x))
                self._clause((-g, y))
            if polarity <= 0:
                self._clause((g, -x, -y))
        elif op == "OR":
            if polarity >= 0:
                self._clause((-g, x, y))
            if polarity <= 0:
                self._clause((g, -x))
                self._clause((g, -y))
        else:
            if polarity >= 0:
                self._clause((-g, x, y))
                self._clause((-g, -x, -y))
            if polarity <= 0:
                self._clause((g, -x, y))
                self._clause((g, x, -y))
        self._gates[e, polarity] = g
        return g

    # ----- 2. laws
    def _laws(self) -> list[tuple[int, int, int]]:
        r, laws, done = self.rest, [], set()
        for c in self.clauses:
            if c in done:
                continue
            complement = tuple(-x for x in c)
            if len(c) in (2, 3) and complement in self.clauses:  # c and its complement: NAE(c)
                done.add(complement)
                laws.append(c if len(c) == 3 else (c[0], c[1], c[1]))
                continue
            while len(c) > 3:  # l1 | l2 | rest  ==  some h: NAE(l1, l2, h) and (not h | rest)
                h = self._new()
                laws.append((c[0], c[1], h))
                c = (-h,) + c[2:]
            if len(c) == 3:
                h = self._new()
                laws += [(c[0], c[1], h), (-h, c[2], r)]
            elif len(c) == 2:
                laws.append((c[0], c[1], r))
            elif c:
                laws.append((c[0], c[0], r))
            else:  # the empty clause: no flat folding at all
                laws.append((r, r, r))
        return laws


POSITIVE = {  # op(a, b) as AND, OR or XOR, with negated arguments where needed: (op, not a?, not b?)
    "AND": ("AND", 0, 0), "OR": ("OR", 0, 0), "NAND": ("OR", 1, 1), "NOR": ("AND", 1, 1),
    "IMP": ("OR", 1, 0), "XOR": ("XOR", 0, 0), "IFF": ("XOR", 0, 1)}


def _shape(e: Op, positive: bool):
    """e, or not e, as (op, a, b) with op AND, OR or XOR."""
    op, na, nb = POSITIVE[e.op]
    if not positive:
        if op == "XOR":
            nb ^= 1
        else:
            op, na, nb = {"AND": "OR", "OR": "AND"}[op], na ^ 1, nb ^ 1
    return op, Not(e.left) if na else e.left, Not(e.right) if nb else e.right


def _disjuncts(e: Expr, positive=True) -> list[tuple[Expr, bool]]:
    """e (or not e) as a disjunction: [(subformula, positive?)]."""
    if isinstance(e, Not):
        return _disjuncts(e.arg, not positive)
    if isinstance(e, Op):
        op, a, b = _shape(e, positive)
        if op == "OR":
            return _disjuncts(a) + _disjuncts(b)
    return [(e, positive)]


def compile_grid(n: int, laws) -> list[str]:
    """The designer's compiler: n threads, laws of three signed threads (1-based literals).
    One row per thread, one row and three columns per law, all crossings to begin with."""
    m = len(laws)
    grid = [["."] * (3 * m) for _ in range(n + m)]
    state = [0] * n

    def tie(v, col):  # '+' and '-' alternate on a row, so that it never wanders more than one jog
        k = "+" if state[v] == 0 else "-"
        state[v] ^= 1
        grid[v][col] = k
        return 1 if k == "+" else -1

    for c, law in enumerate(laws):
        (u, su), (v, sv), (w, sw) = [(abs(x) - 1, 1 if x > 0 else -1) for x in law]
        row, a, b, d = n + c, 3 * c, 3 * c + 1, 3 * c + 2
        sb = tie(v, b) * sv
        grid[row][b] = "T"
        sa = tie(u, a)
        grid[row][a] = "+" if su * sb * sa == 1 else "-"
        sd = tie(w, d)
        grid[row][d] = "+" if -sw * sb * sd == 1 else "-"
    return ["".join(r) for r in grid]
