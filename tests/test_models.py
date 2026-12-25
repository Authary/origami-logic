"""The interface shared by the folding models, and the command line that uses it."""

import hashlib
import json
from collections import Counter

import numpy as np
import pytest

from origami_logic.cli import main
from origami_logic.errors import FormulaError
from origami_logic.logic.formula import parse
from origami_logic.models import MODELS, get_model

# SHA-256 of the flat model's crease patterns, taken before the models were separated.
# A change here means that the flat model draws something else: intended or not?
FLAT_PATTERNS = {
    "a ^ b":
        "9d9c3b6da51d94619498312446af67de07db13353e8b58ded4ba6022c5401462",
    "~(a & (b | ~c)) | (d & e)":
        "64f77accbd1b878923544a00bd697c259a0eb31113684b6691c0098abe511663",
    "a -> b -> c":
        "18cee17a2a5c10f092d7add55d146d1ce64ecdc3599744312c4a9758b42a5d72",
    "(a & b) | (a & c)":
        "8a0c840b72c60ab46385a81b2862247d740aab1c965c21737dcd66a1f7e285d2",
    "a":
        "1195795a8dbc7414386e817755407a87f449f73585971220df1c4fa84d886fd7",
}


@pytest.mark.parametrize("formula", FLAT_PATTERNS)
def test_flat_patterns_unchanged(formula):
    model = get_model("flat")
    svg = model.to_svg(model.compile(formula))
    assert hashlib.sha256(svg.encode()).hexdigest() == FLAT_PATTERNS[formula]


@pytest.mark.parametrize("name", MODELS)
def test_model_contract(name):
    model = get_model(name)
    assert model.name == name and model.description
    p = model.compile("(a -> b) & ~c")
    assert p.variables == ["a", "b", "c"]
    assert model.describe(p)
    assert model.verify(p) == []
    rows = list(model.readings(p))
    assert len(rows) == 8 and all(r.ok for _, r in rows)
    env = {"a": True, "b": True, "c": False}
    assert model.read(p, env).output is True
    assert "<svg" in model.to_svg(p) and model.to_svg(p) != model.to_svg(p, env)
    fold = json.loads(json.dumps(model.to_fold(p, env)))
    assert {"M", "V", "B"} <= set(fold["edges_assignment"])
    with pytest.raises(FormulaError):
        model.compile("a & (b")
    with pytest.raises(ValueError, match="missing"):
        model.read(p, {"a": True})


def _area(p):
    x, y = np.asarray(p, float)[:, :2].T
    return float(x @ np.roll(y, -1) - y @ np.roll(x, -1)) / 2


@pytest.mark.parametrize("name", MODELS)
def test_folded_sheets(name):
    """The same fields in the FOLD files of all models, and foldings that agree with the creases."""
    model = get_model(name)
    p = model.compile("(a -> b) & ~c")
    env = {"a": True, "b": True, "c": False}
    bare = model.to_fold(p)
    assert bare["file_title"] == p.text and "frame_title" not in bare
    s, f = model.sheet(p, env), model.to_fold(p, env)
    assert f["file_creator"] == f"origami_logic {name}" and f["file_title"] == p.text
    assert f.get("frame_title", "a=1 b=1 c=0") == "a=1 b=1 c=0"
    assert len(s.edges) == len(s.marks) and set(s.marks) <= set("MVFUB")
    ends = Counter(v for edge in s.edges for v in edge)
    assert set(ends) == set(range(len(s.points)))  # no isolated point
    outline = Counter(v for edge, mark in zip(s.edges, s.marks) if mark == "B" for v in edge)
    assert outline and set(outline.values()) == {2}  # the edge of the paper is closed
    # Origami Simulator computes neither faces nor angles, and shows nothing without them
    assert len(s.points) - len(s.edges) + len(s.faces) == 1
    assert len(f["edges_foldAngle"]) == len(s.edges) and any(f["edges_foldAngle"])
    assert all((angle > 0) == (mark == "V") for angle, mark in zip(f["edges_foldAngle"], s.marks) if angle)
    if s.folded is None:
        return
    P, Q = np.array(s.points, float), np.array(s.folded, float)
    a, b = np.array(s.edges).T
    assert np.abs(np.linalg.norm(P[a] - P[b], axis=1) - np.linalg.norm(Q[a] - Q[b], axis=1)).max() < 1e-3
    assert min(_area(P[v]) for v in s.faces) > -1e-9  # counterclockwise
    if s.layers is None and s.orders is None:
        return
    # a valley brings together the sides seen in the pattern: the upper face looks down on the lower one
    beside = {}
    for n, face in enumerate(s.faces):
        for u, v in zip(face, face[1:] + face[:1]):
            beside.setdefault(frozenset((u, v)), []).append(n)
    up = [_area(Q[v]) > 0 for v in s.faces]
    above = {(i, j): (side > 0) == up[j] for i, j, side in s.orders or ()}
    checked = 0
    for edge, mark in zip(s.edges, s.marks):
        faces = beside.get(frozenset(edge), ())
        if mark not in "MV" or len(faces) != 2:
            continue
        i, j = faces
        if s.layers is not None:
            over = s.layers[i] > s.layers[j]
        elif (i, j) in above:
            over = above[i, j]
        else:
            over = not above[j, i]
        assert (mark == "V") == (over == up[j]), edge
        checked += 1
    assert checked


