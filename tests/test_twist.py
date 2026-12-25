"""The twist mandala: a whole circuit, copied round a central twist, on one sheet."""

import math

import numpy as np
import pytest

from origami_logic.errors import LayoutError
from origami_logic.errors import ConstantFormula
from origami_logic.models import get_model
from origami_logic.models.pleats.enumerate_states import rigid_states
from origami_logic.models.pleats.twist import TWISTS

model = get_model("twist")


@pytest.mark.parametrize("arms", TWISTS)
def test_twist_has_one_folding_when_all_pleats_agree(arms):
    """From the geometry alone: every rigid state is listed."""
    g = TWISTS[arms]
    key = lambda a, b: tuple(sorted((a, b)))
    agreeing = []
    for s in rigid_states(g.vertices, g.panels):
        pleats = [[s[key(v, t)] for v, t in zip(e[k]["v"], e[k]["t"])] for e in g.ends.values() for k in "AB"]
        if all(abs(r + l) < 1e-9 * abs(r) for r, l in pleats) and len({r > 0 for r, _ in pleats}) == 1:
            agreeing.append(s)
    assert len(agreeing) == 1  # up to scale; multiplied by -1, all the pleats show 0
    ratio = [agreeing[0][c] / g.values[1][c] for c in g.values[1]]
    np.testing.assert_allclose(ratio, ratio[0])


@pytest.mark.parametrize("text", ["a", "a ^ b", "(a -> b) & (b -> c)", "~(a & (b | ~c)) | (d & ~a)"])
def test_formulas(text):
    assert model.verify(model.compile(text)) == []


def test_larger_circuit_gets_four_arms():
    p = model.compile("(a ^ b ^ c) & (d -> (a & b)) & (b | c | ~d) & (a | d)")
    assert p.sheet.gates[0].variant.arms == 4
    assert model.verify(p, angles=(30,)) == []


@pytest.mark.parametrize("text, turn", [("(a -> b) & c", 120), ("a & b & c & d & e & f & g & h & i & j", 180)])
def test_symmetry(text, turn):
    z = model.compile(text).sheet.points @ [1, 1j]
    rotated = z * np.exp(1j * math.radians(turn))
    assert np.abs(rotated[:, None] - z[None]).min(axis=1).max() < 1e-6


def test_one_sheet():
    """Every panel is reached from any other across creases, and the outline is a single loop."""
    s = model.compile("a -> (b & c)").sheet
    side = {(p[i - 1], p[i]): n for n, p in enumerate(s.panels) for i in range(len(p))}
    seen, todo = {0}, [0]
    while todo:
        p = s.panels[todo.pop()]
        for i in range(len(p)):
            n = side.get((p[i], p[i - 1]))
            if n is not None and n not in seen:
                seen.add(n)
                todo.append(n)
    assert len(seen) == len(s.panels)
    assert len(set(s.outline)) == len(s.outline)


def test_centre_rises_for_true_and_sinks_for_false():
    p = model.compile("a | b")
    s = p.sheet
    centre = next(n for n, t in enumerate(s.tags) if t == ("centre", 0))
    around = {n for n, t in enumerate(s.tags) if t is None and len(
        {v for q, u in zip(s.panels, s.tags) if u and u[:2] == ("pleat", 0) for v in q} & set(s.panels[n])) > 2}
    for env, r in model.readings(p):
        X, _ = model.pose(p, model.state(p, env), 40)
        up = X[s.panels[centre]].mean(0) - X[[v for n in around for v in s.panels[n]]].mean(0)
        assert (up[2] > 0.1) if r.output else (up[2] < -0.1)


def test_limits():
    with pytest.raises(ConstantFormula):
        model.compile("a | ~a")
    with pytest.raises(LayoutError, match="limit"):
        model.compile(" & ".join(f"x{i}" for i in range(60)))
