"""Drawings of folded paper seen from above: translucent when the order of the layers is not known,
opaque when it is. Points are complex numbers, their y axis upwards; polygons are counterclockwise."""

from __future__ import annotations

from dataclasses import dataclass

from .fold import FoldedSheet
from .svg import FONT, document, num, text

TRUE, FALSE = "#e08a00", "#5b4bb0"
GROUND, INK, EDGE = "#fffdf7", "#3b3630", "#4a3418"
TRACING, FRONT, BACK = "#a3783a", "#fbf6ea", "#33518f"
WIDTH, MARGIN, LETTERS = 900.0, 70.0, 17.0  # in pixels
ROW = 22.0  # between two lines of labels
SHADOW = 10.0  # its width, in pixels
TINY = 1e-6


@dataclass
class Band:
    """A face of the sheet that belongs to a pleat carrying a value."""
    face: int
    value: bool
    faint: bool = False  # the value is not used


@dataclass
class Label:
    text: str
    at: complex  # on the folded paper
    side: str    # of the paper where it is written: "above", "below" or "left"
    value: bool


def translucent(sheet: FoldedSheet, title: str, labels: list[Label], bands: list[Band] | None) -> str:
    """Tracing paper held up to the light: the more layers, the darker. `bands`: None for paper only."""
    faces = _folded_faces(sheet)
    view = _View(faces, title, labels, bands is not None)
    body = [view.polygon(f, TRACING, 0.17) for f in faces]
    body += [view.polygon(faces[b.face], TRUE if b.value else FALSE, 0.2 if b.faint else 0.62) for b in bands or ()]
    q = [complex(*v) for v in sheet.folded]
    thin = max(0.6, min(1.3, 0.03 * view.scale))
    for marks, width, opacity in (("MV", thin, 0.55), ("B", 1.5 * thin, 0.9)):
        lines = "".join(view.line(q[a], q[b]) for (a, b), mark in zip(sheet.edges, sheet.marks) if mark in marks)
        body.append(f'<path d="{lines}" fill="none" stroke="{EDGE}" stroke-width="{num(width)}" '
                    f'stroke-opacity="{opacity}" stroke-linecap="round"/>')
    return view.document(body)


def opaque(sheet: FoldedSheet, title: str, labels: list[Label], bands: list[Band] | None) -> str:
    """Only what is visible from above, with a shadow where a layer ends over another. The bands are
    the hidden parts of the pleats, shown as if through the paper."""
    faces = _folded_faces(sheet)
    view = _View(faces, title, labels, bands is not None)
    body, edges = [], {}
    for face, up, pieces, sides in visible(sheet):
        colour = FRONT if up else BACK
        body += [view.polygon(p, colour, line=True) for p in pieces]
        for a, b, parts in sides:
            d = (b - a) / abs(b - a)
            line = (round(d.real, 3) + 0.0, round(d.imag, 3) + 0.0, round((d.conjugate() * a).imag, 2) + 0.0)
            start = (d.conjugate() * a).real
            edges.setdefault(line, []).extend((start + s * abs(b - a), start + e * abs(b - a)) for s, e in parts)
    lines = ""
    for (x, y, offset), parts in edges.items():
        d = complex(x, y) / abs(complex(x, y))
        for s, e in _merged(parts):
            a, b = d * complex(s, offset), d * complex(e, offset)
            for i in range(1, 6):  # the paper is on the left of the edge, its shadow on the right
                out = i / 5 * SHADOW / view.scale
                slant = min(0.8 * out, (e - s) / 2)
                body.append(view.polygon([a, b, b - d * slant - 1j * d * out, a + d * slant - 1j * d * out], "#1c1408", 0.06))
            lines += view.line(a, b)
    body += [view.polygon(faces[b.face], TRUE if b.value else FALSE, 0.2 if b.faint else 0.62) for b in bands or ()]
    body.append(f'<path d="{lines}" fill="none" stroke="{INK}" stroke-width="0.8" stroke-linecap="round"/>')
    return view.document(body)


def nothing(title: str, lines: list[str]) -> str:
    """Instead of a drawing, when there is no folded paper."""
    return document(WIDTH, 300, [text(WIDTH / 2, 140 + 34 * i, 22, line, INK, "middle") for i, line in enumerate(lines)],
                    title, GROUND)


def carry(sheet: FoldedSheet, point: complex) -> complex:
    """Where a point of the flat sheet goes."""
    z, q = [complex(*v) for v in sheet.points], [complex(*v) for v in sheet.folded]
    for face in sheet.faces:
        corners = [z[v] for v in face]
        if all(((b - a).conjugate() * (point - a)).imag > -TINY for a, b in _sides(corners)):
            a, b = face[:2]
            t = (point - z[a]) / (z[b] - z[a])
            return q[a] + (t if _area([q[v] for v in face]) > 0 else t.conjugate()) * (q[b] - q[a])
    raise ValueError("this point is not on the sheet")


def visible(sheet: FoldedSheet):
    """For each face of a sheet with its `orders`: its polygon once folded, is its front up, the convex
    pieces of it that show, and its sides as (start, end, parts that show, from 0 to 1)."""
    faces = _folded_faces(sheet)
    q = [complex(*v) for v in sheet.folded]
    up = [_area([q[v] for v in f]) > 0 for f in sheet.faces]
    above = {}
    for i, j, side in sheet.orders:  # FOLD: 1 if i lies on the side of j's front
        low, high = (j, i) if (side > 0) == up[j] else (i, j)
        above.setdefault(low, []).append(faces[high])
    for n, face in enumerate(faces):
        pieces, sides = [face], []
        for cover in above.get(n, ()):
            pieces = [part for p in pieces for part in _outside(p, cover)]
        for a, b in _sides(face):
            parts = [(0.0, 1.0)]
            for cover in above.get(n, ()):
                parts = _uncovered(parts, a, b, cover)
            sides.append((a, b, parts))
        yield face, up[n], pieces, sides


