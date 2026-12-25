# The walled garden model

![(x | y) & (~x | z) as a garden, with x true](../examples/garden_folded.svg)

`--model walled-garden` folds the formula **in relief from one uncut rectangle**, after C. S. Peirce's existential
graphs. Things side by side are joined by "and", a wall around something means "not", and the low
beds are the variables. To read it, press the beds of the true variables flat; then, from the inside out,
press flat every court that still holds something standing. **If the formula is true, nothing is left.**

```
python -m origami_logic --model walled-garden "(x | y) & (~x | z)" x=1 y=0 z=0 --set turn=60 -o out
```

`out_steps.svg` shows [how to fold the garden and how to read it](../examples/garden_steps.svg). `--set show=left`
draws what is left in the end; `turn` and `tilt` move the viewer, and are sliders in the page. The paper
alone decides nothing: every state can be folded, and the rules choose.

## Where it comes from

`--model walled-garden` (`origami_logic/models/walled_garden/`) is a port to Python of the "walled garden logic"
handoff (`garden-handoff.zip`: guide, reference code in JavaScript, test vectors). A formula becomes a plan
of nested courts, folded in relief from one uncut rectangle, after C. S. Peirce's existential graphs.

## From formula to garden

Things side by side are joined by "and"; a wall around something means "not". A low **bed** is a variable,
a **court** is a negation. So `x | y` is a court holding two courts with a bed each: not (not x and not y).
Two courts directly inside one another cancel out. Without `^` and `<->`, whose parts are copied, the
garden grows linearly with the formula.

The shape of a bed (square, wide or long, with one or more kerbs) tells its variable. The items of a court
are set in rows, in the split with the best proportions, and stretched so that walls line up.

## Reading it

True is bare ground, false is an empty standing court.

1. Everything stands. Press the beds of the true variables flat.
2. From the deepest courts outwards, press flat every court that still holds something standing.
3. **The formula is true if and only if nothing is left.**

The paper does not do this by itself: every state can be folded, and the rules choose. Nor does it
force the beds of a same variable to agree.

## How it folds

Each side of a rectangle lies on a line that crosses the whole sheet and takes a strip of paper twice
as wide as the wall is high. Where the wall stands, the strip is pulled up; elsewhere it is a pleat tucked
under the ground, towards the inside of the rectangle. So walls rise and vanish without changing the
outline of the sheet. Lines are spaced so that hidden pleats have room for each other. The only special
fold is the corner of a court; it is drawn enlarged on the sheet of folding steps.

That any maze of walls folds from one sheet was proved by [Demaine, Demaine and
Ku](https://erikdemaine.org/papers/MazeFolding_Origami5/); the corner used here is the handoff's.

## Settings and limits

| `--set` | |
|---|---|
| `show=inputs` or `left` | the garden ready to be read, with the beds of the true variables flat, or what is left in the end |
| `turn=-180` to `180` | rotation of the garden, in degrees |
| `tilt=25` to `90` | height of the viewer, 90 being straight above |

At most 70 enclosures. The FOLD file has the folded state in 3D and its fold angles, without the order of the layers.

- The states are checked, not the movement between them: raising a wall may need the paper to bend.
- Paper has no thickness here, and nothing has been folded physically.

## What differs from the reference

- The parser is this program's, with `nand` and `nor`. Formulas are drawn as written, without simplification.
- Crease pieces and seams in a same line are joined in the drawings. Long variable names are written smaller.
- The page shows one garden at a time, not the thumbnails for every assignment.

## How the port was checked

`tests/test_walled_garden.py` reproduces the reference vectors (`tests/walled_garden/vectors.json`) and ports the
handoff's geometric checker: facets keep their shape, meet without tears and fill the rectangle, and
sections of the folded sheet by planes show no layer crossing another. It runs on every wall alone, all
together, and the states met when reading random formulas. During the port, the FOLD files, readings and
step texts were also compared with those of the JavaScript code on 119 random formulas: identical.
