# The tessellation model

![(x | y) & (~x | z) as a tessellation, for x = 1, y = 0, z = 1](../examples/tessellation_folded.svg)

`--model tessellation` turns the formula into **a tile: a rectangle printed with creases**, repeated side by side on
one uncut sheet. Each upright crease has a label such as `x`, `¬y` or `x⊕y`: fold it if the label is true, leave it
flat otherwise. Two more creases cross the tile, and turn at every folded upright crease. **If the formula is true they leave
the tile at the height where they entered it: the tiles join, and the whole sheet folds flat. If it is false, they stop
dead at every seam, and the sheet cannot be folded.**

```
python -m origami_logic --model tessellation "(x | y) & (~x | z)" x=1 y=0 z=1 -o out
```

| file | what it shows |
|---|---|
| `out_pattern.svg` | one tile, with all the ways its crossing creases can go |
| `out_folded.svg` | the sheet for these inputs, and one tile with its labels |
| `out_paper.svg` | [the sheet folded flat](../examples/tessellation_paper.svg): a rosette |
| `out_steps.svg` | [how to fold it](../examples/tessellation_steps.svg) |

When the formula is false, the folded paper and the FOLD file hold a single column of tiles, which does fold; the drawing says so.

## Where it comes from

It is the "logic tessellation" handoff (`tessera-handoff.zip`), in `origami_logic/models/tessellation/`. `tessera.js` is
the designer's file, run in JavaScript as for [the branch](branch.md): the command line needs Node.js (12 or later).
One expression was rewritten, with the same meaning, because Node.js 12 cannot read it: `o.pad ?? 8` became
`o.pad == null ? 8 : o.pad`.

To update the model, replace `tessera.js`, `tests/tessellation/tessera.test.js` and
`tests/tessellation/tessera-vectors.json` by the designer's new files, and make this change again if it is needed.

## Why it works

Fold the upright creases as an accordion: the paper at `x` lands at a running total `w(x)`, which goes up and down as
the ribbon does, and ends the tile at 0 if the formula is true, at 2 if it is false. The crossing creases are straight
lines on the folded strip, `yA + t·w` and `yB − t·w`.

- **True**: `w` comes back to 0, so the creases go on exactly in the next tile. The accordion is a narrow strip however wide the
  sheet, and is then folded along the crossing creases, one after the other, through all the layers.
- **False**: the creases miss those of the next tile. In a flat folding, a crease cannot end inside the paper, nor turn
  where nothing else is folded. The two lean opposite ways, so sliding the next column repairs one and spoils the other.

This is proved for translated copies of the tile. For copies turned by 180° or turned over, it was only
tested, and copies turned by 90° were not considered.

## Settings and limits

- `--set form=written` (the default) follows the formula; `form=reduced` gives equivalent formulas over the same variables the same tile.
- `--set petals=8`: points of the rosette, from 3 to 12, and rows of the folded sheet. The crossing creases slant by 90° / petals.
- `--set show=creases` draws the mountains and valleys of the sheet instead of the colours of the folded paper.
- At most 10 variables and 400 columns in a tile. Names longer than a letter and a digit become Greek letters, with a legend.
- The paper does not make the creases of a same variable agree.
- Paper has no thickness here, and the accordion is thick. No physical model has been folded.

## How it is checked

`tests/test_tessellation.py` runs the designer's tests: reference vectors, then for random formulas the shape of every
facet, random cuts in which no layer crosses another, and mountains and valleys that agree with the layers. It also compares
the values that come through the bridge with the formula, for every assignment of random formulas.
