# origami-logic

Compiles a Boolean formula, or a formal context, into an origami crease pattern that
computes it, and folds it for given inputs. There are several ways of computing with
folded paper, the *folding models* (see [Folding models](#folding-models)). The default
one is flat folding, with the gadgets of Hull & Zakharevich, *Flat origami is Turing
complete* (arXiv:2309.07932); everything below is about it unless stated otherwise.

**Try it in your browser: <https://authary.github.io/origami-logic/>**

```
python -m origami_logic "~(a & (b | ~c)) | (d & e)" a=1 b=0 c=1 d=0 e=1 -o out
python -m origami_logic "a ^ b" --check-all      # fold every input combination
```

Outputs `out_pattern.svg` (all creases; optional ones in blue), `out_folded.svg`
(the folding for the given inputs: mountains red, valleys dashed blue) and
`out_folded.fold` (FOLD format, for Origami Simulator / Flat-Folder). Add `--pdf` to
also get vector PDFs of both drawings (needs `pip install cairosvg`).

From a formal context instead of a formula (see [Formal contexts](#formal-contexts)):

```
python -m origami_logic --cxt examples/numbers.cxt even prime -o out
```

Syntax: `~ ! ¬ not`, `& ∧ and`, `| ∨ or`, `^ ⊕ xor`, `-> →`, `<-> ↔`, `nand`, `nor`,
constants `0 1 true false`, brackets `( )` or `[ ]`. From the tightest: not, nand/nor, and,
xor, or, implies (right-associative), iff.

## Web page

**<https://authary.github.io/origami-logic/>**: type a formula or open a `.cxt` file, choose the
kind of origami, click the inputs to see the paper fold, save as SVG, PDF or FOLD. Nothing to
install: Python itself runs in your browser (Pyodide, loaded from the jsDelivr CDN), and
formulas and contexts stay there. The exception is the button *Simulate in 3D*, which sends the
folding to the page of [Origami Simulator](https://origamisimulator.org).

*Show the folding steps* (`ribbon`, `curtain`, `walled-garden`, `branch` and `mosaic`) draws the folding step by step.

*How to read it*, under the kind of origami, opens a help panel beside the drawing, for readers who know neither
origami nor this program: what one sees, how to read it, an example with pictures, why it works. It exists for
every kind but `flat`, `twist` and `blossom`.

*Show in 3D* opens the folding in the page itself (`rigid-pleat`, `twist` and `blossom`): drag to turn it,
scroll to zoom, and use the sliders to fold it from flat or to exaggerate the heights. It refolds
when an input is switched. It needs WebGL 2, which current browsers have; nothing is sent
to another site.

To run the page on your own computer, from a copy of this repository:

```
python3 tools/build_web.py --serve
```

It opens on http://localhost:8000. Without `--serve`, the command only writes `site/`, plain files
to copy to any web host.

## Folding models

`--model NAME` chooses how the paper computes:

| | `flat` (default) | `rigid-pleat` (experimental) | `blossom` (experimental) | `loom` |
|---|---|---|---|---|
| Source | Hull & Zakharevich, proven gadgets | designed for this project, see [docs/rigid-pleat.md](docs/rigid-pleat.md) | designed for this project | origami loom handoff, see [docs/loom.md](docs/loom.md) |
| Folded state | completely flat | 3D, rigid panels all along the motion | the same | completely flat, same outline for every input |
| A bit is | which side a pleat is folded to | a step up or down in the paper | a crease folded or not | which scale of a pleat lies on top |
| Gates | NOR, NAND, OR, AND | any connective is one gate, negations are free | AND, OR; negated inputs are free | laws "not all equal" on three threads; any connective |
| Crossing wires, fan-out | yes | no: the gates form a tree | no: gates are copied | yes |
| Variable used several times | one input wire | one pleat per use, **to be folded alike by hand** | one input per use, to be set alike | one input thread |
| `--style`, `--page`, `--hide-junk` | yes | no | no | no |

In the `rigid-pleat` model, repeated variables are not tied together: the sheet evaluates the
formula, but the paper alone does not enforce its consistency. Its folds also get very uneven on large
formulas: the command line prints the sharpest and shallowest folding angles.

```
python -m origami_logic --model rigid-pleat "(a -> b) & (b -> c)" a=1 b=1 c=1 -o out
```

### Twist mandala

![A context of quadrilaterals](examples/quadrilaterals_twist_folded.svg)

`--model twist` folds the whole formula from **one uncut sheet**, with rigid panels. It is the
`rigid-pleat` model made symmetric: 6 copies of the circuit (4 for more than 8 gates) are
arranged round a central twist. The links are pleats, strips of the same paper: golden when
they carry 1, grey when they carry 0. The middle of a gate is red when its value is 1, blue when
it is 0. Every copy gets the same inputs, so the pleats reaching the centre agree, which is
exactly when a twist can fold: **its middle goes up if the formula is true, down if it is false**.

The twist (`tools/design_twist.py`) is a ring of 2m pleats with m-fold symmetry. Its turns are
all 180/m degrees and the skews of its crossings alternate between s and 180 - 360/m - s: two
consecutive crossings then multiply the fold by r and 1/r when the bits are equal, and the ring
closes. The tests list all its rigid states to check that exactly one, up to scale, has all its
pleats in agreement; they also check for every input of several formulas that the whole sheet
stays rigid. The drawings show the sheet folded in 3D, seen from above. The limits of the
`rigid-pleat` model remain: input pleats are folded by hand, alike for a same variable, folds
get uneven in large circuits, and a layout is not guaranteed to exist for every formula.

### Blossom

![The context of quadrilaterals](examples/quadrilaterals_blossom_folded.svg)

`--model blossom` draws a formula as a branch in flower, with **creases as signals**: a
crease is folded for 1 and flat for 0. It runs along a band of paper from a gate to the next.
Everything is one sheet, with rigid panels. Its outline is cut like a branch; there is no other cut.

- **AND** (blue): the inputs are two ridges crossing at right angles, the output a valley between them.
  One ridge can fold alone, straight across. Two ridges can only cross if the valley folds too.
- **OR** (red): the inputs come in at the same places, with two more creases at 22.5 degrees from them.
- **Centre** (gold): a vertex with six creases, where three copies of the circuit meet. **It pops
  if the formula is true and stays flat if it is false.**

Fold the crease of a tip when its label is true, the same way in every copy; with
perfectly rigid panels, all the other folds follow. With the mountains and valleys as drawn, each gate has exactly one set of creases that can
fold for each state of its inputs. The tests list these sets and solve for the angles; they also
check for every input of several formulas that the sheet does not tear, bend its panels or pass
through itself.

**Will real paper do it? Not reliably, beyond one gate.** The folded shapes are exact, but nothing has been
built, and an elastic simulation of the sheet, folded only at its tips, shows two problems:

- From flat, a vertex can bulge the wrong way and stay stuck, with the paper stretched by only 0.02 to
  0.05 %. Creases folded beforehand cure this for single gates (`a & b`, `a | b`), but not for
  the circuits of two levels that were tried: several true formulas did not pop.
- The AND amplifies errors: with one input at 30 degrees, an input that should be flat but is open by
  1 degree already folds the output by 11 degrees (60 when both are at 30).

So beyond one gate, take the drawings as exact geometry, not as instructions that are known to work.
The gates do not fold flat. Linked gates pop to opposite faces. An AND of two equal folds gives exactly twice the
fold, so inputs are folded less in deep circuits. The same variable is one tip per use: the
paper does not force them to agree.
`origami_logic/models/blossom/vertex.py` has the geometry of the gates. They were found for this
project by a search over vertices with creases at multiples of 22.5 and 45 degrees.

### Loom

![(a -> b) & ~c, folded for a = 1, b = 1, c = 0](examples/implication_loom_folded.svg)

`--model loom` weaves the formula from **threads**, pleats of width 1, on one uncut rectangle. It
is a construction of the "origami loom" handoff, ported here: see [docs/loom.md](docs/loom.md).
**Every crease is folded and none is prescribed mountain or valley**, so the folded outline is the same
for every input; only the order of the layers changes. A thread carries 1 when its upper scale
lies on top (its upper crease is a mountain, seen from the front), 0 when the lower one does.

The inputs enter on the left, with one more thread, **r, held at 0** by the folder: since
reversing all the layers complements every thread, something must say which way is "no". Then
**the sheet folds flat exactly for the inputs that make the formula true, and does not fold flat
at all for the others.** There is no output wire: the answer is whether the paper folds.

The sheet is a grid of four square tiles (crossing, tie, counter-tie and law, the last saying of
three threads that they are not all equal). The formula becomes clauses (Tseitin, with hidden
threads), each clause laws on three threads, one row and three columns per law. The drawing
shows the mountains (red) and valleys (dashed blue) of one flat folding, with a half-dark disc
at each input: dark on the side of the scale on top. The FOLD file also has the folded
coordinates and the order of the layers (`faceOrders`), for [Flat-Folder](https://origamimagic.github.io/flat-folder/).

Correctness is global, not local: `--check-all` solves the order of the layers of the **whole
sheet** (taco-taco, taco-tortilla and transitivity) for every input. Sheets get large (a few
hundred to several thousand faces, up to 3000 tiles); a sheet of 7000 faces takes about 10 s,
more in the page. Folding real paper of this size is impractical: this is exact geometry.

### Ribbon and curtain

![The truth table of (x | y) & (~x | z) on one strip](examples/curtain_folded.svg)

`--model ribbon` turns the formula into **one strip of paper**, folded by a single kind of move. White
paper falls left, towards F; blue falls right, towards T; a fold reverses the direction. Each crease has
a label such as `x`, `¬y` or `x⊕y`: fold it if the label is true, leave it flat otherwise. **The end of the
strip lands on T if the formula is true, on F if it is false.**

`--model curtain` folds the **whole truth table on one uncut strip** (above): down the ribbon of the
first assignment, along a bar, up the next one, and so on. The inputs only choose which ribbon is highlighted.

```
python -m origami_logic --model ribbon "(x | y) & (~x | z)" x=1 y=0 z=1 --set form=reduced -o out
```

This also writes `out_steps.svg`, the crease pattern and [a drawing for every fold](examples/ribbon_steps.svg).
`--set form=written` (the default) follows the formula, `form=reduced` gives equivalent formulas the same
ribbon; `--set slant=30` and `--set width=120` change the look. The paper does not make the
creases of a same variable agree. These models are a port of the "logic tanzaku" handoff: see
[docs/tanzaku.md](docs/tanzaku.md).

### Walled garden

![(x | y) & (~x | z) as a garden, with x true](examples/garden_folded.svg)

`--model walled-garden` folds the formula **in relief from one uncut rectangle**, after C. S. Peirce's existential
graphs. Things side by side are joined by "and", a wall around something means "not", and the low
beds are the variables. To read it, press the beds of the true variables flat; then, from the inside out,
press flat every court that still holds something standing. **If the formula is true, nothing is left.**

```
python -m origami_logic --model walled-garden "(x | y) & (~x | z)" x=1 y=0 z=0 --set turn=60 -o out
```

`out_steps.svg` shows [how to fold the garden and how to read it](examples/garden_steps.svg). `--set show=left`
draws what is left in the end; `turn` and `tilt` move the viewer, and are sliders in the page. The paper
alone decides nothing: every state can be folded, and the rules choose. This is a port of the "walled
garden logic" handoff: see [docs/garden.md](docs/garden.md).

### Branch in leaf

![(x | y) & (~x | z) as a branch, for x = 1, y = 0, z = 1](examples/branch_folded.svg)

`--model branch` grows the formula into a **branch with leaves, folded flat from one uncut convex sheet** by the
tree method of origami design. A cluster of leaves is a variable, told by their number, and a kink in its
stalk means "not". A fork means "and", a stem with alternate shoots means "or". To evaluate, close the false
leaves; then, towards the foot, every fork with a closed branch and every stem with only closed shoots.
**The formula is true if the branch is still open; a false one closes into a single stick.**

```
python -m origami_logic --model branch "(x | y) & (~x | z)" x=1 y=0 z=1 -o out
```

`out_steps.svg` shows [how to fold it and how to read it](examples/branch_steps.svg). This model is the JavaScript
of the "logic in leaf" handoff, unchanged: nothing to install for the web page, but the command line needs
[Node.js](https://nodejs.org) (12 or later). See [docs/branch.md](docs/branch.md).

### Mosaic

![The mosaic of ~((a & d) | (b & e) | (c & f)): Sierpinski's triangle](examples/mosaic_folded.svg)

`--model mosaic` folds the **truth table of the formula as a picture, from one uncut strip** of paper with two
colours. There is a square for each assignment, dark where the formula is true, white where it is false; the
bars beside the grid show where each variable is true, and the square of the given inputs is framed. The picture
depends only on the meaning of the formula: equivalent formulas over the same variables give the same mosaic. The one
above, `~((a & d) | (b & e) | (c & f))`, is Sierpinski's triangle; the page offers other remarkable ones.

```
python -m origami_logic --model mosaic "(x | y) & (~x | z)" x=1 y=0 z=1 -o out
```

`out_steps.svg` shows [how to fold it](examples/mosaic_steps.svg). `--set order=gray` arranges the squares as in
a Karnaugh map. At most 8 variables. Like the branch, this is the designer's JavaScript unchanged, and it needs
Node.js on the command line. See [docs/mosaic.md](docs/mosaic.md).

To add a model, implement `FoldingModel` (`origami_logic/models/base.py`) and register it in
`origami_logic/models/__init__.py`. `tests/test_models.py` runs the same checks on every
registered model. A model can also be written in JavaScript: see `origami_logic/javascript.py`
and `models/mosaic/`.

## How it works

| module | role |
|---|---|
| `gadgets.py` | NOR, NAND, OR, AND, intersector, triangle/hexagon twists, eater, transcribed from the paper's TikZ source |
| `pattern.py` | crease/port model, planar arrangement (splitting creases at intersections) |
| `vertex.py` | single-vertex flat-foldability: Kawasaki, Maekawa, crimps (big-little-big) |
| `solver.py` | SAT model: which optional creases are active, given input wire values |
| `formula.py` | parser and rewriting into an AND/OR/NAND/NOR tree |
| `fca.py` | formal contexts (.cxt), proper-premise implication basis, basis → formula |
| `layout.py` | places the gadgets and routes the wires |
| `render.py` | drawing styles, SVG and FOLD output |
| `models/` | the interface of the folding models, and the models: `flat.py` (wraps the modules above), `rigid_pleat/`, `twist/`, `blossom/`, `loom/`, `tanzaku/` (ribbon and curtain), `garden/` (walled garden), `branch/` (branch in leaf), `mosaic/` (truth table) |
| `javascript.py` | runs a model written in JavaScript: in the browser's engine for the page, in Node.js otherwise |
| `explanations.json`, `explanations.py` | the text of the page's help panel; its pictures are drawn by the models (`FoldingModel.figure`) |
| `web.py`, `web/` | the functions the web page calls, and the page |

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

Before that, the formula is simplified (`origami_logic/simplify.py`): constants
(`x ∧ 1`, `x ⊕ 1`...), complements (`x ∧ ¬x`, `x ⊕ x`), absorption
(`x ∧ (x ∨ y)`), reduction (`x ∧ (¬x ∨ y) = x ∧ y`), operands in a canonical order
so that `a ∧ b` and `b ∧ a` are shared, and negated variables grouped under a
NOR/NAND (`¬a ∧ ¬b ∧ ¬c` costs 2 gates, not 5). This rarely loses a sharing the
formula as written had, so both versions are laid out and the one with fewer gates,
then fewer creases, is kept. `--no-simplify` compiles the formula as written.

## Formal contexts

`--cxt FILE` reads a formal context in Burmeister's `.cxt` format (ConExp,
conexp-clj, ToscanaJ...): `B`, an optional name line, the numbers of objects and
attributes, a blank line, the object names, the attribute names, then one row per
object with `X` for incidence and `.` otherwise (`examples/numbers.cxt`).

1. **Implications**: the *proper-premise basis* {A → A• | A• ≠ ∅}, where
   A• = A'' \ (A ∪ ⋃_{a∈A} (A\{a})''). It is complete (its models are exactly the
   intents) and direct (one pass closes a set). Computed as in Ryssel, Distel &
   Borchmann (2014): the proper premises of an attribute m are the minimal
   transversals of {M \ (g' ∪ {m}) : g ↙ m}, found with Berge's algorithm.
2. **Formula**: the conjunction of the implications, `(a1 & a2) -> (b1 & b2)`
   (balanced conjunctions; an empty premise gives just the conclusion, an empty
   basis gives `1`). Its models are exactly the intents of the context, so the
   origami's output wire says whether the input attribute set is closed.
   Attribute names are turned into identifiers (accents dropped, other characters
   to `_`, keywords suffixed); the mapping is printed.
3. **Origami**: as for any formula. Inputs can be given as attribute names (bare
   names mean 1, the attributes not given are 0); `--basis-only` stops after
   printing the basis and the formula.

`A -> B` is compiled as `OR(¬A, B)` when A is a gate and B a variable (negating a
gate is free, its dual; negating a variable costs a NAND), `NAND(A, ¬B)` otherwise.

Tests check the basis against the definition of A• and its completeness on random
contexts, and that the formula's models are the intents.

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

Drawing is in three layers, in `render.py`:

* a `Scene` (built by `OrigamiCircuit.scene`) holds *what* to draw: the paper,
  each crease tagged with a role (`mandatory_mountain`, `optional_valley`,
  `folded_valley`...), the ports with their values, the gadgets, and the signals
  (each routed wire with the gate its value comes from, traced by
  `layout.trace_signals` through twists and intersectors, and whether it is junk);
* a `Style` holds *how*: a line style per role (None hides it), colours, fonts,
  label format, scale, signal colours (`signal_colors`, `junk_color`). A new style is usually `replace(DEFAULT, name=..., ...)`
  added to `STYLES`, which makes it available on the command line;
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
* The `loom` model is the exception: it solves the global layer order of the whole sheet.
  Its port was checked against the handoff's reference code (identical crease patterns and
  constraints) and its FOLD files against the handoff's independent checker.

## Licence

MIT, see [LICENSE](LICENSE).
