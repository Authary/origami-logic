"""Place the gates of a tree on one sheet and join them, without overlaps."""
from __future__ import annotations
import math
from dataclasses import dataclass, field, replace
import numpy as np
from ...errors import LayoutError
from .gates import Variant, crease, variants_for
from .geometry import area, is_simple, segment_distances, segments_meet
from .tree import Gate

# Link lengths to try, in pleat widths, shortest first.
LINKS = [1, 2, 3.5, 5, 7, 10, 14, 19, 26, 35, 48, 65, 90, 125, 170, 240, 340, 480, 700, 1000]
CLEARANCE = 0.6


@dataclass(frozen=True)
class End:
    """One end of a pleat, where it reaches the edge of the sheet."""
    gate: int
    line: int
    side: str      # "A" forward end, "B" backward end
    v: tuple       # (right, left) vertices where the pleat leaves the gate
    t: tuple       # (right, left) tips on the sheet edge
    angle: float   # direction of the pleat's line


@dataclass(frozen=True)
class Placed:
    variant: Variant
    node: Gate
    children: dict  # "a"/"b" -> index of the gate feeding that input


@dataclass
class Sheet:
    points: np.ndarray
    panels: list
    tags: list               # per panel: ("pleat", gate, line), ("centre", gate) or None
    creases: dict            # (u, v) -> (gate, crease of that gate's library sheet)
    gates: list
    ends: list
    root: int                # gate whose output is the formula's value
    outline: list = field(default=None)


def single_gate(variant: Variant, node: Gate) -> Sheet:
    g, m = variant.data, variant.mirror
    pts = np.array(g.vertices, float)
    panels = [list(p) for p in g.panels]
    if m:
        pts[:, 1] *= -1
        panels = [p[::-1] for p in panels]
    tags = [("pleat", 0, line) if line >= 0 else None for line in g.panel_line]
    tags[-1] = ("centre", 0)
    ends = [End(0, line, {"A": "B", "B": "A"}[s] if m else s, tuple(e[s]["v"]), tuple(e[s]["t"]),
                math.pi - g.line_angle[line] if m else g.line_angle[line])
            for line, e in g.ends.items() for s in "AB"]
    creases = {c: (0, c) for c in g.values[0, 0]}
    s = Sheet(pts, panels, tags, creases, [Placed(variant, node, {})], ends, 0)
    s.outline = outline(panels)
    return s


def outline(panels) -> list | None:
    """The boundary as one loop of vertices, or None if it is not a single loop."""
    edges = {(p[i - 1], p[i]) for p in panels for i in range(len(p))}
    nxt = {}
    for a, b in edges:
        if (b, a) not in edges:
            if a in nxt:
                return None
            nxt[a] = b
    start = min(nxt)
    loop = [start]
    while nxt[loop[-1]] != start:
        loop.append(nxt[loop[-1]])
        if len(loop) > len(nxt):
            return None
    return loop if len(loop) == len(nxt) else None


def _shift_tag(tag, by):
    return None if tag is None else (tag[0], tag[1] + by, *tag[2:])


def join(parent: Sheet, pe: End, child: Sheet, ce: End, link: float) -> Sheet | None:
    """Let the child's output pleat (end ce) run straight on as the parent's input pleat (end pe).

    The panels on both sides of the pleat are merged too. That is essential: if only the strip were
    shared, the child's fold angle would not be passed on.
    """
    turn = pe.angle - ce.angle
    sign = 1 if ce.side == "A" else -1
    out = sign * np.array([math.cos(pe.angle), math.sin(pe.angle)])
    c, s = math.cos(turn), math.sin(turn)
    moved = child.points @ np.array([[c, s], [-s, c]])
    moved = moved + parent.points[pe.t[0]] - link * out - moved[ce.t[0]]
    off, goff = len(parent.points), len(parent.gates)
    pts = np.vstack([parent.points, moved])
    ce_t, ce_v = [v + off for v in ce.t], [v + off for v in ce.v]

    panels, tags, halves = [], [], {}
    for sheet, tips, who, add, gadd in ((parent, list(pe.t), 0, 0, 0), (child, ce_t, 1, off, goff)):
        for panel, tag in zip(sheet.panels, sheet.tags):
            p = [v + add for v in panel]
            hit = [k for k in (0, 1) if tips[k] in p]
            if not hit:
                panels.append(p)
                tags.append(_shift_tag(tag, gadd))
            elif len(hit) == 1:  # side panel: open it at the tip
                i = p.index(tips[hit[0]])
                halves[who, hit[0]] = p[i + 1:] + p[:i]
            # len(hit) == 2 is the strip itself; it is replaced below
    strip = [pe.v[0], pe.v[1], ce_v[1], ce_v[0]]
    panels.append(strip if area(pts[strip]) > 0 else strip[::-1])
    tags.append(("pleat", pe.gate, pe.line))
    for k in (0, 1):
        side = halves[0, k] + halves[1, k]
        if area(pts[side]) <= 0 or not is_simple(pts[side]):
            return None
        panels.append(side)
        tags.append(None)

    gone = set(pe.t) | set(ce_t)
    keep = [i for i in range(len(pts)) if i not in gone]
    new = {v: i for i, v in enumerate(keep)}
    panels = [[new[v] for v in p] for p in panels]
    loop = outline(panels)
    if loop is None:
        return None
    pts = pts[keep]
    if not is_simple(pts[loop]) or not _clear(pts, loop, len(parent.points) - 2):
        return None

    creases = {crease(new[a], new[b]): src for (a, b), src in parent.creases.items() if not {a, b} & gone}
    for (a, b), (g, cr) in child.creases.items():
        if not {a + off, b + off} & gone:
            creases[crease(new[a + off], new[b + off])] = (g + goff, cr)
    for k in (0, 1):  # the two long creases of the link
        creases[crease(new[pe.v[k]], new[ce_v[k]])] = parent.creases[crease(pe.v[k], pe.t[k])]
    gates = list(parent.gates) + [replace(g, children={k: i + goff for k, i in g.children.items()})
                                  for g in child.gates]
    ends = [replace(e, v=tuple(new[v] for v in e.v), t=tuple(new[v] for v in e.t))
            for e in parent.ends if e is not pe]
    ends += [replace(e, gate=e.gate + goff, angle=e.angle + turn, v=tuple(new[v + off] for v in e.v),
                     t=tuple(new[v + off] for v in e.t)) for e in child.ends if e is not ce]
    return Sheet(pts, panels, tags, creases, gates, ends, parent.root, loop)


