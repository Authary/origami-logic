"""The text of the help panel: complete, true of our models, and with its pictures drawn by them."""

import json
import xml.etree.ElementTree as ET

import numpy as np
import pytest

from origami_logic import help as help_texts
from origami_logic import web
from origami_logic.logic.formula import assignments
from origami_logic.errors import ConstantFormula
from origami_logic.models import MODELS, get_model

EXPLAINED = [m for m in MODELS if help_texts.tagline(m)]


def fresh(name, formula, **settings):
    m = get_model(name)
    return m, m.compile(formula, **settings)


def body(svg):
    return svg.split("</title>")[1]


def test_the_models_with_a_text():
    assert EXPLAINED == list(MODELS)
    info = {m["name"]: m["tagline"] for m in json.loads(web.info())["models"]}
    assert [n for n, line in info.items() if line] == EXPLAINED


@pytest.mark.parametrize("model", EXPLAINED)
def test_text_and_pictures(model):
    r = json.loads(web.explain(model))
    assert all(r["common"][k] for k in ("title", "intro", "glossary", "compare"))
    m = r["model"]
    assert all(m[k] for k in ("name", "tagline", "summary", "see", "read", "why", "tryit", "notes"))
    assert all(s["text"] and s["url"].startswith("https://") for s in m.get("sources", []))
    figures = m["example"]["figures"]
    drawn = []
    for i, f in enumerate(figures):
        assert f["caption"] and get_model(model).compile(f["formula"])
        drawn.append(json.loads(web.picture(model, i))["svg"])
        ET.fromstring(drawn[-1])
    assert len(set(drawn)) == len(figures) > 0


def test_text_is_text():
    """Paragraphs are strings, or tables with as many cells in each row as in the head."""
    common = help_texts.explanation(EXPLAINED[0])["common"]
    tables = [common["compare"]]
    for name in EXPLAINED:
        m = help_texts.explanation(name)["model"]
        tables += [t for t in m["why"] if not isinstance(t, str)] + [m["example"].get("table", common["compare"])]
        assert all(isinstance(t, str) for k in ("see", "read", "tryit", "notes") for t in m[k])
    assert all(len(r) == len(t["head"]) for t in tables for r in t["rows"])
    assert len(common["compare"]["rows"]) == len(EXPLAINED)


def test_a_picture_leaves_the_current_folding_alone():
    web.compile("a & b", "ribbon")
    before = web.fold('{"a": true, "b": true}')
    web.picture("ribbon", 0)
    assert web.fold('{"a": true, "b": true}') == before


def test_what_the_text_says_of_rigid_folding():
    m, p = fresh("rigid-pleat", "x ^ y")
    assert sorted({t for t, _ in m.labels(p)}) == ["1", "OUT", "x", "y"]
    assert [r.output for _, r in m.readings(p)].count(True) == 2
    # the crease farther from the middle of the ring is a valley (blue) for 1
    s = p.sheet
    centre = next(s.points[q].mean(0) for q, t in zip(s.panels, s.tags) if t and t[0] == "centre")
    for env, r in m.readings(p):
        st = m.state(p, env)
        for text, end, kind in m.named_ends(p):
            assert kind == "output" or _outer_is_valley(s, st, end, centre) == (text == "1" or bool(env.get(text)))
        assert all(_outer_is_valley(s, st, e, centre) == r.output for e in m.output_ends(p))
    # the same sheet for "and" and "or", with other fixed pleats; "not" costs nothing
    (_, a), (_, o), (_, n) = (fresh("rigid-pleat", f) for f in ("x ∧ y", "x ∨ y", "¬(x ∧ y)"))
    assert np.allclose(a.sheet.points, o.sheet.points) and a.sheet.panels == o.sheet.panels
    assert {t for t, _ in m.labels(a)} - {t for t, _ in m.labels(o)} == {"1"}
    assert {t for t, _ in m.labels(o)} - {t for t, _ in m.labels(a)} == {"0"}
    assert len(n.sheet.gates) == 1 and len(fresh("rigid-pleat", "(x ∧ y) ⊕ z")[1].sheet.gates) == 2


def _outer_is_valley(s, st, end, centre):
    """Of the two creases of a pleat's end, is the one farther from the middle a valley?"""
    def distance(v, t):  # from the middle to the line of the crease
        d = s.points[t] - s.points[v]
        w = centre - s.points[v]
        return abs(d[0] * w[1] - d[1] * w[0]) / np.hypot(*d)
    v, t = max(zip(end.v, end.t), key=lambda q: distance(*q))
    return st.values[min(v, t), max(v, t)] > 0


def test_what_the_text_says_of_the_loom():
    m, p = fresh("loom", "x ∨ y")
    assert len(p.weaving.laws) == 1 and p.weaving.threads == ["x", "y", "r"]
    assert [env for env, r in m.readings(p) if not r.output] == [{"x": False, "y": False}]
    drawn = m.figure("x | y", {"x": False, "y": False})
    assert "no flat folding" in drawn and "#1d4e79" not in drawn  # grey creases only
    q = fresh("loom", "x → y")[1]
    pairs = [(a, b) for r, s in zip(p.weaving.rows, q.weaving.rows) for a, b in zip(r, s) if a != b]
    assert pairs == [("+", "-")]
    assert [r.output for _, r in m.readings(fresh("loom", "x ∧ y")[1])].count(True) == 1


@pytest.mark.parametrize("name", ["flat", "rigid-pleat", "loom", "twist", "blossom"])
def test_always_true(name):
    m, p = fresh(name, "((p → q) → p) → p")
    assert all(r.output for _, r in m.readings(p))
    if name == "flat":
        return  # it draws constants too
    with pytest.raises(ConstantFormula):
        m.compile("x ∨ ¬x")


