"""List every rigid folding of a sheet whose interior vertices are flat-foldable with four creases.

This is the proof tool. Such a vertex has exactly two folding modes, and in each the values
tan(fold/2) of its creases have fixed ratios. Combining modes over a connected sheet therefore gives
all rigid states, not a sample. Any new gate of this model should pass through it.
"""
from __future__ import annotations
import math
from collections import Counter
import numpy as np


def vertex_modes(angle: dict) -> list[dict]:
    """angle: crease -> direction (radians) around one vertex. Two dicts crease -> relative value."""
    order = sorted(angle, key=lambda c: angle[c] % (2 * math.pi))
    a = [angle[c] % (2 * math.pi) for c in order]
    al, be = a[1] - a[0], a[2] - a[1]
    if len(order) != 4 or abs((a[3] - a[2]) + al - math.pi) > 1e-9:
        raise ValueError("vertex is not flat-foldable with four creases")
    u = [np.array([math.cos(t), math.sin(t)]) for t in (0, al, al + be, be + math.pi)]
    p, q = u[0] + u[2], u[1] - u[3]
    same = -(p @ q) / (q @ q)       # creases 1 and 3 equal, 2 and 4 opposite
    p, q = u[0] - u[2], u[1] + u[3]
    opposite = -(p @ q) / (q @ q)   # creases 1 and 3 opposite, 2 and 4 equal
    return [dict(zip(order, (1, same, 1, -same))), dict(zip(order, (1, opposite, -1, opposite)))]


def rigid_states(points, panels) -> list[dict]:
    """All states up to a common factor. Multiplying by -1 is the sheet turned over."""
    pts = np.asarray(points, float)
    count = Counter(tuple(sorted((p[i - 1], p[i]))) for p in panels for i in range(len(p)))
    around: dict = {}
    for c, n in count.items():
        if n == 2:
            for v, w in (c, c[::-1]):
                d = pts[w] - pts[v]
                around.setdefault(v, {})[c] = math.atan2(d[1], d[0])
    inner = {v: vertex_modes(a) for v, a in around.items() if len(a) > 1}
    order = [next(iter(inner))]
    while len(order) < len(inner):  # always extend from vertices already placed
        seen = {c for v in order for c in around[v]}
        order.append(max((v for v in inner if v not in order), key=lambda v: len(seen & around[v].keys())))
    states = [dict(m) for m in inner[order[0]]]
    for v in order[1:]:
        grown = []
        for s in states:
            for m in inner[v]:
                shared = [c for c in m if c in s]
                r = s[shared[0]] / m[shared[0]]
                if all(abs(m[c] * r - s[c]) < 1e-7 * abs(s[c]) for c in shared):
                    grown.append({**s, **{c: x * r for c, x in m.items()}})
        states = grown
    return states


def truth_rows(sheet):
    """(rows, uneven): rows maps input bits (x, y) to the set of outputs the paper allows when every
    pleat is proper and the constants are 1; uneven counts states with an improper pleat."""
    rows, uneven = {}, 0
    for state in rigid_states(sheet.vertices, sheet.panels):
        bits, proper = {}, True
        for line, ends in sheet.ends.items():
            r, l = (state[tuple(sorted((v, t)))] for v, t in zip(ends["A"]["v"], ends["A"]["t"]))
            r2, l2 = (state[tuple(sorted((v, t)))] for v, t in zip(ends["B"]["v"], ends["B"]["t"]))
            proper &= abs(r + l) < 1e-6 * abs(r) and abs(r2 + l2) < 1e-6 * abs(r2) and r * r2 > 0
            bits[line] = r > 0
        if not proper:
            uneven += 1
            continue
        for flip in (False, True):
            b = {k: int(v != flip) for k, v in bits.items()}
            if all(b[c] for c in sheet.constants):
                rows.setdefault((b[sheet.input_x], b[sheet.input_y]), set()).add(b[sheet.output])
    return rows, uneven
