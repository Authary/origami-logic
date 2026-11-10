# origami-logic

Compiles a Boolean formula into a flat-origami crease pattern built from the gadgets
of Hull & Zakharevich, *Flat origami is Turing complete* (arXiv:2309.07932), and,
for a given input assignment, computes the mountain/valley assignment that folds it.

```
python -m origami_logic "~(a & (b | ~c)) | (d & e)" a=1 b=0 c=1 d=0 e=1 -o out
python -m origami_logic "a ^ b" --check-all      # fold every input combination
```

Outputs `out_pattern.svg` (all creases; optional ones in blue), `out_folded.svg`
(the folding for the given inputs: mountains red, valleys dashed blue) and
`out_folded.fold` (FOLD format, for Origami Simulator / Flat-Folder). Add `--pdf` to
also get vector PDFs of both drawings (needs `pip install cairosvg`).

Syntax: `~ ! ¬ not`, `& ∧ and`, `| ∨ or`, `^ ⊕ xor`, `-> →`, `<-> ↔`, `nand`, `nor`,
constants `0 1 true false`.

## How it works

| module | role |
|---|---|
| `gadgets.py` | NOR, NAND, OR, AND, intersector, triangle/hexagon twists, eater, transcribed from the paper's TikZ source |
| `pattern.py` | crease/port model, planar arrangement (splitting creases at intersections) |
| `vertex.py` | single-vertex flat-foldability: Kawasaki, Maekawa, crimps (big-little-big) |
| `solver.py` | SAT model: which optional creases are active, given input wire values |
| `formula.py` | parser and rewriting into an AND/OR/NAND/NOR tree |
| `layout.py` | places the gadgets and routes the wires |
| `render.py` | SVG and FOLD output |

Conventions (from the paper): wires are three consecutive lattice lines, a mandatory
mountain between two optional valleys; a wire is TRUE iff the valley on the **left**
of its travel direction is active.

Layout: a child's value goes down into a triangle twist, which makes two negated copies
travelling down-left and down-right; the parent gate sits where the left child's
down-right copy meets the right child's down-left copy. Because inputs arrive
negated, `op(A, B)` is built with the dual gate (AND→NOR, OR→NAND, NAND→OR,
NOR→AND); `¬x` becomes `NAND(x, x)`. The unused twist copies are junk wires sent to
the paper edge through intersectors (the junk wire takes the intersector's shift).

Inputs and sharing: each variable has a single input wire, and each subformula
used more than once (XOR, IFF and → are rewritten in terms of AND/OR/NAND, and
their operands appear twice) is computed only once. If nothing is repeated, the
leaves' wires simply enter from the top. Otherwise:

* each variable enters from the left edge on a *bus* running down-right; over each
  of its leaves a pair of twists sends a copy straight down and turns the bus back
  on course;
* each shared subformula gets its own small circuit, whose output goes through a
  twist into a bus of its own, exactly like a variable;
* the circuits form a staircase going down to the right (shared ones first, the
  output circuit last), each placed below every bus that feeds it.

Twists negate, so leaves receive negated values; the gate trees are rewritten by
De Morgan (AND↔OR, NAND↔NOR) to compensate. Copies crossing other buses go
through intersectors, the bus taking the shift. `python -m origami_logic` prints
which subformulas are computed once.

## What is verified, and what is not

* Every gadget's truth table, by exhaustive SAT search with local flat-foldability
  constraints (tests). The four logic gates fold in exactly one way per input.
* Every generated circuit: `--check-all` folds all input combinations and checks
  that the output wire is forced and equals the formula.
* **Not verified: global layer ordering.** Constraints are local to each vertex.
  For the intersector, local constraints admit a spurious folding which the paper
  rules out with a global argument (Lemma 17); that lemma is imposed as an explicit
  constraint. Check the FOLD output with a global solver for full certainty.
