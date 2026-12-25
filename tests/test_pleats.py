"""The rigid pleat model."""
import itertools
import json
import random
import unittest
from pathlib import Path
import numpy as np
from origami_logic.logic import formula as F
from origami_logic.errors import ConstantFormula
from origami_logic.models.pleats.rigid import RigidPleatModel
from origami_logic.models.pleats.enumerate_states import truth_rows
from origami_logic.models.pleats.gates import SHEETS, variants_for
from origami_logic.models.pleats.tree import Gate, to_gate_tree

GOLDEN = json.loads((Path(__file__).parent / "pleats" / "golden.json").read_text())
EXPECTED = {"AND": lambda x, y: x & y, "NAND": lambda x, y: 1 - (x & y),
            "IMP": lambda x, y: (1 - x) | y, "XOR": lambda x, y: x ^ y}
model = RigidPleatModel()


def random_formula(rng, n):
    if n == 0:
        g = rng.choice("abcde")
    else:
        k = rng.randrange(n)
        g = f"({random_formula(rng, k)} {rng.choice(['&', '|', '->', '<->', '^'])} {random_formula(rng, n - 1 - k)})"
    return "~" + g if rng.random() < 0.25 else g


class Formulas(unittest.TestCase):
    def test_precedence(self):
        for a, b in (("~a & b | c -> d <-> e", "((((~a) & b) | c) -> d) <-> e"), ("a -> b -> c", "a -> (b -> c)"),
                     ("a | b ^ c & d", "a | (b ^ (c & d))"), ("a ∧ ¬b → c", "(a & ~b) -> c")):
            self.assertEqual(F.parse(a), F.parse(b))

    def test_errors(self):
        for bad in ("", "a &", "(a", "a b", "a && & b", "a)"):
            with self.assertRaises(F.FormulaError):
                F.parse(bad)

    def test_gate_tree_keeps_the_meaning(self):
        def run(n, env):
            if isinstance(n, Gate):
                return n.table[2 * run(n.a, env) + run(n.b, env)]
            return F.evaluate(n, env)
        rng = random.Random(1)
        for _ in range(400):
            text = random_formula(rng, rng.randrange(7))
            for c, v in (("a", "1"), ("b", "0")):  # bring in constants
                if rng.random() < 0.3:
                    text = text.replace(c, v)
            e = F.parse(text)
            tree = to_gate_tree(e)
            for env in F.assignments(F.variables(e)):
                self.assertEqual(run(tree, env), F.evaluate(e, env), text)


class Gates(unittest.TestCase):
    def test_truth_tables_from_raw_geometry(self):
        """Lists all rigid states from vertices and panels only; ignores the stored crease values."""
        for name, sheet in SHEETS.items():
            rows, _ = truth_rows(sheet)
            self.assertEqual(rows, {xy: {EXPECTED[name](*xy)} for xy in itertools.product((0, 1), repeat=2)}, name)

    def test_every_two_input_function_is_available(self):
        for t in itertools.product((0, 1), repeat=4):
            depends_on_both = t[:2] != t[2:] and (t[0], t[2]) != (t[1], t[3])
            self.assertEqual(bool(variants_for(t)), depends_on_both, t)

    def test_gates_fold_without_collisions(self):
        for text in ("a & b", "~(a & b)", "a -> b", "a ^ b"):
            p = model.compile(text)
            for env in F.assignments(p.variables):
                self.assertEqual(model.safe_fold(p, model.state(p, env)), 120)


class Sheets(unittest.TestCase):
    def test_same_sheets_as_the_javascript_version(self):
        for g in GOLDEN:
            p = model.compile(g["formula"], form="written")
            got = [[v.variant.sheet, v.variant.constant, v.variant.swap, v.variant.mirror] for v in p.sheet.gates]
            self.assertEqual(got, g["gates"], g["formula"])
            np.testing.assert_allclose(p.sheet.points, g["points"], atol=1e-6, err_msg=g["formula"])
            st = model.state(p, g["env"])
            want = {tuple(map(int, k.split("_"))): v for k, v in g["values"].items()}
            self.assertEqual(st.values.keys(), want.keys())
            for c, v in want.items():
                self.assertAlmostEqual(st.values[c], v, places=7)

    def test_random_formulas(self):
        rng = random.Random(7)
        for _ in range(40):
            text = random_formula(rng, rng.randrange(1, 9))
            p = model.compile(text, form="written")
            self.assertEqual(model.verify(p), [], text)

    def test_simplified_formulas(self):
        """Verified against the formula as written, never with more gates."""
        rng = random.Random(11)
        for _ in range(25):
            text = random_formula(rng, rng.randrange(1, 7))
            try:
                p = model.compile(text)
            except ConstantFormula as e:
                expr = F.parse(text)
                for env in F.assignments(F.variables(expr)):
                    self.assertEqual(F.evaluate(expr, env), e.value, text)
                continue
            self.assertEqual(model.verify(p), [], text)
            self.assertLessEqual(len(p.sheet.gates), len(model.compile(text, form="written").sheet.gates))

    def test_link_matters(self):
        """A wrong vertex position must be noticed: the rigidity check is not vacuous."""
        p = model.compile("(a -> b) -> c")
        p.sheet.points[5] += 0.01
        self.assertTrue(model.verify(p))

    def test_constant_formula(self):
        with self.assertRaises(ConstantFormula):
            model.compile("a | 1")

    def test_exports(self):
        p = model.compile("a & (b | ~c)")
        env = {"a": 1, "b": 0, "c": 1}
        fold = model.to_fold(p, env)
        self.assertEqual(len(fold["edges_vertices"]), len(fold["edges_foldAngle"]))
        names = sorted(t for t, _ in model.labels(p) if t.isalpha())
        self.assertEqual(names, ["OUT", "OUT", "a", "a", "b", "b", "c", "c"])  # both ends of each pleat
        self.assertIn("<svg", model.to_svg(p, env))


if __name__ == "__main__":
    unittest.main()
