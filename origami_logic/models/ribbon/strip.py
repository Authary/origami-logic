"""From a formula to the creases of a strip (docs/ribbon.md, "From formula to strip").

A bit is a direction: the strip falls towards F (left, white side) or towards T (right, blue
side), and a fold reverses it. With e = +1 for false and -1 for true, the strokes of a ribbon
sum to e(formula), whatever the inputs; that is why its end lands on T or on F.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ...errors import LayoutError
from ...logic.formula import Const, Expr, Not, Var

MAX_STROKES = 6000
MAX_REDUCED = 12  # variables of a reduced ribbon: its truth table is written out

# A stroke is (S, g, length): under an assignment it goes g * (-1)^(true variables in the
# bitmask S), where +1 is towards F.
Stroke = tuple[int, int, float]


def _neg(A):
    return [(S, -g, l) for S, g, l in A]


def merge(A):
    """Join the neighbouring strokes that always go the same way."""
    out = []
    for S, g, l in A:
        if out and out[-1][0] == S and out[-1][1] == g:
            out[-1] = (S, g, out[-1][2] + l)
        else:
            out.append((S, g, l))
    return out


def _cost(A):
    """100 for each surplus variable on a crease, and 1 for each crease."""
    c, S, g = 0, 0, 1
    for S2, g2, _ in A:
        k = (S ^ S2).bit_count()
        c += 100 * max(k - 1, 0) + (k > 0 or g != g2)
        S, g = S2, g2
    return c


def _best(options):
    """The first of the cheapest; the options are functions, to build them one at a time."""
    return min((merge(f()) for f in options), key=_cost)


def _guard(n):
    if n > MAX_STROKES:
        raise LayoutError(f"this ribbon would need more than {MAX_STROKES} strokes: "
                          "try the reduced ribbon, or a shorter formula")


def _product(A, B, flip):
    """B copied into every stroke of A, there and back."""
    back = B[::-1]
    return [(S ^ S2, g * g2, l * l2) for i, (S, g, l) in enumerate(A)
            for S2, g2, l2 in (back if (i % 2 == 1) != flip else B)]


def _products(A, B):
    out = []
    for flip in (False, True):
        for r in (1, -1):
            out += [lambda f=flip, r=r: _product(A[::r], B, f),
                    lambda f=flip, r=r: _product(B[::r], A, f)]
    return out


def _conj(A, B):
    """e(a and b) = (1 + e(a) - e(a)e(b) + e(b)) / 2"""
    _guard((len(A) + 1) * (len(B) + 1))
    big = len(A) * len(B) > 600
    options = [lambda P=P, a=a, b=b: [(S, g, l / 2) for S, g, l in [(0, 1, 1.0), *a, *_neg(P()), *b]]
               for P in _products(A, B)
               for a in ([A] if big else [A, A[::-1]]) for b in ([B] if big else [B, B[::-1]])]
    return _best(options[:4] if big else options)


def written(e: Expr, index: dict[str, int]) -> list[Stroke]:
    """The strokes that follow the syntax of the formula."""
    if isinstance(e, Var):
        return [(1 << index[e.name], 1, 1.0)]
    if isinstance(e, Const):
        return [(0, -1 if e.value else 1, 1.0)]
    if isinstance(e, Not):
        return _neg(written(e.arg, index))
    A, B = written(e.left, index), written(e.right, index)
    if e.op in ("XOR", "IFF"):
        _guard(len(A) * len(B))
        P = _best(_products(A, B))
        return P if e.op == "XOR" else _neg(P)
    return {"AND": lambda: _conj(A, B), "NAND": lambda: _neg(_conj(A, B)),
            "OR": lambda: _neg(_conj(_neg(A), _neg(B))), "NOR": lambda: _conj(_neg(A), _neg(B)),
            "IMP": lambda: _neg(_conj(A, _neg(B)))}[e.op]()


def _table(e: Expr, bits: dict[str, np.ndarray]) -> np.ndarray:
    if isinstance(e, Var):
        return bits[e.name]
    if isinstance(e, Const):
        return np.full_like(next(iter(bits.values())), e.value) if bits else np.array([e.value])
    if isinstance(e, Not):
        return ~_table(e.arg, bits)
    a, b = _table(e.left, bits), _table(e.right, bits)
    return {"AND": a & b, "OR": a | b, "NAND": ~(a & b), "NOR": ~(a | b),
            "XOR": a ^ b, "IMP": ~a | b, "IFF": ~(a ^ b)}[e.op]


def reduced(e: Expr, names: list[str]) -> list[Stroke]:
    """The same sum with like strokes gathered (Walsh-Fourier): it depends only on the
    Boolean function. Ordered by nearest neighbour, which keeps the crease labels short."""
    if len(names) > MAX_REDUCED:
        raise LayoutError(f"the reduced ribbon is limited to {MAX_REDUCED} variables")
    masks = np.arange(1 << len(names))
    f = np.where(_table(e, {v: (masks >> i & 1).astype(bool) for i, v in enumerate(names)}), -1.0, 1.0)
    h = 1
    while h < len(f):
        q = f.reshape(-1, 2, h)
        f = np.stack([q[:, 0] + q[:, 1], q[:, 0] - q[:, 1]], axis=1).reshape(-1)
        h *= 2
    sets = np.flatnonzero(f)
    _guard(len(sets))
    signs, lengths = np.sign(f[sets]).astype(int), np.abs(f[sets]) / len(f)
    out, left, S, g = [], np.ones(len(sets), bool), 0, 1
    for _ in sets:
        diff = sets ^ S
        ones = sum((diff >> i) & 1 for i in range(len(names))) if names else diff
        d = np.where(left, 4 * ones + (signs != g) + sets * 1e-6, np.inf)
        k = int(np.argmin(d))
        left[k] = False
        S, g = int(sets[k]), int(signs[k])
        out.append((S, g, float(lengths[k])))
    return out


@dataclass(frozen=True)
class Crease:
    pos: float
    vars: tuple[str, ...]
    flip: bool

    def folded(self, env) -> bool:
        return (sum(bool(env[v]) for v in self.vars) % 2 == 1) != self.flip

    @property
    def label(self) -> str:
        if not self.vars:
            return "•"  # always folded
        name = "⊕".join(self.vars)
        return name if not self.flip else f"¬({name})" if len(self.vars) > 1 else "¬" + name


@dataclass(frozen=True)
class Strip:
    """A ribbon for all assignments: only which creases are folded depends on the inputs."""
    expr: Expr
    variables: list[str]
    lengths: list[float]  # of the strokes, lead-in included
    creases: list[Crease]
    length: float  # measured across the creases, like every position
    head: float    # the lead-in, always white
    grid: float    # every position is a multiple of it
    theta: float   # slant below the horizontal, in radians
    width: float


def automatic_slant(length: float) -> int:
    """Degrees; long ribbons fall less steeply, not to be too tall."""
    return max(20, min(45, math.floor(math.degrees(math.atan(3.6 / length)) + 0.5)))


def build(expr: Expr, names: list[str], is_reduced=False, slant=None, width=1.0,
          both_ends=False) -> Strip:
    """`slant` in degrees (None: automatic), `width` relative to the automatic one. With
    `both_ends` the ribbon also ends towards F, with room at both ends for a turn."""
    body = reduced(expr, names) if is_reduced else written(expr, {v: i for i, v in enumerate(names)})
    grid = min(0.25, *(l for *_, l in body))
    head = 0.25
    strokes = merge([(0, 1, head), *body])
    if slant is None:
        slant = automatic_slant(sum(l for *_, l in strokes))
    theta = math.radians(slant)
    # so that two neighbouring strokes of typical size going the same way do not cover each other
    typical = sorted(l for *_, l in strokes)[int(len(strokes) * 0.3)]
    w = width * min(0.26, max(0.03, 1.1 * typical * math.sin(theta) * math.sqrt(2) * 0.9))
    if both_ends:
        turn = 1.1 * math.cos(theta) * w / 2 * (math.tan(theta) + 1 / math.tan(theta / 2))
        head = max(0.25, math.ceil(turn / grid) * grid)
        strokes = merge([(0, 1, head), *body, (0, 1, head)])
    creases, pos = [], 0.0
    for (S, g, l), (S2, g2, _) in zip(strokes, strokes[1:]):
        pos += l
        creases.append(Crease(pos, tuple(v for i, v in enumerate(names) if (S ^ S2) >> i & 1), g != g2))
    return Strip(expr, names, [l for *_, l in strokes], creases, pos + strokes[-1][2], head, grid, theta, w)
