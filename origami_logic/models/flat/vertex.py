"""Local flat-foldability of a single vertex with a given mountain/valley assignment.

A degree-n vertex folds flat iff n is even, Kawasaki's and Maekawa's theorems hold,
and the vertex can be reduced to a single straight crease by successive *crimps*:
a sector no larger than its two neighbours whose bounding creases have opposite
M/V can be folded away, merging three sectors a, b, c into a - b + c.
This subsumes the big-little-big lemma (e.g. the impossible pi/6 wedge, Fig. 6).
"""

from __future__ import annotations

import math
from functools import lru_cache

TOL = 1e-6


def vertex_foldable(directions: list[float], mvs: list[int]) -> bool:
    """directions: angles (radians) of the active creases; mvs: +1 mountain, -1 valley."""
    n = len(directions)
    if n == 0:
        return True
    if n % 2:
        return False
    if abs(sum(mvs)) != 2:  # Maekawa
        return False
    order = sorted(range(n), key=lambda i: directions[i])
    angs = [directions[i] for i in order]
    mv = tuple(mvs[i] for i in order)
    sectors = tuple(round(((angs[(i + 1) % n] - angs[i]) % (2 * math.pi)), 9) for i in range(n))
    if abs(sum(sectors[0::2]) - math.pi) > TOL:  # Kawasaki
        return False
    return _crimpable(sectors, mv)


@lru_cache(maxsize=None)
def _crimpable(sectors: tuple[float, ...], mv: tuple[int, ...]) -> bool:
    n = len(sectors)
    if n == 2:
        return mv[0] == mv[1]
    # sector i lies between crease i and crease i+1
    for i in range(n):
        prev, cur, nxt = sectors[i - 1], sectors[i], sectors[(i + 1) % n]
        if cur <= prev + TOL and cur <= nxt + TOL and mv[i] != mv[(i + 1) % n]:
            j = (i + 1) % n
            merged = round(prev - cur + nxt, 9)
            # remove creases i and j; sectors i-1, i, j merge into one
            new_sectors, new_mv = [], []
            for k in range(n):
                if k in (i, j):
                    continue
                new_mv.append(mv[k])
            # rebuild sectors in crease order after removal
            keep = [k for k in range(n) if k not in (i, j)]
            for idx, k in enumerate(keep):
                nk = keep[(idx + 1) % len(keep)]
                if nk == (j + 1) % n and k == (i - 1) % n:
                    new_sectors.append(merged)
                else:
                    new_sectors.append(sectors[k])
            if _crimpable(tuple(new_sectors), tuple(new_mv)):
                return True
    return False
