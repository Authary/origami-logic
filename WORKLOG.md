# Work log

What has been built in this repository, session by session. The earlier sessions are
reconstructed from the git history and from the notes kept on the decisions made
along the way; the latest session is described in full.

## Project

`origami_logic` compiles a Boolean formula into a flat-origami crease pattern, using
the gadgets of Hull & Zakharevich, *Flat origami is Turing complete*
(arXiv:2309.07932). Python, with `lark` for parsing and `python-sat` for
flat-foldability.

Decisions that guide the work:

- The output is the mountain/valley folding for a given input assignment; the
  generic pattern (with optional creases) is drawn too.
- Correctness must be checkable: every gadget and circuit is verified by SAT (local
  flat-foldability at each vertex). Global layer ordering is not checked; the
  intersector relies on the paper's Lemma 17, imposed as a constraint.
- Only the paper's proven gadgets are used (twists for fan-out); no new gadgets such
  as an XOR gadget. The paper's NOT gate (Fig. 9) was rejected: its auxiliary pleat
  is off the 60° lattice.
- Gadget count comes before looks: layout cosmetics are acceptable only if they add
  no twists or intersectors (e.g. spreading the bus inputs evenly along the top edge
  was turned down).

## Session 1 — 2026-11-10

**`a41681a` Compile Boolean formulas into flat-origami crease patterns.** Formula
parser, gates (NAND/NOR), triangle twists and intersectors from the paper;
SAT-based local flat-foldability; layout of a gate tree with junk wires routed
through intersectors; SVG, PDF and FOLD output; `--check-all` folds every input
combination and compares with the formula.

**`288546b` One input wire per variable.** A repeated variable enters once, on a bus
above the circuit, and twists copy it down to each leaf. Leaves then received the
negated value, compensated by a De Morgan rewriting of the gate tree.

**`7fa25d9` Compute shared subformulas once.** Repeated subtrees of the gate tree
(e.g. the operands of an expanded XOR) are factored into their own circuits, laid
out as a staircase; each output goes through a twist into a bus, like a variable.
XOR chains grow polynomially instead of doubling per XOR.

**`d6b3997` Fewer twists, inputs from the top edge, pluggable drawing styles.**

- The last tap of a bus no longer turns the bus back: its up-right output is the
  junk wire.
- All inputs enter from the top edge: a variable used once goes straight down to
  its leaf; one used several times enters a twist that starts its bus. Leaves now
  receive the value itself, so the De Morgan rewriting is gone.
- Junk routing looks a little past the paper edge (this made `a ^ (b | c)`
  unfoldable for `b = c = 1`).
- `render.py` split into a Scene, a Style and an overridable SVG renderer; styles
  `default`, `mono`, `gadgets` (`--style`).

## Session 2 — 2026-11-11

**`17583d0` Formal contexts.** `fca.py` and `--cxt FILE`: reads a formal context
(Burmeister `.cxt`), computes its proper-premise implication basis as minimal
transversals (Ryssel, Distel & Borchmann 2014), and folds the conjunction of the
implications, whose models are exactly the intents. Inputs can be given as attribute
names; `--basis-only` stops after printing the basis. `A → B` compiles to `OR(¬A, B)`
when A is a gate and B a variable, saving a NAND. Examples: `numbers`,
`quadrilaterals`, and the leaf lattice 1 + Co(4) (Adaricheva & Nation,
arXiv:1106.2204). Only the proper-premise basis is implemented; other bases (e.g.
Duquenne–Guigues) may follow.

**`aa057dd` Buses drawing style and `--hide-junk`.** Wires are traced back to the
gate or input their value comes from and drawn on pastel bands coloured by source,
with a legend; junk wires are grey. `--hide-junk` leaves out junk wires and the
gadgets serving only them, and crops the drawing (no longer a foldable pattern).

## Session 3 — 2026-11-12: simplification, layout fixes, printing on a page

