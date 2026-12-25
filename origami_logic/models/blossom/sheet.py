"""The sheet of the blossom: its panels, how much each crease folds, and where the panels go."""

from __future__ import annotations

import cmath
import math
from dataclasses import dataclass

import numpy as np

from ..base import Pattern
from .layout import CENTRE, COPIES, HALF, RADIUS, SHRINK, Spot
from .tree import Literal
from .vertex import GATES, INPUTS, crease_rotation, folds


@dataclass(frozen=True)
class Motion:
    """A rigid motion of space, applied to points of the flat sheet."""
    r: np.ndarray
    t: np.ndarray

    def __call__(self, z) -> np.ndarray:
        z = np.atleast_1d(np.asarray(z, complex))
        return np.c_[z.real, z.imag, 0 * z.real] @ self.r.T + self.t

    def then(self, r, t) -> "Motion":
        return Motion(r @ self.r, r @ self.t + t)


@dataclass(frozen=True)
class Panel:
    """A flat piece of the sheet. Pieces with the same motion belong to the same facet."""
    points: tuple[complex, ...]  # the first edge lies on a crease
    kind: str                    # AND, OR, CENTRE or BAND
    spot: int                    # -1 for the centre
    sector: int


@dataclass
class BlossomPattern(Pattern):
    spots: list[Spot]
    strength: list[float]  # fold given to each input when it is 1; 0 for gates
    panels: list[Panel]

    def folds(self, env) -> list[tuple[float, ...]]:
        """Fold angles (absolute values for a "+" crease) round each gate, from the tips to the
        centre, then round the centre. An input is (its fold,)."""
        env = self.values(env)
        into: list[list[float]] = [[0.0, 0.0] for _ in self.spots]
        out: list[tuple[float, ...]] = [()] * len(self.spots)
        for i in reversed(range(len(self.spots))):  # a gate comes before those feeding it
            s = self.spots[i]
            if isinstance(s.node, Literal):
                out[i] = (self.strength[i] if bool(env[s.node.name]) == s.node.positive else 0.0,)
            else:
                out[i] = folds(s.node.op, *(0.0 if x < 1e-12 else x for x in into[i]))
            if s.parent >= 0:
                into[s.parent][s.slot] = abs(out[i][0])
        return out + [folds("CENTRE", *[abs(out[0][0])] * COPIES)]

    # ----- positions in space
    def motions(self, env) -> dict[tuple[int, int], Motion]:
        """Motion of every sector of every vertex: sector k follows crease k counterclockwise.
        Only for the first copy, and for all the sectors of the centre."""
        t = self.folds(env)
        flat = Motion(np.eye(3), np.zeros(3))
        out = _round(-1, "CENTRE", 0j, 0.0, t[-1], 1, flat, 0)
        # stand it upright: the three creases from the circuits symmetric about the vertical
        u = [out[-1, k](cmath.exp(1j * math.radians(60 * k)))[0] for k in (0, 2, 4)]
        n = np.cross(u[1] - u[0], u[2] - u[0])
        z = n / np.linalg.norm(n)
        x = u[0] - (u[0] @ z) * z
        x /= np.linalg.norm(x)
        up = np.array([x, np.cross(z, x), z])
        out = {k: m.then(up, np.zeros(3)) for k, m in out.items()}
        side = -1  # linked vertices pop to opposite faces
        sides = []
        for i, s in enumerate(self.spots):
            side = -1 if s.parent < 0 else -sides[s.parent]
            sides.append(side)
            if isinstance(s.node, Literal):
                continue
            # the facet on one side of the output crease is shared with the gate it feeds
            if s.parent < 0:
                shared = out[-1, 0]
            else:
                shared = out[s.parent, INPUTS[self.spots[s.parent].node.op][s.slot]]
            # counterclockwise after the crease seen from the next gate = before it seen from here
            last = len(GATES[s.node.op]) - 1
            out.update(_round(i, s.node.op, s.at, s.out, t[i], side, shared, last))
        return out

    def panel_motion(self, m, q: Panel) -> Motion:
        if q.kind != "BAND":
            return m[q.spot, q.sector]
        s = self.spots[q.spot]  # sector 0: counterclockwise after the crease, seen from the next gate
        if s.parent < 0:
            return m[-1, 0 if q.sector == 0 else len(GATES["CENTRE"]) - 1]
        k = INPUTS[self.spots[s.parent].node.op][s.slot]
        return m[s.parent, k if q.sector == 0 else k - 1]

    def facets_meet(self, env):
        """Pairs of positions of the same points of the sheet, reached through two facets."""
        m = self.motions(env)
        for i, s in enumerate(self.spots + [Spot(None, 0j, 0.0, 1.0, -2, 0)]):
            i, op = (-1, "CENTRE") if s.node is None else (i, getattr(s.node, "op", None))
            if op is None:
                continue
            n = len(GATES[op])
            for k, (a, _) in enumerate(GATES[op]):
                z = [s.at, s.at + s.size * cmath.exp(1j * (s.out + math.radians(a)))]
                yield m[i, (k - 1) % n](z), m[i, k](z)

    def posed(self, env) -> list[np.ndarray]:
        """Corners of the panels in space, for the first copy of the circuit and the centre."""
        if env is None:
            return [np.c_[np.real(q.points), np.imag(q.points), np.zeros(len(q.points))] for q in self.panels]
        m = self.motions(env)
        return [self.panel_motion(m, q)(q.points) for q in self.panels]

    def whole(self, env):
        """Every panel of the sheet with its corners in space, in the orientation of the drawings."""
        one = self.posed(env)
        for c in range(COPIES):
            r = turn(c)
            yield from ((q, x @ r.T) for q, x in zip(self.panels, one) if q.kind != "CENTRE" or c == 0)

    def steepest(self, env) -> float:
        """Largest angle between a panel and the horizontal plane."""
        up = min(m.r[2, 2] for m in self.motions(env).values())
        return math.acos(max(-1.0, min(1.0, up)))

    def crossings(self, env) -> int:
        """Number of places where the folded sheet passes through itself."""
        tri, owner = [], []
        for j, (q, x) in enumerate(self.whole(env)):
            for a, b in zip(x[1:], x[2:]):
                tri.append((x[0], a, b))
                owner.append(j)
        return _crossings(np.array(tri), np.array(owner))

    # ----- creases
    def creases(self):
        """(start, end, direction, size) of the creases of one circuit, then of the centre."""
        side: list[int] = []
        for s in self.spots:
            side.append(-1 if s.parent < 0 else -side[s.parent])
            parent = 0j if s.parent < 0 else self.spots[s.parent].at
            yield parent, s.at, -side[-1], s.size
            if not isinstance(s.node, Literal):
                for j, (a, d) in enumerate(GATES[s.node.op]):
                    if j and j not in INPUTS[s.node.op]:
                        a = math.radians(a)
                        yield (s.at, s.at + s.size * _reach(a) * cmath.exp(1j * (s.out + a)),
                               d * side[-1], s.size)
        for a, d in GATES["CENTRE"]:
            if d < 0:
                yield 0j, CENTRE * cmath.exp(1j * math.radians(a)), d, 1.0

    def crease_edges(self, t):
        """The creases cut at the corners of the panels: (ends, direction, fold angle)."""
        side: list[int] = []
        for i, s in enumerate(self.spots):
            side.append(-1 if s.parent < 0 else -side[s.parent])
            here = 0.0 if t is None else abs(t[i][0])
            parent = 0j if s.parent < 0 else self.spots[s.parent].at
            cuts = [parent, *_band_cuts(s, parent), s.at]
            for a, b in zip(cuts, cuts[1:]):
                if abs(a - b) > 1e-9:
                    yield a, b, -side[-1], here
            if not isinstance(s.node, Literal):
                for j, (a, d) in enumerate(GATES[s.node.op]):
                    if j and j not in INPUTS[s.node.op]:
                        a = math.radians(a)
                        yield (s.at, s.at + s.size * _reach(a) * cmath.exp(1j * (s.out + a)),
                               d * side[-1], 0.0 if t is None else abs(t[i][j]))
        for j, (a, d) in enumerate(GATES["CENTRE"]):
            if d < 0 and j < 2:
                yield (0j, CENTRE * cmath.exp(1j * math.radians(a)), d,
                       0.0 if t is None else abs(t[-1][j]))


