"""Ribbon and curtain: a formula folded from one strip. The vectors come from the handoff's
reference implementation (docs/ribbon.md)."""

import json
import random
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest

from origami_logic import web
from origami_logic.cli import main
from origami_logic.errors import LayoutError
from origami_logic.logic.formula import assignments
from origami_logic.models import get_model
from origami_logic.models.ribbon import draw
from origami_logic.models.ribbon.geometry import Ribbon

ribbon, curtain = get_model("ribbon"), get_model("curtain")
VECTORS = json.loads((Path(__file__).parent / "ribbon/vectors.json").read_text())


def random_formula(rng, depth):
    if depth == 0 or rng.random() < 0.15:
        return rng.choice(["", "", "~"]) + rng.choice("pqrst") if rng.random() < 0.95 else rng.choice("01")
    return rng.choice(["", "", "", "~"]) + (
        f"({random_formula(rng, depth - 1)} {rng.choice(['&', '|', '^', '->', '<->', 'nand', 'nor'])} "
        f"{random_formula(rng, depth - 1)})")


@pytest.mark.parametrize("v", VECTORS, ids=lambda v: f"{v['formula']} {'reduced' if v['reduced'] else ''}")
def test_reference_vectors(v):
    settings = {"form": "reduced" if v["reduced"] else "written", "slant": v["angle"],
                "width": 100 * v["width_option"]}
    p = ribbon.compile(v["formula"], **settings)
    s = p.strip
    assert p.variables == v["vars"] and s.head == v["head"]
    assert [s.length, s.grid, s.width] == pytest.approx([v["length"], v["grid"], v["width"]], abs=1e-8)
    assert [c.label for c in s.creases] == [label for _, label in v["creases"]]
    assert [c.pos for c in s.creases] == pytest.approx([x for x, _ in v["creases"]], abs=1e-8)
    values = [ribbon.read(p, env).output for env in reversed(list(assignments(p.variables)))]
    assert "".join("FT"[x] for x in values) == v["values"]
    q, want = curtain.compile(v["formula"], **settings), v["curtain"]
    c = q.curtain
    assert [q.strip.head, c.pitch, c.height, c.length] == pytest.approx(
        [want["head"], want["pitch"], want["height"], want["stripLength"]], abs=1e-8)
    assert len(c.folds) == want["folds"]
    assert [x.landing - x.zero for x in c.columns] == pytest.approx(want["landings"], abs=1e-8)


def check_fold_file(f):
    """The panels keep their shape, and white (the front of the pattern) is up where the
    panel keeps its orientation, which is what faceOrders refers to."""
    P, Q = np.array(f["vertices_coords"]), np.array(f["file_frames"][0]["vertices_coords"])
    faces = np.array(f["faces_vertices"])
    a, b = P[faces], Q[faces]
    dist = lambda x: np.linalg.norm(x[:, :, None] - x[:, None], axis=3)  # noqa: E731
    assert np.abs(dist(a) - dist(b)).max() < 1e-7

    def area(x):
        y = np.roll(x, -1, axis=1)
        return (x[..., 0] * y[..., 1] - x[..., 1] * y[..., 0]).sum(axis=1)
    assert area(a).min() > 0
    for i, j, side in f["file_frames"][0].get("faceOrders", []):  # left out of large files
        assert i > j and side == np.sign(area(b)[j])  # later faces lie above


@pytest.mark.parametrize("seed", range(4))
def test_random_formulas(seed):
    rng = random.Random(seed)
    for k in range(20):
        text = random_formula(rng, 1 + k % 3)
        settings = {"form": rng.choice(["written", "reduced"]), "slant": rng.choice([None, 20, 45, 60]),
                    "width": rng.choice([40, 100, 180])}
        p = ribbon.compile(text, **settings)
        assert ribbon.verify(p) == [], text
        rows = list(ribbon.readings(p))
        assert all(r.ok for _, r in rows), text
        check_fold_file(ribbon.to_fold(p, rows[-1][0]))
        try:
            q = curtain.compile(text, **settings)
        except LayoutError:
            continue
        assert curtain.verify(q) == [], text
        assert all(r.ok for _, r in curtain.readings(q)), text
        if len(q.curtain.lines) < 150:
            check_fold_file(curtain.to_fold(q))


def test_reduced_depends_only_on_the_function():
    a, b = (ribbon.compile(t, form="reduced").strip for t in ("~(x & y) | z", "x -> (y -> z)"))
    assert a.creases == b.creases and a.lengths == b.lengths
    assert [c.label for c in ribbon.compile("x | ~x", form="reduced").strip.creases] == ["•"]
    assert [c.label for c in ribbon.compile("x & y").strip.creases] == ["x", "¬y", "¬x"]