def _clear(pts, loop, split) -> bool:
    """Outline edges of the two parts stay CLEARANCE apart, except next to the link."""
    n = len(loop)
    nxt = loop[1:] + loop[:1]
    first = [i for i in range(n) if loop[i] < split and nxt[i] < split]
    second = [i for i in range(n) if loop[i] >= split and nxt[i] >= split]
    if not first or not second:
        return True
    P, Q = pts[loop], pts[nxt]
    d = segment_distances(P[first], Q[first], P[second], Q[second])
    gap = np.abs(np.subtract.outer(first, second))
    near = (gap < 3) | (gap > n - 3)
    return not ((d < CLEARANCE) & ~near).any()


def _free_outputs(s: Sheet) -> int:
    """How many ends of the output pleat still have open space in front of them."""
    P, Q = s.points[s.outline], s.points[s.outline[1:] + s.outline[:1]]
    n = 0
    for e in s.ends:
        if e.gate != s.root or e.line != s.gates[s.root].variant.data.output:
            continue
        d = (1 if e.side == "A" else -1) * np.array([math.cos(e.angle), math.sin(e.angle)])
        normal = np.array([-d[1], d[0]])
        mid = (s.points[e.t[0]] + s.points[e.t[1]]) / 2 + 0.8 * d
        n += not any(segments_meet(mid + w * normal, mid + w * normal + 400 * d, P, Q) for w in (-1.2, 0, 1.2))
    return n


def _score(s: Sheet) -> float:
    w, h = np.ptp(s.points, axis=0)
    return math.hypot(w, h) + 0.35 * max(w, h) + (1e4, 15, 0)[_free_outputs(s)]


def _attach(parent: Sheet, which: str, child: Sheet, start: int) -> list:
    """Every way to hang child on an input of the parent's root gate, each at its shortest link."""
    found = []
    pv, cv = parent.gates[parent.root].variant, child.gates[child.root].variant
    for ce in child.ends:
        if ce.gate != child.root or ce.line != cv.data.output:
            continue
        for pe in parent.ends:
            if pe.gate != parent.root or pe.line != pv.line_of(which) or pe.side == ce.side:
                continue
            for i in range(start, len(LINKS)):
                s = join(parent, pe, child, ce, LINKS[i])
                if s is not None:
                    root = s.gates[s.root]
                    s.gates[s.root] = replace(root, children={**root.children, which: len(parent.gates) + child.root})
                    found.append((s, i))
                    break
    return found


def build_from(node: Gate, start: int) -> Sheet:
    kids = {k: build_from(n, start) for k, n in (("a", node.a), ("b", node.b)) if isinstance(n, Gate)}
    best = (math.inf, None)

    def keep(s):
        nonlocal best
        r = _score(s)
        if r < best[0] - 1e-9:  # on a tie (mirror images) keep the first
            best = (r, s)

    for variant in variants_for(node.table):
        base = single_gate(variant, node)
        if not kids:
            keep(base)
        elif len(kids) == 1:
            (which, child), = kids.items()
            for s, _ in _attach(base, which, child, start):
                keep(s)
        else:
            for p, q in (("a", "b"), ("b", "a")):
                for s, i in _attach(base, p, kids[p], start):
                    done = _attach(s, q, kids[q], start)
                    if not done and best[1] is None:
                        for longer in (2, 5, 8):  # give the second child more room
                            done = [u for t, _ in _attach(base, p, kids[p], i + longer)
                                    for u in _attach(t, q, kids[q], start)]
                            if done:
                                break
                    for t, _ in done:
                        keep(t)
    if best[1] is None:
        raise LayoutError("No layout without overlaps was found for this formula.")
    return best[1]


def build(tree: Gate) -> Sheet:
    for start in (0, 4, 7, 10):  # on failure, retry with longer links everywhere
        try:
            return build_from(tree, start)
        except LayoutError as err:
            last = err
    raise last