class _View:
    """The folded paper on the page: scale, margins and labels."""

    def __init__(self, faces, title, labels, coloured):
        xs, ys = [q.real for f in faces for q in f], [q.imag for f in faces for q in f]
        self.title, self.labels, self.coloured = title, labels, coloured
        left = MARGIN
        if any(l.side == "left" for l in labels):
            left = max(left, 20 + max(map(_length, labels)))
        wide = max(xs) - min(xs)
        above = [l for l in labels if l.side == "above"]
        # the labels may stick out on the right of the paper
        self.scale = min([(WIDTH - left - MARGIN) / wide]
                         + [(WIDTH - left - _length(l) - 10) / (l.at.real - min(xs)) for l in above])
        self.rows = _rows(above, self.scale)
        top = MARGIN + ROW * max(self.rows.values(), default=0)
        self.x0, self.y0 = left - min(xs) * self.scale, top + max(ys) * self.scale
        self.left, self.height = left, (max(ys) - min(ys)) * self.scale + top + MARGIN

    def xy(self, q):
        return self.x0 + q.real * self.scale, self.y0 - q.imag * self.scale

    def polygon(self, points, fill, opacity=1.0, line=False):
        places = " ".join(f"{num(x)},{num(y)}" for x, y in map(self.xy, points))
        more = f' fill-opacity="{opacity}"' if opacity < 1 else ""
        if line:  # hides the seams between pieces
            more += f' stroke="{fill}" stroke-width="1" stroke-linejoin="round"'
        return f'<polygon points="{places}" fill="{fill}"{more}/>'

    def line(self, a, b):
        (x, y), (u, v) = self.xy(a), self.xy(b)
        return f"M{num(x)},{num(y)}L{num(u)},{num(v)}"

    def document(self, body):
        words = []
        for l in self.labels:
            x, y = self.xy(l.at)
            up = ROW * self.rows.get(l.text, 0)
            if l.side == "above":
                words.append(f'<path d="M{num(x)},{num(y - 3)}V{num(y - 26 - up)}" stroke="{INK}" stroke-width="0.6" '
                             'stroke-opacity="0.5"/>')
            x, y, anchor = {"above": (x + 4, y - 14 - up, "start"), "below": (x, y + 26, "middle"),
                            "left": (self.left - 12, y + 0.35 * LETTERS, "end")}[l.side]
            colour = (TRUE if l.value else FALSE) if self.coloured else INK
            words.append(text(x, y, LETTERS, l.text, colour, anchor, 700))
        return document(WIDTH, self.height, body + words, self.title, GROUND, FONT)


def _length(label) -> float:
    return 0.62 * LETTERS * len(label.text)


def _rows(labels, scale) -> dict[str, int]:
    """The line of each label above the paper, 0 being the lowest. Labels start at their wire and go to
    the right, above those that start under them: the lines down to the wires then cross no label."""
    rows = {}
    done = []
    for l in sorted(labels, key=lambda l: -l.at.real):
        x = l.at.real * scale
        rows[l.text] = max((row + 1 for u, row in done if u < x + _length(l) + 6), default=0)
        done.append((x, rows[l.text]))
    return rows


def _folded_faces(sheet) -> list[list[complex]]:
    """Turned counterclockwise, those lying face down included."""
    q = [complex(*v) for v in sheet.folded]
    faces = [[q[v] for v in f] for f in sheet.faces]
    return [f if _area(f) > 0 else f[::-1] for f in faces]


def _sides(polygon):
    return zip(polygon, polygon[1:] + polygon[:1])


def _area(polygon) -> float:
    return sum((a.conjugate() * b).imag for a, b in _sides(polygon)) / 2


def _outside(piece, cover) -> list[list[complex]]:
    """The parts of a convex polygon outside another, as convex polygons."""
    out, rest = [], piece
    for a, b in _sides(cover):
        d = (b - a) / abs(b - a)
        inner, outer = [], []
        for p, q in _sides(rest):
            s, t = (d.conjugate() * (p - a)).imag, (d.conjugate() * (q - a)).imag
            if s >= -TINY:
                inner.append(p)
            if s <= TINY:
                outer.append(p)
            if min(s, t) < -TINY and max(s, t) > TINY:
                cut = p + (q - p) * s / (s - t)
                inner.append(cut)
                outer.append(cut)
        if len(outer) > 2 and _area(outer) > TINY:
            out.append(outer)
        rest = inner
        if len(rest) < 3 or _area(rest) < TINY:
            break
    return out


def _uncovered(parts, a, b, cover):
    """What remains of the parts of the segment ab when a convex polygon covers it; its border does not."""
    low, high = 0.0, 1.0
    for p, q in _sides(cover):
        d = (q - p) / abs(q - p)
        s, t = ((d.conjugate() * (x - p)).imag - 1e-5 for x in (a, b))
        if s < 0 and t < 0:
            return parts
        if s < 0:
            low = max(low, s / (s - t))
        elif t < 0:
            high = min(high, s / (s - t))
    if high <= low:
        return parts
    pieces = [piece for s, e in parts for piece in ((s, min(e, low)), (max(s, high), e))]
    return [(s, e) for s, e in pieces if e - s > 1e-4]


def _merged(parts):
    """Intervals joined where they touch: edges of several layers that end on the same line."""
    out = []
    for s, e in sorted(parts):
        if out and s <= out[-1][1] + 1e-2:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out