A cheap simplification pass before the gate tree is built, two fixes to the fan-out
layout (commit `d40a49a`), this work log (`e13c9a8`), and an option to fit the
drawings on a printed page (see the end of this section). The repository has no git
remote yet, so nothing has been pushed.

### Starting point

Before this work the compiler did no logic minimisation. `to_gate_tree` only applied
local rewrites (`¬¬x = x`, a negated gate becomes its dual for free, `¬0`/`¬1`,
choosing which side of `→` to negate), and `factor_shared` computed each repeated
subtree once. Constants (`a ∧ 1`), idempotence, absorption, complements and
commutativity (`a∧b` vs `b∧a`) were not handled.

### Simplification pass (`origami_logic/simplify.py`)

The formula is put in a normal form where AND, OR and XOR are n-ary with operand
sets (commutativity, associativity, idempotence for free), and simplified bottom-up:

| rule | example |
|---|---|
| constants | `x ∧ 1 = x`, `x ∧ 0 = 0`, `x ⊕ 1 = ¬x` |
| complements | `x ∧ ¬x = 0`, `x ∨ ¬x = 1`, `x ⊕ x = 0` |
| absorption | `x ∧ (x ∨ y) = x`, `(x ∨ y) ∧ (x ∨ y ∨ z) = x ∨ y` |
| reduction | `x ∧ (¬x ∨ y) = x ∧ y` |
| negations | `¬(x ∨ y)` inside an AND is flattened; negations pulled out of XOR; NAND/NOR/IMP/IFF become ¬ AND/OR/XOR |

It is written back as a binary tree with:

- operands in a canonical order, so equal subformulas are shared;
- balanced chains rather than left combs;
- negated variables of an AND (OR) grouped under one NOR (NAND): `¬a ∧ ¬b ∧ ¬c`
  costs 2 gates instead of 5;
- a disjunction containing negated variables written `¬(p ∧ q ∧ ¬C)` (implication
  form), so that conjunctions of variables keep the same polarity everywhere. Without
  this, a premise `p ∧ r` appeared once as AND and once as NAND and was no longer
  shared (seen on `quadrilaterals`).

`to_gate_tree` also got a local De Morgan rule: `AND(¬a, ¬b) → NOR(a, b)`,
`OR(¬a, G) → NAND(a, ¬G)` whenever it saves `NAND(x, x)` negation gates.

#### Choosing between the formula as written and the simplified one

Flattening and reordering can, rarely, break a sharing that the formula as written
had (8 random formulas out of 2000 got more gates). `OrigamiCircuit` therefore lays
out both versions and keeps the one with fewer gates, then fewer creases; a version
whose layout fails is skipped. `--no-simplify` (CLI) / `simplify=False` (API)
compiles the formula as written. `simplify.best_gate_tree` and `simplify.gate_count`
give the gate-level choice without a layout.

#### Measured gain

Gate count after sharing, on 2000 random formulas over 4 variables: better in 69 %,
equal in 31 %, worse in 0.4 % (before the both-versions choice); total gates
27 585 → 14 904 (−46 %).

On specific formulas (before → after):

| formula | gates | gadgets | paper |
|---|---|---|---|
| `(a & b) -> (c \| ~d)` | 4 → 3 | 25 → 12 | 92×95 → 74×39 |
| `~a & ~b & ~c \| d` | 6 → 3 | 57 → 12 | 192×153 → 69×38 |
| `(a\|b) & (a\|b\|c) & (b&a\|c)` | 6 → 4 | 73 → 32 | 241×220 → 91×95 |
| `(a & 1) \| (b & 0) \| (c ^ c)` | 7 → 0 | 54 → 0 | the wire `a` |
| `quadrilaterals.cxt` | 10 → 10 | 147 → 139 | 418×408 → 262×265 |
| README example | 5 → 5 | 33 → 33 | 160×129 → 166×144 (1037 → 1025 creases) |
| `xor3`, `numbers.cxt`, `leaf.cxt`, `4leaf.cxt` | unchanged | unchanged | unchanged |

