"""Gadgets of Hull & Zakharevich, "Flat origami is Turing complete" (arXiv:2309.07932),
transcribed from the TikZ source of the paper (figures 4, 5, 7, 8, 10, 11, 15, 16, 17).

Canonical frame: the triangular lattice whose lines run at 30, 90 and 150 degrees,
spaced sqrt(3)/2 apart, with a lattice vertex at the origin. Logic gates, twists and
the eater have their three ports on the lines through the origin at 30, 150, 270
degrees. Wire creases are long (`REACH`) and get clipped to the paper / trimmed by
the layout code.
"""

from __future__ import annotations

from .geometry import SQRT3, polar, unit
from .pattern import MOUNTAIN, VALLEY, Crease, Gadget, Port

REACH = 6.0
S3 = SQRT3 / 3

M = lambda a, b: Crease(a, b, MOUNTAIN, False)    # mandatory mountain
V = lambda a, b: Crease(a, b, VALLEY, False)      # mandatory valley
Mo = lambda a, b: Crease(a, b, MOUNTAIN, True)    # optional mountain
Vo = lambda a, b: Crease(a, b, VALLEY, True)      # optional valley


def ray(a: complex, deg: float, length: float = REACH) -> tuple[complex, complex]:
    return a, a + polar(deg, length)


def _gate_ports() -> list[Port]:
    return [Port("in_left", polar(150, 2.5), unit(-30), "in"),
            Port("in_right", polar(30, 2.5), unit(210), "in"),
            Port("out", polar(270, 2.5), unit(270), "out")]


def _bidirectional_triangle_twist() -> list[Crease]:
    """Shared base of the NOR/NAND gates, the eater and the triangle twist:
    triangle (30:1)(150:1)(0,-1) with mountains out of its corners and optional
    valleys parallel to them."""
    A, B, C = polar(30), polar(150), polar(270)
    cs = [M(*ray(A, 30)), M(*ray(B, 150)), M(*ray(C, 270)),
          M(A, B), M(B, C), M(C, A)]
    for p, d1, d2 in ((A, 270, 150), (B, 30, 270), (C, 30, 150)):
        cs += [Vo(*ray(p, d1)), Vo(*ray(p, d2))]
    return cs


def _wire_triple() -> list[Crease]:
    """OR/AND base: the three wires meet at the origin (no mandatory triangle)."""
    A, B, C = polar(30), polar(150), polar(270)
    cs = [M(*ray(0j, 30)), M(*ray(0j, 150)), M(*ray(0j, 270))]
    for p, d1, d2 in ((A, 270, 150), (B, 30, 270), (C, 30, 150)):
        cs += [Vo(*ray(p, d1)), Vo(*ray(p, d2))]
    return cs


def nor_gate() -> Gadget:  # Figure 4
    O = 0j
    cs = _bidirectional_triangle_twist() + [
        Vo(O, polar(30)), Vo(O, polar(150)), Vo(O, polar(270)),
        Vo(polar(60, S3), 1j), Vo(O, polar(120, S3)), Vo(O, polar(-120, S3)),
        Vo(complex(-S3, 0), polar(-150)),
        Mo(polar(120, S3), 1j), Mo(O, polar(60, S3)), Mo(O, complex(-S3, 0)),
        Mo(polar(-150), polar(-120, S3)),
    ]
    return Gadget("NOR", cs, _gate_ports())


def nand_gate() -> Gadget:  # Figure 5
    O = 0j
    cs = _bidirectional_triangle_twist() + [
        Vo(O, polar(30)), Vo(O, polar(150)), Vo(O, polar(270)),
        Vo(polar(120, S3), 1j), Vo(O, polar(60, S3)), Vo(O, polar(-60, S3)),
        Vo(complex(S3, 0), polar(-30)),
        Mo(polar(60, S3), 1j), Mo(O, polar(120, S3)), Mo(O, complex(S3, 0)),
        Mo(polar(-30), polar(-60, S3)),
    ]
    return Gadget("NAND", cs, _gate_ports())


def or_gate() -> Gadget:  # Figure 7
    O = 0j
    cs = _wire_triple() + [
        Vo(O, 1j), Vo(O, polar(-30)), Vo(polar(30, 0.5), polar(-30)),
        Vo(polar(30, 2), polar(-30)), Vo(O, polar(-150)),
        Mo(polar(150), polar(-150)), Mo(polar(30), polar(-30)),
        Mo(polar(30, 0.5), 1j), Mo(polar(30, 2), 1j), Mo(polar(-30), -1j),
    ]
    return Gadget("OR", cs, _gate_ports(), core_radius=2.0)


