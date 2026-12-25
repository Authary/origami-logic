# The ribbon and curtain models

![The truth table of (x | y) & (~x | z) on one strip](../examples/curtain_folded.svg)

`--model ribbon` turns the formula into **one strip of paper**, folded by a single kind of move. White
paper falls left, towards F; blue falls right, towards T; a fold reverses the direction. Each crease has
a label such as `x`, `¬y` or `x⊕y`: fold it if the label is true, leave it flat otherwise. **The end of the
strip lands on T if the formula is true, on F if it is false.**

`--model curtain` folds the **whole truth table on one uncut strip** (above): down the ribbon of the
first assignment, along a bar, up the next one, and so on. The inputs only choose which ribbon is highlighted.

```
python -m origami_logic --model ribbon "(x | y) & (~x | z)" x=1 y=0 z=1 --set form=reduced -o out
```

This also writes `out_steps.svg`, the crease pattern and [a drawing for every fold](../examples/ribbon_steps.svg).
`--set form=written` (the default) follows the formula, `form=reduced` gives equivalent formulas the same
ribbon; `--set slant=30` and `--set width=120` change the look. The paper does not make the
creases of a same variable agree.

## Where it comes from

`--model ribbon` and `--model curtain` (`origami_logic/models/ribbon/`) are a port to Python of the
"logic tanzaku" handoff (`tanzaku-handoff.zip`: guide, reference code in JavaScript, test vectors).
A formula becomes one strip of paper, and every step of the folding is the same valley fold.

- **Ribbon**: folded for given inputs, the free end of the strip lands on a line T if the formula is
  true, on a line F if it is false.
- **Curtain**: one uncut strip with a ribbon for each assignment, hence the whole truth table.

## From formula to strip

A bit is a direction. The strip falls at a constant slant, left towards F showing its white side or
right towards T showing its blue side. A fold reverses the direction and shows the other side.

With e = +1 for false and e = -1 for true, e(¬φ) = -e(φ), e(φ⊕ψ) = e(φ)e(ψ) and
e(φ∧ψ) = ½ (1 + e(φ) - e(φ)e(ψ) + e(ψ)). So the formula is a sum of **strokes**: a set of variables
S, a sign and a length; under an assignment, a stroke changes direction with the parity of the
true variables in S. **The strokes sum to e(formula)**, which is why the end lands on T or F. Their
order is free; the one that gives the simplest creases is kept.

A lead-in of ¼, always white, comes first. Between two strokes there is a crease, labelled with the
variables that differ (`x`, `¬x`, `x⊕y`; `•` if there is none): **fold it when its label is true**.

- *As written* follows the syntax. Lengths: |φ∧ψ| = |φ∨ψ| = |φ→ψ| = (1+|φ|)(1+|ψ|)/2 and
  |φ⊕ψ| = |φ||ψ|. The number of creases can grow exponentially.
- *Reduced* gathers like strokes (the Walsh-Fourier expansion), so that equivalent formulas over the
  same variables give the same ribbon.

## Why it folds flat

The creases of a ribbon are all parallel, so folding is a pleat in one dimension. Each flap goes on
top of all the earlier ones, so no layer passes through a crease; this also holds for the
curtain, whose turns onto the bars are not parallel to the rest. Between two ribbons the strip runs
along a bar, and every other ribbon is read upwards; a last white stroke makes all the turns alike.

## Settings and limits

| `--set` | |
|---|---|
| `form=written` or `reduced` | see above |
| `slant=20` to `60` | degrees below the horizontal; by default chosen from the length, from 20 to 45 |
| `width=40` to `180` | percent of the automatic width of the strip |

Limits: 6000 strokes (for all the ribbons of a curtain together), 12 variables for `reduced`, 6 for a
curtain. A sheet of folding steps shows at most 400 of them. The FOLD file of a ribbon with more
than 200 faces leaves out the order of the layers.

- The paper does not make the creases of a same variable agree: the folder does.
- Paper has no thickness here, and nothing has been folded physically. Strips are very long: 1 × 57 for
  `(x | y) & (~x | z)`, 1 × 655 for its curtain.

## What differs from the reference

- The parser is this program's, with `nand` and `nor`; formulas are not simplified before.
- Drawings have the yellow ground of the reference page, also in the steps; the curtain
  highlights the ribbon of the chosen inputs. The page has no separate ribbons for each line of the truth table.
- `faceOrders` leaves out pairs of flaps that only touch.

## How the port was checked

`tests/test_ribbon.py` reproduces the reference vectors (`tests/ribbon/vectors.json`), and checks
random formulas: value for every assignment, no stretching or tearing, landing point, creases of the
curtain that do not cross, congruent faces and layer order in the FOLD files. During the port, the FOLD
files and step texts were also compared with those of the JavaScript code on 360 random ribbons
and 328 curtains: identical, but for the touching pairs above.
