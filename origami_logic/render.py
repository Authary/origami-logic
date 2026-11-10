"""SVG and FOLD output.

Drawing is split in three layers, so that new looks need no change to the rest:

* a `Scene` says *what* to draw: the paper, every crease tagged with its role
  (see `ROLES`), the input/output ports with their values, and the gadgets;
* a `Style` says *how*: line style per crease role (None hides the role), colours,
  fonts, label format, scale. Variants are usually `dataclasses.replace(DEFAULT,
  ...)`; register them in `STYLES` to make them available as `--style name`;
* an `SvgRenderer` turns a scene into SVG with one method per element (paper,
  crease, gadget, port...). For a variation that parameters cannot express,
  subclass it, override the methods concerned and set `renderer=` in the style.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from typing import Callable
from xml.sax.saxutils import escape

from .geometry import ConvexPaper
from .pattern import MOUNTAIN, VALLEY, Arrangement, Port

# --- scene: what to draw ------------------------------------------------------------

# crease roles in the generic pattern...
MANDATORY_MOUNTAIN = "mandatory_mountain"
MANDATORY_VALLEY = "mandatory_valley"
OPTIONAL_VALLEY = "optional_valley"  # used or not; a valley when used (wire valleys)
OPTIONAL_MOUNTAIN = "optional_mountain"  # used or not; a mountain when used
OPTIONAL_EITHER = "optional_either"  # used or not, as a mountain or a valley
# ... and in a folding (only the creases actually folded are in the scene)
FOLDED_MOUNTAIN = "folded_mountain"
FOLDED_VALLEY = "folded_valley"
ROLES = (MANDATORY_MOUNTAIN, MANDATORY_VALLEY, OPTIONAL_VALLEY, OPTIONAL_MOUNTAIN,
         OPTIONAL_EITHER,
         FOLDED_MOUNTAIN, FOLDED_VALLEY)


@dataclass(frozen=True)
class SceneCrease:
    a: complex
    b: complex
    role: str
    mv: int  # MOUNTAIN or VALLEY (for OPTIONAL_EITHER: MOUNTAIN)


@dataclass(frozen=True)
class ScenePort:
    port: Port
    value: bool | None  # None: unknown (generic pattern)


@dataclass(frozen=True)
class SceneGadget:
    name: str  # "NOR", "TRI", "X60"... (see gadgets.ALL)
    center: complex
    radius: float  # its creases lie within this disk


@dataclass
class Scene:
    paper: ConvexPaper
    creases: list[SceneCrease]
    ports: list[ScenePort] = field(default_factory=list)
    gadgets: list[SceneGadget] = field(default_factory=list)
    title: str = ""
    folded: bool = False  # True: a folding for given inputs, False: the generic pattern


def build_scene(arr: Arrangement, paper: ConvexPaper, state: list[int] | None = None,
                ports: list[tuple[Port, bool | None]] = (),
                gadgets: list[SceneGadget] = (), title: str = "") -> Scene:
    """Without `state`: the generic pattern. With `state` (per arrangement edge: 0,
    MOUNTAIN or VALLEY): the folding, with only the folded creases."""
    creases = []
    for e, (u, v, allowed, opt) in enumerate(arr.edges):
        a, b = arr.vertices[u], arr.vertices[v]
        if state is None:
            if not opt:
                mv = allowed[0]
                role = MANDATORY_MOUNTAIN if mv == MOUNTAIN else MANDATORY_VALLEY
            elif len(allowed) == 2:
                mv, role = MOUNTAIN, OPTIONAL_EITHER
            else:
                mv = allowed[0]
                role = OPTIONAL_VALLEY if mv == VALLEY else OPTIONAL_MOUNTAIN
        else:
            mv = state[e]
            if not mv:
                continue
            role = FOLDED_MOUNTAIN if mv == MOUNTAIN else FOLDED_VALLEY
        creases.append(SceneCrease(a, b, role, mv))
    return Scene(paper, creases, [ScenePort(p, v) for p, v in ports], list(gadgets), title,
                 folded=state is not None)


# --- style: how to draw it ----------------------------------------------------------

@dataclass(frozen=True)
class LineStyle:
    color: str
    width: float
    dash: str = ""  # SVG stroke-dasharray, e.g. "0.12 0.08"; "" for a solid line
    linecap: str = "round"

    def css(self) -> str:
        dash = f"stroke-dasharray:{self.dash};" if self.dash else ""
        return f"stroke:{self.color};stroke-width:{self.width};{dash}stroke-linecap:{self.linecap}"


def default_label(port: Port, value: bool | None) -> str:
    return port.name + ("" if value is None else ("=T" if value else "=F"))


@dataclass(frozen=True)
class Style:
    name: str
    description: str
    lines: dict[str, LineStyle | None]  # per crease role; None or missing: not drawn
    scale: float = 60.0  # SVG pixels per unit (the wire spacing is sqrt(3)/2 units)
    pad: float = 1.2  # margin around the paper, in units
    background: str | None = "white"
    paper_fill: str = "#fffdf5"
    paper_stroke: LineStyle | None = LineStyle("#888", 0.02)
    port_color: str = "#2e7d32"
    port_arrow: float = 0.5  # length of the stub drawn along the port's direction
    port_width: float = 0.03
    font_family: str = "sans-serif"
    font_size: float = 0.8
    font_weight: str = "bold"
    label_offset: complex = complex(0.25, 0.2)
    label: Callable[[Port, bool | None], str] = default_label
    gadget_outline: LineStyle | None = None  # circle around each gadget's disk
    gadget_labels: bool = False
    gadget_kinds: frozenset[str] | None = None  # gadgets drawn (None: all)
    renderer: type | None = None  # SvgRenderer subclass (None: SvgRenderer)


_VALLEY_DASH = "0.12 0.08"

DEFAULT = Style(
    "default", "colours: optional creases blue, mountains red, valleys dashed blue",
    lines={
        MANDATORY_MOUNTAIN: LineStyle("#222", 0.035),
        MANDATORY_VALLEY: LineStyle("#222", 0.035, _VALLEY_DASH),
        OPTIONAL_VALLEY: LineStyle("#5c8fd6", 0.025, _VALLEY_DASH),
        OPTIONAL_MOUNTAIN: LineStyle("#5c8fd6", 0.025),
        OPTIONAL_EITHER: LineStyle("#7b1fa2", 0.025),
        FOLDED_MOUNTAIN: LineStyle("#c62828", 0.06),
        FOLDED_VALLEY: LineStyle("#1565c0", 0.06, _VALLEY_DASH),
    })

MONO = replace(
    DEFAULT, name="mono", description="black and white, for printing",
    lines={
        MANDATORY_MOUNTAIN: LineStyle("black", 0.04),
        MANDATORY_VALLEY: LineStyle("black", 0.04, _VALLEY_DASH),
        OPTIONAL_VALLEY: LineStyle("#999", 0.02, _VALLEY_DASH),
        OPTIONAL_MOUNTAIN: LineStyle("#999", 0.02),
        OPTIONAL_EITHER: LineStyle("#999", 0.02, "0.04 0.06"),
        FOLDED_MOUNTAIN: LineStyle("black", 0.06, "0.3 0.08 0.04 0.08"),  # dash-dot
        FOLDED_VALLEY: LineStyle("black", 0.06, _VALLEY_DASH),
    },
    paper_fill="white", paper_stroke=LineStyle("black", 0.03), port_color="black")

GADGETS = replace(
    DEFAULT, name="gadgets", description="default, with each gadget circled and named",
    gadget_outline=LineStyle("#ef6c00", 0.03, "0.1 0.1"), gadget_labels=True)

STYLES: dict[str, Style] = {s.name: s for s in (DEFAULT, MONO, GADGETS)}


def get_style(style: str | Style | None) -> Style:
    if style is None:
        return DEFAULT
    if isinstance(style, Style):
        return style
    try:
        return STYLES[style]
    except KeyError:
        raise ValueError(f"unknown style {style!r} (known: {', '.join(STYLES)})") from None


# --- renderer -----------------------------------------------------------------------

class SvgRenderer:
    """Scene -> SVG. The y axis is flipped (SVG y goes down); every element method
    returns a list of SVG lines, so a subclass can drop, change or add elements."""

    def __init__(self, style: Style):
        self.style = style

    def render(self, scene: Scene) -> str:
        out = self.header(scene)
        out += self.paper(scene.paper)
        for c in scene.creases:
            out += self.crease(c)
        for g in scene.gadgets:
            out += self.gadget(g)
        for p in scene.ports:
            out += self.port(p)
        out += self.footer(scene)
        return "\n".join(out)

    def bounds(self, scene: Scene) -> tuple[float, float, float, float]:
        xs = [c.real for c in scene.paper.corners]
        ys = [c.imag for c in scene.paper.corners]
        pad = self.style.pad
        return min(xs) - pad, max(xs) + pad, min(ys) - pad, max(ys) + pad

    def header(self, scene: Scene) -> list[str]:
        x0, x1, y0, y1 = self.bounds(scene)
        s = self.style.scale
        out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{(x1 - x0) * s:.0f}" '
               f'height="{(y1 - y0) * s:.0f}" viewBox="{x0} {-y1} {x1 - x0} {y1 - y0}">']
        if self.style.background:
            out.append(f'<rect x="{x0}" y="{-y1}" width="{x1 - x0}" height="{y1 - y0}" '
                       f'fill="{self.style.background}"/>')
        if scene.title:
            out.append(f'<title>{escape(scene.title)}</title>')
        return out

    def footer(self, scene: Scene) -> list[str]:
        return ["</svg>"]

    def paper(self, paper: ConvexPaper) -> list[str]:
        pts = " ".join(f"{c.real},{-c.imag}" for c in paper.corners)
        ls = self.style.paper_stroke
        stroke = f' stroke="{ls.color}" stroke-width="{ls.width}"' if ls else ""
        return [f'<polygon points="{pts}" fill="{self.style.paper_fill}"{stroke}/>']

    def crease(self, c: SceneCrease) -> list[str]:
        ls = self.style.lines.get(c.role)
        if ls is None:
            return []
        a, b = c.a, c.b
        return [f'<line x1="{a.real:.5f}" y1="{-a.imag:.5f}" x2="{b.real:.5f}" '
                f'y2="{-b.imag:.5f}" style="{ls.css()}"/>']

    def gadget(self, g: SceneGadget) -> list[str]:
        st = self.style
        if st.gadget_kinds is not None and g.name not in st.gadget_kinds:
            return []
        out = []
        if st.gadget_outline:
            out.append(f'<circle cx="{g.center.real:.4f}" cy="{-g.center.imag:.4f}" '
                       f'r="{g.radius:.4f}" fill="none" style="{st.gadget_outline.css()}"/>')
        if st.gadget_labels:
            out.append(self.text(g.center + complex(0, g.radius + 0.15), g.name,
                                 st.gadget_outline.color if st.gadget_outline else st.port_color,
                                 anchor="middle", size=st.font_size * 0.6))
        return out

    def port(self, p: ScenePort) -> list[str]:
        st = self.style
        a, tip = p.port.point, p.port.point + st.port_arrow * p.port.direction
        out = [f'<line x1="{a.real:.4f}" y1="{-a.imag:.4f}" x2="{tip.real:.4f}" '
               f'y2="{-tip.imag:.4f}" style="stroke:{st.port_color};stroke-width:{st.port_width}"/>']
        off = st.label_offset
        out.append(self.text(complex(a.real + off.real, a.imag + off.imag),
                             st.label(p.port, p.value), st.port_color))
        return out

    def text(self, z: complex, s: str, color: str, anchor: str | None = None,
             size: float | None = None) -> str:
        st = self.style
        anchor = f' text-anchor="{anchor}"' if anchor else ""
        return (f'<text x="{z.real:.3f}" y="{-z.imag:.3f}" font-size="{size or st.font_size:g}" '
                f'font-weight="{st.font_weight}" fill="{color}" '
                f'font-family="{st.font_family}"{anchor}>{escape(s)}</text>')


def to_svg(scene: Scene, style: str | Style | None = None) -> str:
    st = get_style(style)
    return (st.renderer or SvgRenderer)(st).render(scene)


def svg_to_pdf(svg: str, path: str) -> None:
    """Write the SVG as a vector PDF (needs the optional `cairosvg` package)."""
    try:
        import cairosvg
    except ImportError as err:
        raise RuntimeError("PDF output needs cairosvg: pip install cairosvg") from err
    cairosvg.svg2pdf(bytestring=svg.encode(), write_to=path)


# --- FOLD ---------------------------------------------------------------------------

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
