# Adding a folding model

1. Make a folder in `origami_logic/models/` with a class derived from `FoldingModel` (`base.py`), and register it in
   `origami_logic/models/__init__.py`. The command line, its help, the web page and the common tests then know it.
2. Implement four methods:

   | method | what it gives |
   |---|---|
   | `build(p)` | the pattern. `p` has the text, the parsed formula, the variables and the settings; return your own subclass of `Pattern` with what you need besides |
   | `describe(pattern)` | what was built, and what one has to know to fold it: lines of text |
   | `outcome(pattern, env)` | the value read **from the folds**, never from the formula, and whether the paper forces it |
   | `sheet(pattern, env)` | a `FoldedSheet` (`output/fold.py`): creases, faces, folded positions, layers. The FOLD file is made from it |

   and `to_svg(pattern, env)` for the drawing. The base class does the rest: parsing, checking the inputs and settings,
   comparing with the formula.
3. If they make sense for the model: `settings` (controls in the page, `--set` on the command line), `to_steps` (folding
   steps), `to_paper` (the folded paper, with `output/paper.py`), `scene` (3D view, for models that are not flat), `folding_notes`, `verify`, `examples`.
4. To explain it in the page, add it to `models` in `origami_logic/help.json`: a button then appears. The pictures are
   drawn by the method `figure`. `sources`, optional, is a list of links (`text`, `url`) to published work.
5. If the model deserves a web page of its own, put it in a folder of `web/` and set `page` in the class (see `loom`):
   a button then opens it.
6. Write a page in this folder, and tests for what is particular to the model. `tests/test_models.py` and
   `tests/test_web.py` already check for every model that it folds correctly for all inputs, that the paper is not
   stretched, that the layers agree with the mountains and valleys, and that every setting works.

Errors meant for the user are `FormulaError`, `SettingError`, `LayoutError` and `ConstantFormula` (`errors.py`).

**In JavaScript.** A model can be a JavaScript module used as it is: see `models/javascript.py` and `models/mosaic/`. Set
`in_javascript = True`; it then needs Node.js outside the web page.

**Drawings.** `output/svg.py` has the small pieces of SVG, and `output/colours.py` the colours of mountains and valleys.
