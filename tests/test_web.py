"""The functions called by the web page, and the page's build."""

import json
import sys
import zipfile
from pathlib import Path

import pytest

from origami_logic import web
from origami_logic.models import MODELS

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_web  # noqa: E402


@pytest.mark.parametrize("model", MODELS)
def test_compile_then_fold(model):
    r = json.loads(web.compile("(a -> b) & c", model, "default"))
    assert r["variables"] == ["a", "b", "c"] and "<svg" in r["svg"]
    f = json.loads(web.fold('{"a": true, "b": false, "c": true}'))
    assert (f["output"], f["ok"]) == (False, True)
    assert json.loads(web.fold_file('{"a": true, "b": false, "c": true}'))["edges_vertices"]


def test_errors_are_messages():
    assert "too early" in json.loads(web.compile("a &", "blossom", "default"))["error"]
    assert "always 1" in json.loads(web.compile("a | ~a", "blossom", "default"))["error"]
    assert "'B'" in json.loads(web.context("nonsense"))["error"]


def test_context_and_info():
    r = json.loads(web.context((ROOT / "examples/quadrilaterals.cxt").read_text()))
    assert r["names"]["right_angle"] == "right angle" and len(r["implications"]) == 3
    assert [m["name"] for m in json.loads(web.info())["models"]] == list(MODELS)


def test_build(tmp_path):
    site = build_web.build(tmp_path / "site")
    assert all((site / f).exists() for f in ("index.html", "worker.js", "view3d.js"))
    names = zipfile.ZipFile(site / "origami_logic.zip").namelist()
    assert "origami_logic/web.py" in names
    assert "origami_logic/models/rigid_pleat/gates.json" in names
    assert "origami_logic/models/twist/twists.json" in names
    assert "origami_logic/models/branch/branch.js" in names
