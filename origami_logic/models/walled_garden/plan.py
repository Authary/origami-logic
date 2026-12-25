"""From a formula to a garden: nested courts and beds, and how to read them (docs/walled-garden.md).

A graph is a tuple of items, read as their conjunction. An item is a variable's name (a bed) or a
tuple of items (a cut: the negation of its contents), as in Peirce's existential graphs."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cmp_to_key

from ...errors import LayoutError
from ...logic.formula import Const, Expr, Not, Var

WALL, KERB, GAP = 1.0, 0.5, 1.0
MAX_RECTS = 70


def _not(items):
    return items[0] if len(items) == 1 and isinstance(items[0], tuple) else (items,)


def _count(items, rings) -> int:
    return sum(rings[i] if isinstance(i, str) else 1 + _count(i, rings) for i in items)


def graph(e: Expr, rings: dict[str, int]):
    """`rings`: how many rectangles the bed of each variable takes, for the size limit."""
    def check(items, limit=4 * MAX_RECTS):  # generous on the way: a negation can still remove a court
        n = _count(items, rings)
        if n > limit:
            raise LayoutError(f"this garden would need more than {MAX_RECTS} enclosures: try a shorter formula")
        return items

    def go(e):
        if isinstance(e, Var):
            return (e.name,)
        if isinstance(e, Const):
            return () if e.value else ((),)
        if isinstance(e, Not):
            return _not(go(e.arg))
        A, B = go(e.left), go(e.right)
        return check({"AND": lambda: A + B, "NAND": lambda: _not(A + B),
                      "OR": lambda: _not(_not(A) + _not(B)), "NOR": lambda: _not(A) + _not(B),
                      "IMP": lambda: _not(A + _not(B)),
                      "XOR": lambda: _not(_not(A) + _not(B)) + _not(A + B),
                      "IFF": lambda: _not(A + _not(B)) + _not(B + _not(A))}[e.op]())
    return check(go(e), MAX_RECTS)


@dataclass(eq=False)
class Line:
    """The line of the sides at a same position. It crosses the whole sheet and takes a strip of
    paper of twice the height of its wall; dir points to the inside of its rectangles."""
    p: float
    dir: int
    h: float
    i: int = 0
    g: float = 0.0  # position on the ground
    s: float = 0.0  # where its strip starts on the paper


@dataclass(eq=False)
class Rect:
    kind: str  # court or bed
    name: str
    box: tuple[float, float, float, float]  # x0, y0, x1, y1 in the plan
    h: float
    depth: int
    parent: "Rect | None"
    kids: list["Rect"] = field(default_factory=list)
    innermost: bool = False  # the kerb of a bed that carries its name
    lines: tuple[Line, Line, Line, Line] = ()  # x0, y0, x1, y1

    @property
    def ground(self):
        return tuple(l.g for l in self.lines)


@dataclass
class Axis:
    lines: list[Line]
    ground: float  # size of the folded sheet
    paper: float


@dataclass
class _Item:
    name: str | None
    w: float
    h: float
    rings: int = 0
    inside: "_Rows | None" = None


@dataclass
class _Rows:
    rows: list[list[_Item]]
    w: float
    h: float


def bed_size(k: int):
    """The shape of a bed tells its variable: width, height, number of kerbs."""
    r = k // 3
    w, h = [(1.5, 1.5), (3.0, 1.5), (1.5, 3.0)][k % 3]
    return w + 1.5 * r, h + 1.5 * r, r + 1


def _measure(items, sizes, top=False) -> _Rows:
    """The items in rows, in the split with the least area and pleasant proportions."""
    if not items:
        return _Rows([], 2 * WALL, 2 * WALL)
    list_ = []
    for it in items:
        if isinstance(it, str):
            list_.append(_Item(it, *sizes[it]))
        else:
            m = _measure(it, sizes)
            margin = 2 * GAP if it else 0
            list_.append(_Item(None, m.w + margin, m.h + margin, inside=m))
    n = len(list_)
    if n <= 11:
        cuts = ([0, *(i for i in range(1, n) if m >> (i - 1) & 1), n] for m in range(1 << (n - 1)))
    else:
        cuts = ([*range(0, n, k), n] for k in range(1, n + 1))
    best, least = None, None
    for c in cuts:
        w = max(sum(i.w for i in list_[a:b]) + (b - a - 1) * GAP for a, b in zip(c, c[1:]))
        h = sum(max(i.h for i in list_[a:b]) for a, b in zip(c, c[1:])) + (len(c) - 2) * GAP
        cost = w * h * max(w / h / 1.3, 1.3 * h / w) ** (1 if top else 0.6)
        if least is None or cost < least - 1e-9:
            best, least = _Rows([list_[a:b] for a, b in zip(c, c[1:])], w, h), cost
    return best


def _place(m: _Rows, x, y, w, h, depth, parent, out):
    """Rows and courts stretch to fill their parent, so that walls line up; beds do not."""
    for row in m.rows:
        H = max(i.h for i in row) + (h - m.h) / len(m.rows)
        add = (w - sum(i.w for i in row) - (len(row) - 1) * GAP) / len(row)
        cx = x
        for it in row:
            W = it.w + add
            if it.inside is not None:
                q = Rect("court", "", (cx, y, cx + W, y + H), WALL, depth, parent)
                out.append(q)
                if parent:
                    parent.kids.append(q)
                _place(it.inside, cx + GAP, y + GAP, W - 2 * GAP, H - 2 * GAP, depth + 1, q, out)
            else:
                bx, by = cx + (W - it.w) / 2, y + (H - it.h) / 2
                for j in range(it.rings):
                    d = 0.75 * j
                    q = Rect("bed", it.name, (bx + d, by + d, bx + it.w - d, by + it.h - d), KERB, depth, parent)
                    q.innermost = j == it.rings - 1
                    out.append(q)
                    if parent:
                        parent.kids.append(q)
            cx += W + GAP
        y += H + GAP


def _lines(rects, k, size) -> tuple[Axis, dict]:
    """The lines across one axis (k = 0 for x, 1 for y), with room for each other's pleats."""
    L: list[Line] = []

    def get(p, dir_, h):
        for l in L:
            if abs(l.p - p) < 1e-6 and l.dir == dir_ and l.h == h:
                return l
        L.append(Line(p, dir_, h))
        return L[-1]

    sides = {r: (get(r.box[k], 1, r.h), get(r.box[k + 2], -1, r.h)) for r in rects}

    def order(s, t):
        if abs(s.p - t.p) > 1e-6:
            return -1 if s.p < t.p else 1
        return s.dir - t.dir or ((t.h - s.h) if s.dir > 0 else (s.h - t.h))
    L.sort(key=cmp_to_key(order))
    old = g = paper = 0.0
    before = None
    for i, l in enumerate(L):
        need = GAP if before is None else (before.h if before.dir > 0 else 0) + (l.h if l.dir < 0 else 0)
        step = max(l.p - old, need, 0.25)
        old, before = l.p, l
        g, paper = g + step, paper + step
        l.i, l.g, l.s = i, g, paper
        paper += 2 * l.h
    tail = max(size - old, GAP) if L else size
    return Axis(L, g + tail, paper + tail), sides


