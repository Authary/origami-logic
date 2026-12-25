"""Folded sheets, whatever model they come from, and their FOLD files (https://github.com/edemaine/fold)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

MAX_ORDERED = 200  # faces beyond which the order of every two of them would make the file too large


@dataclass
class FoldedSheet:
    """A sheet with its creases and, if the inputs are known, its folding.

    The marks are those of FOLD: M, V, F (flat), U (not known) and B (border). Points have their y axis
    upwards, and faces are counterclockwise in the pattern, seen from the side the marks refer to.
    The order of the layers of a flat folding comes either as `layers`, a level for each face, from
    the bottom up as `folded` is seen, or as `orders`, in the form of FOLD's faceOrders."""
    points: list
    edges: list
    marks: list[str]
    faces: list | None = None
    angles: list | None = None   # in degrees, positive for valleys
    folded: list | None = None   # where each point goes, in 2D or 3D
    layers: list[int] | None = None
    orders: list | None = None
    inputs: dict | None = None   # what the folding depends on
    extra: dict = field(default_factory=dict)  # more fields, their names starting with "logic:"

    def face_orders(self) -> list | None:
        if self.orders is not None or self.layers is None or len(self.faces) > MAX_ORDERED:
            return self.orders
        up = [_area([self.folded[v] for v in f]) > 0 for f in self.faces]
        level = self.layers
        return [[i, j, 1 if (level[i] > level[j]) == up[j] else -1]
                for i in range(len(self.faces)) for j in range(i) if level[i] != level[j]]

    def to_fold(self, author: str, title: str) -> dict:
        """The FOLD file, as a dictionary to write in JSON."""
        out = {"file_spec": 1.1, "file_creator": author, "file_title": title}
        if self.inputs:
            out["frame_title"] = " ".join(f"{v}={int(bool(b))}" for v, b in self.inputs.items())
        out |= {"frame_classes": ["creasePattern"], "frame_attributes": ["2D"],
                "vertices_coords": self.points, "edges_vertices": self.edges,
                "edges_assignment": self.marks}
        if self.angles is not None:
            out["edges_foldAngle"] = [a or 0 for a in self.angles]
        if self.faces is not None:
            out["faces_vertices"] = self.faces
        if self.layers is not None:
            out["logic:faces_layer"] = self.layers
        if self.folded is not None:
            flat = len(self.folded[0]) == 2
            frame = {"frame_classes": ["foldedForm"], "frame_attributes": ["2D" if flat else "3D"],
                     "frame_parent": 0, "frame_inherit": True, "vertices_coords": self.folded}
            orders = self.face_orders()
            if orders is not None:
                frame["faceOrders"] = orders
            out["file_frames"] = [frame]
        return out | self.extra


def flat_angles(marks) -> list[int]:
    """The angles of creases folded flat."""
    return [{"M": -180, "V": 180}.get(m, 0) for m in marks]


def find_faces(points, edges) -> list[list[int]]:
    """Faces traced from the planar graph, counterclockwise (the outer face left out)."""
    near = {}
    for a, b in edges:
        near.setdefault(a, []).append(b)
        near.setdefault(b, []).append(a)
    for v, ends in near.items():
        ends.sort(key=lambda w: math.atan2(points[w][1] - points[v][1], points[w][0] - points[v][0]))
    place = {v: {w: k for k, w in enumerate(ends)} for v, ends in near.items()}
    seen, faces = set(), []
    for a, b in edges:
        for e in ((a, b), (b, a)):
            face = []
            while e not in seen:
                seen.add(e)
                u, v = e
                face.append(u)
                e = (v, near[v][place[v][u] - 1])
            if face and _area([points[v] for v in face]) > 0:
                faces.append(face)
    return faces


def fold_flat(points, faces) -> list[list[float]]:
    """Where the points go when every edge between two faces is folded flat. The largest face stays in place."""
    z = [complex(*p) for p in points]
    beside = {}
    for n, face in enumerate(faces):
        for u, v in zip(face, face[1:] + face[:1]):
            beside.setdefault(frozenset((u, v)), []).append(n)
    root = max(range(len(faces)), key=lambda n: _area([points[v] for v in faces[n]]))
    place, todo = {root: (1, 0, False)}, [root]  # turn, shift, is it face down
    out = [None] * len(z)

    def put(n, v):
        turn, shift, down = place[n]
        return turn * (z[v].conjugate() if down else z[v]) + shift

    while todo:
        n = todo.pop()
        face = faces[n]
        for v in face:
            out[v] = put(n, v)
        for u, v in zip(face, face[1:] + face[:1]):
            for m in beside[frozenset((u, v))]:
                if m not in place:
                    down = not place[n][2]
                    p, q = (z[u].conjugate(), z[v].conjugate()) if down else (z[u], z[v])
                    turn = (out[v] - out[u]) / (q - p)
                    place[m] = (turn, out[u] - turn * p, down)
                    todo.append(m)
    return [[q.real, q.imag] for q in out]


def _area(points) -> float:
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, [*points[1:], points[0]]))
