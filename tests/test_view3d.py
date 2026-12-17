"""The 3D view: its data, and the placing of the panels in JavaScript (checked if a recent Node is there)."""

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from origami_logic import web
from origami_logic.models import MODELS, get_model
from origami_logic.models.base import SCENE_STEPS, FoldingModel

WITH_SCENE = [n for n in MODELS if type(get_model(n)).scene is not FoldingModel.scene]
TEXT, ENV = "(a -> b) & (b ^ c)", {"a": True, "b": True, "c": False}
VIEWER = Path(__file__).resolve().parent.parent / "web/view3d.js"


def node_version() -> int:
    if not shutil.which("node"):
        return 0
    out = subprocess.run(["node", "--version"], capture_output=True, text=True).stdout
    return int(out.lstrip("v").split(".")[0] or 0)


def test_which_models_have_a_view():
    assert WITH_SCENE == ["rigid-pleat", "twist", "blossom"]
    assert [m["name"] for m in json.loads(web.info())["models"] if m["scene"]] == WITH_SCENE


@pytest.mark.parametrize("name", WITH_SCENE)
def test_scene(name):
    web.compile(TEXT, name, "default")
    s = json.loads(web.scene(json.dumps(ENV)))
    assert len(s["colours"]) == len(s["faces"])
    assert len(s["angles"]) == len(SCENE_STEPS) and {len(a) for a in s["angles"]} == {len(s["creases"])}
    assert s["labels"] and max(max(f) for f in s["faces"]) < len(s["points"])


@pytest.mark.skipif(node_version() < 18, reason="needs Node 18 or later")
@pytest.mark.parametrize("name", WITH_SCENE)
def test_viewer_folds_like_python(name, tmp_path):
    model = get_model(name)
    p = model.compile(TEXT)
    scene, fold = model.scene(p, ENV), model.to_fold(p, ENV)
    shutil.copy(VIEWER, tmp_path / "view3d.mjs")
    (tmp_path / "scene.json").write_text(json.dumps(scene))
    (tmp_path / "run.mjs").write_text(
        'import { poses, triangulate } from "./view3d.mjs"; import fs from "fs";'
        'const s = JSON.parse(fs.readFileSync("scene.json"));'
        'console.log(JSON.stringify([poses(s).map(x => [...x]), s.faces.map(f => triangulate(f, s.points))]))')
    out = subprocess.run(["node", "run.mjs"], cwd=tmp_path, capture_output=True, text=True, check=True).stdout
    steps, triangles = json.loads(out)
    X = [np.array(x).reshape(-1, 3) for x in steps]
    flat = np.array(scene["points"])
    size = np.ptp(flat, axis=0).max()
    for x in X:  # rigid panels at every step, with no tear: points are shared
        for f in scene["faces"]:
            a, b = x[f], flat[f]
            d = np.linalg.norm(a[:, None] - a[None], axis=2) - np.linalg.norm(b[:, None] - b[None], axis=2)
            assert np.abs(d).max() < 2e-4 * size
    # the last step is Python's folding, up to the way it is held
    Y = np.array(fold["file_frames"][0]["vertices_coords"])
    A, B = X[-1] - X[-1].mean(0), Y - Y.mean(0)
    u, _, v = np.linalg.svd(A.T @ B)
    r = u @ np.diag([1, 1, np.linalg.det(u @ v)]) @ v
    assert np.abs(A @ r - B).max() < 2e-3 * size

    def area(i):
        (x, y), (z, w) = flat[i[1]] - flat[i[0]], flat[i[2]] - flat[i[0]]
        return (x * w - y * z) / 2
    for f, ts in zip(scene["faces"], triangles):
        q = flat[f]
        whole = (q[:, 0] * np.roll(q[:, 1], -1) - q[:, 1] * np.roll(q[:, 0], -1)).sum() / 2
        assert min(map(area, ts)) > -1e-9 and sum(map(area, ts)) == pytest.approx(whole, rel=1e-4)
