"""The sheet: a tree of gates, each a single vertex, joined by bands of paper, each with one long crease."""

from __future__ import annotations

import cmath
import math
from dataclasses import dataclass

import numpy as np

from ...errors import LayoutError
from .tree import Gate, Literal, Node

RADIUS = 0.5        # of the paper round a gate, whose size is 1
CENTRE = 0.62       # the same, for the centre
HALF = 0.15         # half the width of the band leaving a gate, at the gate
SHRINK = 0.8        # size of a gate relative to the next one
TIP = 0.85          # length of the band of an input
COPIES = 3
TURN = {0: math.radians(135), 1: math.radians(225)}  # direction of the inputs, from the output


@dataclass
class Placed:
    node: Node
    size: float                # relative to the gate it feeds
    distance: float            # from its vertex to the next one, or to the end of an input's band
    inputs: tuple = ()


@dataclass(frozen=True)
class Spot:
    """A gate or the end of an input, in the uncut sheet."""
    node: Node
    at: complex
    out: float                 # direction of its output crease
    size: float
    parent: int                # index of the gate it feeds, -1 for the centre
    slot: int                  # which input of that gate it is


def _segment(a: complex, b: complex, r: float) -> list:
    n = max(1, math.ceil(abs(b - a) / r))
    return [(a + (b - a) * i / n, r) for i in range(n + 1)]


def _array(disks) -> np.ndarray:
    return np.array(disks, complex).reshape(-1, 2)


def _hit(a: np.ndarray, b: np.ndarray) -> bool:
    d = np.abs(a[:, 0][:, None] - b[:, 0][None])
    return bool((d < (a[:, 1][:, None] + b[:, 1][None]).real).any())


def place(node: Node, size: float) -> tuple[Placed, np.ndarray]:
    """The subtree, and the disks it covers: its vertex at 0, output along the x axis, size 1."""
    if isinstance(node, Literal):
        return Placed(node, size, TIP), _array([(0, 0.17), (-0.16, 0.17)])  # the tip and its label
    room = _array([(0j, RADIUS + 0.04)])
    way_out = _array(_segment(0.8 + 0j, 12 + 0j, 0.25))
    kids = []
    for slot, kid in enumerate((node.a, node.b)):
        sub, disks = place(kid, 1.0 if isinstance(kid, Literal) else SHRINK)
        d = cmath.exp(1j * TURN[slot])
        s = sub.size
        for distance in ([TIP] if isinstance(kid, Literal) else np.arange(RADIUS * (1 + s) + 0.12, 40, 0.12)):
            here = np.c_[distance * d - d * s * disks[:, 0], disks[:, 1] * s]
            if not isinstance(kid, Literal):
                band = _array(_segment((RADIUS + 0.26) * d, distance * d, 0.2))
                beyond = disks[1:]  # the band may touch the gate it comes from
                if _hit(band, room) or (len(beyond) and _hit(
                        band, np.c_[distance * d - d * s * beyond[:, 0], beyond[:, 1] * s])):
                    continue
                here = np.vstack([here, band])
            if not _hit(here, room) and not _hit(here, way_out):
                break
        else:
            raise LayoutError("no layout without overlaps was found for this formula")
        sub.distance = float(distance)
        kids.append(sub)
        room = np.vstack([room, here])
    return Placed(node, size, 0.0, tuple(kids)), room


def spots(node: Node) -> list[Spot]:
    """One of the identical circuits round the centre, which is at 0: along the x axis."""
    root, disks = place(node, 1.0)
    if isinstance(node, Literal):
        return [Spot(node, 1.5 * CENTRE + 0j, math.pi, 1.0, -1, 0)]
    for distance in np.arange(CENTRE + RADIUS + 0.2, 80, 0.15):
        here = distance - disks[:, 0]  # turned by 180 degrees: the output points at the centre
        angle = np.abs(np.angle(here))
        edge = np.abs(here) * np.sin(np.clip(math.pi / COPIES - angle, -math.pi / 2, math.pi / 2))
        if (edge > disks[:, 1].real + 0.03).all() and (np.abs(here) > CENTRE + disks[:, 1].real).all():
            break
    else:
        raise LayoutError("no layout without overlaps was found for this formula")
    out: list[Spot] = []

    def walk(p: Placed, at: complex, direction: float, size: float, parent: int, slot: int):
        me = len(out)
        out.append(Spot(p.node, at, direction, size, parent, slot))
        for i, k in enumerate(p.inputs):
            d = direction + TURN[i]
            walk(k, at + size * k.distance * cmath.exp(1j * d), d + math.pi, size * k.size, me, i)

    walk(root, complex(distance), math.pi, 1.0, -1, 0)
    return out


def gates(n: Node) -> int:
    return 1 + gates(n.a) + gates(n.b) if isinstance(n, Gate) else 0
