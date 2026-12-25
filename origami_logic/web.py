"""What the web page calls. Values go in and out as JSON text, which crosses the border
between Python and JavaScript without conversions."""

from __future__ import annotations

import json
from dataclasses import asdict

from . import help as help_texts
from .logic import contexts
from .errors import FormulaError, LayoutError
from .models import MODELS, ConstantFormula, get_model
from .models.base import FoldingModel
from .models.flat.draw import STYLES

_current = None  # (model, pattern, drawing options) last compiled


def _api(f):
    """Expected errors become {"error": message}; anything else is a bug and propagates."""
    def call(*args) -> str:
        try:
            return json.dumps(f(*args))
        except (FormulaError, LayoutError, ConstantFormula) as e:
            return json.dumps({"error": str(e)})
    return call


def _read(model, settings: str) -> dict:
    chosen = json.loads(settings)
    return {s.name: s.read(chosen[s.name]) for s in model.settings if s.name in chosen}


@_api
def info():
    models = [get_model(name) for name in MODELS]
    return {"models": [{"name": m.name, "description": m.description, "styles": m.styles,
                        "scene": type(m).scene is not FoldingModel.scene,
                        "steps": type(m).to_steps is not FoldingModel.to_steps,
                        "scroll": m.scroll, "tagline": help_texts.tagline(m.name), "examples": m.examples, "settings": [asdict(s) for s in m.settings]}
                       for m in models],
            "styles": [{"name": s.name, "description": s.description} for s in STYLES.values()]}


@_api
def explain(model_name: str):
    """The text of the help panel, asked for when it is opened."""
    return help_texts.explanation(model_name)


@_api
def picture(model_name: str, number: int):
    """A picture of the help panel. The formula being folded is left alone."""
    return {"svg": help_texts.picture(model_name, number)}


@_api
def context(text: str):
    try:
        ctx = contexts.parse_cxt(text)
    except ValueError as e:
        raise FormulaError(str(e)) from None
    names = contexts.identifiers(ctx.attributes)
    basis = contexts.proper_premise_basis(ctx)
    return {"formula": contexts.basis_formula(ctx, basis, names),
            "names": dict(zip(names, ctx.attributes)),
            "implications": [contexts.format_implication(ctx, i) for i in basis]}


@_api
def compile(text: str, model_name: str, style: str, settings: str = "{}"):
    global _current
    _current = None
    model = get_model(model_name)
    pattern = model.compile(text, **_read(model, settings))
    drawing = {"style": style} if model.styles else {}
    _current = (model, pattern, drawing)
    return {"svg": model.to_svg(pattern, **drawing), "variables": pattern.variables,
            "notes": model.describe(pattern), "settings": getattr(pattern, "settings", {})}


@_api
def fold(env_json: str):
    model, pattern, drawing = _current
    env = {k: bool(v) for k, v in json.loads(env_json).items()}
    r = model.read(pattern, env)
    return {"svg": model.to_svg(pattern, env, **drawing), "output": r.output, "ok": r.ok,
            "notes": model.folding_notes(pattern, env)}


@_api
def adjust(env_json: str, settings: str):
    """The folding again after a change of settings that only concern the view."""
    model, pattern, drawing = _current
    pattern.settings.update(_read(model, settings))
    return {"svg": model.to_svg(pattern, {k: bool(v) for k, v in json.loads(env_json).items()}, **drawing)}


@_api
def fold_file(env_json: str):
    """The folding in the FOLD format, asked for only when it is saved or sent."""
    model, pattern, _ = _current
    return model.to_fold(pattern, {k: bool(v) for k, v in json.loads(env_json).items()})


@_api
def steps(env_json: str, limit: int):
    """The folding steps, asked for only when they are shown; limit 0: all of them."""
    model, pattern, _ = _current
    env = {k: bool(v) for k, v in json.loads(env_json).items()}
    svg, count = model.to_steps(pattern, env, limit or None)
    return {"svg": svg, "count": count}


@_api
def scene(env_json: str):
    """For the 3D view; asked for only when it is open."""
    model, pattern, _ = _current
    return model.scene(pattern, {k: bool(v) for k, v in json.loads(env_json).items()})