@dataclass
class Step:
    """A stage of the reading: what stands, what is about to be pressed flat, and in words."""
    state: frozenset
    press: frozenset
    text: str


class Garden:
    """A state is a set of standing rectangles; every state can be folded from the same sheet."""

    def __init__(self, expr: Expr, names: list[str]):
        sizes = {v: bed_size(k) for k, v in enumerate(names)}
        self.names = names
        self.graph = graph(expr, {v: s[2] for v, s in sizes.items()})
        m = _measure(self.graph, sizes, top=True)
        W, H = max(m.w, 3) + 2 * GAP, max(m.h, 3) + 2 * GAP
        self.rects: list[Rect] = []
        _place(m, GAP, GAP, W - 2 * GAP, H - 2 * GAP, 0, None, self.rects)
        self.X, x = _lines(self.rects, 0, W)
        self.Y, y = _lines(self.rects, 1, H)
        for r in self.rects:
            r.lines = (x[r][0], y[r][0], x[r][1], y[r][1])
        self.everything = frozenset(self.rects)
        self.depth = max((r.depth for r in self.rects), default=-1)

    def _within(self, r):
        return {r}.union(*(self._within(k) for k in r.kids))

    def reading(self, env) -> list[Step]:
        """Press the beds of the true variables, then, from the inside out, every court that
        still holds something. The formula is true if nothing is left standing."""
        steps, S = [], self.everything

        def press(rects, text):
            nonlocal S
            gone = frozenset().union(*(self._within(r) for r in rects)) & S
            if gone:
                steps.append(Step(S, gone, text))
                S = S - gone
        true = [v for v in self.names if env[v]]
        if true:
            many = len(true) > 1
            who = ", ".join(true[:-1]) + " and " + true[-1] if many else true[0]
            press([r for r in self.rects if r.kind == "bed" and env[r.name]],
                  f"{who} {'are' if many else 'is'} true: press {'their' if many else 'its'} beds flat.")
        for d in range(self.depth, -1, -1):
            c = [r for r in self.rects if r.kind == "court" and r.depth == d and r in S
                 and any(k in S for k in r.kids)]
            press(c, f"{len(c)} courts still hold something: press them flat with their contents." if len(c) > 1
                  else "One court still holds something: press it flat with its contents.")
        steps.append(Step(S, frozenset(), "Something still stands: the formula is false." if S
                          else "The sheet is flat: the formula is true."))
        return steps
