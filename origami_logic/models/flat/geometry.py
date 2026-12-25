"""Planar geometry helpers. Points are Python complex numbers."""

from __future__ import annotations

import cmath
import math
from dataclasses import dataclass

EPS = 1e-7
SQRT3 = math.sqrt(3)
WIRE_SPACING = SQRT3 / 2  # distance between consecutive lattice lines


def polar(deg: float, r: float = 1.0) -> complex:
    """TikZ-style polar coordinate (deg:r)."""
    return cmath.rect(r, math.radians(deg))


def unit(deg: float) -> complex:
    return polar(deg, 1.0)


def cross(a: complex, b: complex) -> float:
    return a.real * b.imag - a.imag * b.real


def dot(a: complex, b: complex) -> float:
    return a.real * b.real + a.imag * b.imag


def angle_of(v: complex) -> float:
    """Angle in [0, 2*pi)."""
    a = math.atan2(v.imag, v.real)
    return a + 2 * math.pi if a < 0 else a


class Snapper:
    """Maps nearly-equal floats (or complex numbers) to one representative."""

    def __init__(self, eps: float = 1e-6):
        self.eps = eps
        self._bins: dict[tuple, list] = {}

    def _key(self, z: complex) -> tuple[int, int]:
        return (round(z.real / self.eps), round(z.imag / self.eps))

    def snap(self, z: complex) -> complex:
        kx, ky = self._key(z)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for rep in self._bins.get((kx + dx, ky + dy), ()):
                    if abs(rep - z) <= self.eps:
                        return rep
        self._bins.setdefault((kx, ky), []).append(z)
        return z


@dataclass(frozen=True)
class ConvexPaper:
    """A convex sheet of paper given by its corners in counter-clockwise order."""

    corners: tuple[complex, ...]

    @staticmethod
    def rectangle(xmin: float, ymin: float, xmax: float, ymax: float) -> "ConvexPaper":
        return ConvexPaper((complex(xmin, ymin), complex(xmax, ymin),
                            complex(xmax, ymax), complex(xmin, ymax)))

    @staticmethod
    def disk(radius: float, sides: int = 72, center: complex = 0j) -> "ConvexPaper":
        return ConvexPaper(tuple(center + polar(360 * k / sides, radius)
                                 for k in range(sides)))

    def _edges(self):
        n = len(self.corners)
        for i in range(n):
            yield self.corners[i], self.corners[(i + 1) % n]

    def clip(self, a: complex, b: complex) -> tuple[complex, complex] | None:
        """Cyrus-Beck clipping of segment ab; None if it lies outside."""
        t0, t1 = 0.0, 1.0
        d = b - a
        for p, q in self._edges():
            e = q - p
            # inside means cross(e, x - p) >= 0
            num = cross(e, a - p)
            den = cross(e, d)
            if abs(den) < 1e-15:
                if num < -EPS:
                    return None
                continue
            t = -num / den
            if den > 0:
                t0 = max(t0, t)
            else:
                t1 = min(t1, t)
            if t0 > t1 - EPS:
                return None
        return a + t0 * d, a + t1 * d

    def on_boundary(self, z: complex, eps: float = 1e-6) -> bool:
        for p, q in self._edges():
            e = q - p
            if abs(cross(e, z - p)) / abs(e) < eps and -eps <= dot(z - p, e) / abs(e) <= abs(e) + eps:
                return True
        return False
