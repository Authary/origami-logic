"""Drawings of the strips: folded, crease pattern, folding steps (docs/tanzaku.md, "Drawings")."""

from __future__ import annotations

import math
from xml.sax.saxutils import escape

import numpy as np

from .geometry import Curtain, Ribbon

FRONT, BACK, EDGE, INK, FAINT = "#2437c9", "#ffffff", "#10174f", "#15183a", "#8a90b8"
MOUNTAIN, VALLEY = "#d22b1f", "#2437c9"
GROUND = "#ffd23e"  # white paper needs a coloured ground to be seen
MAX_STEPS = 400  # on one sheet: beyond, it is too heavy for a browser
FONT = "'Zen Kaku Gothic New','Hiragino Sans',Arial,sans-serif"
CREASES = {"U": f'stroke="{INK}" stroke-width="1.3"', "F": f'stroke="{FAINT}" stroke-width=".8"',
           "M": f'stroke="{MOUNTAIN}" stroke-width="2" stroke-dasharray="9 3 2 3"',
           "V": f'stroke="{VALLEY}" stroke-width="2" stroke-dasharray="6 3"'}


def _n(x) -> str:
    s = f"{x:.2f}".rstrip("0").rstrip(".")
    return "0" if s == "-0" else s


def _points(poly, X, Y, dx=0.0, dy=0.0) -> str:
    return " ".join(f"{_n(X(x) + dx)},{_n(Y(y) + dy)}" for x, y in poly)


def _text(x, y, size, text, anchor="start", weight=400, fill=INK, opacity=1.0) -> str:
    fade = f' opacity="{opacity}"' if opacity < 1 else ""
    return (f'<text x="{_n(x)}" y="{_n(y)}" font-size="{_n(size)}" font-weight="{weight}" '
            f'text-anchor="{anchor}" fill="{fill}"{fade}>{escape(text)}</text>')


def _svg(w, h, body, title, ground) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {_n(w)} {_n(h)}" width="{_n(w)}" '
            f'height="{_n(h)}" font-family="{FONT}">\n<title>{escape(title)}</title>\n'
            f'<rect width="{_n(w)}" height="{_n(h)}" fill="{ground}"/>\n' + "\n".join(body) + "\n</svg>")


def _flap(poly, front, X, Y, k, shadow) -> str:
    d = shadow * k
    return (f'<polygon points="{_points(poly, X, Y, d, 1.4 * d)}" fill="#000" opacity=".16"/>'
            f'<polygon points="{_points(poly, X, Y)}" fill="{FRONT if front else BACK}" stroke="{EDGE}" '
            f'stroke-width="{_n(max(0.9, min(1.4, 0.006 * k)))}" stroke-linejoin="round"/>')


def _rail(x, top, bottom, label, y, size, on) -> str:
    """One of the lines T and F: solid if the ribbon ends on it."""
    dash = "" if on else ' stroke-dasharray="2 5"'
    return (f'<path d="M{_n(x)} {_n(top)}V{_n(bottom)}" stroke="{INK}" stroke-width="{1.6 if on else 0.8}"{dash}/>'
            + _text(x, y, size, label, "middle", 700 if on else 400, opacity=1 if on else 0.55))


def folded_ribbon(r: Ribbon, title: str, k=150.0, pad=0.12) -> str:
    ys = [y for f in r.flaps for _, y in f.poly]
    top, wide = min(ys), max(1, *(abs(x) for f in r.flaps for x, _ in f.poly)) + pad
    X, Y = lambda x: (x + wide) * k, lambda y: (y - top + pad) * k
    H = (max(ys) - top + 2 * pad + 0.2) * k
    body = [_rail(X(x), 0, H - 0.19 * k, t, H - 0.04 * k, 0.14 * k, r.value == (x > 0))
            for x, t in ((-1, "F"), (1, "T"))]
    shadow = min(0.02, 0.12 * r.strip.width)
    body += [_flap(f.poly, f.front, X, Y, k, shadow) for f in r.flaps]
    return _svg(2 * wide * k, H, body, title, GROUND)


