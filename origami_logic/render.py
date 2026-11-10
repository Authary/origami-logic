"""SVG and FOLD output."""

from __future__ import annotations

import json
from xml.sax.saxutils import escape

from .geometry import ConvexPaper
from .pattern import MOUNTAIN, VALLEY, Arrangement, Port

COLORS = {MOUNTAIN: "#c62828", VALLEY: "#1565c0"}
DASH = {MOUNTAIN: "", VALLEY: "stroke-dasharray:0.12 0.08;"}


def to_svg(arr: Arrangement, paper: ConvexPaper, state: list[int] | None = None,
           ports: list[tuple[Port, bool | None]] = (), scale: float = 60.0,
           title: str = "") -> str:
    """Without `state`: the generic pattern (mandatory black, optional grey/blue).
    With `state`: the folded MV assignment (mountains red solid, valleys blue dashed)."""
    xs = [c.real for c in paper.corners]
    ys = [c.imag for c in paper.corners]
    pad = 1.2
    x0, x1, y0, y1 = min(xs) - pad, max(xs) + pad, min(ys) - pad, max(ys) + pad
    w, h = (x1 - x0) * scale, (y1 - y0) * scale
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0f}" height="{h:.0f}" '
           f'viewBox="{x0} {-y1} {x1 - x0} {y1 - y0}">',
           f'<rect x="{x0}" y="{-y1}" width="{x1 - x0}" height="{y1 - y0}" fill="white"/>']
    if title:
        out.append(f'<title>{escape(title)}</title>')
    pts = " ".join(f"{c.real},{-c.imag}" for c in paper.corners)
    out.append(f'<polygon points="{pts}" fill="#fffdf5" stroke="#888" stroke-width="0.02"/>')
    for e, (u, v, allowed, opt) in enumerate(arr.edges):
        a, b = arr.vertices[u], arr.vertices[v]
        if state is None:
            mv = allowed[-1] if len(allowed) == 1 else MOUNTAIN
            color = "#222" if not opt else ("#7b1fa2" if len(allowed) == 2 else "#5c8fd6")
            style = f"stroke:{color};stroke-width:{0.035 if not opt else 0.025};{DASH[mv]}"
        else:
            mv = state[e]
            if not mv:
                continue
            style = f"stroke:{COLORS[mv]};stroke-width:0.06;{DASH[mv]}"
        out.append(f'<line x1="{a.real:.5f}" y1="{-a.imag:.5f}" x2="{b.real:.5f}" '
                   f'y2="{-b.imag:.5f}" style="{style}stroke-linecap:round"/>')
    for port, val in ports:
        p, d = port.point, port.direction
        tip = p + 0.5 * d
        out.append(f'<line x1="{p.real:.4f}" y1="{-p.imag:.4f}" x2="{tip.real:.4f}" y2="{-tip.imag:.4f}" '
                   f'style="stroke:#2e7d32;stroke-width:0.03"/>')
        label = port.name + ("" if val is None else ("=T" if val else "=F"))
        out.append(f'<text x="{p.real + 0.25:.3f}" y="{-p.imag - 0.2:.3f}" font-size="0.8" font-weight="bold" '
                   f'fill="#2e7d32" font-family="sans-serif">{escape(label)}</text>')
    out.append("</svg>")
    return "\n".join(out)


def svg_to_pdf(svg: str, path: str) -> None:
    """Write the SVG as a vector PDF (needs the optional `cairosvg` package)."""
    try:
        import cairosvg
    except ImportError as err:
        raise RuntimeError("PDF output needs cairosvg: pip install cairosvg") from err
    cairosvg.svg2pdf(bytestring=svg.encode(), write_to=path)


def to_fold(arr: Arrangement, paper: ConvexPaper, state: list[int]) -> str:
    """FOLD file (https://github.com/edemaine/fold) with the active creases and the
    paper boundary; faces are left for the importing tool to compute."""
    verts = [[z.real, z.imag] for z in arr.vertices]
    edges, assign = [], []
    for e, (u, v, _, _) in enumerate(arr.edges):
        if state[e]:
            edges.append([u, v])
            assign.append("M" if state[e] == MOUNTAIN else "V")
    # boundary: paper corners, plus boundary vertices, sorted along the outline
    n = len(paper.corners)
    index = {z: i for i, z in enumerate(arr.vertices)}
    for i in range(n):
        a, b = paper.corners[i], paper.corners[(i + 1) % n]
        on = [z for z in arr.vertices if _on_segment(z, a, b)]
        for z in (a, b):
            if z not in index:
                index[z] = len(verts)
                verts.append([z.real, z.imag])
                on.append(z)
        on = sorted(set(on), key=lambda z: abs(z - a))
        for p, q in zip(on, on[1:]):
            edges.append([index[p], index[q]])
            assign.append("B")
    return json.dumps({
        "file_spec": 1.1, "file_creator": "origami_logic",
        "frame_classes": ["creasePattern"],
        "vertices_coords": verts, "edges_vertices": edges,
        "edges_assignment": assign,
    })


def _on_segment(z, a, b, eps=1e-6):
    d = b - a
    t = ((z - a) * d.conjugate()).real / abs(d) ** 2
    return abs(((z - a) * d.conjugate()).imag) / abs(d) < eps and -eps <= t <= 1 + eps
