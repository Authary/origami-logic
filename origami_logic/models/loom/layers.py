"""Flat folding with every crease mandatory and no mountain or valley prescribed.

Ported from the designer's solver (`flat.py` of the handoff), without shapely. The folding map
is the same for every input; what varies is the order of the layers. One SAT variable per pair
of faces whose folded images overlap with positive area ("i above j"), with the conditions of
Justin as formulated by Akitaya et al.: taco-tortilla, taco-taco and transitivity. A crease is
a mountain or a valley according to the order of its two faces.
"""

from __future__ import annotations

import itertools

import numpy as np
from pysat.solvers import Cadical153

from .geometry import Sheet, box_pairs

AREA = 1e-7  # overlaps smaller than this are contacts along an edge
EPS = 1e-6


def clip_convex(p, q):
    """Intersection of two convex counterclockwise polygons (Sutherland-Hodgman)."""
    out = [tuple(x) for x in p]
    for i in range(len(q)):
        ax, ay = q[i]
        bx, by = q[(i + 1) % len(q)]
        dx, dy = bx - ax, by - ay
        inp, out = out, []
        if len(inp) < 3:
            return []
        d = [dx * (y - ay) - dy * (x - ax) for x, y in inp]
        for k in range(len(inp)):
            a, b = inp[k - 1], inp[k]
            u, v = d[k - 1], d[k]
            if (u < 0) != (v < 0):
                t = u / (u - v)
                out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
            if v >= 0:
                out.append(b)
    return out


def area(p):
    if len(p) < 3:
        return 0.0
    return abs(sum(p[i - 1][0] * p[i][1] - p[i][0] * p[i - 1][1] for i in range(len(p)))) / 2


def _boundary_distance(poly, m):
    """Distance from the point m to the boundary of a polygon."""
    a = np.asarray(poly)
    b = np.roll(a, -1, axis=0)
    d = b - a
    t = np.clip(((m - a) * d).sum(1) / (d * d).sum(1), 0, 1)
    return np.linalg.norm(a + t[:, None] * d - m, axis=1).min()


