"""The folded strip: a single ribbon, or a curtain (docs/ribbon.md, sections on geometry).

Coordinates: x to the right, y down. Flaps are stacked in their order along the strip, each
on top of all the earlier ones, so no layer ever has to pass through a crease."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from ...errors import LayoutError
from ...logic.formula import evaluate
from .strip import MAX_STROKES, Strip

EPS = 1e-7
MAX_ORDERED = 200  # faces of a ribbon beyond which the FOLD file leaves out the layer order


@dataclass
class Flap:
    front: bool  # blue side up
    poly: list[tuple[float, float]]
    start: float  # along the strip
    end: float


@dataclass
class Fold:
    """A crease that is folded: all the same move, the free end folded over on top."""
    x: float
    y: float
    text: str           # what to fold
    flat: list[str]     # the creases left flat since the last fold


class Ribbon:
    """A strip folded for one assignment. All creases are parallel (vertical when folded), so
    folding is a pleat in x and leaves y alone."""

    def __init__(self, strip: Strip, env):
        self.strip, self.env = strip, env
        self.tan = math.tan(strip.theta)
        self.h = strip.width / math.cos(strip.theta) / 2
        self.flaps: list[Flap] = []
        self.folds: list[Fold] = []
        self.marks: list[str] = []  # M, V or F for each crease of the strip
        self.spine = [(strip.head, 0.0)]  # the centre line: its corners
        x, start, way, flat = strip.head, 0.0, -1, []
        for c in strip.creases:
            if not c.folded(env):
                flat.append(c.label)
                self.marks.append("F")
                continue
            x = self._flap(x, start, c.pos, way)
            self.marks.append("M" if way > 0 else "V")
            self.folds.append(Fold(x, c.pos * self.tan, _fold_text(c.label), flat))
            start, way, flat = c.pos, -way, []
        self.end = self._flap(x, start, strip.length, way)
        self.trailing = flat
        self.value = self.end > 0

    def _flap(self, x, a, b, way):
        x2, y, y2, h = x + way * (b - a), a * self.tan, b * self.tan, self.h
        self.flaps.append(Flap(way > 0, [(x, y - h), (x2, y2 - h), (x2, y2 + h), (x, y + h)], a, b))
        self.spine.append((x2, y2))
        return x2

    def problems(self) -> list[str]:
        out = []
        for p, q in zip(self.flaps, self.flaps[1:]):
            if p.poly[1] != q.poly[0] or p.poly[2] != q.poly[3] or p.front == q.front:
                out.append("torn crease")
        if any(abs(abs(p.poly[1][0] - p.poly[0][0]) - (p.end - p.start)) > EPS for p in self.flaps):
            out.append("stretched paper")
        if abs(abs(self.end) - 1) > EPS:
            out.append("the end is on neither line")
        if self.value != bool(evaluate(self.strip.expr, self.env)):
            out.append("wrong value")
        return out

    def to_fold(self) -> dict:
        s, h, tan = self.strip, self.h, self.tan
        at = [0.0, *(c.pos for c in s.creases), s.length]
        paper, folded, owner, k = [], [], [], 0
        for i, p in enumerate(at):
            if i:
                owner.append(k)
            f = self.flaps[k]
            x = f.poly[0][0] + (1 if f.front else -1) * (p - f.start)
            paper += [(-p, h - p * tan), (-p, -h - p * tan)]  # y up, white side up
            folded += [(x, h - p * tan), (x, -h - p * tan)]
            k += 0 < i < len(at) - 1 and self.marks[i - 1] != "F"
        faces = [[2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1] for i in range(len(at) - 1)]
        orders = [] if len(faces) > MAX_ORDERED else [
            [i, j, -1 if self.flaps[owner[j]].front else 1]
            for i in range(len(faces)) for j in range(i) if owner[i] != owner[j]]
        return _fold_file(paper, folded, self.marks, faces, orders)


def _fold_text(label):
    return "Fold • (always)." if label == "•" else f"Fold {label}."


def _fold_file(paper, folded, marks, faces, orders) -> dict:
    n = len(faces) + 1
    edges, kinds = [], []
    for i, mark in enumerate(["B", *marks, "B"]):
        edges.append([2 * i, 2 * i + 1])
        kinds.append(mark)
        if i:
            edges += [[2 * i - 2, 2 * i], [2 * i - 1, 2 * i + 1]]
            kinds += ["B", "B"]
    assert len(paper) == len(folded) == 2 * n
    return {"file_spec": 1.1, "file_creator": "origami_logic tanzaku",
            "frame_classes": ["creasePattern"], "frame_attributes": ["2D"],
            "vertices_coords": [list(p) for p in paper], "edges_vertices": edges,
            "edges_assignment": kinds,
            "edges_foldAngle": [{"M": -180, "V": 180, "F": 0}.get(k) for k in kinds],
            "faces_vertices": faces,
            "file_frames": [{"frame_classes": ["foldedForm"], "frame_parent": 0,
                             "frame_inherit": True, "vertices_coords": [list(p) for p in folded],
                             "faceOrders": orders}]}


@dataclass
class Column:
    """One ribbon of a curtain."""
    env: dict
    x: float
    zero: float     # T and F are at zero + 1 and zero - 1
    landing: float

    @property
    def value(self) -> bool:
        return self.landing > self.zero

    @property
    def name(self) -> str:
        return ", ".join(f"{v} {'T' if b else 'F'}" for v, b in self.env.items())


@dataclass
class Line:
    """A crease or an end of the curtain's strip. It meets the two edges of the paper at
    t + s and t - s."""
    t: float
    s: float
    mark: str
    label: str = ""


@dataclass
class Segment:
    """A flap of the curtain: paper position (t, y) is at start + (t - t0) d + y n."""
    t0: float
    start: tuple[float, float]
    d: tuple[float, float]
    front: bool
    n: tuple[float, float] = field(init=False)

    def __post_init__(self):
        k = -1 if self.front else 1
        self.n = (-self.d[1] * k, self.d[0] * k)

    def at(self, t, y):
        return tuple(self.start[i] + self.d[i] * (t - self.t0) + self.n[i] * y for i in (0, 1))


class Curtain:
    """The whole truth table on one uncut strip: down the ribbon of the first assignment, along
    a bottom bar, up the ribbon of the second, along a top bar, and so on. `strip` must have
    been built with both_ends, so that all the turns are alike."""

    def __init__(self, strip: Strip):
        self.strip, w = strip, strip.width
        n, theta = len(strip.variables), strip.theta
        N = 2 ** n
        if N * len(strip.lengths) > MAX_STROKES:
            raise LayoutError(f"this curtain would need {N * len(strip.lengths)} strokes, more than "
                              f"the limit of {MAX_STROKES}: try it reduced, or a single ribbon")
        tan = math.tan(theta)
        self.height, self.skew = strip.length * tan, w / 2 * tan
        walks, lo, hi = [], 0.0, 0.0
        for i in range(N):
            env = {v: not i >> (n - 1 - k) & 1 for k, v in enumerate(strip.variables)}
            way, x, walk = -1, 0.0, []
            for j, l in enumerate(strip.lengths):
                x += way * l
                lo, hi = min(lo, x), max(hi, x)
                walk.append((way * l, l * tan))
                if j < len(strip.creases):
                    c = strip.creases[j]
                    walk.append((c.label, c.folded(env), _fold_text(c.label)))
                    way = -way if c.folded(env) else way
            walks.append((env, walk, x))
        half = math.tan(theta / 2)
        self.pitch = hi - lo + max(0.3, 1.2 * w * (half + 1 / half)) + w
        self.columns: list[Column] = []
        path = []  # strokes (dx, dy) and, between two of them, creases (label, folded, text)
        for i, (env, walk, end) in enumerate(walks):
            x = i * self.pitch
            c = Column(env, x, x - 2 * strip.head, x + end)
            if i:
                up = i % 2
                dx = c.landing - self.columns[-1].landing if up else self.pitch
                path += [("", True, f"Turn along the {'bottom' if up else 'top'} bar."), (dx, 0.0),
                         ("", True, f"Turn {'up' if up else 'down'} for {c.name}.")]
            path += [(-q[0], -q[1]) if len(q) == 2 else q for q in reversed(walk)] if i % 2 else walk
            self.columns.append(c)
        self._walk(path)

    def _walk(self, path):
        w = self.strip.width
        x = y = t = 0.0
        self.segments: list[Segment] = []
        self.folds: list[Fold] = []
        self.creases: list[Line] = []
        folds, flat, turned = [], [], True
        for i, q in enumerate(path):
            if len(q) == 2:
                l = math.hypot(*q)
                if turned:
                    self.segments.append(Segment(t, (x, y), (q[0] / l, q[1] / l), len(self.segments) % 2 == 1))
                x, y, t, turned = x + q[0], y + q[1], t + l, False
                continue
            label, turned, text = q
            g = self.segments[-1]
            mirror = (0.0, 1.0)
            if turned:
                a, b = path[i + 1]
                l = math.hypot(a, b)
                mirror = (g.d[0] + a / l, g.d[1] + b / l)
            s = -(w / 2) * (mirror[0] * g.d[0] + mirror[1] * g.d[1]) / (mirror[0] * g.n[0] + mirror[1] * g.n[1])
            line = Line(t, s, ("M" if g.front else "V") if turned else "F", label)
            self.creases.append(line)
            if turned:
                self.folds.append(Fold(x, y, text, flat))
                folds.append(line)
                flat = []
            else:
                flat.append(label)
        self.trailing, self.length, self.end = flat, t, (x, y)
        self.lines = [Line(0.0, self.skew, "B"), *self.creases, Line(t, self.skew, "B")]
        self.stops = [self.lines[0], *folds, self.lines[-1]]  # segment k is between stops k and k + 1
        self.flaps = [Flap(g.front, self.quad(g, a, b), a.t, b.t)
                      for g, a, b in zip(self.segments, self.stops, self.stops[1:])]

    def quad(self, g: Segment, a: Line, b: Line):
        h = self.strip.width / 2
        return [g.at(a.t + a.s, -h), g.at(b.t + b.s, -h), g.at(b.t - b.s, h), g.at(a.t - a.s, h)]

    def column(self, env) -> Column:
        n = len(self.strip.variables)
        return self.columns[sum((not env[v]) << (n - 1 - k) for k, v in enumerate(self.strip.variables))]

    def problems(self) -> list[str]:
        out = []
        for c in self.columns:
            if abs(abs(c.landing - c.zero) - 1) > EPS:
                out.append(f"the ribbon for {c.name} ends on neither line")
            if c.value != bool(evaluate(self.strip.expr, c.env)):
                out.append(f"wrong value for {c.name}")
        for p, q in zip(self.flaps, self.flaps[1:]):
            if math.dist(p.poly[1], q.poly[0]) > EPS or math.dist(p.poly[2], q.poly[3]) > EPS:
                out.append("torn crease")
        for a, b in zip(self.lines, self.lines[1:]):
            if b.t + b.s <= a.t + a.s or b.t - b.s <= a.t - a.s:
                out.append("creases cross on the paper")
        # the strip does pass through the landing points: the ends of the bottom bars
        corners = np.array([(f.x, f.y) for f in self.folds] + [self.end])
        for c in self.columns:
            if np.abs(corners - (c.landing, self.height)).max(axis=1).min() > EPS:
                out.append(f"the strip misses the landing point for {c.name}")
        return out

    def to_fold(self) -> dict:
        h = self.strip.width / 2
        paper, folded, owner, k = [], [], [], 0
        for i, c in enumerate(self.lines):
            if i:
                owner.append(k)
            g = self.segments[k]
            paper += [(c.t + c.s, h), (c.t - c.s, -h)]
            for x, y in (g.at(c.t + c.s, -h), g.at(c.t - c.s, h)):
                folded.append((x, -y))
            k += c.mark in "MV"
        faces = [[2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2] for i in range(len(self.lines) - 1)]
        P = np.array(folded)[np.array(faces)]
        lo, hi, own = P.min(axis=1), P.max(axis=1), np.array(owner)
        orders = []  # only for the faces whose bounding boxes overlap
        for i in range(1, len(faces)):
            near = (own[:i] != own[i]) & (np.minimum(hi[:i], hi[i]) - np.maximum(lo[:i], lo[i]) > EPS).all(axis=1)
            orders += [[i, j, -1 if self.segments[owner[j]].front else 1] for j in np.flatnonzero(near).tolist()]
        return _fold_file(paper, folded, [c.mark for c in self.creases], faces, orders)
