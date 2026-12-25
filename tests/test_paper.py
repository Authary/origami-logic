"""The drawings of the folded paper."""

import random
import re
import xml.etree.ElementTree as ET

import pytest

from origami_logic.logic.formula import evaluate
from origami_logic.models import get_model
from origami_logic.models.flat.folded import folded_wires
from origami_logic.models.loom.model import _threads
from origami_logic.output import paper

FORMULAS = ["a", "~a", "a & b", "a ^ b", "(a & b) | ~c", "(a -> b) & (b -> c)"]


@pytest.mark.parametrize("text", FORMULAS)
def test_flat_wires_carry_the_values(text):
    """Seen on the folded pleats: the inputs at the top, the value of the formula at the bottom."""
    model = get_model("flat")
    p = model.compile(text)
    layout = p.circuit.layout
    for env, _ in model.readings(p):
        s = model.sheet(p, env)
        z = [complex(*q) for q in s.points]
        bands = folded_wires(layout, s)
        assert len({b.face for b in bands}) == len(bands)

        def value(port):
            """Of the only pleat next to the end of the wire."""
            near = []
            for b in bands:
                face = [z[v] for v in s.faces[b.face]]
                for side in (0.4j, -0.4j):
                    q = port.point + side * port.direction
                    if all(((v - u).conjugate() * (q - u)).imag > 0 for u, v in zip(face, face[1:] + face[:1])):
                        near.append(b.value)
            assert len(near) == 1
            return near[0]

        for port, leaf in layout.inputs:
            assert value(port) == env[leaf.name]
        assert value(layout.output) == evaluate(p.expr, env)


@pytest.mark.parametrize("text", ["a", "a & b", "(a ^ b) & (b | c)", "(a | b) & (~a | c)"])
def test_loom_hides_what_is_covered(text):
    """The visible pieces fill the outline of the folded sheet, once."""
    model = get_model("loom")
    p = model.compile(text)
    rows = p.weaving.rows
    env = next(env for env, r in model.readings(p) if r.output)
    s = model.sheet(p, env)
    seen = sum(paper._area(piece) for _, _, pieces, _ in paper.visible(s) for piece in pieces)
    assert seen == pytest.approx(13 * 13 * len(rows) * len(rows[0]), rel=1e-6)
    assert all(up for _, up, pieces, _ in paper.visible(s) if sum(map(paper._area, pieces)) > 1e-3)


def test_loom_threads_agree_at_the_ties():
    model = get_model("loom")
    p = model.compile("(a ^ b) & (b | c)")
    for env, r in model.readings(p):
        if not r.output:
            continue
        s = model.sheet(p, env)
        threads = _threads(p.sheet, s)

        def at(port):
            """Value of the thread that leaves the sheet there."""
            crease = set(s.edges[p.sheet.ports[port][0]])
            x = [b.value for b in threads if crease <= set(s.faces[b.face])]
            assert len(x) == 1
            return x[0]

        for i, name in enumerate(p.variables):
            assert at(f"W{i}") == env[name]
        assert at(f"W{len(p.variables)}") is False  # the rest thread
        for j, tile in enumerate(p.weaving.rows[0]):  # from the top edge down to the first row
            if tile in "+-":
                assert (at(f"N{j}") == at("W0")) == (tile == "+")


@pytest.mark.parametrize("name", ["flat", "loom"])
def test_drawings(name):
    model = get_model(name)
    for colours in ("none", "values"):
        p = model.compile("(a -> b) & ~c", colours=colours)
        for env, r in model.readings(p):
            svg = model.to_paper(p, env)
            ET.fromstring(svg)
            assert "nan" not in svg
            if name == "loom" and not r.output:
                assert "cannot be folded flat" in svg
                continue
            words = re.findall(r">([^<]+)</text>", svg)
            assert [f"{v} = {int(b)}" for v, b in env.items()] == sorted(words[:3])
            assert (paper.TRUE in svg or paper.FALSE in svg) == (colours == "values")


def test_labels_do_not_overlap():
    rng = random.Random(1)
    for _ in range(300):
        labels = [paper.Label(f"v{i}{'x' * rng.randint(0, 12)} = 1", complex(rng.uniform(0, 40)), "above", True)
                  for i in range(rng.randint(1, 9))]
        scale = rng.uniform(4, 20)
        rows = paper._rows(labels, scale)
        for l in labels:
            start = l.at.real * scale
            for other in labels:  # neither a label of the same line, nor the line down from a higher one
                if other is not l and rows[other.text] >= rows[l.text]:
                    assert not start <= other.at.real * scale <= start + paper._length(l)
