"""The truth table mosaic: the designer's JavaScript, run by its own tests, and its adapter."""

import json
import random
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest

from origami_logic import web
from origami_logic.errors import LayoutError
from origami_logic.logic.formula import evaluate, parse
from origami_logic.models import get_model
from origami_logic.models.mosaic.model import HERE

NODE = shutil.which("node") or shutil.which("nodejs")
pytestmark = pytest.mark.skipif(not NODE, reason="needs Node.js")
model = get_model("mosaic")
FILES = Path(__file__).parent / "mosaic"


def test_the_designers_own_tests(tmp_path):
    """Vectors, then geometric checks on random formulas."""
    for f in (HERE / "mosaic.js", FILES / "mosaic.test.js", FILES / "mosaic-vectors.json"):
        shutil.copy(f, tmp_path)
    out = subprocess.run([NODE, str(tmp_path / "mosaic.test.js")], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr[-2000:]
    assert out.stdout.startswith("ok")


@pytest.mark.parametrize("order", ["plain", "gray"])
def test_random_formulas_through_the_bridge(order):
    rng = random.Random(2)

    def formula(depth):
        if depth == 0:
            return rng.choice(["", "~"]) + rng.choice("pqrst01")
        return f"({formula(depth - 1)} {rng.choice(['&', '|', '^', '->', '<->', 'nand', 'nor'])} {formula(depth - 1)})"
    for k in range(25):
        text = formula(1 + k % 3)
        p = model.compile(text, order=order)
        assert all(r.ok for _, r in model.readings(p)), text


def test_acceptance_example():
    p = model.compile("(x | y) & (~x | z)")
    assert {k: p.facts[k] for k in ("rows", "cols", "length", "folds", "dark")} == {
        "rows": 2, "cols": 4, "length": 20, "folds": 20, "dark": 4}
    env = {"x": True, "y": False, "z": True}
    svg, count = model.to_steps(p, env)
    assert count == 21 and "21. The mosaic is finished." in svg
    short, same = model.to_steps(p, env, 4)
    assert same == 21 and "5. " not in short
    for drawing in (svg, short, model.to_svg(p), model.to_svg(p, env)):
        ET.fromstring(drawing)
    assert model.to_svg(p, env) != model.to_svg(p, {**env, "x": False})  # another square is framed


def test_turning_the_strip_over_is_said():
    found = set()
    for text in ("x", "~x", "1", "0", "x & y", "x | y", "x -> y"):
        p = model.compile(text)
        said = "turn the strip over" in " ".join(model.describe(p))
        assert said == bool(p.facts["start"])
        assert ("urn the strip over" in model.to_steps(p, dict.fromkeys(p.variables, True))[0].replace("\n", " ")
                .replace("</text><text", "")) == said
        found.add(said)
    assert found == {True, False}


def test_long_names_get_a_legend():
    text = "(right_angle & all_equal) -> (AND | b)"
    p = model.compile(text)
    assert p.variables == sorted(p.variables) and list(p.names.values()) == list("αβγδ")
    assert all(r.ok for _, r in model.readings(p))
    svg = model.to_svg(p, dict.fromkeys(p.variables, True))
    ET.fromstring(svg)
    assert "δ = right_angle" in svg.replace("</text>", " ") and "δ = right_angle" in " ".join(model.describe(p))
    plain = model.compile("(z & x) -> (w | y)")  # the same function, with short names in the same places
    assert plain.facts["dark"] == p.facts["dark"] and " = " not in model.describe(plain)[-1]


def test_names_with_an_index():
    p = model.compile("(x1 & x3) | (x2 & x10)")
    assert list(p.names.values()) == list("αβγδ")  # x10 is too long
    p = model.compile("(x1 & x3) | (x2 & y)")
    assert list(p.names.values()) == ["x₁", "x₂", "x₃", "y"] and not model._legend(p)
    assert all(r.ok for _, r in model.readings(p))


def test_same_meaning_same_mosaic():
    a, b = (model.compile(t) for t in ("~(x & y) | z", "x -> (y -> z)"))
    env = dict.fromkeys("xyz", True)
    assert model.to_svg(a, env).split("</title>")[1] == model.to_svg(b, env).split("</title>")[1]


def test_limits_and_constants():
    with pytest.raises(LayoutError, match="8 variables"):
        model.compile("a&b&c&d&e&f&g&h&i")
    big = model.compile("a^b^c^d^e^f^g^h")
    assert big.facts["rows"] * big.facts["cols"] == 256
    svg, count = model.to_steps(big, dict.fromkeys(big.variables, True))
    assert count > 400 and f"The first 400 of {count} steps." in svg
    for text in "01":
        r = json.loads(web.compile(text, "mosaic", "default"))
        assert r["variables"] == [] and json.loads(web.fold("{}"))["output"] is (text == "1")


def test_fold_file():
    f = model.to_fold(model.compile("(x | y) & (~x | z)", order="gray"))
    P, Q = np.array(f["vertices_coords"]), np.array(f["file_frames"][0]["vertices_coords"])
    e = np.array(f["edges_vertices"])
    lengths = [np.linalg.norm(X[e[:, 0]] - X[e[:, 1]], axis=1) for X in (P, Q)]
    assert np.abs(lengths[0] - lengths[1]).max() < 1e-9


def test_examples_are_offered_and_work():
    info = {m["name"]: m for m in json.loads(web.info())["models"]}
    assert len(info["mosaic"]["examples"]) == 6 and info["flat"]["examples"] == []
    for _, formula in info["mosaic"]["examples"]:
        p = model.compile(formula)
        env = dict(zip(p.variables, (True, False) * 3))
        assert len(p.variables) == 6 and model.read(p, env).output == evaluate(parse(formula), env)
