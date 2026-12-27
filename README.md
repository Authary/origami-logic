# origami-logic

Compiles a Boolean formula, or a formal context, into an origami crease pattern that
computes it, and folds it for given inputs. There are several ways of computing with
folded paper, the *folding models* (see [below](#folding-models)). The default
one is flat folding, with the gadgets of Hull & Zakharevich, *Flat origami is Turing
complete* (arXiv:2309.07932).

**Try it in your browser: <https://authary.github.io/origami-logic/>**

```
python -m origami_logic "~(a & (b | ~c)) | (d & e)" a=1 b=0 c=1 d=0 e=1 -o out
python -m origami_logic "a ^ b" --check-all      # fold every input combination
```

This writes `out_pattern.svg` (the crease pattern), `out_folded.svg` (the folding for the given
inputs), `out_folded.fold` (FOLD format, for Origami Simulator / Flat-Folder) and, for some models,
`out_paper.svg` (the paper once folded) and `out_steps.svg` (how to fold it, step by step). `python -m origami_logic --help` lists the models and
their settings. Add `--pdf` to
also get vector PDFs of both drawings (needs `pip install cairosvg`).

From a formal context instead of a formula (see [docs/contexts.md](docs/contexts.md)):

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

*Show the folding steps* (`tessellation`, `ribbon`, `curtain`, `walled-garden`, `branch` and `mosaic`) draws the folding step by step.

*How to read it*, under the kind of origami, opens a help panel beside the drawing, for readers who know neither
origami nor this program: what one sees, how to read it, an example with pictures, why it works.

*How it was designed*, under `loom`, opens [a separate page](web/loom-design/index.html): the correspondence of two AI
agents, a client and a designer, from which the loom comes.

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

`--model NAME` chooses how the paper computes. Each has its page in `docs/`.

| | | the formula is true if | the paper |
|---|---|---|---|
| [`flat`](docs/flat.md) | a circuit of pleats, with proven gadgets | the output pleat lies on its "true" side | decides |
| [`loom`](docs/loom.md) | threads woven on one rectangle | the sheet folds flat at all | decides |
| [`tessellation`](docs/tessellation.md) | a tile of creases, repeated on one sheet (needs Node.js) | the tiles join, and the sheet folds flat | decides, if the inputs are folded alike |
| [`ribbon`](docs/ribbon.md) | one strip, folded by a single move | its end lands on T | decides, if the inputs are folded alike |
| [`curtain`](docs/ribbon.md) | the whole truth table on one strip | the ribbon of the inputs lands on T | shows every case at once |
| [`mosaic`](docs/mosaic.md) | the truth table as a picture (needs Node.js) | the square of the inputs is dark | shows every case at once |
| [`walled-garden`](docs/walled-garden.md) | courts and beds in relief, after Peirce | everything can be pressed flat | follows the rules of the reader |
| [`branch`](docs/branch.md) | a branch with leaves (needs Node.js) | it stays open | follows the rules of the reader |
| [`rigid-pleat`](docs/rigid-pleat.md) | rings of pleats, with rigid panels | the output pleat steps up | decides, if the inputs are folded alike |
| [`twist`](docs/twist.md) | a mandala: copies of a circuit round a twist | its middle goes up | decides, if the inputs are folded alike |
| [`blossom`](docs/blossom.md) | a branch in flower, with creases as signals | its centre pops | decides in exact geometry; real paper may get stuck |

![The context of quadrilaterals as a twist mandala](examples/quadrilaterals_twist_folded.svg)

Every model is checked by folding it for all the inputs and comparing with the formula (`--check-all` does it for yours).
What this establishes, and what it does not, is said on the page of each model: for instance, the flat model does not
verify the order of the layers of the whole sheet, and the loom does.

## The code

```
origami_logic/
  cli.py  web.py  help.py    the command line; what the web page calls; the help panel
  logic/                     formulas, their simplification, formal contexts
  output/                    SVG, FOLD and PDF, shared by the models
  models/                    base.py: what a model is; then one folder for each
web/                         the page; tools/build_web.py puts it together
tools/                       also: the search for new gates, and the drawings of examples/
```

- [Adding a folding model](docs/adding-a-model.md)
- [Decisions made along the way](docs/decisions.md)

```
pip install -e ".[test,pdf,design]"
python -m pytest -n auto
```

## Licence

MIT, see [LICENSE](LICENSE).
