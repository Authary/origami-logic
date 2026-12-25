# The flat model

`--model flat`, the default, folds the paper completely flat with the gadgets of Hull & Zakharevich, *Flat origami is
Turing complete* (arXiv:2309.07932).

| in `origami_logic/models/flat/` | role |
|---|---|
| `gadgets.py` | NOR, NAND, OR, AND, intersector, triangle/hexagon twists, eater, transcribed from the paper's TikZ source |
| `pattern.py` | crease/port model, planar arrangement (splitting creases at intersections) |
| `vertex.py` | single-vertex flat-foldability: Kawasaki, Maekawa, crimps (big-little-big) |
| `solver.py` | SAT model: which optional creases are active, given input wire values |
| `layout.py` | places the gadgets and routes the wires |
| `circuit.py` | from the formula to the pattern and its foldings |
| `folded.py` | wires and labels of the drawing of the folded paper |
| `draw.py` | drawing styles, SVG, and the creases for the FOLD file |

## From formula to pattern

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
leaves' wires simply enter from the top. Otherwise, all inputs still enter from
the top edge, and:

* a variable used once goes straight down to its leaf, crossing the buses;
* a variable used several times enters a twist that starts its *bus*, running
  down-right (the twist's other output is junk, sent to the left edge); over each
  of its leaves a pair of twists sends a copy straight down and turns the bus back
  on course; the last leaf takes a single twist, whose up-right output is junk;
* each shared subformula gets its own small circuit, whose output goes through a
  twist into a bus of its own, exactly like a variable;
* the circuits form a staircase going down to the right (shared ones first, the
  output circuit last), each placed below every bus that feeds it.

A bus starts at a twist and each tap is another twist, so leaves receive the value
itself (two negations) and the gate trees need no rewriting. Copies crossing other buses go
through intersectors, the bus taking the shift. `python -m origami_logic` prints
which subformulas are computed once.

Before that, the formula is simplified (`origami_logic/logic/simplify.py`): constants
(`x ∧ 1`, `x ⊕ 1`...), complements (`x ∧ ¬x`, `x ⊕ x`), absorption
(`x ∧ (x ∨ y)`), reduction (`x ∧ (¬x ∨ y) = x ∧ y`), operands in a canonical order
so that `a ∧ b` and `b ∧ a` are shared, and negated variables grouped under a
NOR/NAND (`¬a ∧ ¬b ∧ ¬c` costs 2 gates, not 5). This rarely loses a sharing the
formula as written had, so both versions are laid out and the one with fewer gates,
then fewer creases, is kept. `--no-simplify` compiles the formula as written.

## The folded paper

"Folded paper" on the page, and `PREFIX_paper.svg` on the command line, show the sheet once folded, like tracing paper held
up to the light: the more layers, the darker. The model does not establish which layer lies on top, so the drawing does not
say. With `--set colours=values`, the wires are orange if they carry true and violet if they carry false, in the direction
in which the value travels; it changes at every twist, which negates. Wires that end at the edge without being used are pale.

## Drawing styles

`--style NAME` picks how the SVG/PDF drawings look (`python -m origami_logic -h`
lists them): `default` (colours), `mono` (black and white, for printing), `gadgets`
(each gadget circled and named), `buses` (each wire on a pastel band coloured by
where its value comes from: blue for inputs, one colour per gate type — NOR, NAND,
OR, AND, the gadgets actually folded, i.e. the duals of the formula's operators —
grey for junk; gates are marked by a disk of their colour, and a legend is added).
`--hide-junk` (with any style) leaves out the junk wires, the twists and
intersectors serving only them, and crops the drawing to what remains: a picture of
the circuit, no longer a foldable crease pattern (intersectors where a useful wire
takes the shift are kept). A wire is junk when its value reaches neither a gate nor
the output.

`--page a4` (or `a3`, `letter`) fits the drawings on a printed page: scaled to the
page within 10 mm margins, in whichever orientation makes them larger, with lines
at least 0.1 mm thick and labels at least 2.5 mm high (input labels are written
upwards when they would run into each other, and made smaller when the inputs are
closer than that). The scale is printed, e.g. `page A4 landscape: 1 unit = 6.57 mm,
wires 5.7 mm apart`; below a few millimetres between wires the pattern is a picture
rather than something to fold by hand.

Drawing is in three layers, in `models/flat/draw.py`:

* a `Scene` (built by `OrigamiCircuit.scene`) holds *what* to draw: the paper,
  each crease tagged with a role (`mandatory_mountain`, `optional_valley`,
  `folded_valley`...), the ports with their values, the gadgets, and the signals
  (each routed wire with the gate its value comes from, traced by
  `layout.trace_signals` through twists and intersectors, and whether it is junk);
* a `Style` holds *how*: a line style per role (None hides it), colours, fonts,
  label format, scale, signal colours (`signal_colors`, `junk_color`). A new style is usually `replace(DEFAULT, name=..., ...)`
  added to `STYLES`, which makes it available on the command line and in the page;
* an `SvgRenderer` has one method per element (`paper`, `crease`, `gadget`,
  `port`...); for changes a style's parameters cannot express, subclass it and
  set the style's `renderer`.

## What is verified, and what is not

* Every gadget's truth table, by exhaustive SAT search with local flat-foldability
  constraints (tests). The four logic gates fold in exactly one way per input.
* Every generated circuit: `--check-all` folds all input combinations and checks
  that the output wire is forced and equals the formula.
* **Not verified: global layer ordering.** Constraints are local to each vertex.
  For the intersector, local constraints admit a spurious folding which the paper
  rules out with a global argument (Lemma 17); that lemma is imposed as an explicit
  constraint. Check the FOLD output with a global solver for full certainty.