def _round(i, op, at, out, t, side, shared: Motion, first: int) -> dict:
    """Motions of the sectors of a vertex, one of them (`first`) being known."""
    n = len(GATES[op])
    m = {first: shared}
    for step in range(1, n):
        k = (first + step) % n
        m[k] = _cross(m[(k - 1) % n], at, out + math.radians(GATES[op][k][0]), -t[k] * side)
    return {(i, k): v for k, v in m.items()}


def _cross(m: Motion, at: complex, angle: float, t: float) -> Motion:
    """Motion of the facet after a crease, from that of the facet before it."""
    q = crease_rotation(angle, t)
    c = np.array([at.real, at.imag, 0.0])
    return Motion(m.r @ q, m.t + m.r @ (c - q @ c))


def _reach(angle: float) -> float:
    """Distance from the vertex to the edge of a gate's paper, an octagon of which the corners
    are at multiples of 45 degrees from the output."""
    half = math.pi / 8
    return RADIUS * math.cos(half) / math.cos((angle % (2 * half)) - half)


def _band_cuts(s: Spot, parent: complex) -> list[complex]:
    """Where the band between s and the gate it feeds leaves the paper of each."""
    d = s.at - parent
    u = d / abs(d)
    near = CENTRE if s.parent < 0 else RADIUS * _parent_size(s)
    far = 0.0 if isinstance(s.node, Literal) else RADIUS * s.size
    return [parent + near * u, s.at - far * u] if far else [parent + near * u]


