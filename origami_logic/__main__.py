"""Command line: python -m origami_logic "(a & b) | ~c" a=1 b=0 c=1 -o out"""

from __future__ import annotations

import argparse
import itertools
import sys

from .circuit import OrigamiCircuit
from .formula import to_text
from .render import STYLES, svg_to_pdf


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


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="origami_logic", description=__doc__)
    ap.add_argument("formula")
    ap.add_argument("assignment", nargs="*", help="name=0/1 for each variable")
    ap.add_argument("-o", "--out", default="circuit", help="output file prefix")
    ap.add_argument("--pdf", action="store_true", help="also write PDF versions of the SVGs")
    ap.add_argument("--style", default="default", choices=list(STYLES),
                    help="drawing style: " + "; ".join(f"{s.name}: {s.description}"
                                                       for s in STYLES.values()))
    ap.add_argument("--check-all", action="store_true",
                    help="fold every input combination and compare with the formula")
    args = ap.parse_args(argv)

    circ = OrigamiCircuit(args.formula)
    arr = circ.arrangement
    print(f"gate tree: {to_text(circ.tree)}")
    for i, sub in enumerate(circ.shared):
        print(f"  computed once: @{i} = {to_text(sub)}")
    if circ.shared:
        print(f"  output: {to_text(circ.main)}")
    print(f"pattern: {len(circ.layout.inputs)} input wires, {len(circ.layout.gadgets)} gadgets, "
          f"{len(arr.vertices)} vertices, {len(arr.edges)} creases")
    _write(args, "_pattern", circ.svg(style=args.style), "all creases")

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
        env = {}
        for a in args.assignment:
            k, _, v = a.partition("=")
            env[k] = _bool(v)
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
