"""Single vertices as logic gates: the folds of the outgoing creases are forced by the inputs.

A signal is a crease: folded for 1, flat for 0. Panels are rigid, and every crease has a fixed
direction, mountain or valley. Angles below are measured from the output crease; "+" and "-" are
opposite directions, and inputs are always +, outputs always -.

* AND: two ridges crossing at 90 degrees, and one valley between them.
      inputs + at 135 and 225, which go straight on as + at 315 and 45; output - at 0.
  One input folds alone as a straight ridge. Two ridges can only cross if the valley folds too.
* OR: inputs + at 135 and 225, output - at 0, two more creases - at 112.5 and 247.5.
* CENTRE: six creases at 60 degrees from each other, + and - in turn. The three +
  come from identical circuits; it pops if they are folded and stays flat if they are not.

For each state of the inputs, exactly one set of creases can fold: `foldable_sets` lists them.
The angles then follow, the closing of the paper round the vertex giving three equations for the
three unknown folds (`folds`). An AND of two folds t gives exactly 2t.
"""

from __future__ import annotations

import itertools
import math
from functools import lru_cache

import numpy as np

GATES = {  # creases in counterclockwise order: (angle in degrees, direction)
    "AND": ((0, -1), (45, 1), (135, 1), (225, 1), (315, 1)),
    "OR": ((0, -1), (112.5, -1), (135, 1), (225, 1), (247.5, -1)),
    "CENTRE": ((0, 1), (60, -1), (120, 1), (180, -1), (240, 1), (300, -1)),
}
INPUTS = {"AND": (2, 3), "OR": (2, 3), "CENTRE": (0, 2, 4)}  # indices in GATES; the output is 0


def crease_rotation(angle: float, t: float) -> np.ndarray:
    """Rotation by t round the direction at this angle in the plane."""
    x, y = math.cos(angle), math.sin(angle)
    c, s = math.cos(t), math.sin(t)
    d = 1 - c
    return np.array([[c + x * x * d, x * y * d, y * s],
                     [x * y * d, c + y * y * d, -x * s],
                     [-y * s, x * s, c]])


def closing_error(op: str, t) -> np.ndarray:
    """Zero when the paper closes up round the vertex, for these fold angles."""
    r = np.eye(3)
    for (a, _), x in zip(GATES[op], t):
        r = r @ crease_rotation(math.radians(a), x)
    e = np.array([r[2, 1] - r[1, 2], r[0, 2] - r[2, 0], r[1, 0] - r[0, 1]]) / 2
    return e if np.trace(r) > 1 else e + np.sign(e + 1e-300)  # a half-turn does not close it


def solve(op: str, known: dict[int, float], start) -> np.ndarray | None:
    """Fold angles with these known ones, by Newton's method; None if it does not converge."""
    t = np.array(start, float)
    for i, v in known.items():
        t[i] = v
    free = [i for i in range(len(t)) if i not in known]
    for _ in range(60):
        e = closing_error(op, t)
        if np.abs(e).max() < 1e-13:
            return t
        jac = np.empty((3, len(free)))
        for k, i in enumerate(free):
            u, v = t.copy(), t.copy()
            u[i] += 1e-6
            v[i] -= 1e-6
            jac[:, k] = (closing_error(op, u) - closing_error(op, v)) / 2e-6
        step = np.linalg.lstsq(jac, -e, rcond=1e-9)[0]
        t[free] += step * min(1.0, 0.5 / max(np.abs(step).max(), 1e-12))
    return t if np.abs(closing_error(op, t)).max() < 1e-10 else None


@lru_cache(maxsize=200_000)
def folds(op: str, *inputs: float) -> tuple[float, ...]:
    """Fold angles of all the creases, from those of the inputs (positive, or 0 when flat)."""
    zero = (0.0,) * len(GATES[op])
    known = dict(zip(INPUTS[op], inputs))
    if not any(inputs):
        return zero
    if op == "AND" and not all(inputs):  # a straight ridge
        a, b = inputs
        return (0.0, b, a, b, a)
    m = sum(inputs) / len(inputs)
    if op == "AND":
        k = math.sqrt(2 * inputs[0] * inputs[1])
        start = (-k * math.sqrt(2), inputs[1] + k, 0, 0, inputs[0] + k)
    elif op == "CENTRE":
        start = [m if s > 0 else -0.27 * m for _, s in GATES[op]]
    else:
        a, b = inputs
        start = (-0.64 * max(a, b) - 0.43 * min(a, b), -2.1 * a - 1.1 * b - 0.2 * b, 0, 0,
                 -2.1 * b - 1.1 * a)
        if not a or not b:
            start = (-0.64 * m * 2, -2.1 * a - 1.35 * b, 0, 0, -2.1 * b - 1.35 * a)
    t = solve(op, known, start)
    if t is None or any(x * s < -1e-9 for x, (_, s) in zip(t, GATES[op])) or max(abs(t)) >= math.pi:
        raise ValueError(f"no folding of the {op} for {[round(math.degrees(x), 1) for x in inputs]}")
    return tuple(float(x) for x in t)


def foldable_sets(op: str) -> list[frozenset[int]]:
    """Sets of creases that can fold together, the others staying flat.

    Near the flat state, folds t_i along unit vectors d_i must satisfy sum t_i d_i = 0 and, to
    second order, sum over i < j of t_i t_j (d_i x d_j) = 0. The solutions of the first equation
    with the right signs are the positive combinations of finitely many extreme ones, so the
    question is whether the quadratic form vanishes inside that cone."""
    d = np.array([[math.cos(math.radians(a)), math.sin(math.radians(a))] for a, _ in GATES[op]])
    sign = np.array([s for _, s in GATES[op]])
    n = len(sign)
    q = np.zeros((n, n))
    for i, j in itertools.combinations(range(n), 2):
        q[i, j] = q[j, i] = (d[i, 0] * d[j, 1] - d[i, 1] * d[j, 0]) / 2
    rng = np.random.default_rng(0)
    found = [frozenset()]
    for size in range(1, n + 1):
        for chosen in itertools.combinations(range(n), size):
            rays = _extreme(chosen, d * sign[:, None], n) * sign
            if not len(rays) or not (np.abs(rays).sum(0)[list(chosen)] > 0).all():
                continue
            b = rays @ q @ rays.T
            c = np.exp(rng.uniform(-6, 6, (2000, len(rays))))
            value = np.einsum("ki,ij,kj->k", c, b, c) / np.einsum("ki,ij,kj->k", c, abs(b) + 1e-30, c)
            if np.allclose(b, 0) or (value.min() < -1e-9 and value.max() > 1e-9):
                found.append(frozenset(chosen))
    return found


def _extreme(chosen, v, n) -> np.ndarray:
    out = []
    for i, j in itertools.combinations(chosen, 2):
        if np.allclose(v[i] + v[j], 0):
            out.append({i: 1.0, j: 1.0})
    for i, j, k in itertools.combinations(chosen, 3):
        c = np.array([np.linalg.det([v[j], v[k]]), np.linalg.det([v[k], v[i]]), np.linalg.det([v[i], v[j]])])
        if (c > 1e-9).all() or (c < -1e-9).all():
            out.append(dict(zip((i, j, k), np.abs(c))))
    return np.array([[r.get(i, 0.0) for i in range(n)] for r in out]).reshape(-1, n)
