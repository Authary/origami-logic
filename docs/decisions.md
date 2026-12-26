# Decisions made along the way

What the code does not say by itself. The history of each change is in git.

## Goals

- A public tool, for researchers and the origami community: a formula or a formal context goes in, a drawing comes out.
- What matters most is how origami can *represent* formulas. Being practical to fold is welcome, not required; when a choice
  is open, the prettier option wins.
- The output is the folding for given inputs, and the crease pattern.
- Several ways of folding, easy to add. Proven and experimental ones are told apart.
- Correctness must be checkable: a value is read from the folds, then compared with the formula.

## Flat model

- Only the gadgets proven in the paper. Its NOT gate (Fig. 9) is off the 60° lattice and was left out; there is no XOR gadget.
- The number of gadgets comes before looks: spreading the inputs evenly along the top edge would have added twists.
- One input wire per variable, and shared subformulas computed once.
- Simplifying can, rarely, break a sharing (8 formulas of 2000 got more gates), so the formula as written is laid out too, and
  the better one kept. On 2000 random formulas over 4 variables, simplification saved 46 % of the gates.
- Some formulas have no layout: about 1 in 300 random ones, for instance
  `((((f | b) ^ (d -> c)) | b) & ((b & (f | e)) -> (a & (e & b))))`, where wires collide near a twist. Not investigated.
- Formulas from formal contexts gain little from simplification. Only the proper-premise basis is implemented; the
  Duquenne-Guigues basis would be another choice.

## Linking gates

- Waterbomb gates after Meng et al. (2021) stand alone in the paper. Linking them by threads, then by straps, was tried and
  removed: a link has to be origami, in the same sheet.
- A waterbomb vertex has too much freedom (8 creases) to pass on a definite value, hence the pleats of the twist mandala.
- In the blossom, the signal is a crease. Its gates were found by listing, for vertices with creases at multiples of 45 and 22.5
  degrees, the sets of creases that can fold. An elastic simulation showed afterwards that paper gets stuck beyond one
  gate; the model is kept for its drawings.

## Models designed elsewhere

Several models come from "handoffs": a guide, reference code and test vectors.

- `rigid-pleat`, `loom`, `ribbon`, `curtain` and `walled-garden` were rewritten in Python, and compared with the reference.
- `branch` and `mosaic` are used in JavaScript, unchanged, so that a new version can simply replace the old one.
- `tessellation` is used in JavaScript too, with one expression rewritten so that Node.js 12 can read it.
- `branch.js` lists its layers in the order of its drawing, but its mountains and valleys fold the paper into the mirror
  image of that drawing (confirmed by the designer). The FOLD file follows the creases. The drawings are left as the designer made them.

## Web page

- Python itself runs in the browser (Pyodide): nothing to install, no server, and formulas stay on the user's computer.
- The panels are placed by JavaScript in the 3D view, from the flat sheet and the angles, so that sliders are immediate.
- Models that fold flat need no 3D view: paper is taken to have no thickness, so a drawing shows everything.
- The page downloads its Python packages again when a download fails, which was frequent in automated runs.
