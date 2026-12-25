"""The folded sheet of a garden: its facets, layer by layer, and its creases (docs/walled-garden.md).

Coordinates: x to the right, y down the sheet, z up. On a line, the paper is a wall where a side
stands, and elsewhere a pleat hidden under the ground."""

from __future__ import annotations

from dataclasses import dataclass

from .plan import Garden


@dataclass(slots=True)
class Facet:
    p: list  # corners on the paper
    q: list  # and once folded
    axis: int  # the facet is perpendicular to it
    ord: float  # place in the stack along that axis, among the facets that touch
    kind: str


@dataclass(slots=True)
class Crease:
    p: tuple
    q: tuple
    facets: list[int]
    mark: str = "B"
    angle: float | None = None


def standing(g: Garden, S):
    """The pieces of lines that carry a wall: (line, cell), where cell j is before line j."""
    v, h = set(), set()
    for r in S:
        x0, y0, x1, y1 = r.lines
        v.update((l.i, j + 1) for l in (x0, x1) for j in range(y0.i, y1.i))
        h.update((l.i, i + 1) for l in (y0, y1) for i in range(x0.i, x1.i))
    return v, h


def _corner():
    """Where two walls meet: the paper square [-1, 1]^2, the inside of the court towards (+, +)."""
    E, N, S, W, c, m = (1, 0), (0, 1), (0, -1), (-1, 0), (0, 0), (.5, .5)
    O, Z, X, Y, F = (0, 0, 0), (0, 0, 1), (1, 0, 0), (0, 1, 0), (.5, 0, .5)
    return [((1, -1), E, S, O, Z, X, 1, -2), (c, E, S, O, Z, X, 1, -1),
            ((-1, 1), N, W, O, Z, Y, 0, -2), (c, N, W, O, Z, Y, 0, -1),
            ((-1, -1), S, W, O, X, Y, 2, -2), (c, S, W, O, X, Y, 2, -1),
            (c, E, m, O, Z, F, 1, -.5), (c, N, m, O, Z, F, 1, -.25),
            ((1, 1), N, m, O, Z, F, 1, .25), ((1, 1), E, m, O, Z, F, 1, .5)]


CORNER = _corner()


def _cells(A):
    out, s, g = [], 0.0, 0.0
    for l in A.lines:
        out.append((s, l.s, g, l.g))
        s, g = l.s + 2 * l.h, l.g
    return [*out, (s, A.paper, g, A.ground)]


def _halves(l):
    """The halves of a line's strip: paper from, to, distance to the line from, to, and layer:
    -1 turned over, -2 underneath (0 is the ground)."""
    a, b, c = l.s, l.s + l.h, l.s + 2 * l.h
    return [(a, b, 0.0, l.h, -2 if l.dir > 0 else -1), (b, c, l.h, 0.0, -1 if l.dir > 0 else -2)]


def facets(g: Garden, S) -> list[Facet]:
    v, h = standing(g, S)
    out: list[Facet] = []

    def quad(u0, u1, v0, v1, q, axis, order, kind):
        out.append(Facet([(u0, v0), (u1, v0), (u1, v1), (u0, v1)], q, axis, order, kind))

    XL = [(l, _halves(l)) for l in g.X.lines] + [None]
    YL = [(l, _halves(l)) for l in g.Y.lines] + [None]
    for j, (v0, v1, y0, y1) in enumerate(_cells(g.Y)):
        for i, (u0, u1, x0, x1) in enumerate(_cells(g.X)):
            quad(u0, u1, v0, v1, [(x0, y0, 0), (x1, y0, 0), (x1, y1, 0), (x0, y1, 0)], 2, 0, "ground")
            if XL[i]:
                l, halves = XL[i]
                for n, (a, b, o, p, k) in enumerate(halves):
                    if (i, j) in v:
                        x = l.g
                        quad(a, b, v0, v1, [(x, y0, o), (x, y0, p), (x, y1, p), (x, y1, o)], 0, 3 if n else -3, "wall")
                    else:
                        x, z = l.g + l.dir * o, l.g + l.dir * p
                        quad(a, b, v0, v1, [(x, y0, 0), (z, y0, 0), (z, y1, 0), (x, y1, 0)], 2, -5 if k == -1 else -6, "tuck")
            if YL[j]:
                l, halves = YL[j]
                for n, (a, b, o, p, k) in enumerate(halves):
                    if (j, i) in h:
                        y = l.g
                        quad(u0, u1, a, b, [(x0, y, o), (x1, y, o), (x1, y, p), (x0, y, p)], 1, 3 if n else -3, "wall")
                    else:
                        y, z = l.g + l.dir * o, l.g + l.dir * p
                        quad(u0, u1, a, b, [(x0, y, 0), (x1, y, 0), (x1, z, 0), (x0, z, 0)], 2, k, "tuck")
            if XL[i] and YL[j]:
                _crossing(XL[i], YL[j], (i, j) in v, (i, j + 1) in v, (j, i) in h, (j, i + 1) in h, quad, out)
    return out