def test_acceptance_example():
    p = curtain.compile("(x | y) & (~x | z)")
    assert "".join("FT"[c.value] for c in p.curtain.columns) == "TFTFTTFF"
    assert p.settings == {"form": "written", "slant": 37, "width": 100}
    for c in p.curtain.columns:
        assert p.curtain.column(c.env) is c
    for flaps in (p.curtain.flaps, Ribbon(p.strip, p.curtain.columns[0].env).flaps):
        for f in flaps:  # white goes down-left and blue down-right, or along a bar
            q = np.array(f.poly)
            dx, dy = (q[1] + q[2] - q[0] - q[3]) / 2
            assert abs(dy) < 1e-9 or (dx * dy > 0) == f.front


@pytest.mark.parametrize("model", [ribbon, curtain], ids=["ribbon", "curtain"])
def test_steps(model):
    p = model.compile("(x | y) & (~x | z)")
    env = {"x": True, "y": False, "z": True}
    svg, count = model.to_steps(p, env)
    ET.fromstring(svg)
    folded = p.curtain or Ribbon(p.strip, env)
    assert count == len(folded.folds) + 1 and f"{count}. " in svg
    short, same = model.to_steps(p, env, 5)
    assert same == count and "6. " not in short and f"The first 5 of {count} steps" in short
    drawings = [svg, model.to_svg(p), model.to_svg(p, env)]
    ids = [re.findall(r'id="(\w+)"', d) for d in drawings]
    assert ids[0] and ids[1] and not set(ids[0]) & set(ids[1])


def test_step_texts():
    env = {"x": True, "y": True}
    r = Ribbon(ribbon.compile("x & y").strip, env)
    assert [draw.step_text(r, i) for i in range(2)] == ["Fold x.", "Leave ¬y, ¬x flat. The end rests on T."]
    c = curtain.compile("x").curtain
    assert [draw.step_text(c, i) for i in range(5)] == [
        "Start with x T. Fold x.", "Fold x.", "Turn along the bottom bar.",
        "Turn up for x F.", "Leave x, x flat. The curtain is finished."]


def test_limits():
    with pytest.raises(LayoutError, match="strokes"):
        ribbon.compile(" & ".join("abcdefghijklmn"))
    with pytest.raises(LayoutError, match="12 variables"):
        ribbon.compile(" & ".join("abcdefghijklm"), form="reduced")
    with pytest.raises(LayoutError, match="6 variables"):
        curtain.compile(" ^ ".join("abcdefg"))
    with pytest.raises(LayoutError, match="strokes"):
        curtain.compile("(a&b)|(c&d)|(e&f)")


@pytest.mark.parametrize("model", ["ribbon", "curtain"])
def test_constants_have_a_strip(model):
    r = json.loads(web.compile("1", model))
    assert r["variables"] == [] and "error" not in r
    assert json.loads(web.fold("{}"))["output"] is True
    assert json.loads(web.steps("{}", 24))["count"] >= 2


def test_page_settings():
    info = {m["name"]: m for m in json.loads(web.info())["models"]}
    assert [s["name"] for s in info["ribbon"]["settings"]] == ["form", "slant", "width"]
    assert info["ribbon"]["steps"] and not info["flat"]["steps"]
    r = json.loads(web.compile("x & y", "ribbon", '{"form": "reduced", "slant": 30}'))
    assert r["settings"] == {"form": "reduced", "slant": 30, "width": 100}
    assert [s["name"] for s in info["flat"]["settings"]] == ["form", "style", "junk", "page"]
    assert json.loads(web.compile("x", "flat"))["settings"]["style"] == "default"
    assert "must be one of" in json.loads(web.compile("x", "flat", '{"style": "x"}'))["error"]


def test_command_line(tmp_path, capsys):
    out = str(tmp_path / "r")
    assert main(["x -> y", "x=1", "y=0", "--model", "ribbon", "--set", "form=reduced", "--set", "slant=30",
                 "--check-all", "-o", out]) == 0
    text = capsys.readouterr().out
    assert "ends cut at 60°" in text and "the strip ends on T: False (formula: False)" in text
    assert sorted(f.name for f in tmp_path.iterdir()) == [
        "r_folded.fold", "r_folded.svg", "r_pattern.svg", "r_steps.svg"]
    for bad in (["--set", "slant=80"], ["--set", "slant=nan"], ["--set", "form=x"], ["--set", "colour=red"],
                ["--model", "flat", "--set", "slant=30"]):
        with pytest.raises(SystemExit):
            main(["x", "--model", "ribbon", "-o", out, *bad])
    assert "has no setting" in capsys.readouterr().err
