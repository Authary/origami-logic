"""Plane and space geometry helpers (numpy only)."""
from __future__ import annotations
import math
import numpy as np


def cross2(a, b):
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def area(poly) -> float:
    p = np.asarray(poly)
    return float(cross2(p, np.roll(p, -1, 0)).sum() / 2)


def _crossings(p, q, r, s):
    """Matrix: does segment p[i]q[i] meet segment r[j]s[j]? Parallel pairs count as no."""
    d, e = (q - p)[:, None], (s - r)[None]
    w = r[None] - p[:, None]
    den = cross2(d, e)
    ok = np.abs(den) >= 1e-12
    den = np.where(ok, den, 1.0)
    t, u = cross2(w, e) / den, cross2(w, d) / den
    eps = 1e-9
    return ok & (t > -eps) & (t < 1 + eps) & (u > -eps) & (u < 1 + eps)


def is_simple(poly) -> bool:
    p = np.asarray(poly)
    n, q = len(p), np.roll(p, -1, 0)
    i, j = np.indices((n, n))
    apart = (j >= i + 2) & ~((i == 0) & (j == n - 1))
    return not (_crossings(p, q, p, q) & apart).any()


def _point_segment(p, a, b):
    """Distances from points p[i] to segments a[j]b[j]."""
    d, w = (b - a)[None], p[:, None] - a[None]
    t = np.clip((w * d).sum(-1) / (d * d).sum(-1), 0, 1)
    return np.linalg.norm(w - t[..., None] * d, axis=-1)


def segment_distances(p, q, r, s):
    m = np.minimum(np.minimum(_point_segment(p, r, s), _point_segment(q, r, s)),
                   np.minimum(_point_segment(r, p, q), _point_segment(s, p, q)).T)
    return np.where(_crossings(p, q, r, s), 0.0, m)


def segments_meet(p, q, r, s) -> bool:
    return bool(_crossings(np.atleast_2d(p), np.atleast_2d(q), r, s).any())


def triangulate(poly) -> list[tuple[int, int, int]]:
    """Ear clipping, best-shaped ear first. poly is simple and counterclockwise."""
    p = [tuple(v) for v in np.asarray(poly).tolist()]
    ids, out = list(range(len(p))), []

    def a2(a, b, c):
        (ax, ay), (bx, by), (cx, cy) = p[a], p[b], p[c]
        return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)

    while len(ids) > 3:
        best, quality, n = None, -1.0, len(ids)
        for i in range(n):
            u, v, w = ids[i - 1], ids[i], ids[(i + 1) % n]
            ar = a2(u, v, w)
            if ar <= 1e-12:
                continue
            if any(k not in (u, v, w) and a2(u, v, k) >= -1e-12 and a2(v, w, k) >= -1e-12
                   and a2(w, u, k) >= -1e-12 for k in ids):
                continue
            q = ar / (math.dist(p[u], p[v]) ** 2 + math.dist(p[v], p[w]) ** 2 + math.dist(p[w], p[u]) ** 2)
            if q > quality:
                best, quality = i, q
        if best is None:  # only collinear points left to drop
            best = next(i for i in range(n) if abs(a2(ids[i - 1], ids[i], ids[(i + 1) % n])) <= 1e-12)
        else:
            out.append((ids[best - 1], ids[best], ids[(best + 1) % n]))
        ids.pop(best)
    if a2(*ids) > 1e-12:
        out.append(tuple(ids))
    return out


def hinges(origins, towards, angles):
    """Rotations by these angles about the lines origin->towards in the z=0 plane, as (R, shift):
    arrays (n, 3, 3) and (n, 3)."""
    d = towards - origins
    x, y = (d / np.linalg.norm(d, axis=1)[:, None]).T
    c, s = np.cos(angles), np.sin(angles)
    o = 1 - c
    R = np.array([[c + x * x * o, x * y * o, y * s], [x * y * o, c + y * y * o, -x * s],
                  [-y * s, x * s, c]]).transpose(2, 0, 1)
    a = np.c_[origins, np.zeros(len(origins))]
    return R, a - np.einsum("nij,nj->ni", R, a)


def triangles_collide(tri_panels, tris, points, touching, eps=1e-7) -> bool:
    """Does any triangle pierce another one? Pairs of panels marked in `touching` are skipped."""
    P = points[tris]
    lo, hi = P.min(1), P.max(1)
    near = np.ones((len(P), len(P)), bool)
    for k in range(3):
        near &= (lo[:, None, k] <= hi[None, :, k]) & (lo[None, :, k] <= hi[:, None, k])
    near &= ~touching[np.ix_(tri_panels, tri_panels)]
    I, J = np.nonzero(near)
    A, e1, e2 = P[J, 0], P[J, 1] - P[J, 0], P[J, 2] - P[J, 0]
    for k in range(3):
        p = P[I, k]
        d = P[I, (k + 1) % 3] - p
        h = np.cross(d, e2)
        a = (e1 * h).sum(1)
        ok = np.abs(a) >= 1e-12
        inv = 1 / np.where(ok, a, 1.0)
        s = p - A
        u = (s * h).sum(1) * inv
        c = np.cross(s, e1)
        v, w = (d * c).sum(1) * inv, (e2 * c).sum(1) * inv
        if (ok & (u > eps) & (v > eps) & (u + v < 1 - eps) & (w > eps) & (w < 1 - eps)).any():
            return True
    return False
