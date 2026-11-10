"""Crease patterns with optional creases, gadgets, and the planar arrangement."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .geometry import EPS, WIRE_SPACING, ConvexPaper, Snapper, angle_of, cross, dot

MOUNTAIN, VALLEY = 1, -1


@dataclass(frozen=True)
class Crease:
    a: complex
    b: complex
    mv: int  # MOUNTAIN or VALLEY
    optional: bool

    def mapped(self, f) -> "Crease":
        return Crease(f(self.a), f(self.b), self.mv, self.optional)


@dataclass(frozen=True)
class Port:
    """A wire end. `point` lies on the wire's mountain line, `direction` is the unit
    travel direction. Convention (paper, proof of Prop. 10): the wire is TRUE iff the
    valley on the *left* of the travel direction is the active one. Reversing the
    travel direction therefore negates the value."""

    name: str
    point: complex
    direction: complex
    role: str  # "in", "out" or "junk"

    def mapped(self, f, fdir) -> "Port":
        return Port(self.name, f(self.point), fdir(self.direction), self.role)

    def valley_points(self) -> tuple[complex, complex]:
        """(TRUE valley point, FALSE valley point) next to `point`."""
        left = self.direction * 1j
        return self.point + WIRE_SPACING * left, self.point - WIRE_SPACING * left


@dataclass
class Gadget:
    name: str
    creases: list[Crease]
    ports: list[Port]
    core_radius: float = 1.0  # creases other than wires stay within this radius
    center: complex = 0j

    def transformed(self, rotate: float = 0.0, reflect: bool = False,
                    translate: complex = 0j, name: str | None = None) -> "Gadget":
        """Reflect in the vertical axis through the gadget centre (optional), rotate
        by `rotate` degrees about it, then translate."""
        rot = complex(math.cos(math.radians(rotate)), math.sin(math.radians(rotate)))
        c = self.center

        def fdir(z: complex) -> complex:
            if reflect:
                z = complex(-z.real, z.imag)
            return z * rot

        def f(z: complex) -> complex:
            return c + fdir(z - c) + translate

        return Gadget(name or self.name,
                      [cr.mapped(f) for cr in self.creases],
                      [p.mapped(f, fdir) for p in self.ports],
                      self.core_radius, c + translate)

    def port(self, name: str) -> Port:
        return next(p for p in self.ports if p.name == name)


class ConflictError(ValueError):
    pass


@dataclass
class Arrangement:
    """Planar graph obtained by splitting all creases at their intersections."""

    vertices: list[complex]
    # (u, v, allowed M/V types, optional). An optional edge drawn both as an optional
    # mountain and an optional valley (OR/AND gates) may fold either way.
    edges: list[tuple[int, int, tuple[int, ...], bool]]
    incident: list[list[int]] = field(default_factory=list)
    boundary: set[int] = field(default_factory=set)

    def edge_at(self, z: complex, tol: float = 1e-6) -> int | None:
        """Index of the edge whose relative interior contains point z."""
        for i, (u, v, _, _) in enumerate(self.edges):
            a, b = self.vertices[u], self.vertices[v]
            d = b - a
            if abs(cross(d, z - a)) / abs(d) < tol and tol < dot(z - a, d) / abs(d) < abs(d) - tol:
                return i
        return None


def build_arrangement(creases: list[Crease], paper: ConvexPaper) -> Arrangement:
    # 1. clip to paper and group collinear creases by supporting line
    lines: dict[tuple, dict] = {}
    key_snap = Snapper(1e-6)
    for cr in creases:
        clipped = paper.clip(cr.a, cr.b)
        if clipped is None:
            continue
        a, b = clipped
        if abs(b - a) < EPS:
            continue
        d = (b - a) / abs(b - a)
        ang = angle_of(d)
        if ang >= math.pi - 1e-9:
            d = -d
            ang -= math.pi
        if ang > math.pi - 1e-6:  # nearly pi: treat as 0
            d, ang = -d, 0.0
        offset = cross(d, a)
        k = key_snap.snap(complex(ang, offset))
        line = lines.setdefault(k, {"d": d, "base": a - dot(a, d) * d, "segs": []})
        t0, t1 = sorted((dot(a, line["d"]), dot(b, line["d"])))
        line["segs"].append((t0, t1, cr.mv, cr.optional))

    keys = list(lines)
    for k in keys:
        line = lines[k]
        line["breaks"] = [t for s in line["segs"] for t in s[:2]]

    # 2. intersections between non-parallel lines
    def covered(line, t):
        return any(s[0] - EPS <= t <= s[1] + EPS for s in line["segs"])

    for i in range(len(keys)):
        L1 = lines[keys[i]]
        for j in range(i + 1, len(keys)):
            L2 = lines[keys[j]]
            den = cross(L1["d"], L2["d"])
            if abs(den) < 1e-9:
                continue
            # base1 + t1 d1 = base2 + t2 d2
            w = L2["base"] - L1["base"]
            t1 = cross(w, L2["d"]) / den
            t2 = cross(w, L1["d"]) / den
            if covered(L1, t1) and covered(L2, t2):
                L1["breaks"].append(t1)
                L2["breaks"].append(t2)

    # 3. split each line into edges
    vsnap = Snapper(1e-6)
    vindex: dict[complex, int] = {}
    vertices: list[complex] = []

    def vid(z: complex) -> int:
        z = vsnap.snap(z)
        if z not in vindex:
            vindex[z] = len(vertices)
            vertices.append(z)
        return vindex[z]

    edges = []
    for k in keys:
        line = lines[k]
        ts = sorted(line["breaks"])
        uniq = [ts[0]]
        for t in ts[1:]:
            if t - uniq[-1] > 1e-6:
                uniq.append(t)
        for t0, t1 in zip(uniq, uniq[1:]):
            mid = (t0 + t1) / 2
            cover = [s for s in line["segs"] if s[0] - EPS <= mid <= s[1] + EPS]
            if not cover:
                continue
            mandatory = {s[2] for s in cover if not s[3]}
            if len(mandatory) > 1:
                p = line["base"] + mid * line["d"]
                raise ConflictError(f"mandatory mountain and valley overlap near {p:.3f}")
            allowed = mandatory or {s[2] for s in cover}
            u = vid(line["base"] + t0 * line["d"])
            v = vid(line["base"] + t1 * line["d"])
            edges.append((u, v, tuple(sorted(allowed)), not mandatory))

    incident = [[] for _ in vertices]
    for e, (u, v, _, _) in enumerate(edges):
        incident[u].append(e)
        incident[v].append(e)
    boundary = {i for i, z in enumerate(vertices) if paper.on_boundary(z)}
    return Arrangement(vertices, edges, incident, boundary)
