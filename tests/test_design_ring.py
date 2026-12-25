import math
import sys
from pathlib import Path

import numpy as np
import pytest

from origami_logic.models.pleats.enumerate_states import rigid_states
from origami_logic.models.pleats.gates import SHEETS

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
try:
    import design_ring
except ImportError:  # scipy missing
    design_ring = None

pytestmark = pytest.mark.skipif(design_ring is None, reason="scipy is not installed")


def test_redraws_the_library_xor():
    pts, panels, lines, ang, ends = design_ring.draw([math.pi / 2] * 4, np.radians([-60, 35, -60, 35]), 2.5, 1.2)
    g = SHEETS["XOR"]
    np.testing.assert_allclose(pts, g.vertices, atol=1e-6)
    assert (panels, lines, ends) == (g.panels, g.panel_line, g.ends)


def test_finds_an_and_ring():
    b = (1, -1)
    rows = [(1 if x == y == 1 else -1, 1, x, y, 1) for x in b for y in b]
    t, k = design_ring.solve(rows)
    assert sorted(s for s in design_ring.allowed(t, k) if s[1] == s[4] == 1) == sorted(rows)


def test_enumeration_rejects_other_vertices():
    pts, panels, *_ = design_ring.draw([math.pi / 2] * 4, np.radians([-60, 35, -60, 35]))
    pts[0] += 0.01
    with pytest.raises(ValueError):
        rigid_states(pts, panels)
