"""What the web page calls. Values go in and out as JSON text, which crosses the border
between Python and JavaScript without conversions."""

from __future__ import annotations

import json

from . import fca
from .errors import FormulaError, LayoutError
from .models import MODELS, ConstantFormula, get_model
from .models.base import FoldingModel
from .render import STYLES

_current = None  # (model, pattern, drawing options) last compiled


def _api(f):
    """Expected errors become {"error": message}; anything else is a bug and propagates."""
    def call(*args) -> str:
        try:
            return json.dumps(f(*args))
        except (FormulaError, LayoutError, ConstantFormula) as e:
            return json.dumps({"error": str(e)})
    return call


@_api
def info():
    models = [get_model(name) for name in MODELS]
    return {"models": [{"name": m.name, "description": m.description, "styles": m.styles,
                        "scene": type(m).scene is not FoldingModel.scene}
                       for m in models],
            "styles": [{"name": s.name, "description": s.description} for s in STYLES.values()]}


@_api
def context(text: str):
    try:
        ctx = fca.parse_cxt(text)
    except ValueError as e:
        raise FormulaError(str(e)) from None
    names = fca.identifiers(ctx.attributes)
    basis = fca.proper_premise_basis(ctx)
    return {"formula": fca.basis_formula(ctx, basis, names),
            "names": dict(zip(names, ctx.attributes)),
            "implications": [fca.format_implication(ctx, i) for i in basis]}


@_api
def compile(text: str, model_name: str, style: str):
    global _current
    _current = None
    model = get_model(model_name)
    pattern = model.compile(text)
    drawing = {"style": style} if model.styles else {}
    _current = (model, pattern, drawing)
    return {"svg": model.to_svg(pattern, **drawing), "variables": pattern.variables,
            "notes": model.describe(pattern)}


@_api
def fold(env_json: str):
    model, pattern, drawing = _current
    env = {k: bool(v) for k, v in json.loads(env_json).items()}
    r = model.read(pattern, env)
    return {"svg": model.to_svg(pattern, env, **drawing), "output": r.output, "ok": r.ok,
            "notes": model.folding_notes(pattern, env), "fold": model.to_fold(pattern, env)}


@_api
def scene(env_json: str):
    """For the 3D view; asked for only when it is open."""
    model, pattern, _ = _current
    return model.scene(pattern, {k: bool(v) for k, v in json.loads(env_json).items()})