Formulas coming from formal contexts gain little: the proper-premise basis has no
redundancy of this kind. Going further needs real minimisation (e.g. exhaustive
search for a minimal NAND/NOR circuit, costed on the actual pattern: gates, twists
and paper size), which is not done.

### Layout fixes (`origami_logic/layout.py`)

The layout failed on about 3 % of random formulas (10 out of 300) even before this
work; the simplified `leaf.cxt` formula exposed it. Two distinct bugs:

1. **Collision near an X60.** In `_staircase`, the input wire of a bus goes up from
   its entry twist to the top edge, drifting right at each crossing. It could end up
   running parallel to a copy going down from a tap, about 3.5 units away; both
   cross the same bus with no room for two intersectors. Retrying at a larger scale
   or with a higher top edge does not change this alignment.
   **Fix:** a new parameter `Params.entry_shift`; `layout` retries with the entry
   twists moved 1 to 3 columns left, which moves the input wires.
2. **"wires drift too far right".** Wires going up drift right, and the routing
   sheet only had an arbitrary 150-column margin. **Fix:** margin raised to 600.
   The sheet is only a sketch: the final paper is cut to the placed gadgets, so
   patterns that already worked are strictly identical (same gadgets, paper,
   creases).

Result: 9 of the 10 failing random formulas now lay out. Still failing:
`((((f | b) ^ (d -> c)) | b) & ((b & (f | e)) -> (a & (e & b))))`, a collision near a
TRI elsewhere in the routing, not investigated. A formula that fails can now cost up
to 16 layout attempts instead of 4; formulas that succeed at the first attempt are
not slowed down.

### Tests

`tests/test_origami_logic.py` (75 tests at that point, all passing):

- `test_simplify_is_equivalent_and_never_larger`: 2000 random formulas; the
  simplified formula and the chosen gate tree are equivalent to the original, and
  never use more gates;
- `test_simplify_gate_counts`: expected gate counts for each rule;
- `test_simplified_away_circuits_fold`: circuits whose formula simplifies to a
  constant or loses variables still fold correctly;
- `test_one_input_per_variable` now runs with `simplify=False`, since
  `(a & 1) | 1` simplifies to the constant `1` and no longer has an input `a`.

### Fitting the drawings on a printed page (`--page`)

`--page a4` (also `a3`, `letter`) scales and centres the SVG/PDF drawings on the
page, within 10 mm margins, in whichever orientation (portrait or landscape) makes
them larger; the PDFs come out at exactly the page size. Implemented in
`origami_logic/render.py`: `Style.page` (page size in mm, from `PAGES`),
`page_margin`, `min_line_mm`, `min_font_mm`, `SvgRenderer.page_fit` and
`fit_to_page`; the CLI prints the resulting scale.

Scaled down, large patterns would become invisible, so `fit_to_page` keeps them
printable:

- lines at least 0.1 mm thick, dashes scaled with them so valleys stay dashed;
  line widths do not change the extent of the drawing, so they are set last, from
  the final scale;
- labels at least 2.5 mm high, with margins grown to match (computed iteratively,
  since larger margins lower the scale);
- input labels written upwards above the paper when they would run into each other,
  and shrunk to the spacing of the inputs when these are closer than a line of
  text. Inputs are recognised as ports going down from the top edge; the output,
  which also goes down but at the bottom, keeps a horizontal label.

Scales obtained:

| example | page | 1 unit | between wires |
|---|---|---|---|
| `(a & b) \| ~c` | A4 landscape | 6.6 mm | 5.7 mm |
| `quadrilaterals.cxt` | A4 portrait | 0.70 mm | 0.6 mm |
| `leaf.cxt` | A4 landscape | 0.17 mm | 0.15 mm (input labels ≈ 0.9 mm) |

