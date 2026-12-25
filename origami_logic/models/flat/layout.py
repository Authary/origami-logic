"""Lay out a gate tree as one crease pattern.

Every value travels downward. For each tree node:

    child value --(vertical wire)--> triangle twist --> two negated copies, down-left
    and down-right; the parent gate sits where the left child's down-right copy meets
    the right child's down-left copy, and its output goes down vertically.

Since the gate inputs arrive negated, a node computing op(A, B) uses the gate
DUAL[op] on (not A, not B). If no variable is repeated, each leaf is its own input
wire entering from the top edge. Otherwise every variable gets one input wire, also
from the top edge, and those used several times feed a *bus* above the circuit that
twists copy down to their leaves (see _staircase).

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

import itertools
import math
from dataclasses import dataclass, field

from ...errors import LayoutError
from ...logic.formula import Const, Expr, Op, Var
from . import gadgets as G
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
CLEAR = 4.0        # fan-out: height between a line and the gadgets of the stage below


def lat(c: float, y: float) -> complex:
    return complex(c * COL, y)


def plane(X: float, Y: float) -> complex:
    """Real point of the lattice point with s = X, k = Y."""
    return lat(X - Y, (X + Y) / 2)


@dataclass
class Placed:
    gadget: Gadget
    radius: float  # creases of the gadget are clipped to this disk


_route_ids = itertools.count()


@dataclass
class Wire:
    """A wire whose mountain runs from `start` to `end`; creases inside the disks
    `cuts` (gadget cores, given as (centre, radius)) are left to the gadgets."""
    start: complex
    end: complex
    cuts: tuple[tuple[complex, float], ...] = ()
    junk: bool = False
    # pieces of one routed wire (split at the intersectors where it takes the shift)
    # share a route number
    route: int = field(default_factory=lambda: next(_route_ids))
    _visible: tuple | None = field(default=None, init=False, repr=False, compare=False)

    def visible(self) -> list[tuple[complex, complex]]:
        """Pieces of the mountain line outside the cut disks."""
        # asked again and again while routing: kept until the wire changes
        key = (self.start, self.end, self.cuts)
        if self._visible is None or self._visible[0] != key:
            self._visible = (key, self._compute_visible())
        return self._visible[1]

    def _compute_visible(self) -> list[tuple[complex, complex]]:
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
    entry_shift: int = 0  # fan-out: extra columns left of the buses' entry twists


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
class Signal:
    """One routed wire, for drawing: the pieces of its mountain line (each running
    from gadget centre to gadget centre, or to the paper edge), the
    gadget its value comes from ("NOR", "NAND", "OR", "AND", or "input" for a value
    that comes from an input wire, through twists only) and whether it is junk
    (it ends at the paper edge without reaching a gate). The value travels along the
    pieces, or `backwards`."""
    pieces: list[tuple[complex, complex]]
    source: str | None
    junk: bool
    backwards: bool = False


@dataclass
class Layout:
    creases: list[Crease]
    paper: ConvexPaper
    inputs: list[tuple[Port, Expr]]  # input wire ends and the leaf (Var/Const) they carry
    output: Port
    gadgets: list[Placed]
    signals: list[Signal] = field(default_factory=list)


def layout(stages: list[Expr], fanout: bool = False) -> Layout:
    """Without `fanout`, `stages` is a single gate tree whose leaves are all
    distinct, each its own input wire. With `fanout`, each variable (or constant)
    has a single input wire, copied by twists to all its leaves; `stages[i]` for
    i < last computes the shared signal "@i" (used as a leaf by later stages) and the
    last stage is the output. All inputs enter from the top edge."""
    tree = stages[-1]
    if isinstance(tree, (Var, Const)):
        return _single_wire(tree)
    last = None
    # An input wire going up to the top edge can end up next to a copy going down
    # from a tap, both crossing the same bus with no room for two intersectors:
    # moving the entry twists sideways (entry_shift) changes where the input wires run.
    shifts = (0, 1, 2, 3) if fanout else (0,)
    for scale in (1.0, 1.5, 2.0, 3.0):
        for shift in shifts:
            prm = Params(7.0 * scale, 6.0 * scale, leaf_pad=2.0 * scale if fanout else 0.0,
                         entry_shift=shift)
            try:
                if fanout:
                    return _staircase([_layout(t, prm) for t in stages], prm)
                return _materialize(_layout(tree, prm))
            except LayoutError as err:
                last = err
    raise last


def _parts(sub: Sub, X0: int, Y0: int, root_twist: bool):
    """Gadgets and internal wires of a circuit translated by (X0, Y0) in the plane
    coordinates. With `root_twist` its output goes into a twist at the subtree
    origin (whose down-left copy is then junk)."""
    nodes, links = list(sub.nodes), list(sub.links)
    if root_twist:
        nodes.append(("TWIST", 0, 0))
        links.append((*sub.gate, 0, 0))
    gadgets, centres = [], {}
    for kind, X, Y in nodes:
        z = plane(X + X0, Y + Y0)
        if kind == "TWIST":
            g = G.triangle_twist().transformed(rotate=180, translate=z)
        else:
            g = G.ALL[kind]().transformed(translate=z)
        gadgets.append(Placed(g, _radius(kind)))
        centres[X, Y] = _radius(kind)
    wires = []
    for X1, Y1, X2, Y2 in links:
        a, b = plane(X1 + X0, Y1 + Y0), plane(X2 + X0, Y2 + Y0)
        wires.append(Wire(a, b, ((a, centres[X1, Y1]), (b, centres[X2, Y2]))))
    return nodes, gadgets, wires, centres


def _finish(wires: list[Wire], gadgets: list[Placed], paper: ConvexPaper, inputs,
            output: Port) -> Layout:
    _check_parallel(wires)
    creases = []
    for p in gadgets:
        creases += clip_to_disk(p.gadget.creases, p.gadget.center, p.radius)
    for w in wires:
        creases += wire_creases(w)
    signals = trace_signals(wires, gadgets, [p for p, _ in inputs], output)
    return Layout(creases, paper, inputs, output, gadgets, signals)


def trace_signals(wires: list[Wire], gadgets: list[Placed], inputs: list[Port],
                  output: Port) -> list[Signal]:
    """Where each routed wire's value comes from. A routed wire runs between two
    gadgets (gates or twists), or between a gadget and the paper edge; intersectors
    are crossed on the way. Values leave gates by their output port and twists by
    the two wires other than the one bringing their value, so the sources spread
    from the gate outputs and the input wires along the twists. A wire is junk
    when its value reaches neither a gate input nor the output."""
    routes: dict[int, list[Wire]] = {}
    for w in wires:
        routes.setdefault(w.route, []).append(w)
    nodes = {}  # gadget centre (rounded) -> gadget, for gates and twists
    for p in gadgets:
        if p.gadget.name in DUAL.values() or p.gadget.name == "TRI":
            c = p.gadget.center
            nodes[round(c.real, 6), round(c.imag, 6)] = p.gadget

    def node_at(z: complex):
        return nodes.get((round(z.real, 6), round(z.imag, 6)))

    ends = {}     # route -> (gadget or None at its start, at its end)
    touching: dict[int, list[int]] = {}  # id(gadget) -> routes touching it
    for r, ws in routes.items():
        a, b = node_at(ws[0].start), node_at(ws[-1].end)
        ends[r] = (a, b)
        for g in (a, b):
            if g is not None:
                touching.setdefault(id(g), []).append(r)

    def on_line(port: Port, ws: list[Wire]) -> bool:
        return any(abs(cross(w.end - w.start, port.point - w.start)) < 1e-6 * abs(w.end - w.start)
                   and -1e-6 <= dot(port.point - w.start, w.end - w.start) <= abs(w.end - w.start) ** 2
                   for w in ws)

    source: dict[int, str] = {}
    upstream: dict[int, object] = {}  # route -> the gadget its value comes from
    queue = []
    for r, ws in routes.items():
        a, b = ends[r]
        for g in (a, b):
            if g is not None and g.name != "TRI":
                out = g.port("out")
                if dot(out.direction, _far_end(ws, g.center) - g.center) > 0:
                    source[r], upstream[r] = g.name, g
                    queue.append(r)
        if a is None or b is None:
            if any(on_line(p, ws) for p in inputs):
                source[r], upstream[r] = "input", None
                queue.append(r)
    assigned = set()
    while queue:
        r = queue.pop()
        a, b = ends[r]
        down = b if upstream[r] is a else a
        if down is None or down.name != "TRI" or id(down) in assigned:
            continue
        assigned.add(id(down))
        for r2 in touching[id(down)]:
            if r2 != r and r2 not in source:
                source[r2], upstream[r2] = source[r], down
                queue.append(r2)
    def downstream(r):
        a, b = ends[r]
        return (b if upstream[r] is a else a) if r in upstream else None

    useful = {r for r in routes if on_line(output, routes[r])}
    useful |= {r for r in routes if (g := downstream(r)) is not None and g.name != "TRI"}
    changed = True
    while changed:  # through twists, back to the sources
        changed = False
        for r in routes:
            g = downstream(r)
            if r not in useful and g is not None and g.name == "TRI" and any(
                    r2 in useful for r2 in touching[id(g)] if upstream.get(r2) is g):
                useful.add(r)
                changed = True
    return [Signal([(w.start, w.end) for w in ws], source.get(r), r not in useful,
                   r in upstream and upstream[r] is not ends[r][0])
            for r, ws in routes.items()]


def _far_end(ws: list[Wire], c: complex) -> complex:
    """The end of a route farthest from c (to tell which way it leaves a gadget)."""
    return max((ws[0].start, ws[-1].end), key=lambda z: abs(z - c))


def _output_wire(sub: Sub, X0: int, Y0: int, centres, wires: list[Wire]):
    gx, gy = sub.gate
    out = plane(gx + X0, gy + Y0)
    bottom = out.imag - GATE_RADIUS["OR"] - TOP_MARGIN
    wires.append(Wire(out, complex(out.real, bottom - 1), ((out, centres[gx, gy]),)))
    return Port("out", complex(out.real, bottom + 0.4), -1j, "out"), bottom


def _materialize(sub: Sub) -> Layout:
    """One tree, each leaf its own input wire from the top edge. The root twist is
    not needed: the final gate output goes straight down."""
    _, gadgets, wires, centres = _parts(sub, 0, 0, False)
    output, bottom = _output_wire(sub, 0, 0, centres, wires)
    xs = [p.gadget.center.real for p in gadgets]
    top_y = sub.top + TOP_MARGIN
    inputs = []
    for X, Y, leaf in sub.leaves:
        z = plane(X, Y)  # its twist was added by Sub.with_root
        wires.append(Wire(complex(z.real, top_y + 1), z, ((z, TWIST_RADIUS),)))
        inputs.append((Port(_leaf_name(leaf), complex(z.real, top_y - 0.4), -1j, "in"), leaf))
    pad = 3.0
    paper = ConvexPaper.rectangle(min(xs) - pad, bottom, max(xs) + pad, top_y)
    # down-right junk first, so that down-left junk is the wire shifted at junk crossings
    for rays, d in ((sub.down_rays, unit(330)), (sub.left_rays, unit(210))):
        for X, Y, _ in rays:
            _route(plane(X, Y), d, TWIST_RADIUS, wires, gadgets, paper=paper)
    return _finish(wires, gadgets, paper, inputs, output)


def _single_wire(leaf: Expr) -> Layout:
    top, bottom = 3.0, -3.0
    creases = wire_creases(Wire(lat(0, top + 1), lat(0, bottom - 1)))  # no gadget at all
    paper = ConvexPaper.rectangle(-2.5 * COL, bottom, 2.5 * COL, top)
    return Layout(creases, paper, [(Port(_leaf_name(leaf), lat(0, top - 0.4), -1j, "in"), leaf)],
                  Port("out", lat(0, bottom + 0.4), -1j, "out"), [])


def _leaf_name(leaf: Expr) -> str:
    return leaf.name if isinstance(leaf, Var) else ("TRUE" if leaf.value else "FALSE")


# --- junk routing --------------------------------------------------------------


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
    rid = next(_route_ids)
    for _ in range(1000):
        t_end = _ray_exit(p, d, paper) if stop_x is None else (stop_x - p.real) / d.real
        # to the edge: also look a little beyond it, where the mountains cross outside
        # the paper but the valleys may still cross inside (refused just below)
        hit, t_hit = None, t_end + (4 * WIRE_SPACING if stop_x is None else -1e-6)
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
                wires.append(Wire(p, end, cuts + ((end, r_stop),), route=rid))
                return end
            wires.append(Wire(p, p + (t_end + 10) * d, cuts, junk=True, route=rid))  # clipped later
            return p
        x = p + t_hit * d
        rx = INTERSECTOR_RADIUS
        if paper is not None and stop_x is None and _edge_distance(x, paper) < rx + 1.0:
            raise LayoutError(f"no room for an intersector at {x:.2f} (paper edge)")
        _check_room(x, rx, [w for w in wires if w is not hit], gadgets)
        gx = _intersector_for(x, hit.end - hit.start, d)
        gadgets.append(Placed(gx, rx))
        wires.append(Wire(p, x, cuts + ((x, rx),), junk=stop_x is None, route=rid))
        out = gx.port("b_out")
        # continue on the shifted line, starting level with the intersector centre
        p = out.point - dot(out.point - x, d) * d
        cuts = ((x, rx),)
    raise LayoutError("wire routing did not terminate")


def _edge_distance(z: complex, paper: ConvexPaper) -> float:
    """Distance from z (inside) to the boundary of the paper (corners counter-clockwise)."""
    n = len(paper.corners)
    return min(cross(b - a, z - a) / abs(b - a)
               for a, b in ((paper.corners[i], paper.corners[(i + 1) % n]) for i in range(n)))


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

def _staircase(subs: list[Sub], prm: Params) -> Layout:
    """Lay out stages (see `layout`) with one input wire per variable.

    Signals travel on *buses*: wires running down-right (330 degrees), i.e. along
    lines of constant X, at height X - c/2 over column c. Where a bus meets the
    column of one of its leaves, a twist pointing up sends a copy straight down to
    the leaf and another one up-right; a twist pointing down a few lines further
    turns the latter back to 330 degrees. A bus starts at a twist (an entry twist for
    a variable, whose input comes straight down from the top edge, or the twist under
    a stage's output), so it carries the negated signal; each tap negates again, so
    leaves receive the signal itself and the trees need no rewriting. The spare
    output of each turn is a junk wire going straight up to the top edge. The last tap needs no turn: its
    up-right output is itself the junk wire (turned up only where it cannot get
    through), so a variable used once costs one twist on its bus.

    The buses of variables are stacked at the top, their entry twists left of every
    stage, each lower bus entering further right: an input wire only crosses the
    buses above it, and the down-left output of an entry twist (junk) reaches the
    left edge without crossing anything. A variable used once has no bus: its input
    comes straight down from the top edge to its leaf, crossing the buses. The
    stages are placed left to right, each below every line routed so far, which
    makes a staircase: stage i, below the buses that feed it, sends its output
    through a twist into the bus of "@i", which goes down-right over the later
    stages; its own junk rays going down-right run as further lines above that bus.
    Copies going down cross the lines below them, which take the shift at the
    intersectors. Everything is checked as it is routed; the stage is lowered when
    its lines come too close to the ones above."""
    n = len(subs)
    nodes = []
    offs, right = [], None  # column offset of each stage, placed left to right
    for i, sub in enumerate(subs):
        nd = sub.nodes + ([("TWIST", 0, 0)] if i < n - 1 else [])
        nodes.append(nd)
        lo = min(X - Y - _radius(k) / COL for k, X, Y in nd)
        hi = max(max(X - Y + _radius(k) / COL for k, X, Y in nd),
                 max(X - Y for X, Y, _ in sub.leaves) + prm.delta + 2)
        a = 0 if right is None else math.ceil(right - lo + 2 * prm.tau)
        offs.append(a)
        right = hi + a
    groups: dict[str, list[tuple[int, tuple[int, int]]]] = {}
    for i, sub in enumerate(subs):
        for j, (X, Y, leaf) in enumerate(sub.leaves):
            groups.setdefault(_leaf_name(leaf), []).append((X - Y + offs[i], (i, j)))
    for taps in groups.values():
        taps.sort()
    leaf_of = {name: subs[taps[0][1][0]].leaves[taps[0][1][1]][2] for name, taps in groups.items()}
    variables = sorted((nm for nm in groups if not nm.startswith("@")), key=lambda nm: groups[nm][-1][0])
    c_min = math.floor(min(min(X - Y - _radius(k) / COL for k, X, Y in nd) + a
                           for nd, a in zip(nodes, offs)))
    # entry twists of the variables' buses: left of every stage, each lower bus
    # entering further right, so that an input wire only crosses the buses above it
    # and an entry's junk reaches the left edge without crossing anything
    # A variable used once needs no bus: its input wire comes straight down from
    # the top edge to its leaf.
    direct = {nm for nm in variables if len(groups[nm]) == 1}
    variables = [nm for nm in variables if nm not in direct]
    step = 2 * prm.delta
    entry = {nm: c_min - 4 - prm.entry_shift - step * (len(variables) - 1 - k)
             for k, nm in enumerate(variables)}
    c_left = min([c_min - 6] + [e - 4 for e in entry.values()])
    # Wires going up drift right at each crossing, so routing uses a sheet wider on
    # the right (and, until the end, with no top or bottom); the final paper is cut
    # to the gadgets actually placed.
    wide = (math.ceil(right) + 600) * COL
    sketch = ConvexPaper.rectangle(c_left * COL, -1e6, wide, 1e6)

    W: list[Wire] = []
    Gs: list[Placed] = []
    floor: dict[int, float] = {}  # lowest line routed so far, per column
    copies: dict[tuple[int, int], int] = {}  # leaf (stage, index) -> index of its copy in W
    band_junk: list[tuple[complex, complex]] = []
    entry_junk: list[complex] = []  # down-left outputs of the entry twists
    bus_entries: list[tuple[str, complex]] = []  # entry twist of each variable's bus
    # input wires going straight down: (variable, start of their last, topmost piece)
    input_wires: list[tuple[str, complex]] = []
    highest = -math.inf

    def commit(prof):
        nonlocal highest
        for c, (lo, hi) in prof.items():
            floor[c] = min(floor.get(c, math.inf), lo)
            if c >= c_left:
                highest = max(highest, hi)

    def gap_to_floor(prof):
        return min((floor[c] - hi for c, (_, hi) in prof.items() if c in floor), default=math.inf)

    # input buses: each input comes straight down from the top edge into a twist,
    # whose down-right output is the bus (carrying the negated input)
    X = 0
    for name in variables:
        for _ in range(20):
            Wt, Gt = list(W), list(Gs)
            start = plane(X, X - entry[name])
            try:
                _check_room(start, TWIST_RADIUS, Wt, Gt)
                Gt.append(Placed(G.triangle_twist().transformed(rotate=180, translate=start),
                                 TWIST_RADIUS))
                bus, jt, cp = _route_bus(start, TWIST_RADIUS, groups[name], Wt, Gt, prm, sketch)
            except LayoutError:  # usually: too close to the buses above
                X -= 2
                continue
            prof = _profile(bus)
            gap = gap_to_floor(prof)
            if gap >= prm.sep:
                break
            X -= math.ceil(prm.sep - gap)
        else:
            raise LayoutError(f"cannot place the bus of {name} below the ones above")
        W, Gs = Wt, Gt
        copies.update(cp)
        band_junk += jt
        commit(prof)
        entry_junk.append(start)
        bus_entries.append((name, start))
        X -= prm.sep

    # stages, left to right, each below everything routed before it
    left_rays = []
    for i, sub in enumerate(subs):
        a, last = offs[i], i == n - 1
        # stage shifted by (a + t, t): column + a, height + a/2 + t
        t = math.inf
        for k, X, Y in nodes[i]:
            c, r = X - Y + a, _radius(k)
            h0 = (X + Y + a) / 2
            for cc in range(math.floor(c - (r + 1) / COL), math.ceil(c + (r + 1) / COL) + 1):
                if cc in floor:
                    t = min(t, floor[cc] - CLEAR - r - h0)
        t = math.floor(t) if t < math.inf else 0
        for _ in range(20):
            Wt, Gt = list(W), list(Gs)
            X0, Y0 = a + t, t
            _, g, w, centres = _parts(sub, X0, Y0, not last)
            Gt += g
            Wt += w
            for j, (X, Y, leaf) in enumerate(sub.leaves):  # copies end at their leaf
                if _leaf_name(leaf) not in direct:
                    z, old = plane(X + X0, Y + Y0), Wt[copies[i, j]]
                    Wt[copies[i, j]] = Wire(old.start, z, old.cuts + ((z, TWIST_RADIUS),),
                                           route=old.route)
            try:
                ins = [(_leaf_name(leaf), _route(plane(X + X0, Y + Y0), 1j, TWIST_RADIUS, Wt, Gt,
                                                 paper=sketch))
                       for X, Y, leaf in sub.leaves if _leaf_name(leaf) in direct]
                if last:
                    break
                first = len(Wt)
                for X, Y, _ in sub.down_rays:
                    _route(plane(X + X0, Y + Y0), unit(330), TWIST_RADIUS, Wt, Gt, paper=sketch)
                lines = Wt[first:]
                bus, jt, cp = _route_bus(plane(X0, Y0), TWIST_RADIUS, groups[f"@{i}"],
                                         Wt, Gt, prm, sketch)
            except LayoutError:
                t -= 2
                continue
            prof = _profile(lines + bus)
            gap = gap_to_floor(prof)
            if gap >= prm.sep:
                break
            t -= math.ceil(prm.sep - gap)
        else:
            raise LayoutError(f"cannot place stage {i} below the lines above it")
        W, Gs = Wt, Gt
        input_wires += ins
        left_rays += [plane(X + X0, Y + Y0) for X, Y, _ in sub.left_rays]
        if not last:
            left_rays.append(plane(X0, Y0))  # down-left copy of the root twist
            copies.update(cp)
            band_junk += jt
            commit(prof)
        else:
            output, bottom = _output_wire(sub, X0, Y0, centres, W)
            down_rays = [plane(X + X0, Y + Y0) for X, Y, _ in sub.down_rays]

    top = highest + TOP_MARGIN + 2
    for _ in range(10):
        try:
            W1, G1 = _route_junk(W, Gs, down_rays, left_rays + entry_junk, band_junk, prm,
                                 ConvexPaper.rectangle(c_left * COL, bottom, wide, top))
            # input wires of the buses, from the top edge down to their entry twist
            # (they cross the buses above, taking the shift)
            ends = []
            for name, z in bus_entries:
                ends.append((name, _route(z, 1j, TWIST_RADIUS, W1, G1,
                                          paper=ConvexPaper.rectangle(c_left * COL, bottom, wide, top))))
            break
        except LayoutError as err:  # usually: an intersector too close to the top edge
            last_err = err
            top += prm.sep
    else:
        raise last_err
    W, Gs = W1, G1
    inputs = [(Port(name, complex(p.real, top - 0.4), -1j, "in"), leaf_of[name])
              for name, p in sorted(input_wires + ends, key=lambda e: e[1].real)]
    x_right = max(g.gadget.center.real + g.radius for g in Gs) + 3.0
    if x_right > wide - 10:
        raise LayoutError("wires drift too far right")
    paper = ConvexPaper.rectangle(c_left * COL, bottom, x_right, top)
    return _finish(W, Gs, paper, inputs, output)


def _route_junk(W: list[Wire], Gs: list[Placed], down_rays, left_rays, band_junk,
                prm: Params, sheet: ConvexPaper) -> tuple[list[Wire], list[Placed]]:
    """Route every junk wire of the staircase to the edge of `sheet`."""
    W, Gs = list(W), list(Gs)
    # down-right junk first, so that down-left junk is the wire shifted at junk crossings
    for rays, d in ((down_rays, unit(330)), (left_rays, unit(210))):
        for z in rays:
            _route(z, d, TWIST_RADIUS, W, Gs, paper=sheet)
    for z, d in band_junk:
        if d == 1j:
            _route(z, d, TWIST_RADIUS, W, Gs, paper=sheet)
    # Spare output of the last tap of each bus: straight up-right if it gets through,
    # otherwise turned up by a twist a few columns on. Right to left, so that the
    # vertical junk of such a turn only crosses up-right junk routed after it.
    for z, d in sorted((j for j in band_junk if j[1] != 1j), key=lambda j: -j[0].real):
        Wt, Gt = list(W), list(Gs)
        try:
            _route(z, d, TWIST_RADIUS, Wt, Gt, paper=sheet)
        except LayoutError:
            Wt, Gt = list(W), list(Gs)
            p = _route(z, d, TWIST_RADIUS, Wt, Gt,
                       stop_x=z.real + prm.delta * COL, r_stop=TWIST_RADIUS)
            _check_room(p, TWIST_RADIUS, Wt[:-1], Gt)
            Gt.append(Placed(G.triangle_twist().transformed(rotate=180, translate=p),
                             TWIST_RADIUS))
            _route(p, unit(330), TWIST_RADIUS, Wt, Gt, paper=sheet)
            _route(p, 1j, TWIST_RADIUS, Wt, Gt, paper=sheet)
        W, Gs = Wt, Gt
    return W, Gs


def _route_bus(start: complex, r: float, taps: list[tuple[int, tuple[int, int]]],
               wires: list[Wire], gadgets: list[Placed], prm: Params, sketch: ConvexPaper):
    """Route a bus (see _staircase) from `start` (on a gadget of radius r) over
    the columns of `taps`. Each copy going down is left unfinished (very long),
    to be cut at its leaf when that stage is placed. Returns the bus's own wires
    (for the spacing check), its junk rays (routed later, see _route_junk) and
    {leaf key: index of its copy}."""
    d = unit(330)
    first = len(wires)
    copies = {}
    junk = []
    p = start
    for k, (c, key) in enumerate(taps):
        t = _route(p, d, r, wires, gadgets, stop_x=c * COL, r_stop=TWIST_RADIUS)
        _check_room(t, TWIST_RADIUS, wires[:-1], gadgets)
        gadgets.append(Placed(G.triangle_twist().transformed(translate=t), TWIST_RADIUS))
        wires.append(Wire(t, t - 1e5j, ((t, TWIST_RADIUS),)))  # copy going down to the leaf
        copies[key] = len(wires) - 1
        if k == len(taps) - 1:
            # last tap: no need to turn the bus back, its up-right output is junk
            junk.append((t, unit(30)))
            break
        p = _route(t, unit(30), TWIST_RADIUS, wires, gadgets,
                   stop_x=(c + prm.delta) * COL, r_stop=TWIST_RADIUS)
        _check_room(p, TWIST_RADIUS, wires[:-1], gadgets)
        gadgets.append(Placed(G.triangle_twist().transformed(rotate=180, translate=p),
                              TWIST_RADIUS))
        junk.append((p, 1j))
        r = TWIST_RADIUS
    own = set(copies.values())
    return [w for i, w in enumerate(wires[first:], first) if i not in own], junk, copies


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


# --- junk, for drawing -----------------------------------------------------------

class JunkMask:
    """Tells which creases (and gadgets) belong only to junk wires, for drawings that
    leave them out. A crease is junk when it lies on one of the three lattice lines
    of a junk wire, on no useful wire, and outside the core of the twist the junk
    leaves; or when it lies in an intersector where a junk wire takes the shift
    (the useful wire, if any, goes straight through and keeps its own creases).
    Intersectors where a useful wire takes the shift are kept whole."""

    def __init__(self, lay: Layout):
        self.lines: dict[tuple[int, int], list[tuple[float, float, bool]]] = {}
        for sig in lay.signals:
            for a, b in sig.pieces:
                self._add(a, b, sig.junk)
        shifted_junk = {}
        useful_ends = set()  # gadget centres touched by a useful wire
        for sig in lay.signals:
            for a, b in sig.pieces:
                shifted_junk[round(b.real, 6), round(b.imag, 6)] = sig.junk
                if not sig.junk:
                    useful_ends |= {(round(z.real, 6), round(z.imag, 6)) for z in (a, b)}
        self.hidden_x = []   # (centre, radius) of the intersectors and twists left out
        self.kept = []       # disks where nothing is left out
        for p in lay.gadgets:
            c = p.gadget.center
            if p.gadget.name == "X60":
                if shifted_junk.get((round(c.real, 6), round(c.imag, 6)), False):
                    self.hidden_x.append((c, p.radius))
                else:
                    self.kept.append((c, p.radius))
            elif p.gadget.name == "TRI" and (round(c.real, 6), round(c.imag, 6)) not in useful_ends:
                self.hidden_x.append((c, p.radius))  # a twist between junk wires only
            else:
                self.kept.append((c, 1.0 + 1e-6))  # the twist/gate core triangle
        self._grid_x = self._grid(self.hidden_x)
        self._grid_k = self._grid(self.kept)

    CELL = 6.0

    def _grid(self, disks):
        g: dict[tuple[int, int], list[tuple[complex, float]]] = {}
        for c, r in disks:
            for i in range(math.floor((c.real - r) / self.CELL), math.floor((c.real + r) / self.CELL) + 1):
                for j in range(math.floor((c.imag - r) / self.CELL), math.floor((c.imag + r) / self.CELL) + 1):
                    g.setdefault((i, j), []).append((c, r))
        return g

    def _in(self, grid, z: complex) -> bool:
        cell = (math.floor(z.real / self.CELL), math.floor(z.imag / self.CELL))
        return any(abs(z - c) < r for c, r in grid.get(cell, ()))

    @staticmethod
    def _key(d: complex) -> tuple[int, complex]:
        ang = round(math.degrees(math.atan2(d.imag, d.real))) % 180
        return ang, unit(ang)

    def _add(self, a: complex, b: complex, junk: bool) -> None:
        if abs(b - a) < 1e-9:
            return
        ang, d = self._key(b - a)
        t0, t1 = sorted((dot(a, d), dot(b, d)))
        k0 = round(cross(d, a) / WIRE_SPACING)
        for k in (k0 - 1, k0, k0 + 1):
            self.lines.setdefault((ang, k), []).append((t0, t1, junk))

    def on_junk(self, a: complex, b: complex) -> bool:
        """Is the crease a-b (a piece of the drawn arrangement) junk only?"""
        m = (a + b) / 2
        if self._in(self._grid_k, m):
            return False
        useful = junk = False
        if abs(b - a) > 1e-9:
            ang, d = self._key(b - a)
            off = cross(d, m) / WIRE_SPACING
            if abs(off - round(off)) < 1e-4:
                t = dot(m, d)
                for t0, t1, j in self.lines.get((ang, round(off)), ()):
                    if t0 - 1e-6 <= t <= t1 + 1e-6:
                        useful |= not j
                        junk |= j
        if useful:
            return False
        return junk or self._in(self._grid_x, m)

    def gadget_is_junk(self, center: complex) -> bool:
        return any(abs(center - c) < 1e-9 for c, _ in self.hidden_x)