class Layers:
    """The flat-folded states of a sheet, as the models of a SAT problem."""

    def __init__(self, sheet: Sheet):
        self.sheet = sheet
        self.edge_faces = self._edge_faces()
        root = next(f for f, vs in enumerate(sheet.faces) if sheet.corner in vs)
        self._fold(root)
        self._layers()

    def _edge_faces(self):
        s = self.sheet
        index = {}
        for k, (a, b, _) in enumerate(s.edges):
            index[a, b] = index[b, a] = k
        ef = [[] for _ in s.edges]
        for f, vs in enumerate(s.faces):
            for a, b in zip(vs, vs[1:] + vs[:1]):
                ef[index[a, b]].append(f)
        for k, (_, _, t) in enumerate(s.edges):
            assert len(ef[k]) == (1 if t == "B" else 2), (k, t, ef[k])
        return ef

    def _fold(self, root):
        """The folding map: a reflection in every crease, from the root face; it must close."""
        s, n = self.sheet, len(self.sheet.faces)
        R, t, up = [None] * n, [None] * n, [None] * n
        R[root], t[root], up[root] = np.eye(2), np.zeros(2), True
        adj = [[] for _ in range(n)]
        for k, (_, _, kind) in enumerate(s.edges):
            if kind != "B":
                f, g = self.edge_faces[k]
                adj[f].append((g, k))
                adj[g].append((f, k))
        stack, err = [root], 0.0
        while stack:
            f = stack.pop()
            for g, k in adj[f]:
                a, b, _ = s.edges[k]
                p, q = s.vertices[a], s.vertices[b]
                d = (q - p) / np.linalg.norm(q - p)
                M = 2 * np.outer(d, d) - np.eye(2)
                Rg, tg = R[f] @ M, R[f] @ (p - M @ p) + t[f]
                if R[g] is None:
                    R[g], t[g], up[g] = Rg, tg, not up[f]
                    stack.append(g)
                else:
                    err = max(err, np.abs(Rg - R[g]).max(), np.abs(tg - t[g]).max())
        assert err < 1e-6, ("the folding map does not close", err)
        self.R, self.t, self.up, self.closing_error = R, t, up, err
        self.folded = [(R[f] @ s.vertices[vs].T).T + t[f] for f, vs in enumerate(s.faces)]

    def _layers(self):
        s, n = self.sheet, len(self.sheet.faces)
        Q = []  # counterclockwise copies of the folded faces, which must be convex
        for p in self.folded:
            q = [tuple(map(float, x)) for x in p]
            if sum(q[i - 1][0] * q[i][1] - q[i][0] * q[i - 1][1] for i in range(len(q))) < 0:
                q = q[::-1]
            for i in range(len(q)):
                a, b, c = q[i - 2], q[i - 1], q[i]
                assert (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]) > -1e-7, \
                    "a face is not convex"
            Q.append(q)
        self.Q = Q
        lo = np.array([p.min(0) for p in self.folded])
        hi = np.array([p.max(0) for p in self.folded])
        var, ov = {}, [set() for _ in range(n)]
        self.smallest_overlap = np.inf
        for i, j in box_pairs(lo, hi):
            a = area(clip_convex(Q[i], Q[j]))
            if a > AREA:
                var[i, j] = len(var) + 1
                ov[i].add(j)
                ov[j].add(i)
                self.smallest_overlap = min(self.smallest_overlap, a)
        self.var, self.overlaps = var, ov
        o = self.above
        clauses = []
        creases = []  # (edge, face, face, folded end points)
        for k, (a, b, kind) in enumerate(s.edges):
            if kind != "B":
                f, g = self.edge_faces[k]
                creases.append((k, f, g, self.R[f] @ s.vertices[a] + self.t[f],
                                self.R[f] @ s.vertices[b] + self.t[f]))
        P = np.array([c[3] for c in creases])
        P2 = np.array([c[4] for c in creases])
        clo, chi = np.minimum(P, P2), np.maximum(P, P2)
        self.stats = dict(taco_tortilla=0, taco_taco=0, transitivity=0)

        # taco-tortilla: a face that crosses a fold is not between the fold's two faces
        for x, h in box_pairs(clo, chi, lo, hi):
            k, f, g, p, q = creases[x]
            if h in (f, g):
                continue
            L = np.linalg.norm(q - p)
            t0, t1, poly = 0.0, 1.0, Q[h]  # the part of the crease inside the convex face
            for z in range(len(poly)):
                ax, ay = poly[z - 1]
                bx, by = poly[z]
                u = (bx - ax) * (p[1] - ay) - (by - ay) * (p[0] - ax)
                w = (bx - ax) * (q[1] - ay) - (by - ay) * (q[0] - ax)
                if u < 0 and w < 0:
                    t1 = -1.0
                    break
                if (u < 0) != (w < 0):
                    tt = u / (u - w)
                    if u < 0:
                        t0 = max(t0, tt)
                    else:
                        t1 = min(t1, tt)
            if (t1 - t0) * L < EPS:
                continue
            if _boundary_distance(poly, p + (t0 + t1) / 2 * (q - p)) > EPS:
                self.stats["taco_tortilla"] += 1
                clauses += [[-o(f, h), o(g, h)], [o(f, h), -o(g, h)]]

        # taco-taco: two folds on the same line, with their faces on the same side, do not interleave
        for x, y in box_pairs(clo - EPS, chi + EPS):
            k, f, g, p, q = creases[x]
            k2, f2, g2, p2, q2 = creases[y]
            L = np.linalg.norm(q - p)
            d = (q - p) / L
            nrm = np.array([-d[1], d[0]])
            if abs(nrm @ (p2 - p)) > EPS or abs(nrm @ (q2 - p)) > EPS:
                continue
            a0, a1 = sorted((d @ (p2 - p), d @ (q2 - p)))
            if min(a1, L) - max(a0, 0) < EPS:
                continue
            assert len({f, g, f2, g2}) == 4, "two folds of a same face on one line"
            if np.sign(nrm @ (self.folded[f2].mean(0) - p)) != np.sign(nrm @ (self.folded[f].mean(0) - p)):
                continue
            self.stats["taco_taco"] += 1
            lits = [o(f, f2), o(f, g2), o(g, f2), o(g, g2)]
            for bits in itertools.product((0, 1), repeat=4):
                ac, ad, bc, bd = bits
                if (ac != bc) != (ad != bd) or (ac != ad) != (bc != bd):
                    clauses.append([-l if v else l for l, v in zip(lits, bits)])

        # transitivity, for three faces with a common overlap
        for i in range(n):
            for j in ov[i]:
                if j < i:
                    continue
                both = None
                for h in ov[i] & ov[j]:
                    if h < j:
                        continue
                    if both is None:
                        both = clip_convex(Q[i], Q[j])
                    if area(clip_convex(both, Q[h])) > AREA:
                        self.stats["transitivity"] += 1
                        clauses.append([-o(i, j), -o(j, h), -o(h, i)])
                        clauses.append([o(i, j), o(j, h), o(h, i)])
        self.solver = Cadical153(bootstrap_with=clauses)

    def above(self, i, j):
        """The literal "face i is above face j" (towards the viewer of the root face's recto)."""
        return self.var[i, j] if i < j else -self.var[j, i]

    def mountain(self, k):
        """The literal "crease k is a mountain", seen from the recto."""
        f, g = self.edge_faces[k]
        if not self.up[f]:
            f, g = g, f
        return self.above(f, g)  # a valley folds g over onto the recto of f

    def solve(self, assumptions):
        """A set of the true literals of one flat-folded state, or None if there is none."""
        if not self.solver.solve(assumptions=assumptions):
            return None
        return set(self.solver.get_model())
