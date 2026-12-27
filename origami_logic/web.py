"""What the web page calls. Values go in and out as JSON text, which crosses the border
between Python and JavaScript without conversions."""

from __future__ import annotations

import functools
import json
from dataclasses import asdict

from . import help as help_texts
from .errors import EXPECTED, FormulaError
from .logic import contexts
from .models import MODELS, get_model
from .models.base import FoldingModel

_current = None  # (model, pattern) last compiled


def _api(f):
    """The result as JSON. Expected errors become {"error": message}; anything else is a bug and propagates."""
    @functools.wraps(f)
    def call(*args) -> str:
        try:
            return json.dumps(f(*args))
        except EXPECTED as e:
            return json.dumps({"error": str(e)})
    return call


def _folding(f):
    """A function of the model and pattern last compiled, and of the inputs, which come as JSON."""
    @_api
    @functools.wraps(f)
    def call(env_json: str, *args):
        return f(*_current, {k: bool(v) for k, v in json.loads(env_json).items()}, *args)
    return call


def _describe(m: FoldingModel) -> dict:
    return {"name": m.name, "description": m.description, "tagline": help_texts.tagline(m.name),
            "examples": m.examples, "settings": [asdict(s) for s in m.settings], "scroll": m.scroll, "unfolded": m.unfolded_name, "general": m.general,
            "page": m.page,
            "scene": type(m).scene is not FoldingModel.scene,
            "steps": type(m).to_steps is not FoldingModel.to_steps,
            "paper": type(m).to_paper is not FoldingModel.to_paper}


@_api
def info():
    return {"models": [_describe(get_model(name)) for name in MODELS]}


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
def compile(text: str, model_name: str, settings: str = "{}"):
    global _current
    _current = None
    model = get_model(model_name)
    pattern = model.compile(text, **json.loads(settings))
    _current = (model, pattern)
    return {"svg": model.to_svg(pattern), "variables": pattern.variables,
            "notes": model.describe(pattern), "settings": pattern.settings}


@_folding
def fold(model, pattern, env):
    r = model.read(pattern, env)
    return {"svg": model.to_svg(pattern, env), "output": r.output, "ok": r.ok,
            "notes": model.folding_notes(pattern, env)}


@_folding
def adjust(model, pattern, env, settings: str):
    """The folding again after a change of settings that only concern the view."""
    pattern.settings.update(model.read_settings(json.loads(settings)))
    return {"svg": model.to_svg(pattern, env)}


@_folding
def fold_file(model, pattern, env):
    """The folding in the FOLD format, asked for only when it is saved or sent."""
    return model.to_fold(pattern, env)


@_folding
def steps(model, pattern, env, limit: int):
    """The folding steps, asked for only when they are shown; limit 0: all of them."""
    svg, count = model.to_steps(pattern, env, limit or None)
    return {"svg": svg, "count": count}


@_folding
def paper(model, pattern, env):
    """The folded paper; asked for only when it is shown."""
    return {"svg": model.to_paper(pattern, env)}


@_folding
def scene(model, pattern, env):
    """For the 3D view; asked for only when it is open."""
    return model.scene(pattern, env)
