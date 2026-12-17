"""Design new gates for the rigid pleat model (needs scipy).

A gate is a ring of n pleats (lines 0..n-1, counterclockwise); consecutive lines cross. At crossing i,
between lines i and i+1:
    turn[i]  angle from line i to line i+1; the turns add up to 360 degrees
    skew[i]  rotation of the little crossing parallelogram, a free parameter
Each crossing fixes |t(i+1) / t(i)|, where t = tan(fold / 2) of a pleat: one value if the two bits are
equal, another if they differ. Going once round the ring, the product must be 1. So a ring folds for
exactly those bit patterns s (entries +1/-1) with
    sum over i of  log_ratio(turn[i], skew[i])[s[i] * s[i+1]]  = 0.
"""
from __future__ import annotations
import itertools
import math
import numpy as np
from scipy.optimize import least_squares, linprog


def unit(a):
    return np.array([math.cos(a), math.sin(a)])


def cross2(a, b):
    return a[0] * b[1] - a[1] * b[0]


def _modes(al, be):
    u = [unit(0), unit(al), unit(al + be), unit(be + math.pi)]
    p, q = u[0] + u[2], u[1] - u[3]
    r, w = u[0] - u[2], u[1] + u[3]
    return -(p @ q) / (q @ q), -(r @ w) / (w @ w)


def log_ratio(turn, skew):
    """{+1: value if bits equal, -1: value if they differ}, or None if the crossing is unusable."""
    if min(turn, turn + skew, math.pi - turn, math.pi - turn - skew) <= 1e-3:
        return None
    r = {int(-np.sign(k)): math.log(abs(k)) for k in _modes(turn, turn + skew)}
    return r if len(r) == 2 else None


def residual(turn, skew, s):
    n = len(turn)
    return sum(log_ratio(turn[i], skew[i])[s[i] * s[(i + 1) % n]] for i in range(n))


def allowed(turn, skew, tol=1e-9):
    return [s for s in itertools.product((1, -1), repeat=len(turn)) if abs(residual(turn, skew, s)) < tol]


def solve(rows, tries=2000, seed=0, min_sector=math.radians(25), good_enough=3.5):
    """Find turns and skews for which every row folds. Afterwards check allowed() for unwanted rows.

    Only a few random starts in a hundred succeed. Stops early at a solution whose fold angles are not
    too unequal (good_enough bounds the largest log ratio)."""
    n, rng, best = len(rows[0]), np.random.default_rng(seed), None

    def split(v):
        t = np.append(v[n:], 2 * math.pi - v[n:].sum())
        return t, v[:n]

    def f(v):
        t, k = split(v)
        limits = [2 * max(0, min_sector - s) for a, b in zip(t, k) for s in (a, a + b, math.pi - a, math.pi - a - b)]
        limits += [2 * max(0, math.radians(12) - abs(b)) for b in k]
        if any(log_ratio(a, b) is None for a, b in zip(t, k)):
            return np.r_[np.full(len(rows), 3.0), limits]
        return np.r_[[residual(t, k, s) for s in rows], limits]

    for _ in range(tries):
        x0 = np.r_[rng.uniform(-1.2, 1.2, n), 2 * math.pi / n + rng.normal(0, 0.25, n - 1)]
        r = least_squares(f, x0, max_nfev=300, xtol=1e-15, ftol=1e-15, gtol=1e-15)
        if r.cost < 1e-24:
            t, k = split(r.x)
            spread = max(abs(v) for a, b in zip(t, k) for v in log_ratio(a, b).values())
            if best is None or spread < best[0]:
                best = spread, t, k
                if spread < good_enough:
                    break
    return best and best[1:]


