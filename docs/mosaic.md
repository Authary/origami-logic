# The mosaic model

![The mosaic of ~((a & d) | (b & e) | (c & f)): Sierpinski's triangle](../examples/mosaic_folded.svg)

`--model mosaic` folds the **truth table of the formula as a picture, from one uncut strip** of paper with two
colours. There is a square for each assignment, dark where the formula is true, white where it is false; the
bars beside the grid show where each variable is true, and the square of the given inputs is framed. The picture
depends only on the meaning of the formula: equivalent formulas over the same variables give the same mosaic. The one
above, `~((a & d) | (b & e) | (c & f))`, is Sierpinski's triangle; the page offers other remarkable ones.

```
python -m origami_logic --model mosaic "(x | y) & (~x | z)" x=1 y=0 z=1 -o out
```

`out_steps.svg` shows [how to fold it](../examples/mosaic_steps.svg). `--set order=gray` arranges the squares as in
a Karnaugh map. At most 8 variables. Like the branch, this is the designer's JavaScript unchanged, and it needs
Node.js on the command line.

## Where it comes from

`--model mosaic` (`origami_logic/models/mosaic/`) is the "truth table mosaic" handoff (`mosaic-handoff.zip`): the
truth table of a formula as a picture in two colours, the two sides of one uncut strip of paper.

`mosaic.js` is the designer's file, unchanged. It runs in the browser's own engine in the page, and in Node.js
elsewhere, as [the branch](branch.md) does. `model.py` reads the formula with this program's parser and hands it
over as text. To update the model, replace `mosaic.js`, `tests/mosaic/mosaic.test.js` and
`tests/mosaic/mosaic-vectors.json` by the designer's new files.

## Reading it

There is a square for each assignment, dark where the formula is true. The first half of the variables, in
alphabetical order, choose the row and the others the column; a bar beside the grid marks the lines where a variable is
true. The top left square is the one where all are true. The square of the current inputs is framed.

There is room for a letter and a digit beside the grid. With longer names, the drawing uses Greek letters and
a legend.

## How it folds

The strip is as wide as a square. It goes along the first row, back along the second, and so on. In each
square it runs straight across or turns on a diagonal, and may be folded back at the edges, until the wanted colour covers
the square; a search finds the route with the least paper and folds. Each fold lands on top of
everything before it, so no layer ever has to pass through another.

The crease pattern is seen from the white side. When the strip starts dark side up, the instructions say to
turn it over first. In the steps every fold is a valley, since the free end always comes over the top.

## Settings and limits

- `--set order=plain` (the default) counts through the assignments; `order=gray` makes neighbouring rows and
  columns differ by one variable, as in a Karnaugh map.
- At most 8 variables, which is 256 squares. The sheet of steps stops at 400.
- The mosaic shows what a formula means, not how it is written.
- Paper has no thickness here, and layers pile up where the colour changes. No physical model has been folded.
- The FOLD file lists the faces from the bottom layer to the top (`mosaic:faces_layer`), without `faceOrders`.

## How it is checked

`tests/test_mosaic.py` runs the designer's own tests on `mosaic.js`: reference vectors, then for random formulas
the shape of every facet, the colour of every square, and random cuts in which no layer crosses another. It
also compares the colours that come through the bridge with the formula, for every assignment of random formulas.
