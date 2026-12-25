"""The loom model: a formula woven from pleats, on a sheet that folds flat only when it is true."""

import itertools
import random

import numpy as np
import pytest

from origami_logic.errors import LayoutError
from origami_logic.logic.formula import assignments, evaluate, parse, variables
from origami_logic.errors import ConstantFormula
from origami_logic.models import get_model
from origami_logic.models.loom.geometry import TILES
from origami_logic.models.loom.layers import Layers
from origami_logic.models.loom.logic import Weaving, compile_grid

model = get_model("loom")


def random_formula(rng, depth):
    if depth == 0 or rng.random() < 0.2:
        return rng.choice("abcd") if rng.random() < 0.9 else rng.choice("01")
    t = f"({random_formula(rng, depth - 1)} {rng.choice(['&', '|', '^', '->', '<->', 'nand', 'nor'])} " \
        f"{random_formula(rng, depth - 1)})"
    return "~" + t if rng.random() < 0.3 else t


def law_models(w: Weaving, n: int):
    """The inputs for which the laws hold for some hidden threads, with r at 0."""
    out = set()
    for x in itertools.product((0, 1), repeat=len(w.threads)):
        if not x[w.rest - 1] and all(len({x[abs(v) - 1] ^ (v < 0) for v in law}) > 1 for law in w.laws):
            out.add(x[:n])
    return out


def test_laws_say_the_formula():
    rng = random.Random(3)
    for _ in range(200):
        e = parse(random_formula(rng, 3))
        names = variables(e)
        w = Weaving(e, names)
        if len(w.threads) > 20:
            continue
        want = {tuple(int(env[v]) for v in names) for env in assignments(names) if evaluate(e, env)}
        assert law_models(w, len(names)) == want, e


def test_tiles_are_the_designers():
    """Knot corners of the handoff's specification (section 8), before the jogs."""
    def corners(k):
        return [np.round(c, 5).tolist() for c, _ in TILES[k][0]]
    assert corners(".") == [[[0.5, -0.5], [0.5, 0.5], [-0.5, 0.5], [-0.5, -0.5]]]
    assert corners("+") == [[[0.5, -0.07735], [-0.5, 0.5], [-1.07735, -0.5]],
                            [[3.1, -3.1], [2.52265, -2.1], [2.1, -3.67735]]]
    assert np.allclose(TILES["T"][0][0][0], [[0.5, -0.876382], [-0.5, 0.5], [-1.876382, -0.5]])
    assert {k: np.round(TILES[k][1:], 6).tolist() for k in TILES} == {
        ".": [0, 0], "+": [-2.6, 2.6], "-": [2.6, -2.6], "T": [-3.399032, 2.6]}


def test_grid_of_the_designers_compiler():
    # NAE(x, y, not z): a tie on each thread, a law between the first two, and the third
    # column ties the law's exit to not (not z)
    assert compile_grid(3, [(1, 2, -3)]) == ["+..", ".+.", "..+", "+T+"]
    assert compile_grid(3, [(1, 2, 3)]) == ["+..", ".+.", "..+", "+T-"]


@pytest.mark.parametrize("formula", ["a & b", "a ^ b", "(p | q) & (~p | s) & (~q | ~s)",
                                     "~(a & (b | ~c)) | (d & e)"])
def test_whole_sheet_folds_exactly_the_models(formula):
    """The flat-folded states of the whole sheet, every row of the ports, with r free:
    the formula's models with r = 0, and their complements with r = 1."""
    p = model.compile(formula)
    L = Layers(p.sheet)
    assert L.closing_error < 1e-9 and L.smallest_overlap > 0.3
    lits = [L.mountain(p.sheet.ports["W%d" % i][0]) for i in range(len(p.variables) + 1)]
    got = {x for x in itertools.product((0, 1), repeat=len(lits))
           if L.solve([v if b else -v for v, b in zip(lits, x)]) is not None}
    want = set()
    for env in assignments(p.variables):
        if evaluate(p.expr, env):
            x = tuple(int(env[v]) for v in p.variables)
            want |= {x + (0,), tuple(1 - b for b in x) + (1,)}
    assert got == want


def test_both_creases_of_a_thread_are_opposite():
    p = model.compile("a -> b")
    L = Layers(p.sheet)
    for upper, lower in p.sheet.ports.values():
        for s in (1, -1):
            assert L.solve([s * L.mountain(upper), s * L.mountain(lower)]) is None


def test_fold_file():
    p = model.compile("a | ~b")
    f = model.to_fold(p, {"a": False, "b": False})
    assert f["logic:folds_flat"] and set(f["edges_assignment"]) == {"B", "M", "V"}
    for name, bit in (("a", 0), ("b", 0), ("r", 0)):
        assert f["edges_assignment"][f["logic:ports"][name]["left_edge"]] == "MV"[1 - bit]
    frame = f["file_frames"][0]
    assert len(frame["vertices_coords"]) == len(f["vertices_coords"]) and frame["faceOrders"]
    f = model.to_fold(p, {"a": False, "b": True})
    assert not f["logic:folds_flat"] and set(f["edges_assignment"]) == {"B", "U"}
    assert "no flat folding" in model.to_svg(p, {"a": False, "b": True})


def test_simplification_and_limits():
    assert model.compile("a & (b | ~b)").variables == ["a", "b"]   # b: a free thread
    assert model.verify(model.compile("a & (b | ~b)")) == []
    with pytest.raises(ConstantFormula):
        model.compile("a & ~a")
    with pytest.raises(LayoutError, match="tiles"):
        model.compile("(a<->b)^(c<->d)^(e<->f)")

