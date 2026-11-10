"""Lay out a gate tree as one crease pattern.

Every value travels downward. For each tree node:

    child value --(vertical wire)--> triangle twist --> two negated copies, down-left
    and down-right; the parent gate sits where the left child's down-right copy meets
    the right child's down-left copy, and its output goes down vertically.

Since the gate inputs arrive negated, a node computing op(A, B) uses the gate
DUAL[op] on (not A, not B). If no variable is repeated, each leaf is its own input
wire entering from the top edge. Otherwise every variable gets one input wire, a
*bus* above the circuit that twists copy down to its leaves (see _fan_out).

The unused copy made by each twist is a *junk* wire, sent to the paper edge.
Placement uses the lattice coordinates X = s = y + c/2 and Y = k = y - c/2 (c is
the column): down-right wires keep X, down-left wires keep Y, vertical wires keep
X - Y. Relative to its root twist a subtree occupies the quadrant X, Y >= 0, its
left child sits straight "above" the gate (same X) and its right child straight to
the "right" (same Y). Junk rays from left children then run in -X, from right
children in -Y, and if the two diagonals are long enough they cross only wires,
inside the rectangle between the children and the gate.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import gadgets as G
from .formula import Const, Expr, Op, Var
from .geometry import SQRT3, WIRE_SPACING, ConvexPaper, cross, dot, unit
from .pattern import MOUNTAIN, VALLEY, Crease, Gadget, Port

COL = SQRT3 / 2  # real width of one lattice column

# gate placed for op(A, B) when it receives (not A, not B)
DUAL = {"AND": "NOR", "OR": "NAND", "NAND": "OR", "NOR": "AND"}
GATE_RADIUS = {"NOR": 1.3, "NAND": 1.3, "OR": 2.3, "AND": 2.3}
TWIST_RADIUS = 1.3
INTERSECTOR_RADIUS = 2.3
MARGIN = 1.0       # extra clearance (real units) between unrelated parts
TOP_MARGIN = 2.0   # length of free wire between the top/bottom edges and the gadgets


def lat(c: float, y: float) -> complex:
    return complex(c * COL, y)


def plane(X: float, Y: float) -> complex:
    """Real point of the lattice point with s = X, k = Y."""
    return lat(X - Y, (X + Y) / 2)


@dataclass
class Placed:
    gadget: Gadget
    radius: float  # creases of the gadget are clipped to this disk


@dataclass
class Wire:
    """A wire whose mountain runs from `start` to `end`; creases inside the disks
    `cuts` (gadget cores, given as (centre, radius)) are left to the gadgets."""
    start: complex
    end: complex
    cuts: tuple[tuple[complex, float], ...] = ()
    junk: bool = False

    def visible(self) -> list[tuple[complex, complex]]:
        """Pieces of the mountain line outside the cut disks."""
        pieces = [(self.start, self.end)]
        for c, r in self.cuts:
            new = []
            for a, b in pieces:
                for t0, t1 in _minus_disk(a, b, c, r):
                    new.append((a + t0 * (b - a), a + t1 * (b - a)))
            pieces = new
        return pieces


def _radius(kind: str) -> float:
    return TWIST_RADIUS if kind == "TWIST" else GATE_RADIUS[kind]


@dataclass
class Sub:
    """A subtree in (X, Y) coordinates relative to its root twist at (0, 0); the root
    twist itself is not in `nodes`."""
    nodes: list[tuple[str, float, float]] = field(default_factory=list)  # (kind, X, Y)
    links: list[tuple[float, float, float, float]] = field(default_factory=list)
    leaves: list[tuple[float, float, Expr]] = field(default_factory=list)
    gate: tuple[float, float] | None = None  # gate feeding the root twist
    # junk rays: [X_source, Y_source, predicted line] (Y for left rays, X for down rays)
    left_rays: list[list[float]] = field(default_factory=list)
    down_rays: list[list[float]] = field(default_factory=list)
    lo: float = 0.0  # column extent relative to the root twist
    hi: float = 0.0
    top: float = 0.0  # highest real y relative to the root twist

    def moved(self, dX: float, dY: float, keep_root: bool = False) -> "Sub":
        """Translate; with keep_root the root twist stays put (its drop gets longer)."""
        return Sub([(k, X + dX, Y + dY) for k, X, Y in self.nodes],
                   [(a + dX, b + dY, c + dX, d + dY) for a, b, c, d in self.links],
                   [(X + dX, Y + dY, e) for X, Y, e in self.leaves],
                   None if self.gate is None else (self.gate[0] + dX, self.gate[1] + dY),
                   [[x + dX, y + dY, l + dY] for x, y, l in self.left_rays],
                   [[x + dX, y + dY, l + dX] for x, y, l in self.down_rays],
                   self.lo + (0 if keep_root else dX - dY),
                   self.hi + (0 if keep_root else dX - dY),
                   self.top + (dX + dY) / 2)

    def raised(self, d: float) -> "Sub":
        """Lengthen the vertical drop between the root gate and the root twist by d."""
        return self.moved(d, d, keep_root=True)

    def with_root(self, X: float, Y: float) -> "Sub":
        """Translate so the root twist lands on (X, Y), and add it explicitly."""
        s = self.moved(X, Y)
        s.nodes.append(("TWIST", X, Y))
        if s.gate is not None:
            s.links.append((*s.gate, X, Y))
        return s


@dataclass
class Params:
    tau: float = 7.0     # spacing between parallel junk rays and clearances
    tau_g: float = 6.0   # distance from a gadget to the nearest intersector on its wire
    leaf_pad: float = 0.0  # extra columns on each side of a leaf (room for fan-out wires)
    delta: int = 4       # fan-out: length of the up-right step after each tap
    sep: float = 6.0     # fan-out: vertical distance between buses


def _layout(e: Expr, prm: Params) -> Sub:
    if isinstance(e, (Var, Const)):
        w = max(TWIST_RADIUS / COL, 1.0) + MARGIN / COL / 2 + prm.leaf_pad
        return Sub(leaves=[(0, 0, e)], lo=-w, hi=w, top=TWIST_RADIUS)
    assert isinstance(e, Op)
    gate = DUAL[e.op]
    rg = GATE_RADIUS[gate]
    L, R = _layout(e.left, prm), _layout(e.right, prm)
    n_l = len(L.down_rays)
    # R's left rays cross L's down rays and the L->gate wire, drifting one line toward
    # the gate each time; L's down rays cross only the R->gate wire. Keep both clear.
    if R.left_rays:
        need = prm.tau_g + n_l + 1 - min(r[2] for r in R.left_rays)
        if need > 0:
            R = R.raised(math.ceil(need))
    if L.down_rays:
        need = prm.tau_g + 1 - min(r[2] for r in L.down_rays)
        if need > 0:
            L = L.raised(math.ceil(need))
    dmin = math.ceil(TWIST_RADIUS + rg + MARGIN)
    half = (rg + MARGIN) / COL
    dl = max(dmin, math.ceil(L.hi + half),
             math.ceil(max((r[2] for r in R.left_rays), default=0) + prm.tau))
    dr = max(dmin, math.ceil(half - R.lo),
             math.ceil(max((r[2] for r in L.down_rays), default=0) + prm.tau))
    L, R = L.with_root(0, dl), R.with_root(dr, 0)
    h = math.ceil(rg + TWIST_RADIUS + MARGIN)
    sub = Sub(
        nodes=L.nodes + R.nodes + [(gate, 0, 0)],
        links=L.links + R.links + [(0, dl, 0, 0), (dr, 0, 0, 0)],
        leaves=L.leaves + R.leaves,
        gate=(0, 0),
        left_rays=L.left_rays + [[0, dl, dl]] + [[x, y, l - n_l - 1] for x, y, l in R.left_rays],
        down_rays=R.down_rays + [[dr, 0, dr]] + [[x, y, l - 1] for x, y, l in L.down_rays],
        lo=min(L.lo, -half), hi=max(R.hi, half),
        top=max(L.top, R.top, rg),
    )
    return sub.moved(h, h)  # root twist h below the gate


@dataclass
class Layout:
    creases: list[Crease]
    paper: ConvexPaper
    inputs: list[tuple[Port, Expr]]  # input wire ends and the leaf (Var/Const) they carry
    output: Port
    gadgets: list[Placed]


def layout(tree: Expr, fanout: bool = False) -> Layout:
    """With `fanout`, each variable (or constant) has a single input wire, copied by
    twists to all its leaves; the leaves then receive the *negated* value."""
    if isinstance(tree, (Var, Const)):
        return _single_wire(tree)
    last = None
    for scale in (1.0, 1.5, 2.0, 3.0):
        prm = Params(7.0 * scale, 6.0 * scale, leaf_pad=2.0 * scale if fanout else 0.0)
        try:
            return _materialize(_layout(tree, prm), prm, fanout)
        except LayoutError as err:
            last = err
    raise last


def _materialize(sub: Sub, prm: Params, fanout: bool) -> Layout:
    # the root twist is not needed: the final gate output goes straight down
    gadgets = []
    centres = {}
    for kind, X, Y in sub.nodes:
        z = plane(X, Y)
        if kind == "TWIST":
            g = G.triangle_twist().transformed(rotate=180, translate=z)
        else:
            g = G.ALL[kind]().transformed(translate=z)
        gadgets.append(Placed(g, _radius(kind)))
        centres[X, Y] = _radius(kind)
    wires = []
    for X1, Y1, X2, Y2 in sub.links:
        a, b = plane(X1, Y1), plane(X2, Y2)
        wires.append(Wire(a, b, ((a, centres[X1, Y1]), (b, centres[X2, Y2]))))
    gx, gy = sub.gate
    out = plane(gx, gy)
    bottom = out.imag - GATE_RADIUS["OR"] - TOP_MARGIN
    wires.append(Wire(out, complex(out.real, bottom - 1), ((out, centres[gx, gy]),)))
    output = Port("out", complex(out.real, bottom + 0.4), -1j, "out")
    xs = [p.gadget.center.real for p in gadgets]
    leaves = [(plane(X, Y), leaf) for X, Y, leaf in sub.leaves]  # twists added by with_root
    pad = 3.0
    if fanout:
        inputs, paper, band_junk = _fan_out(leaves, sub.top, bottom, xs, wires, gadgets, prm)
    else:
        top_y = sub.top + TOP_MARGIN
        inputs, band_junk = [], []
        for z, leaf in leaves:
            wires.append(Wire(complex(z.real, top_y + 1), z, ((z, TWIST_RADIUS),)))
            inputs.append((Port(_leaf_name(leaf), complex(z.real, top_y - 0.4), -1j, "in"), leaf))
        paper = ConvexPaper.rectangle(min(xs) - pad, bottom, max(xs) + pad, top_y)
    # down-right junk first, so that down-left junk is the wire shifted at junk crossings
    for rays, d in ((sub.down_rays, unit(330)), (sub.left_rays, unit(210))):
        for X, Y, _ in rays:
            _route(plane(X, Y), d, TWIST_RADIUS, wires, gadgets, paper=paper)
    for z, d in band_junk:
        _route(z, d, TWIST_RADIUS, wires, gadgets, paper=paper)
    _check_parallel(wires)
    creases = []
    for p in gadgets:
        creases += clip_to_disk(p.gadget.creases, p.gadget.center, p.radius)
    for w in wires:
        creases += wire_creases(w)
    return Layout(creases, paper, inputs, output, gadgets)


def _single_wire(leaf: Expr) -> Layout:
    top, bottom = 3.0, -3.0
    creases = wire_creases(Wire(lat(0, top + 1), lat(0, bottom - 1)))  # no gadget at all
    paper = ConvexPaper.rectangle(-2.5 * COL, bottom, 2.5 * COL, top)
    return Layout(creases, paper, [(Port(_leaf_name(leaf), lat(0, top - 0.4), -1j, "in"), leaf)],
                  Port("out", lat(0, bottom + 0.4), -1j, "out"), [])


def _leaf_name(leaf: Expr) -> str:
    return leaf.name if isinstance(leaf, Var) else ("TRUE" if leaf.value else "FALSE")


# --- junk routing --------------------------------------------------------------


class LayoutError(RuntimeError):
    pass


def _ray_exit(p: complex, d: complex, paper: ConvexPaper) -> float:
    """Distance along the ray p + t d to the paper boundary (p inside the paper)."""
    best = math.inf
    n = len(paper.corners)
    for i in range(n):
        a, b = paper.corners[i], paper.corners[(i + 1) % n]
        e = b - a
        den = cross(d, e)
        if abs(den) < 1e-12:
            continue
        t = cross(a - p, e) / den
        u = cross(a - p, d) / den
        if t > 1e-9 and -1e-9 <= u <= 1 + 1e-9:
            best = min(best, t)
    return best


def _ray_disk(p: complex, d: complex, c: complex, r: float) -> float | None:
    b = dot(d, p - c)
    cc = dot(p - c, p - c) - r * r
    disc = b * b - cc
    if disc < 0:
        return None
    t = -b - math.sqrt(disc)
    return t if t > 1e-9 else None


def _seg_dist(z: complex, a: complex, b: complex) -> float:
    d = b - a
    t = max(0.0, min(1.0, dot(z - a, d) / dot(d, d)))
    return abs(z - (a + t * d))


def _intersector_for(center: complex, straight_dir: complex, travel: complex) -> Gadget:
    """Intersector centred on the crossing, with wire `a` along `straight_dir` and the
    junk wire `b` entering along `travel` (it leaves shifted by one lattice line)."""
    raw = G.intersector60()
    for reflect in (False, True):
        for k in range(12):
            g = raw.transformed(rotate=30 * k, reflect=reflect)
            b_in, a_in = g.port("b_in"), g.port("a_in")
            if abs(b_in.direction - travel) < 1e-9 and abs(cross(a_in.direction, straight_dir)) < 1e-9:
                return g.transformed(translate=center)
    raise LayoutError("no intersector orientation fits")


def _route(start: complex, d: complex, r_start: float, wires: list[Wire],
           gadgets: list[Placed], *, paper: ConvexPaper | None = None,
           stop_x: float | None = None, r_stop: float = 0.0) -> complex:
    """Run a wire from `start` along `d`, inserting an intersector at every wire it
    crosses; this wire is the one that gets shifted. Without `stop_x` it is a junk
    wire running to the edge of `paper`; with it, the wire stops at real abscissa
    `stop_x` (on a gadget of radius `r_stop`) and the end point is returned."""
    p, cuts = start, ((start, r_start),)
    for _ in range(1000):
        t_end = _ray_exit(p, d, paper) if stop_x is None else (stop_x - p.real) / d.real
        hit, t_hit = None, t_end - (0 if stop_x is None else 1e-6)
        for w in wires:
            for a, b in w.visible():
                e = b - a
                den = cross(d, e)
                if abs(den) < 1e-12:
                    continue
                t = cross(a - p, e) / den
                u = cross(a - p, d) / den
                if 1e-6 < t < t_hit and -1e-9 <= u <= 1 + 1e-9:
                    hit, t_hit = w, t
        for g in gadgets:
            if g.gadget.center == p or any(abs(g.gadget.center - c) < 1e-9 for c, _ in cuts):
                continue
            t = _ray_disk(p, d, g.gadget.center, g.radius + WIRE_SPACING)
            if t is not None and t < t_hit:
                raise LayoutError(f"wire from {start:.2f} runs into the {g.gadget.name} "
                                  f"at {g.gadget.center:.2f}")
        if hit is None:
            if stop_x is not None:
                end = p + t_end * d
                wires.append(Wire(p, end, cuts + ((end, r_stop),)))
                return end
            wires.append(Wire(p, p + (t_end + 10) * d, cuts, junk=True))  # clipped later
            return p
        x = p + t_hit * d
        rx = INTERSECTOR_RADIUS
        _check_room(x, rx, [w for w in wires if w is not hit], gadgets)
        gx = _intersector_for(x, hit.end - hit.start, d)
        gadgets.append(Placed(gx, rx))
        wires.append(Wire(p, x, cuts + ((x, rx),), junk=stop_x is None))
        out = gx.port("b_out")
        # continue on the shifted line, starting level with the intersector centre
        p = out.point - dot(out.point - x, d) * d
        cuts = ((x, rx),)
    raise LayoutError("wire routing did not terminate")


def _check_room(z: complex, r: float, wires: list[Wire], gadgets: list[Placed]) -> None:
    """A gadget of radius r at z must keep clear of other gadgets and wires."""
    for g in gadgets:
        if abs(g.gadget.center - z) < r + g.radius + 0.3:
            raise LayoutError(f"no room for a gadget at {z:.2f} (near {g.gadget.name})")
    for w in wires:
        if any(_seg_dist(z, a, b) < r + WIRE_SPACING + 0.3 for a, b in w.visible()):
            raise LayoutError(f"no room for a gadget at {z:.2f} (wires too close)")


def _check_parallel(wires: list[Wire]) -> None:
    """Parallel wires must be at least three lattice lines apart where they overlap."""
    pieces = [(a, b) for w in wires for a, b in w.visible() if abs(b - a) > 1e-9]
    for i, (a, b) in enumerate(pieces):
        d = (b - a) / abs(b - a)
        for c, e in pieces[i + 1:]:
            if abs(cross(d, e - c)) > 1e-6 * abs(e - c):
                continue
            if abs(cross(d, c - a)) > 3 * WIRE_SPACING - 1e-6:
                continue
            t = sorted((dot(c - a, d), dot(e - a, d)))
            if min(t[1], abs(b - a)) - max(t[0], 0.0) > 1e-6:
                raise LayoutError(f"parallel wires too close near {c:.2f}")


# --- fan-out -------------------------------------------------------------------

def _fan_out(leaves: list[tuple[complex, Expr]], circuit_top: float, bottom: float,
             xs: list[float], wires: list[Wire], gadgets: list[Placed], prm: Params):
    """One input wire per variable. It enters from the left edge as a *bus* running
    down-right (330 degrees) above the circuit. Where the bus meets the column of a
    leaf of its variable, a twist pointing up sends a copy straight down to the
    leaf, and another one up-right; a twist pointing down a few lines further turns
    the latter back to 330 degrees. Each twist negates, so leaves receive the
    negated value and the bus keeps the original. The spare outputs (up at each
    turn, up-right after the last tap) are junk wires sent to the top edge.

    Buses are stacked, the one ending leftmost on top, so that the junk leaving the
    end of a bus never meets a bus above it. Copies going down cross the buses
    below, which take the shift at the intersectors.

    Returns the input ports, the paper, and the junk rays still to route."""
    groups: dict[str, list[tuple[int, complex, Expr]]] = {}
    for z, leaf in leaves:
        groups.setdefault(_leaf_name(leaf), []).append((round(z.real / COL), z, leaf))
    for taps in groups.values():
        taps.sort(key=lambda t: t[0])
    names = sorted(groups, key=lambda n: groups[n][-1][0])
    cols = [c for taps in groups.values() for c, _, _ in taps]
    c_left = math.floor(min(min(cols), min(xs) / COL)) - 6
    c_right = math.ceil(max(max(cols) + prm.delta, max(xs) / COL)) + 4
    clear = circuit_top + 4.0  # lowest height a bus may reach
    # bus line X (it keeps X) is at height X - c/2 over column c
    base = math.ceil(clear + max(cols) / 2) + 1
    for _ in range(20):
        W, Gs = list(wires), list(gadgets)
        floor: dict[int, float] = {}
        ports, junk, lowest, highest = [], [], math.inf, -math.inf
        X = base + (len(names) - 1) * prm.sep
        for name in names:
            for _ in range(20):
                Wt, Gt = list(W), list(Gs)
                try:
                    port, bus, jt = _route_bus(name, groups[name], X, c_left, Wt, Gt, prm)
                except LayoutError:  # usually: too close to the buses above
                    X -= 2
                    continue
                prof = _profile(bus)
                gap = min((floor[c] - hi for c, (_, hi) in prof.items() if c in floor),
                          default=math.inf)
                if gap >= prm.sep:
                    break
                X -= math.ceil(prm.sep - gap)
            else:
                raise LayoutError(f"cannot place the bus of {name} below the ones above")
            W, Gs = Wt, Gt
            ports.append((port, groups[name][0][2]))
            junk += jt
            for c, (lo, hi) in prof.items():
                floor[c] = min(floor.get(c, math.inf), lo)
                if c >= c_left:
                    lowest, highest = min(lowest, lo), max(highest, hi)
            X -= prm.sep
        if lowest >= clear:
            break
        base += math.ceil(clear - lowest)
    else:
        raise LayoutError("cannot fit the fan-out above the circuit")
    wires[:], gadgets[:] = W, Gs
    paper = ConvexPaper.rectangle(c_left * COL, bottom, c_right * COL, highest + TOP_MARGIN + 2)
    return ports, paper, junk


def _route_bus(name: str, taps: list[tuple[int, complex, Expr]], X: int, c_left: int,
               wires: list[Wire], gadgets: list[Placed], prm: Params):
    """Route one bus on lattice line X (see _fan_out); returns its input port, its
    own wires (for the spacing check) and its junk rays."""
    d = unit(330)
    start = plane(X, X - (c_left - 2))  # outside the paper, clipped later
    first = len(wires)
    copies = set()
    junk = []
    p, r = start, 0.0
    for k, (c, z, _) in enumerate(taps):
        t = _route(p, d, r, wires, gadgets, stop_x=c * COL, r_stop=TWIST_RADIUS)
        _check_room(t, TWIST_RADIUS, wires[:-1], gadgets)
        gadgets.append(Placed(G.triangle_twist().transformed(translate=t), TWIST_RADIUS))
        wires.append(Wire(t, z, ((t, TWIST_RADIUS), (z, TWIST_RADIUS))))  # copy to the leaf
        copies.add(id(wires[-1]))
        if k == len(taps) - 1:
            junk.append((t, unit(30)))
            break
        p = _route(t, unit(30), TWIST_RADIUS, wires, gadgets,
                   stop_x=(c + prm.delta) * COL, r_stop=TWIST_RADIUS)
        _check_room(p, TWIST_RADIUS, wires[:-1], gadgets)
        gadgets.append(Placed(G.triangle_twist().transformed(rotate=180, translate=p),
                              TWIST_RADIUS))
        junk.append((p, 1j))
        r = TWIST_RADIUS
    x_port = c_left * COL + 1.0  # both valleys of the port inside the paper
    port = Port(name, start + (x_port - start.real) / d.real * d, d, "in")
    return port, [w for w in wires[first:] if id(w) not in copies], junk


def _profile(ws: list[Wire]) -> dict[int, tuple[float, float]]:
    """Lowest and highest height of the wires over each integer column."""
    prof: dict[int, tuple[float, float]] = {}
    for w in ws:
        a, b = w.start, w.end
        if abs(b.real - a.real) < 1e-9:
            continue
        lo, hi = sorted((a.real / COL, b.real / COL))
        for c in range(math.ceil(lo - 1e-9), math.floor(hi + 1e-9) + 1):
            y = a.imag + (c * COL - a.real) * (b.imag - a.imag) / (b.real - a.real)
            mn, mx = prof.get(c, (y, y))
            prof[c] = (min(mn, y), max(mx, y))
    return prof


# --- crease generation -------------------------------------------------------

def _segment_disk(a: complex, b: complex, c: complex, r: float) -> tuple[float, float] | None:
    """Parameter interval [t0, t1] of segment a + t(b - a) inside the disk (c, r)."""
    d = b - a
    A = dot(d, d)
    B = 2 * dot(d, a - c)
    C = dot(a - c, a - c) - r * r
    disc = B * B - 4 * A * C
    if disc <= 0:
        return None
    s = math.sqrt(disc)
    t0, t1 = (-B - s) / (2 * A), (-B + s) / (2 * A)
    t0, t1 = max(t0, 0.0), min(t1, 1.0)
    return (t0, t1) if t1 > t0 else None


def clip_to_disk(creases: list[Crease], c: complex, r: float) -> list[Crease]:
    out = []
    for cr in creases:
        iv = _segment_disk(cr.a, cr.b, c, r)
        if iv:
            d = cr.b - cr.a
            out.append(Crease(cr.a + iv[0] * d, cr.a + iv[1] * d, cr.mv, cr.optional))
    return out


def _minus_disk(a: complex, b: complex, c: complex, r: float) -> list[tuple[float, float]]:
    iv = _segment_disk(a, b, c, r) if r > 0 else None
    if not iv:
        return [(0.0, 1.0)]
    return [p for p in ((0.0, iv[0]), (iv[1], 1.0)) if p[1] - p[0] > 1e-9]


def wire_creases(w: Wire) -> list[Crease]:
    """Mountain on the line start->end, optional valleys on the neighbouring lattice
    lines, all with the cut disks removed."""
    d = (w.end - w.start) / abs(w.end - w.start)
    n = d * 1j
    out = []
    for k in (-1, 0, 1):
        a, b = w.start + k * WIRE_SPACING * n, w.end + k * WIRE_SPACING * n
        for pa, pb in Wire(a, b, w.cuts).visible():
            out.append(Crease(pa, pb, MOUNTAIN, False) if k == 0 else Crease(pa, pb, VALLEY, True))
    return out
