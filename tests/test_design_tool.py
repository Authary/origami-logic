import math
import sys
import unittest
from pathlib import Path
import numpy as np
from origami_logic.models.rigid_pleat.enumerate_states import rigid_states
from origami_logic.models.rigid_pleat.gates import SHEETS

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
try:
    import design_ring
except ImportError:  # scipy missing
    design_ring = None


@unittest.skipIf(design_ring is None, "scipy is not installed")
class DesignTool(unittest.TestCase):
    def test_redraws_the_library_xor(self):
        pts, panels, lines, ang, ends = design_ring.draw([math.pi / 2] * 4, np.radians([-60, 35, -60, 35]), 2.5, 1.2)
        g = SHEETS["XOR"]
        np.testing.assert_allclose(pts, g.vertices, atol=1e-6)
        self.assertEqual((panels, lines, ends), (g.panels, g.panel_line, g.ends))

    def test_finds_an_and_ring(self):
        b = (1, -1)
        rows = [(1 if x == y == 1 else -1, 1, x, y, 1) for x in b for y in b]
        t, k = design_ring.solve(rows)
        self.assertEqual(sorted(s for s in design_ring.allowed(t, k) if s[1] == s[4] == 1), sorted(rows))

    def test_enumeration_rejects_other_vertices(self):
        pts, panels, *_ = design_ring.draw([math.pi / 2] * 4, np.radians([-60, 35, -60, 35]))
        pts[0] += 0.01
        with self.assertRaises(ValueError):
            rigid_states(pts, panels)
