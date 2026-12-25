"""Command line: python -m origami_logic "(a & b) | ~c" a=1 b=0 c=1 -o out
or, from a formal context: python -m origami_logic --cxt context.cxt [attr ...] -o out"""

from __future__ import annotations

import argparse
import json
import sys
import textwrap

from .errors import EXPECTED, ConstantFormula, SettingError
from .logic import contexts
from .models import MODELS, get_model
from .output.pdf import svg_to_pdf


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


def _formula_from_context(path: str) -> tuple[str, dict[str, str]]:
    """The formula, and the variable of each attribute."""
    ctx = contexts.read_cxt(path)
    names = contexts.identifiers(ctx.attributes)
    print(f"context{' ' + repr(ctx.name) if ctx.name else ''}: "
          f"{len(ctx.objects)} objects, {len(ctx.attributes)} attributes")
    renamed = [f"{m} = {v}" for m, v in zip(ctx.attributes, names) if m != v]
    if renamed:
        print("  formula variables: " + "; ".join(renamed))
    basis = contexts.proper_premise_basis(ctx)
    print(f"proper-premise basis: {len(basis)} implications")
    for imp in basis:
        print("  " + contexts.format_implication(ctx, imp))
    formula = contexts.basis_formula(ctx, basis, names)
    print(f"formula (true exactly on the intents): {formula}")
    return formula, {**{v: v for v in names}, **dict(zip(ctx.attributes, names))}


def _models_help() -> str:
    """The models and their settings, for --help."""
    lines = ["ways of folding (--model), and their settings (--set):"]
    for name in MODELS:
        model = get_model(name)
        lines.append(f"  {name}: {model.description}")
        for s in model.settings:
            what = (" or ".join(v for v, _ in s.choices) if s.choices
                    else f"{s.low:g} to {s.high:g}{s.unit}")
            default = "" if s.default is None else f" (default {s.default})"
            lines += textwrap.wrap(f"{s.name}={what}{default}", 90, initial_indent=" " * 6,
                                   subsequent_indent=" " * 8)
    return "\n".join(lines)


class _Parser(argparse.ArgumentParser):
    def format_help(self) -> str:  # the models are loaded only when it is asked for
        self.epilog = _models_help()
        return super().format_help()


# options that are shortcuts for a setting: (option, setting, value; None: that of the option)
SHORTCUTS = (("style", "style", None), ("page", "page", None), ("hide_junk", "junk", "hidden"),
             ("no_simplify", "form", "written"))


def _settings(ap, args, model) -> dict:
    """The settings asked for by --set and by the shortcuts."""
    given = {}
    for text in args.settings:
        name, _, value = text.partition("=")
        given[name] = value
    known = {s.name for s in model.settings}
    for option, name, value in SHORTCUTS:
        chosen = getattr(args, option)
        if chosen:
            if name not in known:
                ap.error(f"--{option.replace('_', '-')} is not available with --model {model.name}")
            given[name] = value or chosen
    try:
        return model.read_settings(given)
    except SettingError as e:
        ap.error(str(e))


def main(argv=None) -> int:
    ap = _Parser(prog="origami_logic", description=__doc__,
                 formatter_class=argparse.RawDescriptionHelpFormatter)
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
                    help="way of folding; see the list below")
    ap.add_argument("--set", metavar="NAME=VALUE", action="append", default=[], dest="settings",
                    help="setting of the model; see the list below")
    ap.add_argument("-o", "--out", default="circuit", help="output file prefix")
    ap.add_argument("--pdf", action="store_true", help="also write PDF versions of the SVGs")
    ap.add_argument("--style", help="drawing style; the same as --set style=...")
    ap.add_argument("--page", type=str.lower,
                    help="fit the drawings on a printed page (orientation chosen to make them as "
                         "large as possible, 10 mm margins); the same as --set page=...")
    ap.add_argument("--hide-junk", action="store_true",
                    help="leave the junk wires out of the drawings (nicer, but no longer "
                         "a foldable crease pattern); the same as --set junk=hidden")
    ap.add_argument("--no-simplify", action="store_true",
                    help="compile the formula as written, without the simplification pass; "
                         "the same as --set form=written")
    ap.add_argument("--check-all", action="store_true",
                    help="fold every input combination and compare with the formula")
    args = ap.parse_args(argv)
    model = get_model(args.model)
    settings = _settings(ap, args, model)

    if args.cxt:
        if args.formula is not None:
            args.assignment.insert(0, args.formula)
        args.formula, attr_vars = _formula_from_context(args.cxt)
        if args.basis_only:
            return 0
    elif args.formula is None:
        ap.error("a formula, or --cxt FILE, is required")

    try:
        pattern = model.compile(args.formula, **settings)
    except ConstantFormula as e:
        print(e)
        return 0
    except EXPECTED as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print("\n".join(model.describe(pattern)))
    _write(args, "_pattern", model.to_svg(pattern), "all creases")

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
        _write(args, "_folded", model.to_svg(pattern, env), "the folding for these inputs")
        paper = model.to_paper(pattern, env)
        if paper:
            _write(args, "_paper", paper, "the folded paper")
        steps = model.to_steps(pattern, env)
        if steps:
            _write(args, "_steps", steps[0], f"how to fold it, in {steps[1]} steps")
        with open(args.out + "_folded.fold", "w") as f:
            json.dump(model.to_fold(pattern, env), f)
        print(f"wrote {args.out}_folded.fold")
        for note in model.folding_notes(pattern, env):
            print(note)
    return int(failed)
