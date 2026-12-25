"""The walled garden. The vectors and the geometric checker come from the handoff's reference
implementation (docs/walled-garden.md)."""

import json
import math
import random
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

from origami_logic import web
from origami_logic.errors import LayoutError
from origami_logic.logic.formula import assignments
from origami_logic.models import get_model
from origami_logic.models.walled_garden.fold import creases, facets, key

model = get_model("walled-garden")
VECTORS = json.loads((Path(__file__).parent / "walled_garden/vectors.json").read_text())


def nested(items):
    return [i if isinstance(i, str) else nested(i) for i in items]


@pytest.mark.parametrize("v", VECTORS, ids=lambda v: v["formula"])
def test_reference_vectors(v):
    p = model.compile(v["formula"])
    g = p.garden
    assert p.variables == v["vars"] and nested(g.graph) == v["graph"]
    readings = [g.reading(env) for env in reversed(list(assignments(p.variables)))]
    assert "".join("TF"[bool(r[-1].state)] for r in readings) == v["values"]
    assert [len(r) for r in readings] == v["steps"]
    assert [g.X.paper, g.Y.paper, g.X.ground, g.Y.ground] == pytest.approx(v["paper"] + v["ground"], abs=1e-8)
    assert [[r.kind, r.name, r.depth] for r in g.rects] == [r[:3] for r in v["rects"]]
    for r, want in zip(g.rects, v["rects"]):
        assert r.ground == pytest.approx(want[3:], abs=1e-8)
    F = facets(g, g.everything)
    n = Counter(f"{e.mark}{abs(e.angle)}" for e in creases(F) if e.angle)
    assert len(F) == v["facets"] and {k: n[k] for k in v["crease_segments"]} == v["crease_segments"]


# ----- the geometry of a folded state

def check_isometry(g, F):
    """Facets keep their shape, share their corners, and fill one rectangle without holes."""
    at, area = {}, 0
    for f in F:
        for i, (p, q) in enumerate(zip(f.p, f.q)):
            for a, b in zip(f.p[:i], f.q[:i]):
                assert abs(math.dist(p, a) - math.dist(q, b)) < 1e-9, "stretched"
            assert math.dist(at.setdefault(key(p), q), q) < 1e-9, "torn"
            assert abs(q[f.axis] - f.q[0][f.axis]) < 1e-9, "wrong plane"
        area += abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(f.p, f.p[1:] + f.p[:1]))) / 2
    size = g.X.paper, g.Y.paper
    assert area == pytest.approx(size[0] * size[1])
    for e in creases(F):
        assert len(e.facets) <= 2
        if e.mark == "B":
            assert any(abs(e.p[0][d] - e.p[1][d]) < 1e-9 and min(abs(e.p[0][d]), abs(e.p[0][d] - size[d])) < 1e-9
                       for d in (0, 1)), "hole"


def check_section(F, axis, c):
    """Cut the folded sheet by a plane. Round every point of the section, the layers that arrive
    must be joined without crossing, given their order in the stacks."""
    U = [i for i in range(3) if i != axis]
    segments = []
    for f in F:
        if f.axis == axis:
            continue
        hits = []
        for i, a in enumerate(f.q):
            j = (i + 1) % len(f.q)
            b = f.q[j]
            s, t = a[axis] - c, b[axis] - c
            if s * t < 0:
                t = s / (s - t)
                hits.append(([a[d] + t * (b[d] - a[d]) for d in U], tuple(sorted((key(f.p[i]), key(f.p[j]))))))
        if hits:
            (u, _), (v, _) = hits
            along = 0 if abs(u[0] - v[0]) > 1e-9 else 1
            assert U[1 - along] == f.axis
            segments.append((f.ord, along, *sorted(hits, key=lambda h: h[0][along])))
    points = {tuple(round(x * 1e6) for x in h[0]): h[0] for s in segments for h in s[2:]}
    for p in points.values():
        rays = []  # direction (0 to 3: +u, +v, -u, -v), place in the stack, join
        for n, (order, d, (lo, first), (hi, last)) in enumerate(segments):
            if abs(lo[1 - d] - p[1 - d]) > 1e-9 or not lo[d] - 1e-9 <= p[d] <= hi[d] + 1e-9:
                continue
            at_lo, at_hi = abs(p[d] - lo[d]) < 1e-9, abs(p[d] - hi[d]) < 1e-9
            if not at_hi:
                rays.append((d, order, first if at_lo else n))
            if not at_lo:
                rays.append((d + 2, order, last if at_hi else n))
        ends = Counter(r[2] for r in rays)
        rays = [r for r in rays if ends[r[2]] == 2]  # single ends are edges of the sheet
        rays.sort(key=lambda r: (r[0], (1, -1, -1, 1)[r[0]] * r[1]))  # counterclockwise
        assert all(a[:2] != b[:2] for a, b in zip(rays, rays[1:])), "ambiguous order"
        stack = []
        for r in rays:
            if stack and stack[-1] == r[2]:
                stack.pop()
            else:
                stack.append(r[2])
        assert not stack, "crossing"


