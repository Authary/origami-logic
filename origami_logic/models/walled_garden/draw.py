"""Drawings of a garden: relief, crease pattern, folding and reading steps."""

from __future__ import annotations

import math
from bisect import bisect_left

from ...output.colours import MOUNTAIN, VALLEY
from ...output.svg import document, num as _n, step_sheet, text, wrap
from .fold import creases, facets, standing
from .plan import Garden

SHEET, LIT, SHADED, EDGE, SEAM, SHADOW = "#fbfaf5", "#e9e7de", "#b9bfc2", "#6f7a78", "#dcdad0", "#c2cbd0"
INK, PRESS, PRESS_DARK, BED = "#16302a", "#ff7f50", "#7a2408", "#2f7d55"
GROUND = "#2f6b4f"
STYLE = {"M": f'stroke="{MOUNTAIN}"', "V": f'stroke="{VALLEY}" stroke-dasharray="5 2.5"'}


def view(g: Garden, S, turn, tilt, width, press=frozenset(), labels=True) -> tuple[list[str], float]:
    """The relief seen from afar, as SVG elements and their height. turn: degrees about the
    vertical; tilt: height of the viewer in degrees, 90 being straight above."""
    W, H = g.X.ground, g.Y.ground
    co, si = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    ce, se = math.cos(math.radians(tilt)), math.sin(math.radians(tilt))

    def P(x, y, z):
        a, b = x - W / 2, y - H / 2
        return a * co - b * si, (a * si + b * co) * se - z * ce
    seen = [P(x, y, z) for x in (0, W) for y in (0, H) for z in (0, 1)]
    left, top = min(p[0] for p in seen), min(p[1] for p in seen)
    pad = 0.35
    k = width / (max(p[0] for p in seen) - left + 2 * pad)
    height = (max(p[1] for p in seen) - top + 2 * pad) * k

    def at(x, y, z=0.0):
        a, b = P(x, y, z)
        return f"{_n((a - left + pad) * k)} {_n((b - top + pad) * k)}"

    def pen(x):
        return _n(max(0.35, min(2, x * k / 45)))

    def loop(*points):
        return "M" + "L".join(at(*p) for p in points) + "z"
    d = 0.12
    out = [f'<path d="{loop((d, d, -.16), (W + d, d, -.16), (W + d, H + d, -.16), (d, H + d, -.16))}" fill="#000" opacity=".22"/>',
           f'<path d="{loop((0, 0), (W, 0), (W, H), (0, H))}" fill="{SHEET}" stroke="{EDGE}" stroke-width="{pen(1)}"/>']
    gx, gy = [0.0, *(l.g for l in g.X.lines), W], [0.0, *(l.g for l in g.Y.lines), H]

    # thin seams where the hidden pleats meet the ground
    v, h = standing(g, S)
    seams = []
    for i, l in enumerate(g.X.lines):
        seams += [f"M{at(l.g, gy[a])}L{at(l.g, gy[b])}" for a, b in _runs(j for j in range(len(gy) - 1) if (i, j) not in v)]
    for j, l in enumerate(g.Y.lines):
        seams += [f"M{at(gx[a], l.g)}L{at(gx[b], l.g)}" for a, b in _runs(i for i in range(len(gx) - 1) if (j, i) not in h)]
    out.append(f'<path d="{"".join(seams)}" stroke="{SEAM}" stroke-width="{pen(1)}" fill="none"/>')

    # the light comes from the viewer's left; shadows are too short to reach the next wall
    lx, ly = 0.68 * co + 0.3 * si, 0.3 * co - 0.68 * si
    walls, shade = [], []
    fx, fy = (1 if si >= 0 else -1), (1 if co >= 0 else -1)
    for r in sorted(S, key=lambda r: r.ground):
        x0, y0, x1, y1 = r.ground
        for a, b, c, e in ((x0, y0, x1, y0), (x0, y1, x1, y1), (x0, y0, x0, y1), (x1, y0, x1, y1)):
            shade.append(loop((a, b), (c, e), (c + lx * r.h, e + ly * r.h), (a + lx * r.h, b + ly * r.h)))
        # cut at every line, the pieces lie on a grid: ordering them by grid steps towards the
        # viewer is a correct painter's order
        i0, i1, j0, j1 = bisect_left(gx, x0), bisect_left(gx, x1), bisect_left(gy, y0), bisect_left(gy, y1)
        walls += [(fx * (2 * i + 1) + fy * 2 * j, r, (gx[i], gy[j], gx[i + 1], gy[j]), True)
                  for j in (j0, j1) for i in range(i0, i1)]
        walls += [(fx * 2 * i + fy * (2 * j + 1), r, (gx[i], gy[j], gx[i], gy[j + 1]), False)
                  for i in (i0, i1) for j in range(j0, j1)]
    out.append(f'<path d="{"".join(shade)}" fill="{SHADOW}" stroke="{SHADOW}" stroke-width=".4"/>')
    if labels:
        for r in g.rects:
            if r.innermost:
                x0, y0, x1, y1 = r.ground
                x, y = map(float, at((x0 + x1) / 2, (y0 + y1) / 2).split())
                size = 0.66 * k * min(1, 2.2 / max(2, len(r.name)))  # long names in small beds
                out.append(text(x, y + 0.2 * size, size, r.name, BED if r in S else EDGE, "middle", 700,
                                1 if r in S else 0.55))
    # the more a wall looks to the viewer's right, the darker
    dark = {True: 0.5 - 0.5 * si * fy, False: 0.5 + 0.5 * co * fx}
    for _, r, (a, b, c, e), across in sorted(walls, key=lambda w: w[0]):
        hot = r in press
        base, over = (PRESS, PRESS_DARK) if hot else (LIT, SHADED)
        face = loop((a, b), (c, e), (c, e, r.h), (a, b, r.h))
        out.append(f'<path d="{face}" fill="{base}" stroke="{base}" stroke-width=".5"/>'
                   f'<path d="{face}" fill="{over}" opacity="{_n(dark[across] * (.35 if hot else 1))}"/>'
                   f'<path d="M{at(a, b, r.h)}L{at(c, e, r.h)}M{at(a, b)}L{at(c, e)}" stroke="{EDGE}" '
                   f'stroke-width="{pen(1.3)}" stroke-linecap="round" fill="none"/>')
    return out, height


