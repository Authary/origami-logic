# Formula simplification and layout fixes

Summary of the work done on 2026-11-12: a cheap simplification pass before the
gate tree is built, and two fixes to the fan-out layout.

## Starting point

Before this work the compiler did no logic minimisation. `to_gate_tree` only applied
local rewrites (`¬¬x = x`, a negated gate becomes its dual for free, `¬0`/`¬1`,
choosing which side of `→` to negate), and `factor_shared` computed each repeated
subtree once. Constants (`a ∧ 1`), idempotence, absorption, complements and
commutativity (`a∧b` vs `b∧a`) were not handled.

## Simplification pass (`origami_logic/simplify.py`)

The formula is put in a normal form where AND, OR and XOR are n-ary with operand
sets (commutativity, associativity, idempotence for free), and simplified bottom-up:

| rule | example |
|---|---|
| constants | `x ∧ 1 = x`, `x ∧ 0 = 0`, `x ⊕ 1 = ¬x` |
| complements | `x ∧ ¬x = 0`, `x ∨ ¬x = 1`, `x ⊕ x = 0` |
| absorption | `x ∧ (x ∨ y) = x`, `(x ∨ y) ∧ (x ∨ y ∨ z) = x ∨ y` |
| reduction | `x ∧ (¬x ∨ y) = x ∧ y` |
| negations | `¬(x ∨ y)` inside an AND is flattened; negations pulled out of XOR; NAND/NOR/IMP/IFF become ¬ AND/OR/XOR |

It is written back as a binary tree with:

- operands in a canonical order, so equal subformulas are shared;
- balanced chains rather than left combs;
- negated variables of an AND (OR) grouped under one NOR (NAND): `¬a ∧ ¬b ∧ ¬c`
  costs 2 gates instead of 5;
- a disjunction containing negated variables written `¬(p ∧ q ∧ ¬C)` (implication
  form), so that conjunctions of variables keep the same polarity everywhere. Without
  this, a premise `p ∧ r` appeared once as AND and once as NAND and was no longer
  shared (seen on `quadrilaterals`).

`to_gate_tree` also got a local De Morgan rule: `AND(¬a, ¬b) → NOR(a, b)`,
`OR(¬a, G) → NAND(a, ¬G)` whenever it saves `NAND(x, x)` negation gates.

### Choosing between the formula as written and the simplified one

Flattening and reordering can, rarely, break a sharing that the formula as written
had (8 random formulas out of 2000 got more gates). `OrigamiCircuit` therefore lays
out both versions and keeps the one with fewer gates, then fewer creases; a version
whose layout fails is skipped. `--no-simplify` (CLI) / `simplify=False` (API)
compiles the formula as written. `simplify.best_gate_tree` and `simplify.gate_count`
give the gate-level choice without a layout.

### Measured gain

Gate count after sharing, on 2000 random formulas over 4 variables: better in 69 %,
equal in 31 %, worse in 0.4 % (before the both-versions choice); total gates
27 585 → 14 904 (−46 %).

On specific formulas (before → after):

| formula | gates | gadgets | paper |
|---|---|---|---|
| `(a & b) -> (c \| ~d)` | 4 → 3 | 25 → 12 | 92×95 → 74×39 |
| `~a & ~b & ~c \| d` | 6 → 3 | 57 → 12 | 192×153 → 69×38 |
| `(a\|b) & (a\|b\|c) & (b&a\|c)` | 6 → 4 | 73 → 32 | 241×220 → 91×95 |
| `(a & 1) \| (b & 0) \| (c ^ c)` | 7 → 0 | 54 → 0 | the wire `a` |
| `quadrilaterals.cxt` | 10 → 10 | 147 → 139 | 418×408 → 262×265 |
| README example | 5 → 5 | 33 → 33 | 160×129 → 166×144 (1037 → 1025 creases) |
| `xor3`, `numbers.cxt`, `leaf.cxt`, `4leaf.cxt` | unchanged | unchanged | unchanged |

Formulas coming from formal contexts gain little: the proper-premise basis has no
redundancy of this kind. Going further needs real minimisation (e.g. exhaustive
search for a minimal NAND/NOR circuit, costed on the actual pattern: gates, twists
and paper size), which is not done.

## Layout fixes (`origami_logic/layout.py`)

The layout failed on about 3 % of random formulas (10 out of 300) even before this
work; the simplified `leaf.cxt` formula exposed it. Two distinct bugs:

1. **Collision near an X60.** In `_staircase`, the input wire of a bus goes up from
   its entry twist to the top edge, drifting right at each crossing. It could end up
   running parallel to a copy going down from a tap, about 3.5 units away; both
   cross the same bus with no room for two intersectors. Retrying at a larger scale
   or with a higher top edge does not change this alignment.
   **Fix:** a new parameter `Params.entry_shift`; `layout` retries with the entry
   twists moved 1 to 3 columns left, which moves the input wires.
2. **"wires drift too far right".** Wires going up drift right, and the routing
   sheet only had an arbitrary 150-column margin. **Fix:** margin raised to 600.
   The sheet is only a sketch: the final paper is cut to the placed gadgets, so
   patterns that already worked are strictly identical (same gadgets, paper,
   creases).

Result: 9 of the 10 failing random formulas now lay out. Still failing:
`((((f | b) ^ (d -> c)) | b) & ((b & (f | e)) -> (a & (e & b))))`, a collision near a
TRI elsewhere in the routing, not investigated. A formula that fails can now cost up
to 16 layout attempts instead of 4; formulas that succeed at the first attempt are
not slowed down.

## Tests

`tests/test_origami_logic.py` (75 tests, all passing):

- `test_simplify_is_equivalent_and_never_larger`: 2000 random formulas; the
  simplified formula and the chosen gate tree are equivalent to the original, and
  never use more gates;
- `test_simplify_gate_counts`: expected gate counts for each rule;
- `test_simplified_away_circuits_fold`: circuits whose formula simplifies to a
  constant or loses variables still fold correctly;
- `test_one_input_per_variable` now runs with `simplify=False`, since
  `(a & 1) | 1` simplifies to the constant `1` and no longer has an input `a`.