def check_state(g, S):
    F = facets(g, S)
    check_isometry(g, F)
    for axis in range(3):
        z = sorted({round(q[axis], 6) for f in F for q in f.q})
        for a, b in zip(z, z[1:]):
            check_section(F, axis, a + 0.37 * (b - a))
    corners = np.array([q for f in F for q in f.q])  # same outline in every state
    assert corners.min(axis=0)[:2] == pytest.approx([0, 0])
    assert corners.max(axis=0)[:2] == pytest.approx([g.X.ground, g.Y.ground])


@pytest.mark.parametrize("formula", ["0", "x", "~x", "x & y", "x | y", "x -> y", "a & b & c & d"])
def test_every_wall_alone_and_together(formula):
    g = model.compile(formula).garden
    for S in [g.everything, frozenset(), *(frozenset([r]) for r in g.rects)]:
        check_state(g, S)


def random_formula(rng, depth):
    if depth == 0 or rng.random() < 0.15:
        return rng.choice(["", "", "~"]) + rng.choice("pqrst")
    return rng.choice(["", "", "", "~"]) + (
        f"({random_formula(rng, depth - 1)} {rng.choice(['&', '&', '|', '|', '^', '->', '<->', 'nand', 'nor'])} "
        f"{random_formula(rng, depth - 1)})")


@pytest.mark.parametrize("seed", range(4))
def test_random_formulas(seed):
    rng = random.Random(seed)
    checked = 0
    for k in range(40):
        text = random_formula(rng, 1 + k % 3)
        try:
            p = model.compile(text)
        except LayoutError:
            continue
        assert all(r.ok for _, r in model.readings(p)), text
        if len(p.garden.rects) < 12 and checked < 5:
            checked += 1
            for s in p.garden.reading({v: rng.random() < 0.5 for v in p.variables}):
                check_state(p.garden, s.state)
    assert checked == 5


# ----- the program round it

def test_fold_file():
    p = model.compile("(x | y) & (~x | z)")
    for show in ("inputs", "left"):
        p.settings["show"] = show
        f = json.loads(json.dumps(model.to_fold(p, {"x": True, "y": True, "z": False})))
        P, Q = np.array(f["vertices_coords"]), np.array(f["file_frames"][0]["vertices_coords"])
        assert Q[:, 2].max() == 1
        for v in f["faces_vertices"]:
            a, b = P[v], np.roll(P[v], -1, axis=0)
            assert (a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]).sum() > 0  # counterclockwise
        assert {k: abs(a) for k, a in zip(f["edges_assignment"], f["edges_foldAngle"]) if k == "F"} == {"F": 0}


def test_drawings():
    p = model.compile("(x | y) & (~x | z)")
    env = {"x": True, "y": False, "z": True}
    for turn in (-180, -90, -30, 0, 28, 90, 135):
        for tilt in (25, 90):
            p.settings.update(turn=turn, tilt=tilt)
            ET.fromstring(model.to_svg(p, env))
    svg, count = model.to_steps(p, env)
    ET.fromstring(svg)
    assert count == 3 + 3 + len(p.garden.reading(env)) and f"{count}. The sheet is flat" in svg
    short, same = model.to_steps(p, env, 4)
    assert same == count and f"The first 4 of {count} steps." in short and "5. " not in short


def test_limits():
    for text in ("^".join(f"v{i}" for i in range(60)), " & ".join(f"(a{i} | ~b{i})" for i in range(20))):
        with pytest.raises(LayoutError, match="70 enclosures"):
            model.compile(text)


def test_constants():
    assert model.compile("1").garden.rects == [] and len(model.compile("0").garden.rects) == 1
    for text in "01":
        r = json.loads(web.compile(text, "walled-garden", "default"))
        assert r["variables"] == [] and json.loads(web.fold("{}"))["output"] is (text == "1")
        assert json.loads(web.steps("{}", 24))["count"] >= 2


def test_view_settings_change_without_compiling():
    web.compile("x | y", "walled-garden", "default")
    env = '{"x": true, "y": false}'
    first = json.loads(web.fold(env))["svg"]
    turned = json.loads(web.adjust(env, '{"turn": 90}'))["svg"]
    assert turned != first
    assert json.loads(web.adjust(env, '{"turn": 28}'))["svg"] == first
    left = json.loads(web.adjust(env, '{"turn": 28, "show": "left"}'))["svg"]
    assert len(left) < len(first)  # a bare sheet
