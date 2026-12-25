"""The branch in leaf: the designer's JavaScript, run by its own tests, and its adapter."""

import json
import random
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest

import origami_logic.models.javascript as javascript
from origami_logic import web
from origami_logic.errors import FormulaError, LayoutError
from origami_logic.logic.formula import assignments, evaluate, parse, variables
from origami_logic.errors import ConstantFormula
from origami_logic.models import get_model
from origami_logic.models.branch.model import HERE, _literals

pytestmark = pytest.mark.skipif(not (shutil.which("node") or shutil.which("nodejs")), reason="needs Node.js")
model = get_model("branch")
FILES = Path(__file__).parent / "branch"


def test_the_designers_own_tests(tmp_path):
    """Vectors, then full geometric checks (isometry, no layer through another) on a few formulas."""
    for f in (HERE / "branch.js", FILES / "branch.test.js", FILES / "branch-vectors.json"):
        shutil.copy(f, tmp_path)
    out = subprocess.run([shutil.which("node") or shutil.which("nodejs"), "-r", str(FILES / "old_node.js"),
                          str(tmp_path / "branch.test.js"), "2"], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr[-2000:]
    assert out.stdout.startswith("ok")


def random_formula(rng, depth):
    if depth == 0 or rng.random() < 0.15:
        return rng.choice(["", "", "~"]) + rng.choice("pqrst") if rng.random() < 0.93 else rng.choice("01")
    return rng.choice(["", "", "", "~"]) + (
        f"({random_formula(rng, depth - 1)} {rng.choice(['&', '|', '^', '->', '<->', 'nand', 'nor'])} "
        f"{random_formula(rng, depth - 1)})")


def test_random_formulas_through_the_bridge():
    rng, grown, constant = random.Random(1), 0, 0
    for k in range(50):
        text = random_formula(rng, 1 + k % 3)
        try:
            p = model.compile(text)
        except ConstantFormula as e:
            expr = parse(text)
            assert all(evaluate(expr, env) == bool(e.value) for env in assignments(variables(expr))), text
            constant += 1
            continue
        except LayoutError as e:
            assert "tips" in str(e) or "shape" in str(e)
            continue
        assert all(r.ok for _, r in model.readings(p)), text
        grown += 1
    assert grown > 20 and constant


def test_counting_literals():
    for text, count in (("a ^ b", 4), ("~(a & b)", 2), ("a ^ b ^ c", 10), ("a & (b | 1)", 1), ("a & 0", False),
                        ("a nor 0", 1), ("(a <-> b) -> c", 5)):
        assert _literals(parse(text))[0] == count
    assert javascript.source_text(parse("a nand (b -> ~c)")) == "!(a & (b -> !c))"


def test_limits_and_errors():
    with pytest.raises(LayoutError, match="more than 40 tips"):
        model.compile("^".join(f"v{i}" for i in range(60)))  # must not try: it is exponential
    with pytest.raises(LayoutError, match="the limit is 40"):   # said by branch.js
        model.compile(" & ".join("abcdefghijklmno"))
    with pytest.raises(ConstantFormula):
        model.compile("a & 0")
    with pytest.raises(FormulaError, match="'AND'"):
        model.compile("AND | b")
    assert model.verify(model.compile("a")) == []               # and the bridge still works


def test_without_node(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: None)
    fresh = javascript.Module(HERE / "branch.js", HERE / "bridge.js", "Branch")
    with pytest.raises(LayoutError, match="Node.js"):
        fresh("compile", "a")


def test_drawings_and_fold_file():
    p = model.compile("(x | y) & (~x | z)")
    assert p.tips == 14 and p.variables == ["x", "y", "z"]
    env = {"x": True, "y": False, "z": False}
    left = model.to_svg(p, env)
    p.settings["show"] = "inputs"
    assert model.to_svg(p, env) != left
    svg, count = model.to_steps(p, env)
    for drawing in (left, svg, model.to_svg(p)):
        ET.fromstring(drawing)
    assert f"{count}. Only a closed stick is left" in svg
    short, same = model.to_steps(p, env, 4)
    assert same == count and "5. " not in short
    f = model.to_fold(p, env)
    P, Q = np.array(f["vertices_coords"]), np.array(f["file_frames"][0]["vertices_coords"])
    e = np.array(f["edges_vertices"])
    lengths = [np.linalg.norm(X[e[:, 0]] - X[e[:, 1]], axis=1) for X in (P, Q)]
    assert np.abs(lengths[0] - lengths[1]).max() < 1e-3


def test_long_names_and_accents_cross_the_bridge():
    r = json.loads(web.compile("right_angle -> ~b", "branch"))
    assert "right_angle" in json.loads(web.fold('{"right_angle": true, "b": false}'))["svg"]
    assert "¬right_angle" in json.loads(web.steps('{"right_angle": true, "b": true}', 24))["svg"]
    assert r["variables"] == ["b", "right_angle"]


def test_names_fit_in_the_drawing():
    p = model.compile("a_rather_long_name & another_quite_long_name")
    svg = ET.fromstring(model.to_svg(p, dict.fromkeys(p.variables, True)))
    width = float(svg.get("viewBox").split()[2])
    group = next(e for e in svg if e.get("transform"))
    shift = float(group.get("transform")[10:].split()[0])
    texts = [e for e in group if e.tag.endswith("text")]
    assert len(texts) == 2
    for t in texts:
        x, half = float(t.get("x")) + shift, 0.3 * float(t.get("font-size")) * len(t.text)
        assert half <= x <= width - half
