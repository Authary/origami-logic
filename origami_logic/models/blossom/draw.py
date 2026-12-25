"""The drawing of a blossom, open or seen from above once folded."""

from __future__ import annotations

import cmath
import math
from xml.sax.saxutils import escape

import numpy as np

from .layout import COPIES
from .sheet import BlossomPattern, Panel, turn
from .tree import Literal

TABLE, INK = "#d3c6b0", "#3b3630"
COLOURS = {  # (output folded, output flat)
    "AND": ((38, 84, 124), (186, 201, 211)), "OR": ((205, 83, 52), (233, 203, 187)),
    "CENTRE": ((176, 122, 24), (236, 224, 196)), "BAND": ((222, 170, 62), (252, 247, 236))}
SHADOW = (0.16, -0.28, 0.0)  # per unit of height
MOUNTAIN, VALLEY = "#c8102e", "#0b4fd6"
LIGHT = np.array([-0.3, 0.75, 0.6]) / np.linalg.norm([-0.3, 0.75, 0.6])


def svg(p: BlossomPattern, env=None, width=1000.0) -> str:
    t = p.folds(env) if env is not None else None
    on = [False] * (len(p.spots) + 1) if t is None else [abs(f[0]) > 1e-12 for f in t]
    shown, labels = list(p.whole(env)), []
    ends = list(_label_places(p, env))
    for c in range(COPIES):
        labels += [(i, e @ turn(c).T) for i, e in ends]
    corners = np.vstack([x for _, x in shown] + [e for _, e in labels])
    low = corners[:, 2].min()
    if env is not None:  # the shadows too
        corners = np.vstack([corners, corners + np.outer(corners[:, 2] - low + 0.12, SHADOW)])
    lo, hi = corners[:, :2].min(0), corners[:, :2].max(0)
    mid, half = (lo + hi) / 2, (hi - lo).max() / 2 * 1.04 + 0.15
    k = width / (2 * half)

    def xy(q):
        return f"{(q[0] - mid[0] + half) * k:.2f},{(half - q[1] + mid[1]) * k:.2f}"

    def poly(pts, fill, extra=""):
        return f'<polygon points="{" ".join(map(xy, pts))}" fill="{fill}"{extra}/>'

    under, over = [], []
    if env is not None:
        shown.sort(key=lambda s: s[1][:, 2].mean())
    for q, x in shown:
        base = COLOURS[q.kind][0 if on[q.spot] else 1]
        if env is None:
            under.append(poly(x, INK, f' stroke="{INK}" stroke-width="{.03 * _size(p, q) * k:.3f}"'))
            over.append(poly(x, _hex(base, 1), f' stroke="{_hex(base, 1)}" stroke-width="{.003 * k:.3f}"'))
            continue
        n = np.cross(x[1] - x[0], x[2] - x[0])
        c = _hex(base, 1 + 0.6 * (abs(n @ LIGHT) / np.linalg.norm(n) - LIGHT[2]))
        over.append(poly(x, c, f' stroke="{c}" stroke-width="{.004 * k:.3f}"'))
        under.append(poly(x + np.outer(x[:, 2] - low + 0.12, SHADOW), INK))
    lines = _crease_lines(p, xy, k) if env is None else []
    text = []
    for i, e in labels:
        s = p.spots[i]
        label = str(s.node)
        size = s.size * k * min(0.24, 0.8 / len(label))
        x, y = xy(e[0]).split(",")
        text.append(f'<text x="{x}" y="{float(y) + .35 * size:.2f}" font-size="{size:.3f}" '
                    f'fill="{INK}">{escape(label)}</text>')
    n = f"{width:.0f}"
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{n}" height="{n}" viewBox="0 0 {n} {n}">',
        f"<title>{escape(p.text)}</title>", f'<rect width="{n}" height="{n}" fill="{TABLE}"/>',
        f'<g opacity="{1 if env is None else 0.2}">', *under, "</g>",
        '<g stroke-linejoin="round">', *over, *lines, "</g>",
        '<g font-family="Georgia, serif" font-style="italic" text-anchor="middle">', *text,
        "</g>", "</svg>"])


def _size(p: BlossomPattern, q: Panel) -> float:
    return 1.0 if q.spot < 0 else p.spots[q.spot].size


def _label_places(p: BlossomPattern, env):
    m = None if env is None else p.motions(env)
    for i, s in enumerate(p.spots):
        if isinstance(s.node, Literal):
            z = [s.at - 0.16 * s.size * cmath.exp(1j * s.out)]
            yield i, (np.array([[z[0].real, z[0].imag, 0.0]]) if m is None
                      else p.panel_motion(m, Panel((), "BAND", i, 0))(z))


def _crease_lines(p: BlossomPattern, xy, k) -> list[str]:
    out = []
    for c in range(COPIES):
        turned = cmath.exp(1j * (2 * math.pi * c / COPIES + math.pi / 2))
        for a, b, d, size in p.creases():
            a, b = a * turned, b * turned
            dash = "" if d > 0 else f' stroke-dasharray="{.05 * size * k:.3f} {.035 * size * k:.3f}"'
            out.append(f'<path d="M{xy((a.real, a.imag))}L{xy((b.real, b.imag))}" '
                       f'stroke="{MOUNTAIN if d > 0 else VALLEY}" '
                       f'stroke-width="{.014 * size * k:.3f}"{dash}/>')
    return out


def _hex(rgb, shade: float) -> str:
    return "#" + "".join(f"{min(255, max(0, round(c * shade))):02x}" for c in rgb)
