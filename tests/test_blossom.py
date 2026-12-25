"""The blossom model: one sheet, with creases as signals."""

import itertools
import math
import random
from collections import Counter

import numpy as np
import pytest

from origami_logic.errors import LayoutError
from origami_logic.logic.formula import assignments, parse
from origami_logic.errors import ConstantFormula
from origami_logic.models import get_model
from origami_logic.models.blossom.tree import Literal, to_gate_tree
from origami_logic.models.blossom.vertex import (GATES, INPUTS, closing_error, foldable_sets,
                                                   folds, solve)

model = get_model("blossom")
TRUTH = {"AND": all, "OR": any}


def random_formula(rng, depth):
    if depth == 0 or rng.random() < 0.15:
        return rng.choice("abcd")
    if rng.random() < 0.2:
        return f"~({random_formula(rng, depth - 1)})"
    op = rng.choice(["&", "|", "->", "<->", "^", "nand", "nor"])
    return f"({random_formula(rng, depth - 1)} {op} {random_formula(rng, depth - 1)})"


@pytest.mark.parametrize("op", TRUTH)
def test_one_set_of_folds_for_each_input_and_the_right_output(op):
    sets = foldable_sets(op)
    assert len(sets) == 4
    for bits in itertools.product((False, True), repeat=2):
        s, = [s for s in sets if tuple(i in s for i in INPUTS[op]) == bits]
        assert (0 in s) == TRUTH[op](bits)


def test_centre_is_flat_without_its_inputs():
    assert [s for s in foldable_sets("CENTRE") if not s & set(INPUTS["CENTRE"])] == [frozenset()]


@pytest.mark.parametrize("op", TRUTH)
def test_angles_are_the_only_solution(op):
    """At large folds too: from any starting point, Newton's method ends on the same folding."""
    rng = np.random.default_rng(0)
    sign = np.array([s for _, s in GATES[op]])
    for a, b in itertools.product((0.0, 0.1, 0.6), repeat=2):
        t = np.array(folds(op, a, b))
        assert np.abs(closing_error(op, t)).max() < 1e-9
        assert (t * sign >= 0).all() and (abs(t[0]) > 1e-3) == TRUTH[op]((a > 0, b > 0))
        for _ in range(15):
            u = solve(op, dict(zip(INPUTS[op], (a, b))), sign * rng.uniform(0, 2, len(sign)))
            if u is not None and (u * sign > -1e-5).all() and np.abs(u).max() < math.pi:
                np.testing.assert_allclose(u, t, atol=2e-3)


def test_and_doubles_the_fold():
    for t in (0.05, 0.3, 0.7):
        assert folds("AND", t, t)[0] == pytest.approx(-2 * t)


def test_tree_is_shallow_and_constants_vanish():
    assert to_gate_tree(parse(" & ".join("abcdefgh"))).depth == 3
    assert to_gate_tree(parse("(a | 0) & 1")) == Literal("a")
    with pytest.raises(ConstantFormula):
        model.compile("a | 1", form="written")


def test_random_formulas():
    rng = random.Random(2)
    done = 0
    while done < 12:
        try:
            p = model.compile(random_formula(rng, 3), form="simplified" if done % 2 == 0 else "written")
        except ConstantFormula:
            continue
        assert model.verify(p) == [], p.text
        done += 1


def test_single_variable():
    p = model.compile("~a")
    assert model.verify(p) == []


def test_one_connected_rigid_sheet():
    """In the FOLD file: one piece without holes, panels of constant shape, folds as announced."""
    p = model.compile("(a -> b) & (b ^ c)")
    for env in assignments(p.variables):
        f = model.to_fold(p, env)
        flat = np.array(f["vertices_coords"])
        posed = np.array(f["file_frames"][0]["vertices_coords"])
        faces = f["faces_vertices"]
        used = Counter(frozenset(e) for q in faces for e in zip(q, q[1:] + q[:1]))
        assert max(used.values()) == 2
        assert len(flat) - len(used) + len(faces) == 1  # a disk, if it is connected
        group = list(range(len(flat)))

        def find(i):
            while group[i] != i:
                i = group[i]
            return i
        for q in faces:
            for i in q:
                group[find(i)] = find(q[0])
            for i, j in itertools.combinations(q, 2):
                assert np.linalg.norm(posed[i] - posed[j]) == pytest.approx(
                    np.linalg.norm(flat[i] - flat[j]), abs=1e-7)
        assert len({find(i) for i in range(len(flat))}) == 1
        for e, kind, angle in zip(f["edges_vertices"], f["edges_assignment"], f["edges_foldAngle"]):
            assert (used[frozenset(e)] == 1) == (kind == "B")
            if kind == "B":
                continue
            # dihedral angle measured in space
            (q, r) = [q for q in faces if set(e) <= set(q)]
            n = [np.cross(posed[x[1]] - posed[x[0]], posed[x[2]] - posed[x[0]]) for x in (q, r)]
            n = [v / np.linalg.norm(v) for v in n]
            i = q.index(e[0])
            a, b = (e[0], e[1]) if q[(i + 1) % len(q)] == e[1] else (e[1], e[0])
            axis = (posed[b] - posed[a]) / np.linalg.norm(posed[b] - posed[a])
            # in a valley, the normals lean towards each other
            got = -math.degrees(math.atan2(np.cross(*n) @ axis, n[0] @ n[1]))
            assert got == pytest.approx(angle, abs=1e-4)


def test_constants_and_size_limit():
    with pytest.raises(ConstantFormula):
        model.compile("a | ~a")
    with pytest.raises(LayoutError, match="limit"):
        model.compile(" ^ ".join(f"x{i}" for i in range(10)), form="written")