def _parent_size(s: Spot) -> float:
    return s.size if isinstance(s.node, Literal) or s.parent < 0 else s.size / SHRINK


def panels_of(where: list[Spot]) -> list[Panel]:
    out = []
    # the width of the bands, measured along the edge of the paper they leave
    e = HALF / math.cos(math.pi / 8)
    e6 = HALF / math.cos(math.pi / 6)
    for i, s in enumerate([Spot(None, 0j, 0.0, 1.0, -2, 0)] + where, -1):
        if isinstance(s.node, Literal):
            continue
        op = "CENTRE" if i < 0 else s.node.op
        n, r, cut = (6, CENTRE, e6) if i < 0 else (8, RADIUS, e)
        corner = [r * cmath.exp(2j * math.pi * k / n) for k in range(n)]
        wires = [GATES[op][k][0] for k in INPUTS[op]] + ([0] if i >= 0 else [])
        edge = {round(360 * k / n, 6): c for k, c in enumerate(corner)}
        for a in wires:
            c = round(a * n / 360)
            for q in (corner[(c + 1) % n], corner[c - 1]):
                z = corner[c] + cut * (q - corner[c]) / abs(q - corner[c])
                edge[math.degrees(cmath.phase(z)) % 360] = z
        for a, _ in GATES[op]:
            if round(a, 6) not in edge:
                edge[a] = _reach(math.radians(a)) * cmath.exp(1j * math.radians(a))
        angles = [a for a, _ in GATES[op]]
        for k, (a, b) in enumerate(zip(angles, angles[1:] + [360])):
            pts = [edge[x] for x in sorted(edge) if a - 1e-6 <= x <= b + 1e-6]
            if b == 360:
                pts.append(edge[0.0])
            turn = s.size * cmath.exp(1j * s.out)
            out.append(Panel((s.at, *(s.at + turn * z for z in pts)), op, i, k))
    for i, s in enumerate(where):
        parent = 0j if s.parent < 0 else where[s.parent].at
        u = (s.at - parent) / abs(s.at - parent)
        size = _parent_size(s)
        a, *b = _band_cuts(s, parent)
        for sector, left in ((0, 1j), (1, -1j)):
            slope = cmath.exp(-1j * math.pi / 6 if s.parent < 0 else -1j * math.pi / 8)
            slope = slope if sector else slope.conjugate()
            first = a + (e6 if s.parent < 0 else e * size) * u * left * slope
            if b:
                last = [b[0], b[0] + e * s.size * u * left * slope_out(sector)]
            else:
                last = [s.at, s.at + HALF * s.size * u * left]
            pts = [a, last[0], last[1], first] if sector == 0 else [last[0], a, first, last[1]]
            out.append(Panel(tuple(pts), "BAND", i, sector))
    return out


def slope_out(sector: int) -> complex:
    a = math.pi / 8
    return cmath.exp(1j * (a if sector else -a))


def turn(copy: int) -> np.ndarray:
    a = 2 * math.pi * copy / COPIES + math.pi / 2
    return np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])


def _crossings(tri: np.ndarray, owner: np.ndarray) -> int:
    """Edges of a triangle passing through the inside of another one, of another panel."""
    lo, hi = tri.min(1), tri.max(1)
    apart = np.zeros((len(tri), len(tri)), bool)
    for k in range(3):
        apart |= lo[:, None, k] > hi[None, :, k] - 1e-9
    i, j = np.nonzero(~(apart | apart.T) & (owner[:, None] != owner[None]))
    a, e1, e2 = tri[j, 0], tri[j, 1] - tri[j, 0], tri[j, 2] - tri[j, 0]
    found = np.zeros(len(i), bool)
    for k in range(3):  # Moller-Trumbore
        o, d = tri[i, k], tri[i, (k + 1) % 3] - tri[i, k]
        h = np.cross(d, e2)
        det = (e1 * h).sum(1)
        ok = np.abs(det) > 1e-9
        f = np.where(ok, 1 / np.where(ok, det, 1), 0)
        u = f * ((o - a) * h).sum(1)
        q = np.cross(o - a, e1)
        v, t = f * (d * q).sum(1), f * (e2 * q).sum(1)
        found |= ok & (np.minimum.reduce([u, v, 1 - u - v, t, 1 - t]) > 1e-6)
    return int(found.sum())
