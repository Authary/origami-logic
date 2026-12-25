# Formal contexts

`--cxt FILE` reads a formal context in Burmeister's `.cxt` format (ConExp,
conexp-clj, ToscanaJ...): `B`, an optional name line, the numbers of objects and
attributes, a blank line, the object names, the attribute names, then one row per
object with `X` for incidence and `.` otherwise (`examples/numbers.cxt`). The code is in `origami_logic/logic/contexts.py`.

1. **Implications**: the *proper-premise basis* {A → A• | A• ≠ ∅}, where
   A• = A'' \ (A ∪ ⋃_{a∈A} (A\{a})''). It is complete (its models are exactly the
   intents) and direct (one pass closes a set). Computed as in Ryssel, Distel &
   Borchmann (2014): the proper premises of an attribute m are the minimal
   transversals of {M \ (g' ∪ {m}) : g ↙ m}, found with Berge's algorithm.
2. **Formula**: the conjunction of the implications, `(a1 & a2) -> (b1 & b2)`
   (balanced conjunctions; an empty premise gives just the conclusion, an empty
   basis gives `1`). Its models are exactly the intents of the context, so the
   origami's output wire says whether the input attribute set is closed.
   Attribute names are turned into identifiers (accents dropped, other characters
   to `_`, keywords suffixed); the mapping is printed.
3. **Origami**: as for any formula. Inputs can be given as attribute names (bare
   names mean 1, the attributes not given are 0); `--basis-only` stops after
   printing the basis and the formula.

`A -> B` is compiled as `OR(¬A, B)` when A is a gate and B a variable (negating a
gate is free, its dual; negating a variable costs a NAND), `NAND(A, ¬B)` otherwise.

Tests check the basis against the definition of A• and its completeness on random
contexts, and that the formula's models are the intents.