def draw(turn, skew, min_link=2.5, tip=0.6):
    """Coordinates for a ring: (points, panels, panel_line, line_angle, ends). Pleats are 1 wide.

    Raises ValueError if the proportions do not work. The result can still overlap itself: check it.
    """
    n = len(turn)
    ang = np.r_[0, np.cumsum(turn[:-1])]
    X = []
    for i in range(n):
        a, b = unit(ang[i]), unit(ang[i] + turn[i])
        u = unit(ang[i] + skew[i] + 2 * turn[i] - math.pi)
        v = unit(ang[i] + turn[i] + skew[i])
        u, v = u / abs(cross2(b, u)), v / abs(cross2(a, v))
        if cross2(a, v) <= 0 or cross2(b, u) >= 0:
            raise ValueError("crossing is inside out")
        X.append((u, v, a, b))
    need = [max(min_link, min_link - (X[i][0] + X[(i + 1) % n][1]) @ X[i][3]) for i in range(n)]
    r = linprog(np.ones(n), bounds=[(m, None) for m in need], A_eq=np.array([x[3] for x in X]).T,
                b_eq=-sum(x[0] + x[1] for x in X))
    if r.status:
        raise ValueError(r.message)
    pts, ix = [], {}

    def add(key, p):
        ix[key] = len(pts)
        pts.append(np.array(p, float))

    P = np.zeros(2)
    for i, (u, v, a, b) in enumerate(X):
        for key, q in (((i, 0, 0), P), ((i, 1, 0), P + u), ((i, 0, 1), P + v), ((i, 1, 1), P + u + v)):
            add(key, q)
        P = P + u + v + r.x[i] * b
    for i, (u, v, a, b) in enumerate(X):  # free ends: line i forwards, line i+1 backwards
        for name, pair, d in (("F", ((1, 0), (1, 1)), a), ("B", ((0, 0), (1, 0)), -b)):
            m = max(pts[ix[(i, *c)]] @ d for c in pair) + tip
            for c in pair:
                q = pts[ix[(i, *c)]]
                add((i, name, c), q + (m - q @ d) * d)
    panels, lines = [], []

    def panel(keys, line):
        p = [ix[k] for k in keys]
        s = sum(cross2(pts[p[k - 1]], pts[p[k]]) for k in range(len(p)))
        if abs(s) < 1e-6:
            raise ValueError("empty panel")
        panels.append(p if s > 0 else p[::-1])
        lines.append(line)

    for i in range(n):
        j = (i + 1) % n
        panel([(i, 0, 0), (i, 1, 0), (i, 1, 1), (i, 0, 1)], -2)
        panel([(i, 0, 1), (i, 1, 1), (j, 0, 0), (j, 0, 1)], j)
        panel([(i, 1, 0), (i, "F", (1, 0)), (i, "F", (1, 1)), (i, 1, 1)], i)
        panel([(i, 0, 0), (i, "B", (0, 0)), (i, "B", (1, 0)), (i, 1, 0)], j)
        panel([(i, 1, 0), (i, "B", (1, 0)), (i, "F", (1, 0))], -1)
        panel([(i, 1, 1), (i, "F", (1, 1)), (j, "B", (0, 0)), (j, 0, 0)], -1)
    panel([(i, 0, 1) for i in range(n)], -1)
    ends = {}
    for i in range(n):
        h = (i - 1) % n
        ends[i] = {"A": {"v": [ix[i, 1, 0], ix[i, 1, 1]], "t": [ix[i, "F", (1, 0)], ix[i, "F", (1, 1)]]},
                   "B": {"v": [ix[h, 1, 0], ix[h, 0, 0]], "t": [ix[h, "B", (1, 0)], ix[h, "B", (0, 0)]]}}
    return np.array(pts), panels, lines, ang, ends


if __name__ == "__main__":
    b = (1, -1)
    rows = [(1 if x == y == 1 else -1, 1, x, y, 1) for x in b for y in b]  # output, 1, x, y, 1
    t, k = solve(rows)
    print("turns", np.degrees(t).round(3), "skews", np.degrees(k).round(3))
    print("folds with both constants at 1:", sorted(s for s in allowed(t, k) if s[1] == s[4] == 1) == sorted(rows))