def test_what_the_text_says_of_strips():
    ribbon, p = fresh("ribbon", "x & y")
    assert [c.label for c in p.strip.creases] == ["x", "¬y", "¬x"]
    assert [r.output for _, r in ribbon.readings(p)].count(True) == 1
    same = [body(m.to_svg(q, {"x": True, "y": False})) for m, q in
            (fresh("ribbon", f, form="reduced") for f in ("x -> y", "~x | y"))]
    assert same[0] == same[1]
    _, p = fresh("ribbon", "x ∨ ¬x", form="reduced")
    assert not any(c.vars for c in p.strip.creases)
    _, p = fresh("curtain", "x ⊕ y")
    assert [(c.name, c.value) for c in p.curtain.columns] == [
        ("x T, y T", False), ("x T, y F", True), ("x F, y T", True), ("x F, y F", False)]


def test_what_the_text_says_of_the_garden():
    env = {"x": False}
    twice, once = (body(m.to_svg(p, env)) for m, p in (fresh("walled-garden", f) for f in ("¬¬x", "x")))
    assert twice == once
    m, p = fresh("walled-garden", "((p → q) → p) → p", show="left")
    bare = {body(m.to_svg(p, e)) for e in assignments(p.variables)}
    assert len(bare) == 1
    labels = dict(m.settings[0].choices)
    assert labels["left"] in " ".join(help_texts.explanation("walled-garden")["model"]["tryit"])


@pytest.mark.parametrize("model", ["branch"])
def test_what_the_text_says_of_the_branch(model):
    m, p = fresh(model, "¬(x ∧ y)")
    _, q = fresh("branch", "¬x ∨ ¬y")
    env = {"x": False, "y": False}
    assert body(m.to_svg(p, env)) == body(m.to_svg(q, env))
    m, p = fresh("branch", "(x | y) & (!x | z)")
    assert m.read(p, {"x": True, "y": False, "z": True}).output
    assert not m.read(p, {"x": True, "y": False, "z": False}).output


@pytest.mark.parametrize("model", ["mosaic"])
def test_what_the_text_says_of_the_mosaic(model):
    env = {"x": True, "y": False}
    (m, p), (_, q) = fresh(model, "x → y"), fresh(model, "¬x ∨ y")
    assert body(m.to_svg(p, env)) == body(m.to_svg(q, env))
    assert (p.facts["rows"], p.facts["cols"], p.facts["dark"]) == (2, 2, 3) and not m.read(p, env).output
    assert "#ffb400" in m.to_svg(p, env) and "#ffb400" not in m.figure("x -> y")  # no square is framed


def test_what_the_text_says_of_flat_folding():
    m, p = fresh("flat", "x ∧ y")
    layout = p.circuit.layout
    names = lambda f: sorted(g.gadget.name for g in fresh("flat", f)[1].circuit.layout.gadgets)
    gates = next(t for t in help_texts.explanation("flat")["model"]["why"] if not isinstance(t, str))["rows"]
    assert len(gates) == 4 and all(names(formula) == sorted([gate, "TRI", "TRI"]) for gate, _, formula in gates)
    assert len(names("x ⊕ y")) == 24
    # inputs and output run down the page, with the valley to the right of the mountain for true
    ports = [(port, leaf.name) for port, leaf in layout.inputs] + [(layout.output, None)]
    assert all(abs(port.direction + 1j) < 1e-9 for port, _ in ports)
    for env, r in m.readings(p):
        s = m.sheet(p, env)
        for port, name in ports:
            y = port.point.imag + (-0.1 if name else 0.1)  # just inside the paper
            at = {}
            for (a, b), mark in zip(s.edges, s.marks):
                (ax, ay), (bx, by) = s.points[a], s.points[b]
                if mark in "MV" and abs(ax - bx) < 1e-6 and min(ay, by) < y < max(ay, by) and abs(ax - port.point.real) < 1:
                    at[mark] = ax
            assert (at["V"] > at["M"]) == (env[name] if name else r.output)


def test_what_the_text_says_of_the_twist():
    m, p = fresh("twist", "x ∧ y")
    assert p.sheet.gates[0].variant.arms == 6 and len(p.sheet.gates) == 7
    _, q = fresh("twist", "x ∨ y")
    assert np.allclose(p.sheet.points, q.sheet.points) and p.sheet.panels == q.sheet.panels
    constants = [{t for t, _, kind in m.named_ends(s) if kind == "constant"} for s in (p, q)]
    assert constants == [{"1"}, {"0"}]
    middle = p.sheet.tags.index(("centre", 0))
    for env, r in m.readings(p):
        st = m.state(p, env)
        X, _ = m.pose(p, st, m.safe_angle(p, st))
        red, _, blue = m.panel_colours(p, st)[middle]
        around = [v for v in p.sheet.outline]
        assert (red > blue) == r.output == (X[p.sheet.panels[middle], 2].mean() > X[around, 2].mean())


def test_what_the_text_says_of_the_blossom():
    def flowers(formula):
        spots = fresh("blossom", formula)[1].spots
        return (sorted(s.node.op for s in spots if hasattr(s.node, "op")),
                sorted(str(s.node) for s in spots if not hasattr(s.node, "op")))
    assert flowers("x ∧ y") == (["AND"], ["x", "y"])
    assert flowers("¬(x ∧ y)") == (["OR"], ["¬x", "¬y"])
    assert flowers("x ⊕ y") == (["AND", "AND", "OR"], ["x", "y", "¬x", "¬y"])
    m, p = fresh("blossom", "x ∧ y")
    assert not m.read(p, {"x": True, "y": False}).output and m.read(p, {"x": True, "y": True}).output