Only small circuits stay foldable by hand on A4; for the others the page is a
picture of the pattern. Splitting a large pattern into tiles over several pages is
a possible next step. Checked visually on the three examples; test
`test_page_fit_a4` checks the page size, that the drawing fits within the margins
and the minimum line width (77 tests, all passing).

## Session — 2026-12-17: folding models

Direction decided with the user: a public tool with a user interface, several families of
gates (flat, rigid, others later), and an optional folding simulator.

- **Interface** (`origami_logic/models/base.py`): what every folding model provides
  (compile, describe, read the output, check, SVG, FOLD) and what it declares it can do
  (crossings, fan-out, rigid motion, repeated variables). `--model` selects one.
- **Flat model**: unchanged, wrapped by `models/flat.py`. Its output was compared byte for
  byte with the previous version on 10 command lines; hashes of 5 patterns are kept in
  `tests/test_models.py`.
- **Rigid pleat model**: added from the user's `rigid-origami-handoff.zip`, with its geometry
  and `gates.json` untouched and its tests passing. It now uses this project's parser
  (same precedence; `&& || ⇒ ⊃ ⇔ ≡ [ ]` were added to it) and simplification.
- Invalid formulas and missing inputs give a message instead of a Python traceback.
- Finding: on large formulas the rigid folds are too uneven for paper
  (`docs/rigid-pleat.md`, section 7).
