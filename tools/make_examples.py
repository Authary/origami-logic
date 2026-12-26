"""Draw the files of examples/ again: python3 tools/make_examples.py [name ...]

To run after a change in the drawings. Needs cairosvg for the PDFs and Node.js for three models."""

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from origami_logic.logic import contexts  # noqa: E402
from origami_logic.models import get_model  # noqa: E402
from origami_logic.output.pdf import svg_to_pdf  # noqa: E402

OUT = ROOT / "examples"
SMALL = "(x | y) & (~x | z)"
ALL = "pattern folded"
FILES = "pattern folded paper pdf fold"
# name: (model, formula or context, inputs that are true, files, settings)
EXAMPLES = {
    "example": ("flat", "(a & b) | ~c", "a c", FILES, {}),
    "xor3": ("flat", "(a ^ b) ^ c", "a c", FILES, {}),
    "numbers": ("flat", "numbers.cxt", "even prime", FILES, {}),
    "leaf": ("flat", "leaf.cxt", "s1 i12 i13", FILES, {}),
    "quadrilaterals": ("flat", "quadrilaterals.cxt", "parallelogram right_angle", FILES, {}),
    "quadrilaterals_buses": ("flat", "quadrilaterals.cxt", "parallelogram right_angle", "pattern folded pdf",
                             {"style": "buses"}),
    "quadrilaterals_clean": ("flat", "quadrilaterals.cxt", "parallelogram right_angle", "pattern folded pdf",
                             {"style": "buses", "junk": "hidden"}),
    "xor_twist": ("twist", "a ^ b", "a", ALL, {}),
    "numbers_twist": ("twist", "numbers.cxt", "even prime", ALL, {}),
    "quadrilaterals_twist": ("twist", "quadrilaterals.cxt",
                             "rectangle parallelogram right_angle equal_diagonals", ALL, {}),
    "xor_blossom": ("blossom", "a ^ b", "a", ALL, {}),
    "leaf_blossom": ("blossom", "leaf.cxt", "s1 i12 i13", ALL, {}),
    "quadrilaterals_blossom": ("blossom", "quadrilaterals.cxt",
                               "rectangle parallelogram right_angle equal_diagonals", ALL, {}),
    "implication_loom": ("loom", "(a -> b) & ~c", "a b", "pattern folded paper", {"colours": "values"}),
    "tessellation": ("tessellation", SMALL, "x z", "folded paper steps", {}),
    "curtain": ("curtain", SMALL, "x z", "folded", {}),
    "ribbon": ("ribbon", SMALL, "x z", "steps", {}),
    "garden": ("walled-garden", SMALL, "x", "folded steps", {}),
    "branch": ("branch", SMALL, "x z", "folded steps", {}),
    "mosaic": ("mosaic", "~((a & d) | (b & e) | (c & f))", "a", "folded", {}),
    "mosaic_small": ("mosaic", SMALL, "x z", "steps", {}),
}


def formula(source: str) -> str:
    if not source.endswith(".cxt"):
        return source
    ctx = contexts.read_cxt(str(OUT / source))
    return contexts.basis_formula(ctx, contexts.proper_premise_basis(ctx), contexts.identifiers(ctx.attributes))


def make(name: str) -> str:
    model_name, source, true, files, settings = EXAMPLES[name]
    model = get_model(model_name)
    p = model.compile(formula(source), **settings)
    env = {v: v in true.split() for v in p.variables}
    assert set(true.split()) <= set(p.variables) and model.read(p, env).ok
    prefix = str(OUT / name.replace("_small", ""))
    drawings = {"pattern": lambda: model.to_svg(p), "folded": lambda: model.to_svg(p, env),
                "paper": lambda: model.to_paper(p, env), "steps": lambda: model.to_steps(p, env)[0]}
    for kind, draw in drawings.items():
        if kind in files.split():
            svg = draw()
            Path(f"{prefix}_{kind}.svg").write_text(svg, encoding="utf-8")
            if "pdf" in files.split():
                svg_to_pdf(svg, f"{prefix}_{kind}.pdf")
    if "fold" in files.split():
        Path(f"{prefix}_folded.fold").write_text(json.dumps(model.to_fold(p, env)))
    return name


if __name__ == "__main__":
    with ProcessPoolExecutor(5) as pool:
        for done in pool.map(make, sys.argv[1:] or EXAMPLES):
            print(done, flush=True)
