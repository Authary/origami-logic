import cmath
import itertools
import math

import pytest

from origami_logic.models import get_model
from origami_logic.models.flat import gadgets as G
from origami_logic.models.flat.circuit import OrigamiCircuit
from origami_logic.models.flat.draw import sheet
from origami_logic.logic.formula import evaluate, factor_shared, parse, to_gate_tree, variables
from origami_logic.models.flat.geometry import ConvexPaper
from origami_logic.models.flat.pattern import MOUNTAIN, VALLEY, build_arrangement
from origami_logic.logic.simplify import best_gate_tree, gate_count, simplify
from origami_logic.models.flat.solver import FoldProblem
from origami_logic.models.flat.vertex import vertex_foldable

rad = math.radians


# --- single vertex ---------------------------------------------------------------

def test_straight_crease():
    assert vertex_foldable([rad(0), rad(180)], [VALLEY, VALLEY])
    assert not vertex_foldable([rad(0), rad(180)], [VALLEY, MOUNTAIN])


def test_impossible_pi6_wedge():
    # Figure 6 of the paper: Kawasaki and Maekawa hold but the pi/6 wedge is too narrow
    dirs = [rad(270), rad(150), rad(120), rad(60)]
    assert not vertex_foldable(dirs, [VALLEY, VALLEY, VALLEY, MOUNTAIN])
    assert vertex_foldable(dirs, [VALLEY, MOUNTAIN, VALLEY, VALLEY])


def test_degree4_kawasaki():
    assert vertex_foldable([rad(a) for a in (0, 90, 180, 270)], [MOUNTAIN, MOUNTAIN, MOUNTAIN, VALLEY])
    assert not vertex_foldable([rad(a) for a in (0, 80, 180, 270)], [MOUNTAIN, MOUNTAIN, MOUNTAIN, VALLEY])


# --- gadgets in isolation ---------------------------------------------------------

def _gadget_table(g, inputs, radius=2.8):
    fp = FoldProblem(build_arrangement(g.creases, ConvexPaper.disk(radius)))
    ins = [g.port(n) for n in inputs]
    outs = [p for p in g.ports if p.name not in inputs]
    table = {}
    for vals in itertools.product((False, True), repeat=len(ins)):
        table[vals] = fp.output_values(dict(zip(ins, vals)), outs)
    return fp, table


@pytest.mark.parametrize("name,fn", [
    ("NOR", lambda a, b: not (a or b)), ("NAND", lambda a, b: not (a and b)),
    ("OR", lambda a, b: a or b), ("AND", lambda a, b: a and b)])
def test_logic_gates(name, fn):
    fp, table = _gadget_table(G.ALL[name](), ["in_left", "in_right"])
    for (a, b), outs in table.items():
        assert outs == {(fn(a, b),)}
        assert fp.count_solutions({G.ALL[name]().port("in_left"): a,
                                   G.ALL[name]().port("in_right"): b}) == 1


def test_triangle_twist_negates_and_duplicates():
    _, table = _gadget_table(G.triangle_twist(), ["in"])
    assert table == {(False,): {(True, True)}, (True,): {(False, False)}}


def test_eater_accepts_everything():
    _, table = _gadget_table(G.eater(), ["a", "b", "c"])
    assert all(outs == {()} for outs in table.values())


def test_intersector_needs_global_argument():
    # Locally, a TRUE straight wire may come out either way: the paper excludes the
    # spurious folding with a layer-ordering argument (Lemma 17).
    _, table = _gadget_table(G.intersector60(), ["a_in", "b_in"], radius=3.3)
    for (a, b), outs in table.items():
        assert (a, b) in outs
        assert all(o[1] == b for o in outs)


# --- formulas ----------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "a & b | ~c", "a -> b -> c", "a <-> (b ^ c)", "~~a nand 1", "(a nor b) & true",
])
def test_gate_tree_preserves_semantics(text):
    f = parse(text)
    t = to_gate_tree(f)
    vs = variables(f)
    for vals in itertools.product((False, True), repeat=len(vs)):
        env = dict(zip(vs, vals))
        assert evaluate(f, env) == evaluate(t, env)


@pytest.mark.parametrize("text,n_shared", [("a ^ b", 0), ("(a ^ b) ^ c", 1),
                                           ("((a ^ b) ^ c) ^ d", 2), ("(a & b) | (a & b)", 1)])
def test_shared_subformulas_are_factored(text, n_shared):
    t = to_gate_tree(parse(text))
    shared, main = factor_shared(t)
    assert len(shared) == n_shared
    vs = variables(t)
    for vals in itertools.product((False, True), repeat=len(vs)):
        env = dict(zip(vs, vals))
        for i, s in enumerate(shared):  # dependencies come first
            env[f"@{i}"] = evaluate(s, env)
        assert evaluate(main, env) == evaluate(t, env)


@pytest.mark.parametrize("text", ["~a", "(a & b) | ~c", "a ^ b", "(a & 1) | 1", "(a ^ b) ^ c"])
def test_one_input_per_variable(text):
    circ = OrigamiCircuit(text, simplify=False)
    names = [port.name for port, _ in circ.layout.inputs]
    assert len(names) == len(set(names))
    assert set(circ.variables) <= set(names)


