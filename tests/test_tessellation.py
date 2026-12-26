"""The tessellation: the designer's JavaScript, run by its own tests, and its adapter."""

import json
import random
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from origami_logic import web
from origami_logic.errors import LayoutError, SettingError
from origami_logic.models import MODELS, get_model
from origami_logic.models.tessellation.model import BROKEN, HERE

NODE = shutil.which("node") or shutil.which("nodejs")
model = get_model("tessellation")
FILES = Path(__file__).parent / "tessellation"
TRUE, FALSE = {"x": True, "y": True}, {"x": True, "y": False}


def test_third_in_the_menu():
    assert list(MODELS)[2] == "tessellation" and model.description.startswith("Tessellation")


def test_the_designers_own_tests(tmp_path):
    """Vectors, then geometric checks on random formulas."""
    for f in (HERE / "tessera.js", FILES / "tessera.test.js", FILES / "tessera-vectors.json"):
        shutil.copy(f, tmp_path)
    out = subprocess.run([NODE, str(tmp_path / "tessera.test.js")], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr[-2000:]
    assert out.stdout.startswith("ok")


@pytest.mark.parametrize("form", ["written", "reduced"])
def test_random_formulas_through_the_bridge(form):
    rng = random.Random(4)

    def formula(depth):
        if depth == 0:
            return rng.choice(["", "~"]) + rng.choice("pqrs01")
        return f"({formula(depth - 1)} {rng.choice(['&', '|', '^', '->', '<->', 'nand', 'nor'])} {formula(depth - 1)})"
    for k in range(25):
        text = formula(1 + k % 3)
        p = model.compile(text, form=form, petals=3 + k % 10)
        assert all(r.ok for _, r in model.readings(p)), text


def test_acceptance_example():
    f = model.compile("x & y").facts
    assert [(c["x"], c["label"]) for c in f["creases"]] == [(1, "x"), (1.5, "¬y"), (2, "¬x"), (2.5, "y")] and f["W"] == 3


def test_a_false_formula_is_never_shown_folded_in_several_columns():
    p = model.compile("x & y")
    good, bad = model.sheet(p, TRUE), model.sheet(p, FALSE)
    assert [max(x for x, _ in s.points) for s in (good, bad)] == pytest.approx([9, 3])
    assert BROKEN in model.to_svg(p, FALSE) and BROKEN not in model.to_svg(p, TRUE)
    assert "single column" in model.to_paper(p, FALSE) and "single column" not in model.to_paper(p, TRUE)
    assert model.to_steps(p, FALSE)[1] == 1 and model.to_steps(p, TRUE)[1] > 5
    assert "cannot be folded" in " ".join(model.folding_notes(p, FALSE))
    for env in (TRUE, FALSE):
        for svg in (model.to_svg(p), model.to_svg(p, env), model.to_paper(p, env), model.to_steps(p, env)[0]):
            ET.fromstring(svg)


def test_all_the_ways_end_at_true_or_false():
    p = model.compile("(x | y) & (~x | z)")
    assert {round(w1, 6) for _, x1, _, w1 in p.ask("paths") if x1 == p.facts["W"]} == {0, 2}


def test_reduced_tiles_depend_on_the_meaning_only():
    a, b = (model.compile(t, form="reduced").facts for t in ("x -> y", "~x | y"))
    assert a == b


def test_long_names_get_a_legend():
    p = model.compile("right_angle -> AND1")
    for svg in (model.to_svg(p), model.to_svg(p, {"right_angle": True, "AND1": True})):
        assert "β = right_angle" in svg


def test_limits():
    with pytest.raises(LayoutError, match="10 variables"):
        model.compile("a&b&c&d&e&f&g&h&i&j&k")
    with pytest.raises(LayoutError, match="more than 400"):
        model.compile("a&b&c&d&e&f&g&h&i&j", form="written")
    with pytest.raises(SettingError, match="whole number"):
        model.compile("a", petals=6.5)


def test_the_page_names_the_unfolded_view():
    info = {m["name"]: m["unfolded"] for m in json.loads(web.info())["models"]}
    assert info["tessellation"] == "Tiled sheet" and info["loom"] == "Crease pattern"
