# The loom model

`--model loom` (`origami_logic/models/loom/`) is a port of the "origami loom" handoff
(`origami-loom-handoff.zip`: specification, reference code in Python with shapely, tests).
This note says what was taken over unchanged, what was changed and how the port was checked.

## The construction

- **Paper**: ideal, zero thickness, one uncut sheet. The claim is about flat-folded states (a
  folding map and a consistent order of the layers), not about a folding motion.
- **Every crease is mandatory, none is prescribed mountain or valley** (FOLD assignment `U`).
  The folded outline is the same for every input; only the layer order changes.
- A **thread** is a pleat, two parallel creases 1 apart. Walking along it, its bit is 1 if the
  left-hand scale lies on top (left crease a mountain, seen from the front), 0 otherwise. Rows are
  read eastwards, so for an input thread 1 means its upper crease is a mountain.
- Reversing all the layers complements every bit. So the **rest thread `r`** is needed: held at
  0, the sheet folds exactly for the satisfying inputs; at 1, for their complements.
- **Tiles** (square, side 15), one row and one column thread each: crossing `.` (E = W, S = N),
  tie `+` (W = N = E = S), counter-tie `-` (E = W, S = N, N = not W) and law `T` (E = S and W,
  N, not E not all equal).
- **Gluing theorem** (the designer's): every thread crosses the tile boundaries at right angles,
  so each tile folds to exactly a 13 x 13 square in every state, and the flat states of the
  sheet are exactly the choices of one state per tile that agree on the shared threads. It rests
  on a finite floating-point check of the 101 positions in which the grid compiler can put a
  tile (`closure.py` in the handoff), not on a formal proof.

## What is taken over unchanged

`geometry.py` is the reference `loom.py` and `knot.py`: knot polygons, tiles, jogs, sheet
assembly. Same vertices, edges and faces in the same order (checked on three formulas: identical
arrays). `compile_grid` in `logic.py` is the reference `compile_nae`, whose alternation of `+`
and `-` keeps every tile among the 101 checked positions. **Do not change S, the thread width,
the twists or the jogs** without re-running the designer's closure check.

`layers.py` is the reference solver `flat.py` (folding map, then a SAT problem on "face i above
face j" with taco-tortilla, taco-taco and transitivity), without shapely: overlaps by convex
clipping (as the reference already did), candidate pairs by bounding boxes. On the three test
sheets it produced exactly the same numbers of variables and of each kind of constraint.

## What is changed

The clauses. The reference uses the full Tseitin transformation and asserts the root with a unit
clause. Here:

- the root is asserted directly: conjunctions are split, a disjunction becomes one clause, an
  XOR two;
- connectives below are encoded one-sided (Plaisted-Greenbaum): a hidden thread is constrained
  only in the directions in which it is used. For fixed inputs the hidden threads can satisfy the
  clauses iff the formula is true, which is all the sheet needs;
- a clause and its complement (both on 2 or 3 literals) become a single law;
- clauses longer than 3 are split with hidden threads (`l1 | l2 | rest` = some h: NAE(l1, l2, h)
  and `not h | rest`);
- the formula simplified by `simplify.py` is used if it gives a smaller grid; a variable it
  removes keeps its row, a plain row of crossings, which is among the checked positions.

Any list of laws goes through the same grid compiler, so the tiles stay in checked positions. The
sheets are much smaller: `a & b` 167 faces instead of 711, `(p | q) & (~p | r1) & (~q | ~r1)`
321 instead of 9269, `x <-> (y <-> z)` 2143 instead of 6693.

## How it was checked

- The laws against the truth table, by enumeration, for 200 random formulas (test).
- The whole sheet, all ports with r free, for several formulas: exactly the models with r = 0
  and their complements with r = 1 (test).
- The FOLD files written by the port, by the handoff's **independent checker** (a separately
  written layer-order solver): the relations of `a & b`, `a | b`, `~a`, `a -> b`, `a ^ b`,
  `x <-> (y <-> z)`, `(p | q) & (~p | r1) & (~q | ~r1)`, `(a -> b) -> c` and
  `(a ^ b) | (c & ~d)` are correct, and the M/V files fold flat. This check needs shapely, so it is
  not part of the tests.
- `--check-all` and `verify` solve the whole sheet for every input.

## Not taken over

The designer's hand-made pieces (the "grown" four-fold body for `x <-> (y <-> z)`, the round 1
gates: heart, loop, spine) are not produced by any general procedure; they stay in the handoff
as verified examples.

## Limits

- 3000 tiles at most. A sheet of 1734 tiles (7311 faces) takes about 10 s to solve on a desktop,
  more in the web page.
- Folding real paper of this size is impractical: thousands of faces.
- `r` must be held at 0 by the folder: without a prescribed crease, no sheet can know which way
  is "no".
- In some foldings the scales overlap in a global cycle, so there is no single top-to-bottom
  order of the faces. This is allowed (transitivity concerns faces with a common point), but a
  drawing of the folded state cannot simply paint the faces in order; the drawings show the crease
  pattern with its mountains and valleys instead.