@pytest.mark.parametrize("text", ["a", "~a", "a & b", "a | ~b", "a ^ b", "(a | b) & (c | d)",
                                  "a -> (b <-> c)", "(a & 1) | 0", "(a & b) | ~c",
                                  "(a | b) & (~a | c)", "(a ^ b) ^ c",
                                  "((a & b) ^ c) | ((a & b) & d)", "a ^ (b | c)"])
def test_circuits_fold_correctly(text):
    circ = OrigamiCircuit(text)
    for vals in itertools.product((False, True), repeat=len(circ.variables)):
        env = dict(zip(circ.variables, vals))
        r = circ.fold(env)
        assert r.output == r.expected
        assert r.output_forced


def test_bus_twists():
    # a feeds two leaves: a bus with an entry twist, a tap per leaf and one turn
    # between them (4). b and c are used once: no bus, their inputs go straight down.
    # Plus each leaf's own twist (4) and one under each inner gate (2).
    circ = OrigamiCircuit("(a & b) | (a & c)")
    twists = [p for p in circ.layout.gadgets if p.gadget.name == "TRI"]
    assert len(twists) == 4 + 4 + 2
    assert all(port.direction == -1j for port, _ in circ.layout.inputs)  # all from the top


def test_outputs_files():
    circ = OrigamiCircuit("a & ~b")
    r = circ.fold({"a": True, "b": False})
    assert circ.svg(r).startswith("<svg")
    drawn = sheet(circ.arrangement, circ.layout.paper, r.solution.state)
    assert set(drawn.marks) == {"M", "V", "B"} and len(drawn.edges) == len(drawn.marks)
    everything = sheet(circ.arrangement, circ.layout.paper)
    assert set(everything.marks) == {"M", "B", "U"} and len(everything.edges) > len(drawn.edges)


def test_svg_is_valid_xml_and_pdf(tmp_path):
    import xml.etree.ElementTree as ET
    circ = OrigamiCircuit("(a & b) | ~c")
    svg = circ.svg(circ.fold({"a": True, "b": False, "c": True}), {"a": True, "b": False, "c": True})
    ET.fromstring(svg)
    pytest.importorskip("cairosvg")
    from origami_logic.output.pdf import svg_to_pdf
    svg_to_pdf(svg, str(tmp_path / "x.pdf"))
    assert (tmp_path / "x.pdf").read_bytes().startswith(b"%PDF")


# --- drawing styles -----------------------------------------------------------------

def test_every_style_draws_valid_svg():
    import xml.etree.ElementTree as ET
    from origami_logic.models.flat.draw import ROLES, STYLES
    circ = OrigamiCircuit("(a & b) | (a & c)")
    env = {"a": True, "b": False, "c": True}
    r = circ.fold(env)
    for name, style in STYLES.items():
        assert set(style.lines) == set(ROLES), name  # every crease role is styled
        for svg in (circ.svg(style=name), circ.svg(r, env, style=name)):
            ET.fromstring(svg)


def test_custom_renderer():
    from dataclasses import replace
    from origami_logic.models.flat.draw import DEFAULT, SvgRenderer

    class NoPorts(SvgRenderer):
        def port(self, p):
            return []

    circ = OrigamiCircuit("a & b")
    svg = circ.svg(style=replace(DEFAULT, name="noports", renderer=NoPorts))
    assert "<text" not in svg and "<line" in svg


@pytest.mark.parametrize("text", ["a & b", "(a & b) | ~c", "(a ^ b) ^ c", "a -> (b <-> c)"])
def test_signal_sources(text):
    # every routed wire is traced back to a gate or an input; the output wire
    # comes from the last gate, and junk never reaches a gate
    circ = OrigamiCircuit(text)
    sigs = circ.layout.signals
    assert sigs and all(s.source in ("input", "NOR", "NAND", "OR", "AND") for s in sigs)
    out = circ.layout.output.point
    last = [s for s in sigs if any(abs(b.real - out.real) < 1e-6 and b.imag < out.imag
                                   for _, b in s.pieces)]
    assert last and last[0].source != "input" and not last[0].junk


def test_buses_style_colours_wires():
    from origami_logic.models.flat.draw import PASTELS
    circ = OrigamiCircuit("(a & b) | (a & c)")
    svg = circ.svg(style="buses")
    assert PASTELS["input"] in svg and PASTELS["NOR"] in svg and "junk" in svg


@pytest.mark.parametrize("text", ["(a & b) | (a & c)", "(a ^ b) ^ c"])
def test_junk_mask(text):
    # useful wires are never hidden; the middle of a junk wire's mountain is, unless
    # it lies on a useful wire or in a gadget that is kept
    circ = OrigamiCircuit(text)
    mask = circ.junk_mask
    hidden = 0
    for s in circ.layout.signals:
        for a, b in s.pieces:
            if abs(b - a) < 6:
                continue
            m, d = (a + b) / 2, (b - a) / abs(b - a)
            if s.junk:
                hidden += mask.on_junk(m - 0.1 * d, m + 0.1 * d)
            else:
                assert not mask.on_junk(m - 0.1 * d, m + 0.1 * d)
    assert hidden > 0
    scene = circ.scene()
    assert any(c.junk for c in scene.creases) and not all(c.junk for c in scene.creases)