- **Waterbomb mandala** (removed since, at the user's request), after Meng et al. 2021. The user cares about the
  artistic side: representing formulas, not building machines. The paper does not connect its
  gates; threads in tubes do it here, computed as ideal geometry. Layout: output in
  the centre, each gate fed by copies 0.42 times as large on its free sides, which cannot
  overlap at any depth. Formulas are put in negation normal form and balanced, to be shallow.
- **Web page** (`web/`, `origami_logic/web.py`, `tools/build_web.py`): static, Python in the
  browser. Driven in headless Chrome: formulas, errors, inputs, the three models, a context,
  printing, and sending a rigid folding to Origami Simulator.
- **Flat layout** twice as fast (12 s to 5 s on `quadrilaterals`), same output: the visible
  pieces of a wire are no longer recomputed at every query.
- **Twist mandala** (`models/twist/`): the user liked the linked waterbombs but wanted an
  origami link, on a single sheet. A waterbomb vertex alone has too much freedom (8 creases) to
  pass on a definite value, so the link is a pleat, with the gates of the rigid model. New
  piece: a symmetric central twist (`tools/design_twist.py`) which folds when all the copies of
  the circuit agree, and whose middle rises for true, sinks for false. Checked by listing its
  rigid states. `leaf` (34 gates, 4 copies) fits but is sparse, and takes about 30 s.
- **Blossom** (`models/blossom/`, called `waterbomb` at first; renamed since its gates are not
  waterbombs): the user liked the twist mandala but wanted
  waterbombs, linked by origami. A first version with paper straps pulling on the next waterbomb
  did not convince (a strap acts like a string) and was removed. Now the signal is a crease,
  folded or flat. The full waterbomb (8 creases) does not force its folds, but with its two ridges
  and a single valley it is an AND, with one folding per input. Found by listing, for every vertex
  with creases at multiples of 45 degrees and fixed directions, the sets of creases that can fold.
  The OR was found the same way and moved to 22.5 degrees, where its output is close to its
  inputs (0.64 to 1.07 times), to compensate the AND, which doubles. Three copies meet in a
  six-crease vertex. The sheet has no closed loop of gates, so closing at each vertex is enough
  for the whole to fold exactly. Fold strength: the largest without self-crossing or panels
  steeper than 62 degrees. 72 random formulas all fitted, the slowest in 14 s.
  **Caveat, found afterwards** with an elastic simulation (stretching springs and hinges, only
  the tips driven): the folded states exist, but the sheet does not reach them reliably. Single gates
  work if pre-creased (300 runs of 300); circuits of two levels often get stuck, even when every
  gate is worked from the tips to the centre, and small errors on a 0 are amplified by the AND
  (output 2 sqrt(ab)), which sometimes gave a false pop.
- **3D view in the page** (`web/view3d.js`, `FoldingModel.scene`): in Origami Simulator all inputs
  looked alike, since it cannot take our colours and the heights are small. Python sends
  the flat sheet and the crease angles at 8 steps; JavaScript places the panels and
  interpolates, and draws only when something changes. Headless Chrome, without a graphics card:
  16 to 20 ms per frame, 17 to 43 ms with the page's processor slowed 6 times, nothing when idle. The wait
  after switching an input is Python's: placing the panels in batches (`Hinges`) cut it by 40 to 55 %
  for the twist mandala, to 0.5 s for a small formula and 8 s for `leaf`.

## Session — 2026-12-22: the loom

- **Loom** (`models/loom/`, `docs/loom.md`): a port of the "origami loom" handoff (the user's
  `origami-loom-handoff.zip`). The formula is woven from pleats on one rectangle of square tiles;
  every crease is mandatory, none prescribed mountain or valley, and with the rest thread r held
  at 0 the sheet folds flat exactly when the formula is true. Geometry, grid compiler and
  layer-order solver taken over unchanged (shapely replaced by numpy: identical crease patterns
  and constraint counts to the reference). The clauses are new: root asserted directly,
  one-sided Tseitin, complementary clauses merged, so that sheets are 3 to 30 times smaller than
  the reference's. FOLD files checked with the handoff's independent checker. Limit 3000 tiles
  (about 10 s for 1734 tiles).

## Session — 2026-12-24: ribbon and curtain

- **Ribbon, curtain** (`models/tanzaku/`, `docs/tanzaku.md`): a port to Python of the "logic tanzaku" handoff
  (the user's `tanzaku-handoff.zip`), one strip whose end falls on T or F, and the whole truth table on one uncut
  strip. Same creases, FOLD files and step texts as the reference JavaScript on hundreds of random formulas.
- The interface of the models gained **settings** (`Setting`: page controls, `--set` on the command line),
  **folding steps** (`to_steps`: a button in the page, `_steps.svg`) and `scroll`, for drawings that must
  not shrink to fit the page.
- **Walled garden** (`models/garden/`, `docs/garden.md`): a port of the "walled garden logic" handoff (the user's
  `garden-handoff.zip`), Peirce's existential graphs in relief on one sheet. Same FOLD files, readings and
  texts as the reference on random formulas; its geometric checker is now in the tests.
- Settings that only change the view (`Setting.view`) redraw without compiling, so the garden turns
  with its slider. The page asks for the FOLD file only when it is saved or sent.
- **Branch in leaf** (`models/branch/`, `docs/branch.md`): the "logic in leaf" handoff (the user's `branch-handoff.zip`). Its
  designer advised against porting it, so its `branch.js` is used unchanged, through `origami_logic/javascript.py`:
  the browser's engine in the page, a Node.js process on the command line and in the tests.
- The page downloads its Python packages again when a download fails (it happened in about half of the
  automated runs, and the page did not start).
- **Mosaic** (`models/mosaic/`, `docs/mosaic.md`): the "truth table mosaic" handoff (the user's `mosaic-handoff.zip`), its
  `mosaic.js` used unchanged like the branch's. Models can now offer their own examples in the page
  (`FoldingModel.examples`).
- **Help panel** in the page (`origami_logic/explanations.json`): a text for seven models, its pictures drawn by the models.
  Five come from the user's `explanations1.json`, where only one sentence was changed (the garden's "Try it" names our
  choice "What is left in the end"). Rigid folding and the loom are condensed from the user's `rigid_explanation.md`
  and `loom_explanation.md`: what concerns the design project (gears in detail, heart, octagonal body, proofs) is left out,
  and the introduction, comparison and glossary now cover them. `tests/test_explanations.py` checks the text's claims on our models.
  To explain another model, add it to `models` in the JSON file: its button then appears.
