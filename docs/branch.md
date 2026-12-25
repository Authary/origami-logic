# The branch model

![(x | y) & (~x | z) as a branch, for x = 1, y = 0, z = 1](../examples/branch_folded.svg)

`--model branch` grows the formula into a **branch with leaves, folded flat from one uncut convex sheet** by the
tree method of origami design. A cluster of leaves is a variable, told by their number, and a kink in its
stalk means "not". A fork means "and", a stem with alternate shoots means "or". To evaluate, close the false
leaves; then, towards the foot, every fork with a closed branch and every stem with only closed shoots.
**The formula is true if the branch is still open; a false one closes into a single stick.**

```
python -m origami_logic --model branch "(x | y) & (~x | z)" x=1 y=0 z=1 -o out
```

`out_steps.svg` shows [how to fold it and how to read it](../examples/branch_steps.svg). This model is the JavaScript
of the "logic in leaf" handoff, unchanged: nothing to install for the web page, but the command line needs
[Node.js](https://nodejs.org) (12 or later).

## Where it comes from

`--model branch` (`origami_logic/models/branch/`) is the "logic in leaf" handoff (`branch-handoff.zip`). A formula
becomes a branch with leaves, folded flat from one uncut convex sheet, that closes when the formula is false.

## JavaScript, used as it is

This model is the hardest to rewrite in another language, so `branch.js` is the designer's file, unchanged.

- In the web page, Python itself runs inside the browser's JavaScript engine, which runs `branch.js` directly.
- Elsewhere, `origami_logic/models/javascript.py` starts Node.js (12 or later) once and exchanges lines of JSON with it.
  Without Node.js, this model gives a message and the others work as usual.
- `bridge.js` lists the functions that Python may call. `model.py` reads the formula with this program's parser, writes
  it again in the syntax of `branch.js`, and lays out the sheet of folding steps.

To update the model, replace `branch.js`, `tests/branch/branch.test.js` and `tests/branch/branch-vectors.json` by the
designer's new files.

## From formula to branch

Negations are pushed to the variables, `->`, `^` and `<->` are rewritten with "and" and "or", and constants
disappear. So the branch shows this normal form, not the formula as typed: `~(x & y)` looks like `~x | ~y`.

| | |
|---|---|
| variable | a cluster of 2, 3, 4 or 5 leaves, by alphabetical order; then the same with every second leaf shorter |
| not | a kink in the stalk of the cluster |
| and | a fork: all the branches leave from one point |
| or | a stem with alternate shoots, ending in a bud |

**Reading it.** Close the clusters of the false literals. Then, from the tips to the foot, close every fork with a
closed branch, and every stem whose shoots are all closed. The formula is true if and only if the branch is
still open. The paper does not choose by itself, nor does it force the clusters of a same variable to agree.

## How it folds

The sheet is a convex polygon with a corner for each tip: leaf, bud or foot. Two neighbouring corners are as
far apart as their tips are along the branch. It is collapsed by R. J. Lang's universal molecule, folded up
and down in rings into a narrow strip, and each flap is opened by a pleat. The lengths and angles of the
branch are adjusted until no flap covers a stem that carries it, which is the one way layers could collide.

## Settings and limits

`--set show=left` (the default) shows the branch once evaluated, `show=inputs` with only the false leaves closed.

- At most 40 tips; `^` and `<->` use them up quickly. A formula whose constants decide its value has no branch.
- The folded states are checked, not the movement between them.
- Paper has no thickness here. `(x | y) & (~x | z)` needs a sheet 36 units across for a branch half a unit wide:
  this is exact geometry, not a practical model.
- The FOLD file lists the faces from the bottom layer to the top (`branch:faces_layer`), without `faceOrders`.

## How it is checked

`tests/test_branch.py` runs the designer's own tests on `branch.js`: reference vectors, then for random formulas
the shape of every facet, the sheet covered exactly, and random cuts of the folded model in which no layer
crosses another. It also compares the results that come through the bridge with the formula, for every
assignment of random formulas. `--check-all` checks that no flap covers its stem at any step.