def test_hide_junk_draws_less():
    from dataclasses import replace
    from origami_logic.models.flat.draw import BUSES
    circ = OrigamiCircuit("(a & b) | (a & c)")
    full = circ.svg(style=BUSES)
    clean = circ.svg(style=replace(BUSES, hide_junk=True))
    assert clean.count("<line") < full.count("<line") and BUSES.junk_color not in clean


# --- simplification -----------------------------------------------------------------

def _random_formula(rng, depth):
    if depth == 0 or rng.random() < 0.2:
        return rng.choice(["a", "b", "c", "d", "1", "0"] if rng.random() < 0.1 else "abcd")
    if rng.random() < 0.15:
        return "~" + _random_formula(rng, depth - 1)
    op = rng.choice(["&", "|", "^", "->", "<->", "nand", "nor"])
    return f"({_random_formula(rng, depth - 1)} {op} {_random_formula(rng, depth - 1)})"


def test_simplify_is_equivalent_and_never_larger():
    import random
    rng = random.Random(0)
    for _ in range(2000):
        e = parse(_random_formula(rng, 5))
        s = simplify(e)
        t = best_gate_tree(e)
        for vals in itertools.product((False, True), repeat=4):
            env = dict(zip("abcd", vals))
            assert evaluate(s, env) == evaluate(t, env) == evaluate(e, env)
        assert gate_count(t) <= gate_count(to_gate_tree(e))


@pytest.mark.parametrize("text,gates", [
    ("(a & 1) | (b & 0) | (c ^ c)", 0),       # constants, x ^ x = 0: just the wire a
    ("a & ~a | b", 0),                        # complement
    ("a & (a | b)", 0),                       # absorption
    ("a & (~a | b)", 1),                      # reduction to a & b
    ("~a & ~b & ~c", 2),                      # NOR tree, no NAND(x, x)
    ("(a & b) | (b & a)", 1),                 # commutativity
    ("(a & b) -> (c | ~d)", 3),
])
def test_simplify_gate_counts(text, gates):
    assert gate_count(best_gate_tree(parse(text))) == gates


@pytest.mark.parametrize("text", ["(a & 1) | 1", "a & ~a", "(a & (a | b)) | (c & ~c)"])
def test_simplified_away_circuits_fold(text):
    circ = OrigamiCircuit(text)
    for vals in itertools.product((False, True), repeat=len(circ.variables)):
        r = circ.fold(dict(zip(circ.variables, vals)))
        assert r.output == r.expected and r.output_forced


# --- page fitting -------------------------------------------------------------------

@pytest.mark.parametrize("text", ["a & b", "(a & b) | (c & d) | (a & c)"])
def test_page_fit_a4(text):
    import re
    from dataclasses import replace as dc_replace
    from origami_logic.models.flat.draw import DEFAULT, PAGES, SvgRenderer, fit_to_page
    circ = OrigamiCircuit(text)
    style = dc_replace(DEFAULT, page=PAGES["a4"])
    svg = circ.svg(style=style)
    w, h = (float(x) for x in re.search(r'width="([\d.]+)mm" height="([\d.]+)mm"', svg).groups())
    assert sorted((w, h)) == [210, 297]
    st, k = fit_to_page(circ.scene(), style)
    x0, x1, y0, y1 = SvgRenderer(st).bounds(circ.scene())
    assert (x1 - x0) * k <= w - 2 * st.page_margin + 1e-6
    assert (y1 - y0) * k <= h - 2 * st.page_margin + 1e-6
    widths = [ls.width for ls in st.lines.values() if ls is not None]
    assert min(widths) * k >= st.min_line_mm - 1e-9


@pytest.mark.parametrize("text", ["a & b", "(a & b) | ~c", "a ^ b"])
def test_exported_creases_fold_flat(text):
    """In the file itself, without the program's own structures: Maekawa and Kawasaki at every vertex."""
    model = get_model("flat")
    p = model.compile(text)
    for values in itertools.product((False, True), repeat=len(p.variables)):
        s = model.sheet(p, dict(zip(p.variables, values)))
        z = [complex(*q) for q in s.points]
        around = {}
        for (u, v), mark in zip(s.edges, s.marks):
            around.setdefault(u, []).append((cmath.phase(z[v] - z[u]), mark))
            around.setdefault(v, []).append((cmath.phase(z[u] - z[v]), mark))
        for creases in around.values():
            marks = [m for _, m in creases]
            if "B" in marks:
                continue
            assert abs(marks.count("M") - marks.count("V")) == 2
            a = sorted(t for t, _ in creases)
            assert sum(a[1::2]) - sum(a[::2]) == pytest.approx(math.pi, abs=1e-6)
