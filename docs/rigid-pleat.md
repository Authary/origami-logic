# Rigid pleat model: specification

Turns a propositional formula into one uncut sheet that folds with rigid panels and shows the formula's value. This document covers the model, its code, and what is and isn't established. It was designed in a separate project (December 2026); this is its specification, updated for this repository.

## 1. Quick start

Needs numpy. The design tool also needs scipy.

```
python -m origami_logic --model rigid-pleat "(a -> b) & (b -> c)" a=1 b=0 c=1 -o out
```

| Path | Contents |
|---|---|
| `origami_logic/logic/formula.py` | **Shared.** Parser, evaluation |
| `origami_logic/models/base.py` | **Shared.** Interface of the folding models |
| `origami_logic/models/pleats/` | Gates, layout, folding, checks and export, shared with [the twist mandala](twist.md) |
| `.../rigid.py` | **This model** |
| `.../tree.py` | Reduction to a tree of two-input functions |
| `.../gates.json` | The four gate sheets, with exact coordinates |
| `.../enumerate_states.py` | Lists every rigid state of a sheet; the proof tool for gates |
| `tools/design_ring.py` | Finds and draws new gates |
| `tests/test_pleats.py` | Tests, including 30 sheets that must match the original JavaScript version |

## 2. How a bit is represented

A signal is a **pleat**: a strip between two parallel creases, one valley and one mountain. It makes a step in the paper.

- **1** = the paper steps **up** going from outside the gate towards the middle of its ring.
- **0** = it steps **down**.

In code, each pleat is a line directed counterclockwise round its ring, so the middle is on its left. The bit is 1 when the **right-hand crease is a valley**. Code stores `tan(fold / 2)` per crease, positive for a valley.

- The size of the fold angle carries no information. Pleats in one sheet fold by different angles, and the angles change with the inputs.
- Turning the sheet over flips every bit. This is why each gate needs constant pleats: they fix which side is up.

## 3. Gates

A gate is a ring of 4 or 5 crossing pleats. Every interior vertex has four creases and is flat-foldable (opposite sector angles add up to 180°). Such a vertex has exactly two folding modes, and in each mode the ratios of `tan(fold / 2)` are fixed.

So each crossing fixes the ratio between its two pleats: one value if their bits are equal, another if they differ. Round the ring, the product of the ratios must be 1. The angles are chosen so that this holds only for the rows of the truth table.

| Sheet | Pleats | Constants at 1 | Constants at 0 |
|---|---|---|---|
| AND | 5 | a ∧ b | a ∨ b |
| NAND | 5 | ¬(a ∧ b) | ¬(a ∨ b) |
| IMP | 5 | a → b | ¬a ∧ b |
| XOR | 4 | a ⊕ b | a ↔ b |

With the two inputs swapped where needed, these cover all ten functions that depend on both inputs. Each sheet also has a mirror image: same function, but its pleats are accessible from the opposite ends.

`crease_values` in `gates.json` are derived data. `enumerate_states.py` recomputes the truth tables from vertices and panels alone.

**Don't round the coordinates.** The vertices must stay flat-foldable; a small error breaks the gate.

## 4. Joining gates

The child gate's output pleat runs straight on as the parent's input pleat.

1. Rotate and shift the child until the two pleats line up.
2. Replace both pleat ends with one strip.
3. **Merge the panels on both sides of that strip as well.** This is essential: if only the strip is shared, the child's fold angle isn't passed on and the gates don't interact.

A forward end (`A`) must meet a backward end (`B`), which keeps the bit unchanged.

A gate fixes only ratios, so its fold values can be scaled freely. To fold a whole sheet, start at the root and scale each child until the shared pleat has the same value in both gates. Gates never need redesigning when they are combined.

## 5. From formula to sheet

1. Parse. Simplify the formula, if that saves gates. Absorb negations into the gates' truth tables and remove constants. Each binary connective becomes exactly one gate.
2. Build from the leaves up. At each gate, try every library variant (swap, mirror), every usable pleat end, and link lengths from a fixed list.
3. Reject a candidate if its outline crosses itself or the parts come too close. Keep the most compact one that leaves an output end reachable.
4. If that fails, retry with longer links.

The layout is a greedy search, not an optimum. In Python, the slowest 20-connective formula tested took 12 seconds.

## 6. What is established

| Claim | Status |
|---|---|
| Each gate sheet shows only the correct output for proper input pleats | Shown by listing all rigid states (numerical, tolerance 1e-7) |
| Gates fold rigidly from flat to 120° without collisions | Checked every 2° |
| Joined sheets stay rigid | Follows from section 4; also checked numerically |
| Generated sheets are correct and don't overlap when flat | 888 random formulas in JavaScript and 155 in Python, 1 to 20 connectives, no failure |
| A layout exists for every formula | **Not proven.** The code raises `LayoutError` if it finds none |
| No collisions in generated sheets | **Not guaranteed at sharp folds.** Use `safe_fold`, which checks in steps |

## 7. Limits

- **Trees only.** No signal can split, and no two signals can cross. A variable used twice gets two separate pleats, and the paper doesn't force them to agree. The sheet therefore *evaluates* a formula; it doesn't decide satisfiability.
- **"Proper" inputs.** AND, NAND and IMP have four extra rigid states in which one input's two creases fold by unequal angles. These are not valid signals.
- **Uneven folds.** Ratios multiply from gate to gate, so in long formulas some gates fold thousands of times less than others. Measured on the formulas of the example contexts, over all inputs, with the sharpest crease at 60°:

  | Context | Gates | Shallowest crease | Output pleat |
  |---|---|---|---|
  | `numbers` | 7 | 0.7° | 7.7° to 41° |
  | `quadrilaterals` | 11 | 0.11° | 2.6° to 60° |
  | `leaf` | 34 | 0.0004° | 0.15° to 60° |

  The last one is correct on the computer but not something paper can show.
- Panels have zero thickness. No physical model has been tested.

## 8. Adding a gate

1. Write the truth-table rows as ±1 patterns round the ring and run `solve` in `tools/design_ring.py`. One ring imposes one condition, so most functions of three or more inputs won't fit; combine gates instead.
2. `draw` it. Try several `min_link` and `tip` values.
3. Accept it only if the flat sheet doesn't overlap, `truth_rows` gives exactly one output per input row, and it folds to the angle you need without collisions.