def _runs(cells):
    """Consecutive numbers joined: (first, last + 1)."""
    out = []
    for i in cells:
        if out and out[-1][1] == i:
            out[-1][1] = i + 1
        else:
            out.append([i, i + 1])
    return out


def relief(g: Garden, S, title, turn, tilt, width=900.0) -> str:
    body, height = view(g, S, turn, tilt, width)
    return document(width, height, body, title, GROUND)


class CreasePattern:
    """The creases of a state, neighbouring ones on a same line joined."""

    def __init__(self, g: Garden, S):
        self.size = g.X.paper, g.Y.paper
        F = facets(g, S)
        self.walls = [f.p for f in F if f.kind == "wall"]
        self.creases: list[tuple[str, tuple, tuple]] = []  # M90, M180, V90 or V180, and two points
        rows: dict[tuple, list] = {}
        for e in creases(F):
            if e.mark not in "MV":
                continue
            kind, (a, b) = f"{e.mark}{abs(e.angle)}", e.p
            for d in (0, 1):
                if abs(a[d] - b[d]) < 1e-9:
                    rows.setdefault((kind, d, round(a[d], 6)), []).append(sorted((a[1 - d], b[1 - d])))
                    break
            else:
                self.creases.append((kind, a, b))
        for (kind, d, c), spans in rows.items():
            joined = []
            for a, b in sorted(spans):
                if joined and a - joined[-1][1] < 1e-6:
                    joined[-1][1] = b
                else:
                    joined.append([a, b])
            self.creases += [(kind, (c, a), (c, b)) if d == 0 else (kind, (a, c), (b, c)) for a, b in joined]

    def draw(self, width) -> tuple[list[str], float]:
        k = width / self.size[0]
        height = self.size[1] * k

        def at(p):
            return f"{_n(p[0] * k)} {_n(p[1] * k)}"
        w = max(0.5, min(1.8, k / 14))
        paths: dict[str, list[str]] = {}
        for kind, a, b in self.creases:
            paths.setdefault(kind, []).append(f"M{at(a)}L{at(b)}")
        walls = "".join("M" + "L".join(map(at, p)) + "z" for p in self.walls)
        return [f'<path d="M0 0H{_n(width)}V{_n(height)}H0z" fill="{SHEET}" stroke="{INK}" stroke-width="2"/>',
                f'<path d="{walls}" fill="{SHADED}" opacity=".75"/>',
                *(f'<path d="{"".join(d)}" fill="none" {STYLE[kind[0]]} '
                  f'stroke-width="{_n(w if kind.endswith("180") else .6 * w)}"/>' for kind, d in paths.items())], height

    def svg(self, title, width=900.0) -> str:
        body, height = self.draw(width)
        return document(width, height, body, title, SHEET)


def corner(size: float) -> list[str]:
    """The one special fold, enlarged: the paper round the first corner of an empty court."""
    from ...logic.formula import Const
    g = Garden(Const(False), [])
    a, b, k = g.X.lines[0].s - 0.8, g.Y.lines[0].s - 0.8, size / 3.6
    out = [f'<svg width="{_n(size)}" height="{_n(size)}" viewBox="0 0 {_n(size)} {_n(size)}">'
           f'<rect width="{_n(size)}" height="{_n(size)}" fill="{SHEET}"/>']
    for kind, p, q in CreasePattern(g, g.everything).creases:
        out.append(f'<path d="M{_n((p[0] - a) * k)} {_n((p[1] - b) * k)}L{_n((q[0] - a) * k)} {_n((q[1] - b) * k)}" '
                   f'{STYLE[kind[0]]} stroke-width="{2.4 if kind.endswith("180") else 1.3}"/>')
    out += [f'<circle cx="{_n(x * k)}" cy="{_n(y * k)}" r="5" fill="{PRESS}"/>' for x in (.8, 2.8) for y in (.8, 2.8)]
    return [*out, "</svg>"]


