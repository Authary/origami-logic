"""SVG and FOLD output.

Drawing is split in three layers, so that new looks need no change to the rest:

* a `Scene` says *what* to draw: the paper, every crease tagged with its role
  (see `ROLES`), the input/output ports with their values, the gadgets, and the
  signals (each routed wire with the gate its value comes from);
* a `Style` says *how*: line style per crease role (None hides the role), colours,
  fonts, label format, scale. Variants are usually `dataclasses.replace(DEFAULT,
  ...)`; register them in `STYLES` to make them available as `--style name`;
* an `SvgRenderer` turns a scene into SVG with one method per element (paper,
  crease, gadget, port...). For a variation that parameters cannot express,
  subclass it, override the methods concerned and set `renderer=` in the style.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Callable
from xml.sax.saxutils import escape

from ...output import colours
from ...output.fold import FoldedSheet, find_faces, flat_angles, fold_flat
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
    junk: bool = False  # belongs only to junk wires (see layout.JunkMask)


@dataclass(frozen=True)
class ScenePort:
    port: Port
    value: bool | None  # None: unknown (generic pattern)


@dataclass(frozen=True)
class SceneGadget:
    name: str  # "NOR", "TRI", "X60"... (see gadgets.ALL)
    center: complex
    radius: float  # its creases lie within this disk
    junk: bool = False  # an intersector that only serves junk wires


@dataclass(frozen=True)
class SceneSignal:
    pieces: tuple[tuple[complex, complex], ...]  # the wire's mountain line, centre to centre
    source: str | None  # "NOR", "NAND", "OR", "AND" or "input" (see layout.Signal)
    junk: bool


@dataclass
class Scene:
    paper: ConvexPaper
    creases: list[SceneCrease]
    ports: list[ScenePort] = field(default_factory=list)
    gadgets: list[SceneGadget] = field(default_factory=list)
    signals: list[SceneSignal] = field(default_factory=list)
    title: str = ""
    folded: bool = False  # True: a folding for given inputs, False: the generic pattern


def build_scene(arr: Arrangement, paper: ConvexPaper, state: list[int] | None = None,
                ports: list[tuple[Port, bool | None]] = (),
                gadgets: list[SceneGadget] = (), title: str = "",
                signals: list[SceneSignal] = (),
                is_junk: Callable[[complex, complex], bool] | None = None) -> Scene:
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
        creases.append(SceneCrease(a, b, role, mv, bool(is_junk and is_junk(a, b))))
    return Scene(paper, creases, [ScenePort(p, v) for p, v in ports], list(gadgets),
                 list(signals), title, folded=state is not None)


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
    # Signal bands: a band of colour under each wire, by the gate its value comes
    # from (keys "NOR", "NAND", "OR", "AND", "input"; a missing key: no band).
    signal_colors: dict[str, str] | None = None
    junk_color: str | None = None  # band of junk wires (None: coloured by source)
    signal_width: float = 2.0  # band width; the wire's outer valleys are 1.73 apart
    gate_fill: bool = False  # a disk of the gate's signal colour on each gate
    gate_fill_radius: float = 1.5
    legend: bool = False  # legend of the signal colours under the paper
    # leave out the junk wires and the intersectors serving them (the drawing is
    # then no longer a foldable crease pattern, only a picture of the circuit)
    hide_junk: bool = False
    renderer: type | None = None  # SvgRenderer subclass (None: SvgRenderer)
    # Printed page (width, height) in mm, e.g. PAGES["a4"]: the drawing is scaled
    # to fit within the margins, in whichever orientation makes it larger, and lines
    # and labels are kept at least min_line_mm / min_font_mm thick / high.
    page: tuple[float, float] | None = None
    page_margin: float = 10.0
    min_line_mm: float = 0.1
    min_font_mm: float = 2.5
    vertical_input_labels: bool = False  # input labels written upwards, above the paper
    input_font_size: float | None = None  # size of the input labels (None: font_size)


PAGES = {"a4": (210.0, 297.0), "a3": (297.0, 420.0), "letter": (215.9, 279.4)}


_VALLEY_DASH = "0.12 0.08"

DEFAULT = Style(
    "default", "colours: optional creases blue, mountains red, valleys dashed blue",
    lines={
        MANDATORY_MOUNTAIN: LineStyle("#222", 0.035),
        MANDATORY_VALLEY: LineStyle("#222", 0.035, _VALLEY_DASH),
        OPTIONAL_VALLEY: LineStyle("#5c8fd6", 0.025, _VALLEY_DASH),
        OPTIONAL_MOUNTAIN: LineStyle("#5c8fd6", 0.025),
        OPTIONAL_EITHER: LineStyle("#7b1fa2", 0.025),
        FOLDED_MOUNTAIN: LineStyle(colours.MOUNTAIN, 0.06),
        FOLDED_VALLEY: LineStyle(colours.VALLEY, 0.06, _VALLEY_DASH),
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

PASTELS = {
    "input": "#a8c8f0",  # sky blue
    "AND": "#b4e2c0",    # mint
    "OR": "#ffd3a6",     # peach
    "NAND": "#d4c1f0",   # lavender
    "NOR": "#ffb3b8",    # rose
}

BUSES = replace(
    DEFAULT, name="buses",
    description="default, with each wire on a pastel band coloured by the gate it "
                "comes from (inputs blue, junk grey) and a legend",
    signal_colors=PASTELS, junk_color="#e4e2dc", gate_fill=True, legend=True,
    paper_fill="white")

STYLES: dict[str, Style] = {s.name: s for s in (DEFAULT, MONO, GADGETS, BUSES)}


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
        self.scene = scene
        out = self.header(scene)
        out += self.paper(scene.paper)
        out += self.signals(scene)
        for c in scene.creases:
            out += self.crease(c)
        for g in scene.gadgets:
            out += self.gadget(g)
        for p in scene.ports:
            out += self.port(p)
        out += self.legend(scene)
        out += self.footer(scene)
        return "\n".join(out)

    def bounds(self, scene: Scene) -> tuple[float, float, float, float]:
        xs = [c.real for c in scene.paper.corners]
        ys = [c.imag for c in scene.paper.corners]
        if self.style.hide_junk:  # crop to what is drawn, within the paper
            pts = [z for c in scene.creases if not c.junk for z in (c.a, c.b)]
            pts += [p.port.point for p in scene.ports]
            if pts:
                xs = [max(min(xs), min(z.real for z in pts)), min(max(xs), max(z.real for z in pts))]
                ys = [max(min(ys), min(z.imag for z in pts)), min(max(ys), max(z.imag for z in pts))]
        pad = self.style.pad
        y0 = min(ys) - pad - (self._legend_height(scene) if self._legend_items(scene) else 0)
        y1 = max(ys) + pad
        if self.style.vertical_input_labels:
            fs = self.style.input_font_size or self.style.font_size
            y1 += max((_text_width(self.style.label(p.port, p.value), fs)
                       for p in scene.ports if _is_input(p.port, scene)), default=0)
        return min(xs) - pad, max(xs) + pad, y0, y1

    def page_fit(self, scene: Scene) -> tuple[float, float, float]:
        """Page width and height (mm, in the orientation chosen) and mm per unit."""
        x0, x1, y0, y1 = self.bounds(scene)
        m = self.style.page_margin
        pw, ph = self.style.page
        fits = [((w, h), min((w - 2 * m) / (x1 - x0), (h - 2 * m) / (y1 - y0)))
                for w, h in ((pw, ph), (ph, pw))]
        (w, h), k = max(fits, key=lambda f: f[1])
        return w, h, k

    def header(self, scene: Scene) -> list[str]:
        x0, x1, y0, y1 = self.bounds(scene)
        if self.style.page:   # centre the drawing on the page
            w, h, k = self.page_fit(scene)
            vw, vh = w / k, h / k
            x0, y1 = x0 - (vw - (x1 - x0)) / 2, y1 + (vh - (y1 - y0)) / 2
            x1, y0 = x0 + vw, y1 - vh
            size = f'width="{w:g}mm" height="{h:g}mm"'
        else:
            s = self.style.scale
            size = f'width="{(x1 - x0) * s:.0f}" height="{(y1 - y0) * s:.0f}"'
        out = [f'<svg xmlns="http://www.w3.org/2000/svg" {size} '
               f'viewBox="{x0} {-y1} {x1 - x0} {y1 - y0}">']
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

    def signal_color(self, sig: SceneSignal) -> str | None:
        st = self.style
        if not st.signal_colors or (sig.junk and st.hide_junk):
            return None
        if sig.junk and st.junk_color:
            return st.junk_color
        return st.signal_colors.get(sig.source)

    def signals(self, scene: Scene) -> list[str]:
        """Signal bands (under the creases, clipped to the paper) and gate fills."""
        st = self.style
        if not st.signal_colors:
            return []
        pts = " ".join(f"{c.real},{-c.imag}" for c in scene.paper.corners)
        out = [f'<clipPath id="paper-clip"><polygon points="{pts}"/></clipPath>',
               '<g clip-path="url(#paper-clip)">']
        # junk first, so that useful signals are drawn over it where bands overlap
        for sig in sorted(scene.signals, key=lambda s: not s.junk):
            color = self.signal_color(sig)
            if color is None:
                continue
            for a, b in sig.pieces:
                out.append(f'<line x1="{a.real:.5f}" y1="{-a.imag:.5f}" x2="{b.real:.5f}" '
                           f'y2="{-b.imag:.5f}" style="stroke:{color};'
                           f'stroke-width:{st.signal_width};stroke-linecap:round"/>')
        if st.gate_fill:
            for g in scene.gadgets:
                color = st.signal_colors.get(g.name)
                if color and g.name != "input":
                    out.append(f'<circle cx="{g.center.real:.4f}" cy="{-g.center.imag:.4f}" '
                               f'r="{st.gate_fill_radius:.4f}" fill="{color}"/>')
        out.append("</g>")
        return out

    def _legend_items(self, scene: Scene) -> list[tuple[str, str]]:
        st = self.style
        if not (st.legend and st.signal_colors and scene.signals):
            return []
        used = {s.source for s in scene.signals if not (s.junk and st.junk_color)}
        items = [("input" if k == "input" else f"from {k}", c)
                 for k, c in st.signal_colors.items() if k in used]
        if st.junk_color and not st.hide_junk and any(s.junk for s in scene.signals):
            items.append(("junk", st.junk_color))
        return items

    def _legend_height(self, scene: Scene) -> float:
        return 2.0 * self.style.font_size

    def legend(self, scene: Scene) -> list[str]:
        items = self._legend_items(scene)
        if not items:
            return []
        st = self.style
        fs = st.font_size
        x0, _, y0, _ = self.bounds(scene)
        x, y = x0 + st.pad, y0 + 1.1 * fs
        out = []
        for label, color in items:
            out.append(f'<rect x="{x:.3f}" y="{-y - 0.4 * fs:.3f}" width="{2 * fs:.3f}" '
                       f'height="{0.8 * fs:.3f}" fill="{color}"/>')
            out.append(self.text(complex(x + 2.4 * fs, y - 0.3 * fs), label, "#444"))
            x += 2.4 * fs + 0.6 * fs * len(label) + 1.5 * fs
        return out

    def crease(self, c: SceneCrease) -> list[str]:
        ls = self.style.lines.get(c.role)
        if ls is None or (c.junk and self.style.hide_junk):
            return []
        a, b = c.a, c.b
        return [f'<line x1="{a.real:.5f}" y1="{-a.imag:.5f}" x2="{b.real:.5f}" '
                f'y2="{-b.imag:.5f}" style="{ls.css()}"/>']

    def gadget(self, g: SceneGadget) -> list[str]:
        st = self.style
        if st.gadget_kinds is not None and g.name not in st.gadget_kinds:
            return []
        if g.junk and st.hide_junk:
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
        if st.vertical_input_labels and _is_input(p.port, self.scene):
            fs = st.input_font_size or st.font_size
            z = complex(a.real + 0.35 * fs, a.imag + 0.4 + 0.3 * fs)  # above the edge
            out.append(self.text(z, st.label(p.port, p.value), st.port_color, size=fs,
                                 rotate=-90))
            return out
        out.append(self.text(complex(a.real + off.real, a.imag + off.imag),
                             st.label(p.port, p.value), st.port_color))
        return out

    def text(self, z: complex, s: str, color: str, anchor: str | None = None,
             size: float | None = None, rotate: float = 0) -> str:
        st = self.style
        anchor = f' text-anchor="{anchor}"' if anchor else ""
        rot = f' transform="rotate({rotate:g} {z.real:.3f} {-z.imag:.3f})"' if rotate else ""
        return (f'<text x="{z.real:.3f}" y="{-z.imag:.3f}" font-size="{size or st.font_size:g}" '
                f'font-weight="{st.font_weight}" fill="{color}" '
                f'font-family="{st.font_family}"{anchor}{rot}>{escape(s)}</text>')


def _is_input(port: Port, scene: Scene) -> bool:
    """Inputs enter from the top edge, going down (the output leaves at the bottom)."""
    top = max(c.imag for c in scene.paper.corners)
    return abs(port.direction + 1j) < 1e-9 and port.point.imag > top - 1


def _text_width(s: str, size: float) -> float:
    return 0.62 * size * len(s)   # rough, for a bold sans-serif


def _labels_overlap(scene: Scene, st: Style) -> bool:
    """Would the input labels, written horizontally, run into each other?"""
    xs = sorted((p.port.point.real, st.label(p.port, p.value))
                for p in scene.ports if _is_input(p.port, scene))
    return any(x2 - x1 < st.label_offset.real + _text_width(s1, st.font_size) + 0.3 * st.font_size
               for (x1, s1), (x2, _) in zip(xs, xs[1:]))


def fit_to_page(scene: Scene, style: Style) -> tuple[Style, float]:
    """The style with its lines and labels thickened to stay printable once the
    drawing is scaled to style.page, and the scale (mm per unit)."""
    base, st = style, style

    def scale(st):
        return (st.renderer or SvgRenderer)(st).page_fit(scene)[2]

    # labels first: larger ones need more margin, which lowers the scale
    for _ in range(6):
        font = max(base.font_size, base.min_font_mm / scale(st))
        st = replace(base, port_arrow=base.port_arrow * font / base.font_size,
                     font_size=font, pad=max(base.pad, 1.5 * font))
        if _labels_overlap(scene, st):
            # upwards; if the inputs are closer than a line of text, smaller labels
            xs = sorted(p.port.point.real for p in scene.ports if _is_input(p.port, scene))
            gap = min((b - a for a, b in zip(xs, xs[1:])), default=font)
            st = replace(st, vertical_input_labels=True,
                         input_font_size=min(font, 0.85 * gap))
    # then lines, which do not change the extent of the drawing
    k = scale(st)
    line = base.min_line_mm / k

    def thick(ls):
        if ls is None or ls.width >= line:
            return ls
        f = line / ls.width   # scale the dashes too, or they merge into a solid line
        dash = " ".join(f"{float(d) * f:g}" for d in ls.dash.split()) if ls.dash else ""
        return replace(ls, width=line, dash=dash)

    st = replace(st, lines={r: thick(ls) for r, ls in st.lines.items()},
                 paper_stroke=thick(st.paper_stroke), gadget_outline=thick(st.gadget_outline),
                 port_width=max(st.port_width, line))
    return st, k


def to_svg(scene: Scene, style: str | Style | None = None) -> str:
    st = get_style(style)
    if st.page:
        st, _ = fit_to_page(scene, st)
    return (st.renderer or SvgRenderer)(st).render(scene)


def sheet(arr: Arrangement, paper: ConvexPaper, state: list[int] | None = None) -> FoldedSheet:
    """The active creases, or all of them without `state`, and the paper boundary."""
    verts = [[z.real, z.imag] for z in arr.vertices]
    edges, marks = [], []
    for e, (u, v, kinds, optional) in enumerate(arr.edges):
        if state is None or state[e]:
            edges.append([u, v])
            kind = kinds[0] if state is None else state[e]
            marks.append("U" if state is None and optional else "M" if kind == MOUNTAIN else "V")
    # boundary: along each side of the paper, from corner to corner through the ends of the creases
    used = {i for e in edges for i in e}
    ends = {z: i for i, z in enumerate(arr.vertices) if i in used}
    for z in paper.corners:
        if z not in ends:
            ends[z] = len(verts)
            verts.append([z.real, z.imag])
    n = len(paper.corners)
    for i in range(n):
        a, b = paper.corners[i], paper.corners[(i + 1) % n]
        on = sorted((z for z in ends if _on_segment(z, a, b)), key=lambda z: abs(z - a))
        for p, q in zip(on, on[1:]):
            edges.append([ends[p], ends[q]])
            marks.append("B")
    verts, edges, marks = _join(verts, edges, marks)
    faces = find_faces(verts, edges)
    if state is None:
        return FoldedSheet(verts, edges, marks, faces)
    return FoldedSheet(verts, edges, marks, faces, flat_angles(marks), fold_flat(verts, faces))


def _join(verts, edges, marks):
    """Makes one crease of the pieces in line that a crease left unfolded had cut, and drops the unused points."""
    edges = dict(enumerate(edges))
    at = {}
    for e, ends in edges.items():
        for v in ends:
            at.setdefault(v, []).append(e)
    for v, here in at.items():
        if len(here) != 2 or marks[here[0]] != marks[here[1]]:
            continue
        e, f = here
        a, b = (next(w for w in edges[k] if w != v) for k in here)
        if _on_segment(complex(*verts[v]), complex(*verts[a]), complex(*verts[b])):
            edges[e] = [a, b]
            del edges[f]
            at[b] = [e if k == f else k for k in at[b]]
            at[v] = []
    new = {v: i for i, v in enumerate(sorted({v for ends in edges.values() for v in ends}))}
    return ([verts[v] for v in new], [[new[v] for v in ends] for ends in edges.values()], [marks[e] for e in edges])


def _on_segment(z, a, b, eps=1e-6):
    d = b - a
    t = ((z - a) * d.conjugate()).real / abs(d) ** 2
    return abs(((z - a) * d.conjugate()).imag) / abs(d) < eps and -eps <= t <= 1 + eps