def _crossing(XL, YL, up, down, left, right, quad, out):
    """The square where two strips cross; up, down, left, right: is there a wall on that side?"""
    (lx, xs), (ly, ys) = XL, YL
    if (up or down) and (left or right):
        sx, sy, w = (1 if right else -1), (1 if down else -1), lx.h
        cx, cy = lx.s + w, ly.s + w
        for *p, q0, q1, q2, axis, order in CORNER:
            out.append(Facet([(cx + sx * w * a, cy + sy * w * b) for a, b in p],
                             [(lx.g + sx * w * a, ly.g + sy * w * b, w * c) for a, b, c in (q0, q1, q2)],
                             axis, order * (sx, sy, 1)[axis], "corner"))
        return
    for n, (a, b, o, p, k) in enumerate(xs):
        X0, X1 = lx.g + lx.dir * o, lx.g + lx.dir * p
        for r, (c, d, e, f, m) in enumerate(ys):
            Y0, Y1 = ly.g + ly.dir * e, ly.g + ly.dir * f
            if up:
                x = lx.g
                quad(a, b, c, d, [(x, Y0, o), (x, Y0, p), (x, Y1, p), (x, Y1, o)], 0, 3 + m if n else -3 - m, "cross")
            elif left:
                y = ly.g
                quad(a, b, c, d, [(X0, y, e), (X1, y, e), (X1, y, f), (X0, y, f)], 1, 3 + k if r else -3 - k, "cross")
            else:
                quad(a, b, c, d, [(X0, Y0, 0), (X1, Y0, 0), (X1, Y1, 0), (X0, Y1, 0)], 2,
                     3 * k + (-2 - m if k == -1 else m), "cross")


def key(p):
    return round(p[0] * 4096), round(p[1] * 4096)


def _up(f: Facet) -> int:
    """Which way along its axis the upper side of the paper looks: 1 or -1."""
    (a, b, c), (u, v, w) = f.p[:3], f.q[:3]
    k = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    i, j = (f.axis + 1) % 3, (f.axis + 2) % 3
    return 1 if k * ((v[i] - u[i]) * (w[j] - u[j]) - (v[j] - u[j]) * (w[i] - u[i])) > 0 else -1


def creases(F: list[Facet]) -> list[Crease]:
    """All the edges between facets, those of the sheet (B) and the unfolded ones (F) included."""
    E: dict[tuple, Crease] = {}
    for n, f in enumerate(F):
        keys = [key(p) for p in f.p]
        for i, a in enumerate(keys):
            j = (i + 1) % len(keys)
            b = keys[j]
            k = (a, b) if a < b else (b, a)
            if k in E:
                E[k].facets.append(n)
            else:
                E[k] = Crease((f.p[i], f.p[j]), (f.q[i], f.q[j]), [n])
    ups = [_up(f) for f in F]
    for e in E.values():
        if len(e.facets) < 2:
            continue
        m, n = e.facets
        a, b = F[m], F[n]
        if a.axis == b.axis:
            if ups[m] == ups[n]:
                e.mark, e.angle = "F", 0
                continue
            side, size = (b.ord - a.ord) * ups[m], 180
        else:  # is the second facet on the upper side of the first?
            side = ups[m] * (sum(x[a.axis] for x in b.q) / len(b.q) - e.q[0][a.axis])
            size = 90
        e.mark, e.angle = ("V", size) if side > 0 else ("M", -size)
    return list(E.values())


def to_fold(g: Garden, S) -> dict:
    """Crease pattern and folded state in 3D; the y axis points up the sheet."""
    F = facets(g, S)
    E = creases(F)
    index, paper, folded = {}, [], []

    def vertex(p, q):
        k = key(p)
        if k not in index:
            index[k] = len(paper)
            paper.append([p[0], -p[1]])
            folded.append([q[0], -q[1], q[2]])
        return index[k]
    faces = []
    for f in F:
        ids = [vertex(p, q) for p, q in zip(f.p, f.q)]
        area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(f.p, f.p[1:] + f.p[:1]))
        faces.append(ids[::-1] if area > 0 else ids)
    return {"file_spec": 1.1, "file_creator": "origami_logic garden",
            "frame_classes": ["creasePattern"], "frame_attributes": ["2D"], "vertices_coords": paper,
            "edges_vertices": [[vertex(p, q) for p, q in zip(e.p, e.q)] for e in E],
            "edges_assignment": [e.mark for e in E], "edges_foldAngle": [e.angle for e in E],
            "faces_vertices": faces,
            "file_frames": [{"frame_classes": ["foldedForm"], "frame_attributes": ["3D"], "frame_parent": 0,
                             "frame_inherit": True, "vertices_coords": folded}]}
