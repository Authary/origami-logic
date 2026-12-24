"""Command line: python -m origami_logic "(a & b) | ~c" a=1 b=0 c=1 -o out
or, from a formal context: python -m origami_logic --cxt context.cxt [attr ...] -o out"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace

from . import fca
from .errors import FormulaError, LayoutError
from .models import MODELS, ConstantFormula, get_model
from .render import PAGES, STYLES, SvgRenderer, fit_to_page, svg_to_pdf


def _bool(s: str) -> bool:
    if s.lower() in ("1", "t", "true"):
        return True
    if s.lower() in ("0", "f", "false"):
        return False
    raise argparse.ArgumentTypeError(f"not a Boolean: {s}")


def _write(args, suffix: str, svg: str, what: str) -> None:
    names = [args.out + suffix + ".svg"]
    with open(names[0], "w") as f:
        f.write(svg)
    if args.pdf:
        names.append(args.out + suffix + ".pdf")
        svg_to_pdf(svg, names[1])
    print(f"wrote {' and '.join(names)} ({what})")


def _formula_from_context(path: str) -> str:
    ctx = fca.read_cxt(path)
    names = fca.identifiers(ctx.attributes)
    print(f"context{' ' + repr(ctx.name) if ctx.name else ''}: "
          f"{len(ctx.objects)} objects, {len(ctx.attributes)} attributes")
    renamed = [f"{m} = {v}" for m, v in zip(ctx.attributes, names) if m != v]
    if renamed:
        print("  formula variables: " + "; ".join(renamed))
    basis = fca.proper_premise_basis(ctx)
    print(f"proper-premise basis: {len(basis)} implications")
    for imp in basis:
        print("  " + fca.format_implication(ctx, imp))
    formula = fca.basis_formula(ctx, basis, names)
    print(f"formula (true exactly on the intents): {formula}")
    return formula, {**{v: v for v in names}, **dict(zip(ctx.attributes, names))}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="origami_logic", description=__doc__)
    ap.add_argument("formula", nargs="?",
                    help="Boolean formula (omitted with --cxt)")
    ap.add_argument("assignment", nargs="*",
                    help="name=0/1 for each variable; a bare name means name=1. With --cxt, "
                         "the attributes not given are 0")
    ap.add_argument("--cxt", metavar="FILE",
                    help="formal context (Burmeister .cxt): compute its proper-premise "
                         "implication basis and fold the formula whose models are its intents")
    ap.add_argument("--basis-only", action="store_true",
                    help="with --cxt: print the basis and the formula, draw nothing")
    ap.add_argument("--model", choices=list(MODELS), default="flat",
                    help="way of folding: flat (Hull & Zakharevich), rigid-pleat (rigid "
                         "panels, experimental), twist (mandala on one sheet, artistic), "
                         "blossom (creases as signals on one sheet, rigid), loom (woven "
                         "pleats on one sheet, which folds flat only when the formula is true), "
                         "ribbon (a strip whose end falls on T or F), curtain (the whole truth "
                         "table on one uncut strip), walled-garden (courts in relief, which "
                         "can all be pressed flat when the formula is true), branch (a branch in "
                         "leaf, still open in the end when the formula is true; needs Node.js) "
                         "or mosaic (the truth table as a picture in two colours; needs Node.js)")
    ap.add_argument("--set", metavar="NAME=VALUE", action="append", default=[], dest="settings",
                    help="setting of the model; ribbon and curtain have form=written or reduced, "
                         "slant=20 to 60 (degrees) and width=40 to 180 (percent); "
                         "walled-garden has show=inputs or left, turn=-180 to 180 and tilt=25 to "
                         "90 (degrees); branch has show=left or inputs; mosaic has order=plain or gray")
    ap.add_argument("-o", "--out", default="circuit", help="output file prefix")
    ap.add_argument("--pdf", action="store_true", help="also write PDF versions of the SVGs")
    ap.add_argument("--style", choices=list(STYLES),
                    help="drawing style: " + "; ".join(f"{s.name}: {s.description}"
                                                       for s in STYLES.values()))
    ap.add_argument("--page", choices=list(PAGES), type=str.lower,
                    help="fit the drawings on a printed page (orientation chosen to make "
                         "them as large as possible, 10 mm margins)")
    ap.add_argument("--hide-junk", action="store_true",
                    help="leave the junk wires out of the drawings (nicer, but no longer "
                         "a foldable crease pattern)")
    ap.add_argument("--no-simplify", action="store_true",
                    help="compile the formula as written, without the simplification pass")
    ap.add_argument("--check-all", action="store_true",
                    help="fold every input combination and compare with the formula")
    args = ap.parse_args(argv)
    model = get_model(args.model)
    if not model.styles:
        for opt in ("style", "page", "hide_junk"):
            if getattr(args, opt):
                ap.error(f"--{opt.replace('_', '-')} is not available with --model {model.name}")
    settings, known = {}, {s.name: s for s in model.settings}
    for text in args.settings:
        k, _, v = text.partition("=")
        if k not in known:
            ap.error(f"--model {model.name} has no setting {k!r}"
                     + (f": it has {', '.join(known)}" if known else ""))
        try:
            settings[k] = known[k].read(v)
        except ValueError as e:
            ap.error(str(e))
    args.style = args.style or "default"
    if args.hide_junk or args.page:
        args.style = replace(STYLES[args.style], hide_junk=args.hide_junk,
                             page=PAGES[args.page] if args.page else None)

    if args.cxt:
        if args.formula is not None:
            args.assignment.insert(0, args.formula)
        args.formula, attr_vars = _formula_from_context(args.cxt)
        if args.basis_only:
            return 0
    elif args.formula is None:
        ap.error("a formula, or --cxt FILE, is required")

    try:
        pattern = model.compile(args.formula, simplify=not args.no_simplify, **settings)
    except ConstantFormula as e:
        print(e)
        return 0
    except (FormulaError, LayoutError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    drawing = {"style": args.style} if model.styles else {}
    print("\n".join(model.describe(pattern)))
    _write(args, "_pattern", model.to_svg(pattern, **drawing), "all creases")
    if args.page:
        scene = pattern.circuit.scene()
        st, k = fit_to_page(scene, args.style)
        w, h, _ = (st.renderer or SvgRenderer)(st).page_fit(scene)
        print(f"page {args.page.upper()} {'landscape' if w > h else 'portrait'}: "
              f"1 unit = {k:.3g} mm, wires {k * 3 ** 0.5 / 2:.2g} mm apart")

    failed = False
    if args.check_all:
        for env, r in model.readings(pattern):
            failed |= not r.ok
            print("  ", " ".join(f"{k}={int(v)}" for k, v in env.items()),
                  "->", r.output, "(expected", r.expected, ")",
                  "" if r.forced else "NOT FORCED", "" if r.ok else "  <-- MISMATCH")
        print("MISMATCHES FOUND" if failed else "all input combinations fold correctly")
        if model.check_text:
            problems = model.verify(pattern)
            failed |= bool(problems)
            print("; ".join(problems) or model.check_text)

    if args.assignment:
        env = dict.fromkeys(pattern.variables, False) if args.cxt else {}
        for a in args.assignment:
            k, eq, v = a.partition("=")
            if args.cxt:
                if k not in attr_vars:
                    ap.error(f"unknown attribute {k!r}")
                k = attr_vars[k]
            env[k] = _bool(v) if eq else True
        missing = [v for v in pattern.variables if v not in env]
        if missing:
            ap.error(f"missing values for: {', '.join(missing)}")
        r = model.read(pattern, env)
        print(f"{model.output_name}: {r.output} "
              f"(formula: {r.expected}); "
              f"{model.forced_text if r.forced else 'NOT forced'}")
        _write(args, "_folded", model.to_svg(pattern, env, **drawing), "the folding for these inputs")
        steps = model.to_steps(pattern, env)
        if steps:
            _write(args, "_steps", steps[0], f"how to fold it, in {steps[1]} steps")
        with open(args.out + "_folded.fold", "w") as f:
            json.dump(model.to_fold(pattern, env), f)
        print(f"wrote {args.out}_folded.fold")
        for note in model.folding_notes(pattern, env):
            print(note)
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