def folded_curtain(c: Curtain, title: str, env=None, k=60.0) -> str:
    """With `env`, its ribbon stands on a lighter ground."""
    fs = max(0.2, 13 / k)
    P = np.array([f.poly for f in c.flaps]).reshape(-1, 2)
    (left, top), (right, bottom) = P.min(axis=0), P.max(axis=0)
    left = min(left, *(q.zero - 1 - fs for q in c.columns))
    right = max(right, *(q.zero + 1 + fs for q in c.columns))
    X, Y = lambda x: (x - left + 0.1) * k, lambda y: (y - top + 0.12) * k
    W, H = (right - left + 0.2) * k, (bottom - top + 0.4 + 2.8 * fs) * k
    chosen = None if env is None else c.column(env)
    body = []
    if chosen:
        x0, x1 = max(0, X(chosen.zero - c.pitch / 2)), min(W, X(chosen.zero + c.pitch / 2))
        body.append(f'<rect class="chosen" x="{_n(x0)}" y="0" width="{_n(x1 - x0)}" height="{_n(H)}" fill="#fff" opacity=".45"/>')
    for q in c.columns:
        body += [_rail(X(q.zero + d), Y(c.height), Y(bottom + 0.12), t, Y(bottom + 0.14 + fs), fs * k,
                       q.value == (d > 0)) for d, t in ((-1, "F"), (1, "T"))]
        body.append(_text(X(q.zero), Y(bottom + 0.2 + 2.4 * fs), 0.95 * fs * k, q.name, "middle",
                          700 if q is chosen else 400))
    shadow = min(0.03, 0.12 * c.strip.width)
    body += [_flap(f.poly, f.front, X, Y, k, shadow) for f in c.flaps]
    return _svg(W, H, body, title, GROUND)


def _rows(lines, length, skew, w, gap, W, clip) -> tuple[list[str], float]:
    """The strip laid flat, white side up, in as many rows as it needs, and their height.
    `lines` are (t, s, mark, label); `clip` is a prefix of ids, unique in the document."""
    total = length + 2 * skew
    # large enough for the labels of the two closest creases
    need = 8 * max([1, *(len(label) for *_, label in lines)]) + 6
    k = max((W - 24) / total, min(260, need / gap))
    span = (W - 24) / k
    n = max(1, math.ceil(total / span - 1e-9))
    tall = max(16, w * k)
    pitch = tall + 44
    marks, labels = [[] for _ in range(n)], [[] for _ in range(n)]

    def X(t, i):
        return 12 + (t + skew - i * span) * k

    for t, s, mark, label in lines:
        y0 = lambda i: i * pitch + 6  # noqa: E731
        for i in range(max(0, math.floor((t - abs(s) + skew) / span)),
                       min(n - 1, math.floor((t + abs(s) + skew) / span)) + 1):
            marks[i].append(f'<path d="M{_n(X(t + s, i))} {_n(y0(i))}L{_n(X(t - s, i))} '
                            f'{_n(y0(i) + tall)}" {CREASES[mark]}/>')
        i = min(n - 1, max(0, math.floor((t - s + skew) / span)))
        if label:
            labels[i].append(_text(X(t - s, i), y0(i) + tall + 15, 13, label, "middle",
                                   400 if mark == "F" else 700, FAINT if mark == "F" else INK))
    out = []
    for i in range(n):
        y0, y1 = i * pitch + 6, i * pitch + 6 + tall
        paper = [(X(skew, i), y0), (X(length + skew, i), y0), (X(length - skew, i), y1), (X(-skew, i), y1)]
        out += [f'<clipPath id="{clip}{i}"><rect x="12" y="{_n(i * pitch)}" width="{_n(W - 24)}" '
                f'height="{_n(pitch)}"/></clipPath>',
                f'<g clip-path="url(#{clip}{i})"><polygon points="{_points(paper, float, float)}" '
                f'fill="{BACK}" stroke="{EDGE}" stroke-width="1.2"/>', *marks[i], "</g>", *labels[i]]
    return out, n * pitch