def and_gate() -> Gadget:  # Figure 8
    O = 0j
    cs = _wire_triple() + [
        Vo(O, 1j), Vo(O, polar(-30)), Vo(polar(150, 0.5), polar(-150)),
        Vo(polar(150, 2), polar(-150)), Vo(O, polar(-150)),
        Mo(polar(30), polar(-30)), Mo(polar(-150), -1j), Mo(polar(-150), polar(150)),
        Mo(polar(150, 0.5), 1j), Mo(polar(150, 2), 1j),
    ]
    return Gadget("AND", cs, _gate_ports(), core_radius=2.0)


def eater() -> Gadget:  # Figure 17
    O = 0j
    cs = _bidirectional_triangle_twist() + [
        Vo(O, polar(30)), Vo(O, polar(150)), Vo(O, polar(270)),
        Vo(O, 0.5j), Vo(O, polar(-150, 0.5)), Vo(O, polar(-30, 0.5)),
        Mo(0.5j, 1j), Mo(polar(-150, 0.5), polar(-150)), Mo(polar(-30, 0.5), polar(-30)),
    ]
    ports = [Port("a", polar(150, 2.5), unit(-30), "in"),
             Port("b", polar(30, 2.5), unit(210), "in"),
             Port("c", polar(270, 2.5), unit(90), "in")]
    return Gadget("EATER", cs, ports)


def triangle_twist() -> Gadget:  # Figure 16 (drawn here pointing down, ports 30/150/270)
    ports = [Port("in", polar(270, 2.5), unit(90), "in"),     # placeholder roles; any
             Port("out_left", polar(150, 2.5), unit(150), "out"),  # wire can be the input
             Port("out_right", polar(30, 2.5), unit(30), "out")]
    return Gadget("TRI", _bidirectional_triangle_twist(), ports)


def hex_twist() -> Gadget:  # Figure 15
    verts = [polar(a) for a in (30, 90, 150, 210, 270, 330)]
    cs = [M(verts[i], verts[(i + 1) % 6]) for i in range(6)]
    for v, a in zip(verts, (30, 90, 150, 210, 270, 330)):
        cs.append(M(*ray(v, a)))
        cs += [Vo(*ray(v, a + 60)), Vo(*ray(v, a - 60))]
    ports = [Port(f"p{a}", polar(a, 2.5), unit(a), "out") for a in (30, 90, 150, 210, 270, 330)]
    return Gadget("HEX", cs, ports)


def _intersector_raw() -> list[Crease]:
    """pi/3 intersector exactly as in Figure 10 (lattice rotated by 30 degrees:
    straight wire along 120/-60, shifted wire horizontal)."""
    L = REACH
    cs = [
        M(polar(120, L), polar(-60, L)),
        Vo(polar(120, L) + 1, polar(120, L) + 1 + polar(-60, 2 * L)),
        Vo(polar(120, L) + polar(-120), polar(120, L) + polar(-120) + polar(-60, 2 * L)),
        Vo(0j, complex(L, 0)),
        M(polar(60), polar(60) + L),
        Vo(polar(120, 2), polar(120, 2) + L),
        M(-1 + 0j, complex(-L, 0)),
        Vo(-1 + polar(120), -1 + polar(120) - L),
        Vo(polar(-120), polar(-120) - L),
        Mo(polar(120, 2), polar(120, 2) + polar(-120)),
        Mo(polar(60), polar(120)),
        Vo(polar(120), polar(120) + polar(-120)),
        Mo(0j, polar(-120)),
        Vo(polar(120), polar(120) - 1),
        Mo(0j, -1 + 0j),
        Mo(polar(120), polar(120) + polar(60)),
        Vo(0j, polar(60)),
        Vo(polar(-120), polar(-60)),
        Mo(polar(-60), 1 + 0j),
    ]
    return cs


def intersector60() -> Gadget:
    """Figure 10, in the paper's frame (lattice lines at 0/60/120 degrees, i.e. the
    canonical lattice rotated by 30 degrees). Wire `a` (along 120/-60) goes straight
    through; wire `b` (horizontal) comes out shifted by one lattice line."""
    raw = Gadget("X60", _intersector_raw(), [
        Port("a_in", polar(120, 2.5), unit(-60), "in"),
        Port("a_out", polar(-60, 2.5), unit(-60), "out"),
        Port("b_in", complex(-2.5, 0), 1 + 0j, "in"),
        Port("b_out", polar(60) + 2.0, 1 + 0j, "out"),
    ], core_radius=2.0)
    return raw


def intersector120() -> Gadget:
    """Figure 11: Figure 10 rotated by 60 degrees (in its own frame)."""
    return intersector60().transformed(rotate=60, name="X120")


ALL = {
    "NOR": nor_gate, "NAND": nand_gate, "OR": or_gate, "AND": and_gate,
    "EATER": eater, "TRI": triangle_twist, "HEX": hex_twist,
    "X60": intersector60, "X120": intersector120,
}
