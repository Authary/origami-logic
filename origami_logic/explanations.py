"""The explanations shown in the page's help panel: explanations.json, a text written for readers who
know neither origami nor this program. Its pictures are drawn by the models themselves."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from .models import get_model

_NAMES = {"garden": "walled-garden"}  # models that have another name in the text


@lru_cache(maxsize=1)
def _load() -> tuple[dict, dict]:
    """The text common to all models, and that of each model by name."""
    data = json.loads(Path(__file__).with_name("explanations.json").read_text(encoding="utf-8"))
    models = {_NAMES.get(m["id"], m["id"]): m for m in data.pop("models")}
    return data, models


def tagline(name: str) -> str | None:
    """One line on a model; None if nothing is written about it yet."""
    m = _load()[1].get(name)
    return m and m["tagline"]


def explanation(name: str) -> dict:
    common, models = _load()
    return {"common": common, "model": models[name]}


def picture(name: str, number: int) -> str:
    """The drawing of an example's figure."""
    f = _load()[1][name]["example"]["figures"][number]
    return get_model(name).figure(f["formula"], f.get("assignment"), f.get("state"))
