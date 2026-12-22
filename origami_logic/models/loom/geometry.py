"""The loom's crease pattern: square tiles woven from threads (pleats of width 1).

Ported from the designer's reference (`loom.py`, `knot.py` of the handoff). The tiles, their
side S, the thread width, the twists and the jogs are those covered by the designer's finite
check (101 tile positions): do not change them without re-running it.

Tiles: '.' crossing (twist 90): the row and the column pass independently;
       '+' tie, knots on the falling diagonal (twists 60 and 120): W = N = E = S;
       '-' counter-tie, mirror image of '+': E = W, S = N, N = not W;
       'T' law, as '+' with a first twist of 36: E = S, and W, N, not E are not all equal.
Rows are read eastwards, columns southwards; W and N come in, E and S go out.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

S = 15.0           # side of a tile
A = 1.3            # half the jog of a tie
SQRT2 = math.sqrt(2)


def rot(v, a):
    c, s = math.cos(a), math.sin(a)
    return np.array([c * v[0] - s * v[1], s * v[0] + c * v[1]])


def knot_poly(dirs, widths, twist):
    """Corners of a knot whose threads leave in the directions `dirs` (degrees, counterclockwise),
    with these widths (in equilibrium: sum of w u = 0) and this twist (degrees), centred."""
    u = [rot((1, 0), math.radians(d)) for d in dirs]
    assert np.linalg.norm(sum(w * x for w, x in zip(widths, u))) < 1e-6, "not in equilibrium"
    p = [np.zeros(2)]
    for x, w in zip(u, widths):
        p.append(p[-1] + rot(x, math.radians(twist)) * w / math.sin(math.radians(twist)))
    p = np.array(p[:-1])
    return p - p.mean(0), u


def _strip_middle(c, u, q):
    n = np.array([-u[1], u[0]])
    return (n @ c[q] + n @ c[(q + 1) % len(c)]) / 2


def _cluster(kind):
    """The knots of a tile: [(corners, side names)], and its jogs (dy: E minus W, dx: S minus N).
    Side q joins corner q to corner q + 1; 'd' is the diagonal thread between the two knots."""
    if kind == ".":
        c, _ = knot_poly([0, 90, 180, 270], [1] * 4, 90)
        return [(c, ["E", "N", "W", "S"])], 0.0, 0.0
    c1, u1 = knot_poly([90, 180, 315], [1, 1, SQRT2], 36.0 if kind == "T" else 60.0)
    c2, u2 = knot_poly([0, 135, 270], [1, SQRT2, 1], 120.0)
    c1 = c1 - np.array([-_strip_middle(c1, u1[0], 0), -_strip_middle(c1, u1[1], 1)])
    c2 = c2 - np.array([_strip_middle(c2, u2[2], 2), 0.0]) + np.array([2 * A, 0.0])
    d1, d2 = _strip_middle(c1, u1[2], 2), -_strip_middle(c2, u2[1], 1)
    c2 = c2 + np.array([0.0, (d1 - d2) / (SQRT2 / 2)])
    dy = _strip_middle(c2, u2[0], 0)
    return [(c1, ["N", "W", "d"]), (c2, ["E", "d", "S"])], dy, 2 * A


def _mirror(cluster):
    knots, dy, dx = cluster
    out = []
    for c, sides in knots:
        c = (c * np.array([-1, 1]))[::-1]
        swapped = [{"E": "W", "W": "E"}.get(x, x) for x in sides]
        n = len(sides)
        out.append((c - np.array([0, dy]), [swapped[(n - 2 - q) % n] for q in range(n)]))
    return out, -dy, -dx


TILES = {k: _cluster(k) for k in ".+T"}
TILES["-"] = _mirror(TILES["+"])


@dataclass
class Sheet:
    """A woven crease pattern. Edges are (a, b, kind) with kind 'B' (border) or 'U' (crease)."""
    vertices: np.ndarray
    edges: list
    faces: list
    rows: list
    ports: dict            # 'W3' -> (edge of the upper crease, edge of the lower crease), etc.
    knots: list            # (row, column, tile, vertex ids) of every knot core
    strips: set = field(default_factory=set)  # vertex sets of the thread strips
    size: tuple = (0.0, 0.0)
    corner: int = 0        # the vertex at the north-west corner


def weave(rows: list[str]) -> Sheet:
    """The crease pattern of a grid of tiles, given as strings of '.', '+', '-' and 'T'."""
    R, M = len(rows), len(rows[0])
    jy = np.array([[TILES[c][1] for c in r] for r in rows])
    jx = np.array([[TILES[c][2] for c in r] for r in rows])
    Y = np.concatenate([np.zeros((R, 1)), np.cumsum(jy, 1)], 1)
    X = np.concatenate([np.zeros((1, M)), np.cumsum(jx, 0)], 0)
    Y = Y - (Y.max(1, keepdims=True) + Y.min(1, keepdims=True)) / 2  # each row centred
    X = X - (X.max(0, keepdims=True) + X.min(0, keepdims=True)) / 2  # each column centred
    V, E, knots, strips = [], [], [], set()

    def add(p):
        V.append(p)
        return len(V) - 1

    W, H = M * S, R * S
    ends, ports = {}, {}  # loose ends of the threads: rows (upper, lower), columns (left, right)
    left = []
    for i in range(R):
        y = -(i + .5) * S + Y[i, 0]
        left.append([add((0.0, y + .5)), add((0.0, y - .5))])
        ends["W%d" % i] = tuple(left[i])
    top = []
    for j in range(M):
        x = (j + .5) * S + X[0, j]
        top.append([add((x - .5, 0.0)), add((x + .5, 0.0))])
        ends["N%d" % j] = tuple(top[j])

    def link(a, b, c, d):  # a strip: creases a-c and b-d
        E.append((a, c))
        E.append((b, d))
        strips.add(frozenset((a, b, c, d)))

    for i in range(R):
        for j in range(M):
            c = rows[i][j]
            o = np.array([(j + .5) * S + X[i, j], -(i + .5) * S + Y[i, j]])
            side = {}
            for corners, names in TILES[c][0]:
                ids = [add(tuple(q + o)) for q in corners]
                n = len(ids)
                knots.append((i, j, c, ids))
                for q in range(n):
                    E.append((ids[q], ids[(q + 1) % n]))
                    side.setdefault(names[q], []).append((ids[q], ids[(q + 1) % n]))
            if "d" in side:
                (a, b), (x, y) = side["d"]
                link(a, b, y, x)
            a, b = side["W"][0]
            hi, lo = (a, b) if V[a][1] > V[b][1] else (b, a)
            link(left[i][0], left[i][1], hi, lo)
            ports.setdefault("W%d" % i, (len(E) - 2, len(E) - 1))
            a, b = side["E"][0]
            left[i] = list((a, b) if V[a][1] > V[b][1] else (b, a))
            a, b = side["N"][0]
            l_, r_ = (a, b) if V[a][0] < V[b][0] else (b, a)
            link(top[j][0], top[j][1], l_, r_)
            ports.setdefault("N%d" % j, (len(E) - 2, len(E) - 1))
            a, b = side["S"][0]
            top[j] = list((a, b) if V[a][0] < V[b][0] else (b, a))
    for i in range(R):
        a, b = add((W, V[left[i][0]][1])), add((W, V[left[i][1]][1]))
        link(left[i][0], left[i][1], a, b)
        ends["E%d" % i] = (a, b)
        ports["E%d" % i] = (len(E) - 2, len(E) - 1)
    for j in range(M):
        a, b = add((V[top[j][0]][0], -H)), add((V[top[j][1]][0], -H))
        link(top[j][0], top[j][1], a, b)
        ends["S%d" % j] = (a, b)
        ports["S%d" % j] = (len(E) - 2, len(E) - 1)
    c = [add((0.0, 0.0)), add((W, 0.0)), add((W, -H)), add((0.0, -H))]
    rim = ([c[0]] + [v for j in range(M) for v in ends["N%d" % j]] + [c[1]]
           + [v for i in range(R) for v in ends["E%d" % i]] + [c[2]]
           + [v for j in reversed(range(M)) for v in ends["S%d" % j][::-1]] + [c[3]]
           + [v for i in reversed(range(R)) for v in ends["W%d" % i][::-1]])
    edges = [(a, b, "U") for a, b in E] + [(a, b, "B") for a, b in zip(rim, rim[1:] + rim[:1])]
    V = np.array(V)
    _check_planar(V, edges)
    faces = _faces(V, edges)
    assert len(V) - len(edges) + len(faces) == 1, "the sheet is not one disc"
    return Sheet(V, edges, faces, list(rows), ports, knots, strips, (W, H), c[0])


def _faces(V, edges):
    """Faces traced from the planar graph, counterclockwise (the outer face left out)."""
    nb = {}
    for a, b, _ in edges:
        nb.setdefault(a, []).append(b)
        nb.setdefault(b, []).append(a)
    for v in nb:
        nb[v].sort(key=lambda w: math.atan2(V[w][1] - V[v][1], V[w][0] - V[v][0]))
    pos = {v: {w: k for k, w in enumerate(ws)} for v, ws in nb.items()}
    seen, faces = set(), []
    for a, b, _ in edges:
        for h in ((a, b), (b, a)):
            if h in seen:
                continue
            f, e = [], h
            while e not in seen:
                seen.add(e)
                f.append(e[0])
                u, v = e
                e = (v, nb[v][(pos[v][u] - 1) % len(nb[v])])
            q = V[f]
            if (q[:, 0] @ np.roll(q[:, 1], -1) - np.roll(q[:, 0], -1) @ q[:, 1]) > 0:
                faces.append(f)
    return faces


def _segment_distance(p, q, r, s):
    """Distance between the segments pq and rs."""
    def to_point(a, b, x):
        d = b - a
        t = np.clip((x - a) @ d / (d @ d), 0, 1)
        return np.linalg.norm(a + t * d - x)

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    d1, d2, d3, d4 = cross(r, s, p), cross(r, s, q), cross(p, q, r), cross(p, q, s)
    if d1 * d2 < 0 and d3 * d4 < 0:  # they cross
        return 0.0
    return min(to_point(r, s, p), to_point(r, s, q), to_point(p, q, r), to_point(p, q, s))


def _check_planar(V, edges, tol=1e-3):
    """No two creases come within tol of each other, except at a shared vertex."""
    for x, y in box_pairs(*_segment_boxes(V, edges, tol)):
        a, b, _ = edges[x]
        c, d, _ = edges[y]
        if {a, b} & {c, d}:
            continue
        assert _segment_distance(V[a], V[b], V[c], V[d]) > tol, ("creases meet", edges[x], edges[y])


def _segment_boxes(V, edges, pad):
    ends = np.array([(a, b) for a, b, _ in edges])
    p, q = V[ends[:, 0]], V[ends[:, 1]]
    return np.minimum(p, q) - pad, np.maximum(p, q) + pad


def box_pairs(lo, hi, lo2=None, hi2=None):
    """Pairs (i, j) of boxes that meet: i < j within one set of boxes, or (i in the first set,
    j in the second) for two sets. A box is (lower corner, upper corner)."""
    same = lo2 is None
    if same:
        lo2, hi2 = lo, hi
    order = np.argsort(lo2[:, 0], kind="stable")
    xs = lo2[order, 0]
    widest = (hi2[:, 0] - lo2[:, 0]).max() if len(lo2) else 0.0
    out = []
    for i in range(len(lo)):
        js = order[np.searchsorted(xs, lo[i, 0] - widest):np.searchsorted(xs, hi[i, 0], "right")]
        js = js[(hi2[js, 0] >= lo[i, 0]) & (lo2[js, 1] <= hi[i, 1]) & (hi2[js, 1] >= lo[i, 1])]
        if same:
            js = js[js > i]
        out.extend((i, int(j)) for j in np.sort(js))
    return out
