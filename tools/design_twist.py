"""Compute the central twists of the twist mandala (needs scipy): writes
origami_logic/models/twist/twists.json.

The twist is a ring of 2m pleats, like the gates of the rigid pleat model, with m-fold symmetry:
every turn is 180/m degrees and the skews alternate between s and 180 - 360/m - s. Then two
consecutive crossings multiply the fold ratio by r and 1/r when all the bits are equal, so the
ring closes: it folds when all its pleats agree, all 1 or all 0. The choice of s is free; it
sets r and the look of the centre.
"""

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from design_ring import draw  # noqa: E402
from origami_logic.models.rigid_pleat.enumerate_states import rigid_states  # noqa: E402

SHAPES = {4: (-62, 5.0), 6: (-38, 5.0)}  # arms -> first skew (degrees), least side of the centre


def key(a, b):
    return tuple(sorted((a, b)))


def agreeing_state(points, panels, ends):
    """The rigid state in which every pleat is proper and shows 1 (unique up to a factor)."""
    found = []
    for state in rigid_states(points, panels):
        pleats = [[state[key(v, t)] for v, t in zip(e[s]["v"], e[s]["t"])]
                  for e in ends.values() for s in "AB"]
        if all(abs(r + l) < 1e-9 * abs(r) for r, l in pleats) and len({r > 0 for r, _ in pleats}) == 1:
            sign = 1 if pleats[0][0] > 0 else -1
            found.append({c: sign * v / abs(pleats[0][0]) for c, v in state.items()})
    assert len(found) == 1, f"{len(found)} states"
    return found[0]


def twist(arms, skew, side):
    m = arms // 2
    turn = np.full(arms, np.pi / m)
    skews = np.radians([skew, 180 - 360 / m - skew] * m)
    points, panels, lines, angles, ends = draw(turn, skews, side, 0.6)
    points = points - points[panels[-1]].mean(0)
    state = agreeing_state(points, panels, ends)
    return {"vertices": points.tolist(), "panels": panels, "panel_line": lines,
            "line_angle": angles.tolist(), "ends": ends,
            "crease_values": {f"{a}_{b}": v for (a, b), v in state.items()}}


if __name__ == "__main__":
    out = ROOT / "origami_logic/models/twist/twists.json"
    out.write_text(json.dumps({n: twist(n, *shape) for n, shape in SHAPES.items()}))
    print(f"wrote {out}")
