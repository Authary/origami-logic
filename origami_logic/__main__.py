"""Command line: python -m origami_logic "(a & b) | ~c" a=1 b=0 c=1 -o out
or, from a formal context: python -m origami_logic --cxt context.cxt [attr ...] -o out"""

from __future__ import annotations

import argparse
import itertools
import sys
from dataclasses import replace

from .circuit import OrigamiCircuit
from . import fca
from .formula import to_text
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
    ap.add_argument("-o", "--out", default="circuit", help="output file prefix")
    ap.add_argument("--pdf", action="store_true", help="also write PDF versions of the SVGs")
    ap.add_argument("--style", default="default", choices=list(STYLES),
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

    circ = OrigamiCircuit(args.formula, simplify=not args.no_simplify)
    arr = circ.arrangement
    print(f"gate tree: {to_text(circ.tree)}")
    for i, sub in enumerate(circ.shared):
        print(f"  computed once: @{i} = {to_text(sub)}")
    if circ.shared:
        print(f"  output: {to_text(circ.main)}")
    print(f"pattern: {len(circ.layout.inputs)} input wires, {len(circ.layout.gadgets)} gadgets, "
          f"{len(arr.vertices)} vertices, {len(arr.edges)} creases")
    _write(args, "_pattern", circ.svg(style=args.style), "all creases")
    if args.page:
        scene = circ.scene()
        st, k = fit_to_page(scene, args.style)
        w, h, _ = (st.renderer or SvgRenderer)(st).page_fit(scene)
        print(f"page {args.page.upper()} {'landscape' if w > h else 'portrait'}: "
              f"1 unit = {k:.3g} mm, wires {k * 3 ** 0.5 / 2:.2g} mm apart")

    if args.check_all:
        ok = True
        for vals in itertools.product((False, True), repeat=len(circ.variables)):
            env = dict(zip(circ.variables, vals))
            r = circ.fold(env)
            good = r.output == r.expected and r.output_forced
            ok &= good
            print("  ", " ".join(f"{k}={int(v)}" for k, v in env.items()),
                  "->", r.output, "(expected", r.expected, ")",
                  "" if r.output_forced else "NOT FORCED", "" if good else "  <-- MISMATCH")
        print("all input combinations fold correctly" if ok else "MISMATCHES FOUND")

    if args.assignment:
        env = dict.fromkeys(circ.variables, False) if args.cxt else {}
        for a in args.assignment:
            k, eq, v = a.partition("=")
            if args.cxt:
                if k not in attr_vars:
                    ap.error(f"unknown attribute {k!r}")
                k = attr_vars[k]
            env[k] = _bool(v) if eq else True
        r = circ.fold(env)
        print(f"output wire: {r.output} (formula: {r.expected}); "
              f"{'forced by the crease pattern' if r.output_forced else 'NOT forced'}")
        _write(args, "_folded", circ.svg(r, env, style=args.style), "the folding for these inputs")
        with open(args.out + "_folded.fold", "w") as f:
            f.write(circ.fold_file(r))
        print(f"wrote {args.out}_folded.fold")
    return 0


if __name__ == "__main__":
    sys.exit(main())