def test_rigid_export_stops_before_collisions():
    model = get_model("rigid-pleat")
    p = model.compile("(a -> b) & (b -> c) & (c -> d)")
    for env, _ in model.readings(p):
        fold = model.to_fold(p, env)
        sharpest = max(map(abs, fold["edges_foldAngle"]))
        if sharpest == 0:
            assert "collide" in model.folding_notes(p, env)[0]
            continue
        assert sharpest <= 60 + 1e-9
        assert not model.collides(p, model.pose(p, model.state(p, env), sharpest)[0])


@pytest.mark.parametrize("text, same", [
    ("a && b || c", "(a & b) | c"), ("[a ∧ b] ⇒ c", "(a & b) -> c"),
    ("a ⊃ b ⊃ c", "a -> (b -> c)"), ("a ⇔ b", "a <-> b"), ("a ≡ b", "a <-> b")])
def test_symbol_aliases(text, same):
    assert parse(text) == parse(same)


@pytest.mark.parametrize("bad, message", [
    ("", "empty"), ("a &", "too early"), ("(a", "too early"), ("a b", "column 3"),
    ("a # b", "column 3"), ("a)", "column 2")])
def test_formula_errors(bad, message):
    with pytest.raises(FormulaError, match=message):
        parse(bad)


def test_rigid_command_line(tmp_path, capsys):
    out = str(tmp_path / "r")
    assert main(["(a -> b) & (b -> c)", "a=1", "b=0", "c=1", "--model", "rigid-pleat",
                 "--check-all", "-o", out]) == 0
    text = capsys.readouterr().out
    assert "b (2 pleats)" in text
    assert "all input combinations fold correctly" in text
    assert "the rigid panels fit together" in text
    assert "output pleat: False (formula: False)" in text
    assert sorted(f.name for f in tmp_path.iterdir()) == [
        "r_folded.fold", "r_folded.svg", "r_pattern.svg"]


def test_rigid_from_context(tmp_path, capsys):
    out = str(tmp_path / "r")
    assert main(["--cxt", "examples/numbers.cxt", "even", "prime", "--model", "rigid-pleat",
                 "-o", out]) == 0
    assert "formula: " in capsys.readouterr().out


def test_command_line_errors(tmp_path, capsys):
    out = str(tmp_path / "r")
    assert main(["a &", "-o", out]) == 2
    assert main(["a | 1", "--model", "rigid-pleat", "-o", out]) == 0
    assert "always 1" in capsys.readouterr().out
    for bad in (["a ^ b", "a=1", "-o", out],
                ["a ^ b", "--model", "rigid-pleat", "--style", "mono", "-o", out],
                ["a ^ b", "--model", "walled-garden", "--no-simplify", "-o", out],
                ["a ^ b", "--style", "unknown", "-o", out]):
        with pytest.raises(SystemExit):
            main(bad)
    assert not (tmp_path / "r_folded.svg").exists()
