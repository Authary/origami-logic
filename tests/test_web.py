"""The functions called by the web page, and the page's build."""

import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest

from origami_logic import web
from origami_logic.models import MODELS, get_model
from origami_logic.models.base import FoldingModel

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_web  # noqa: E402


@pytest.mark.parametrize("model", MODELS)
def test_compile_then_fold(model):
    r = json.loads(web.compile("(a -> b) & c", model))
    assert r["variables"] == ["a", "b", "c"] and "<svg" in r["svg"]
    f = json.loads(web.fold('{"a": true, "b": false, "c": true}'))
    assert (f["output"], f["ok"]) == (False, True)
    assert json.loads(web.fold_file('{"a": true, "b": false, "c": true}'))["edges_vertices"]


@pytest.mark.parametrize("model", MODELS)
def test_constants(model):
    """Drawn, with nothing to click on, or refused with a message."""
    for text in "01":
        r = json.loads(web.compile(text, model))
        if "error" in r:
            assert r["error"] == f"the formula is always {text}: nothing to fold"
            continue
        f = json.loads(web.fold("{}"))
        assert r["variables"] == [] and (f["output"], f["ok"]) == (text == "1", True)
        if type(get_model(model)).to_steps is not FoldingModel.to_steps:
            assert json.loads(web.steps("{}", 24))["count"] >= 1


@pytest.mark.parametrize("model", MODELS)
def test_every_setting(model):
    """Each value of each setting gives a drawing; what is not a value gives a message."""
    env = '{"a": true, "b": false}'
    for s in get_model(model).settings:
        for value in [v for v, _ in s.choices] or [s.low, s.high]:
            r = json.loads(web.compile("a & ~b", model, json.dumps({s.name: value})))
            assert r["settings"][s.name] == value
            ET.fromstring(r["svg"])
            f = json.loads(web.fold(env))
            assert f["output"] and f["ok"]
            if s.view:  # the same drawing without compiling
                web.compile("a & ~b", model)
                assert json.loads(web.adjust(env, json.dumps({s.name: value})))["svg"] == f["svg"]
        assert "must be" in json.loads(web.compile("a", model, json.dumps({s.name: "?"})))["error"]
    assert "no setting" in json.loads(web.compile("a", model, '{"?": 1}'))["error"]


def test_errors_are_messages():
    assert "too early" in json.loads(web.compile("a &", "blossom"))["error"]
    assert "always 1" in json.loads(web.compile("a | ~a", "blossom"))["error"]
    assert "'B'" in json.loads(web.context("nonsense"))["error"]


def test_context_and_info():
    r = json.loads(web.context((ROOT / "examples/quadrilaterals.cxt").read_text()))
    assert r["names"]["right_angle"] == "right angle" and len(r["implications"]) == 3
    assert [m["name"] for m in json.loads(web.info())["models"]] == list(MODELS)


def test_build(tmp_path):
    site = build_web.build(tmp_path / "site")
    assert all((site / f).exists() for f in ("index.html", "style.css", "app.js", "worker.js", "view3d.js"))
    for page in filter(None, (get_model(name).page for name in MODELS)):
        index = site / page[1] / "index.html"
        pictures = re.findall(r'src="([^":]+)"', index.read_text(encoding="utf-8"))
        assert pictures and all((index.parent / f).exists() for f in pictures)
    names = zipfile.ZipFile(site / "origami_logic.zip").namelist()
    assert "origami_logic/web.py" in names
    assert "origami_logic/models/pleats/gates.json" in names
    assert "origami_logic/models/pleats/twists.json" in names
    assert "origami_logic/models/branch/branch.js" in names
