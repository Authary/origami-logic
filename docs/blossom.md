# The blossom model

![The context of quadrilaterals](../examples/quadrilaterals_blossom_folded.svg)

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