def _pattern(model, unassigned, W, clip):
    if isinstance(model, Curtain):
        lines, length = [(c.t, c.s, c.mark, c.label) for c in model.creases], model.length
        strip = model.strip
    else:
        strip = model.strip
        cos = math.cos(strip.theta)
        length, skew = strip.length / cos, strip.width / 2 * math.tan(strip.theta)
        lines = [(c.pos / cos, skew, "U" if unassigned else m, c.label)
                 for c, m in zip(strip.creases, model.marks)]
    return _rows(lines, length, strip.width / 2 * math.tan(strip.theta), strip.width,
                 min(strip.lengths) / math.cos(strip.theta), W, clip)


def pattern(model: Ribbon | Curtain, title: str, unassigned=False, W=900.0) -> str:
    """With `unassigned`, all the creases are alike: which ones to fold depends on the inputs."""
    body, H = _pattern(model, unassigned, W, "cp")
    return _svg(W, H, body, title, "#fff")


def step_text(model: Ribbon | Curtain, i: int) -> str:
    done = i == len(model.folds)
    flat = model.trailing if done else model.folds[i].flat
    text = f"Leave {', '.join(flat)} flat. " if flat else ""
    if isinstance(model, Curtain):
        start = "" if i else f"Start with {model.columns[0].name or 'the only ribbon'}. "
        return start + text + ("The curtain is finished." if done else model.folds[i].text)
    return text + (f"The end rests on {'T' if model.value else 'F'}." if done else model.folds[i].text)


class _Steps:
    """One drawing per fold, a window that follows the folder's hands."""

    def __init__(self, model: Ribbon | Curtain, size: float):
        self.model, self.size = model, size
        self.curtain = isinstance(model, Curtain)
        self.R = max(0.45, min(1.3, 7 * min(model.strip.lengths)))  # half of the window's side
        P = np.array([f.poly for f in model.flaps])
        self.lo, self.hi = P.min(axis=1), P.max(axis=1)

    def _strip(self, i, y):
        """The strip going straight on from flap i, a little beyond the window; the paper of
        the crease being folded, its two sides (from, to) as directions, and the crease."""
        m, R, f = self.model, self.R, self.model.flaps[i]
        last = i == len(m.folds)
        if self.curtain:
            g, a, b = m.segments[i], m.stops[i], m.stops[i + 1]
            cut = b.t + 3 * R
            end = m.stops[-1] if last or cut >= m.length else type(b)(cut, 0.0, "B")
            q = m.quad(g, a, b)
            return m.quad(g, a, end), (q[1], q[2]), g.d, None if last else m.segments[i + 1].d
        way, cos = 1 if f.front else -1, math.cos(m.strip.theta)
        x, y0 = f.poly[0][0], f.start * m.tan
        cut = min((f.end if last else m.strip.length) - f.start,
                  y / m.tan - f.start + 2 * R / min(1, m.tan) + 1)
        x2, y2 = x + way * cut, y0 + cut * m.tan
        d = (way * cos, math.sin(m.strip.theta))
        return ([(x, y0 - m.h), (x2, y2 - m.h), (x2, y2 + m.h), (x, y0 + m.h)],
                (f.poly[1], f.poly[2]), d, (-d[0], d[1]))

    def draw(self, i, left, top) -> str:
        m, R, size = self.model, self.R, self.size
        done, k = i == len(m.folds), size / (2 * R)
        if done:
            x, y = m.end if self.curtain else (m.end, m.strip.length * m.tan)
        else:
            x, y = m.folds[i].x, m.folds[i].y
        if not self.curtain and R > 1.2:
            x = 0.0  # the whole width fits: keep the lines T and F in place
        X, Y = lambda u: (u - x + R) * k, lambda v: (v - y + R) * k
        body = [f'<rect width="{_n(size)}" height="{_n(size)}" fill="{GROUND}"/>']
        if not self.curtain:
            for u, t in ((-1, "F"), (1, "T")):
                body.append(f'<path d="M{_n(X(u))} 0V{_n(size)}" stroke="{INK}" stroke-width=".8" '
                            f'stroke-dasharray="2 5"/>' + _text(X(u) + 4, 13, 13, t))
        c = np.array((x, y))
        seen = (self.hi[:i] > c - R).all(axis=1) & (self.lo[:i] < c + R).all(axis=1)
        shadow = 0.72 / k
        body += [_flap(m.flaps[j].poly, m.flaps[j].front, X, Y, k, shadow) for j in np.flatnonzero(seen)]
        paper, (p, q), d, out = self._strip(i, y)
        front = m.flaps[i].front
        body.append(_flap(paper, front, X, Y, k, shadow))
        if not done:
            body.append(f'<path d="M{_points([p], X, Y)}L{_points([q], X, Y)}" stroke="{BACK if front else FRONT}" '
                        'stroke-width="2.4" stroke-dasharray="5 3"/>')
            body.append(self._arrow(X((p[0] + q[0]) / 2), Y((p[1] + q[1]) / 2), d, out))
        return (f'<svg x="{_n(left)}" y="{_n(top)}" width="{_n(size)}" height="{_n(size)}" '
                f'viewBox="0 0 {_n(size)} {_n(size)}">{"".join(body)}</svg>'
                f'<rect x="{_n(left)}" y="{_n(top)}" width="{_n(size)}" height="{_n(size)}" fill="none" '
                f'stroke="{INK}" stroke-width="1.2"/>')

    def _arrow(self, x, y, d, out) -> str:
        """From the strip going on in direction d to where the fold sends it, direction out."""
        l = 0.19 * self.size
        mx, my = d[0] + out[0], d[1] + out[1]
        z = math.hypot(mx, my)
        A, B = (x + d[0] * l, y + d[1] * l), (x + out[0] * l, y + out[1] * l)
        C = (x + mx / z * 1.7 * l, y + my / z * 1.7 * l)
        e = math.atan2(B[1] - C[1], B[0] - C[0])

        def P(a, b):
            return f"{_n(B[0] + a * math.cos(e) - b * math.sin(e))} {_n(B[1] + a * math.sin(e) + b * math.cos(e))}"
        return (f'<path d="M{_n(A[0])} {_n(A[1])}Q{_n(C[0])} {_n(C[1])} {P(-6, 0)}" fill="none" '
                f'stroke="{MOUNTAIN}" stroke-width="2.2"/>'
                f'<path d="M{P(4, 0)}L{P(-8, 6)}L{P(-8, -6)}z" fill="{MOUNTAIN}"/>')