def _pleats(g: Garden, k, down) -> list[str]:
    """The sheet with its pleats marked: across it, or, once these are folded, down it."""
    W, H = g.X.paper * k, (g.Y.ground if down else g.Y.paper) * k
    out = [f'<path d="M0 0H{_n(W)}V{_n(H)}H0z" fill="{SHEET}" stroke="{INK}" stroke-width="1.5"/>']

    def line(c, vertical, style):
        c *= k
        return f'<path d="{f"M{_n(c)} 0V{_n(H)}" if vertical else f"M0 {_n(c)}H{_n(W)}"}" {style} stroke-width=".9"/>'
    if down:
        out += [line(l.g, False, f'stroke="{EDGE}"') for l in g.Y.lines]
    for l in (g.X if down else g.Y).lines:
        out += [line(l.s + (2 * l.h if l.dir > 0 else 0), down, STYLE["M"]), line(l.s + l.h, down, STYLE["V"])]
    return out


def _several(n, word) -> str:
    return f"{n} {word}{'s' * (n != 1)}"


def making(g: Garden) -> list[tuple]:
    """How to fold the whole garden: (what to draw, text)."""
    out = []
    if g.rects:
        out = [(("pleats", False), f"Fold {_several(len(g.Y.lines), 'pleat')} across the sheet and tuck them underneath."),
               (("pleats", True), f"Fold {_several(len(g.X.lines), 'pleat')} down the sheet and tuck them underneath.")]
    out.append((("view", frozenset(), frozenset(), False), "Bare ground. All the walls are hidden under it."
                if g.rects else "Bare ground: there is nothing to fold."))
    for d in range(g.depth + 1):
        new = [r for r in g.rects if r.depth == d]
        what = [_several(n, word) for n, word in ((sum(r.kind == "court" for r in new), "court"),
                                                  (sum(r.innermost for r in new), "bed")) if n]
        out.append((("view", frozenset(r for r in g.rects if r.depth <= d), frozenset(), True),
                    f"Draw out and raise {' and '.join(what)}{', one level in' if d else ''}. Gather each corner."))
    return out


def steps(g: Garden, env, pattern: CreasePattern, title, lines, turn, tilt, limit=None) -> tuple[str, int]:
    """One sheet: crease pattern and corner, how to fold the garden, how to read it for `env`."""
    def top(y):
        wide = 580.0
        if pattern.size[1] > 1.3 * pattern.size[0]:
            wide *= 1.3 * pattern.size[0] / pattern.size[1]
        drawing, h = pattern.draw(wide)
        out = [f'<g transform="translate(12 {_n(y)})">', *drawing, "</g>"]
        if g.rects:
            x = 624.0
            note = ("The corner, enlarged: the only special fold. The four orange points meet at the foot of the "
                    "corner, and the square between them goes into the two walls and under the floor. Mountains are "
                    "red, valleys dashed blue; thick lines fold right over, thin ones stop at a right angle. Grey "
                    "strips become walls.")
            words = [text(x, y + 286 + 16 * i, 12.5, l, INK) for i, l in enumerate(wrap(note, 40, 13))]
            out += [f'<g transform="translate({_n(x)} {_n(y)})">', *corner(264), "</g>", *words]
            h = max(h, 286 + 16 * len(words))
        return out, h

    def cells(steps):
        return [(lambda what=what: _cell(g, what, turn, tilt), words) for what, words in steps]
    values = ", ".join(f"{v} = {'T' if b else 'F'}" for v, b in env.items())
    read = [(("view", s.state, s.press, True), s.text) for s in g.reading(env)]
    return step_sheet(title, lines, top, [("Folding the garden", cells(making(g))),
                                          (f"Reading it{' for ' + values if values else ''}", cells(read))],
                      limit, INK, GROUND)


def _cell(g, what, turn, tilt, width=272.0):
    if what[0] == "view":
        _, S, press, labels = what
        body, h = view(g, S, turn, tilt, width, press, labels)
        return ['<g transform="translate(6 0)">', *body, "</g>"], h
    k = min(width / g.X.paper, width / g.Y.paper) * 0.95
    down = what[1]
    H = (g.Y.ground if down else g.Y.paper) * k
    return [f'<g transform="translate({_n(6 + (width - g.X.paper * k) / 2)} 6)">', *_pleats(g, k, down), "</g>"], H + 12