def _wrap(text, width, most=3):
    lines = [""]
    for word in text.split(" "):
        if lines[-1] and len(lines[-1]) + 1 + len(word) > width:
            lines.append("")
        lines[-1] = f"{lines[-1]} {word}".strip()
    return lines if len(lines) <= most else [*lines[:most - 1], lines[most - 1] + " …"]


def steps(model: Ribbon | Curtain, title: str, lines: list[str], limit=None, W=900.0) -> str:
    """One sheet: crease pattern, then a drawing per fold and the finished model. `lines` go
    under the title; `limit`: at most this number of drawings, never more than MAX_STEPS."""
    count = len(model.folds) + 1
    shown = min(count, limit or MAX_STEPS, MAX_STEPS)
    if shown < count:
        lines = [*lines, f"The first {shown} of {count} steps."]
    head = _wrap(title, 62, 4)
    body = [_text(12, 34 + 28 * i, 24, l, weight=700) for i, l in enumerate(head)]
    y = 32 + 28 * len(head)
    for l in (part for line in lines for part in _wrap(line, 120, 6)):
        body.append(_text(12, y, 14, l))
        y += 20
    rows, h = _pattern(model, False, W, "st")
    body += [f'<g transform="translate(0 {_n(y)})">', *rows, "</g>"]
    y += h + 16
    columns = 4
    cell = (W - 24) / columns
    size, tall = cell - 16, cell + 44
    drawings = _Steps(model, size)
    for i in range(shown):
        left, top = 12 + i % columns * cell, y + i // columns * tall
        body.append(drawings.draw(i, left, top))
        body += [_text(left, top + size + 16 + 15 * j, 12.5, l)
                 for j, l in enumerate(_wrap(f"{i + 1}. {step_text(model, i)}", 31))]
    return _svg(W, y + math.ceil(shown / columns) * tall, body, title, "#fff")
