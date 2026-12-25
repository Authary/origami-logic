# The twist model

![A context of quadrilaterals](../examples/quadrilaterals_twist_folded.svg)

`--model twist` folds the whole formula from **one uncut sheet**, with rigid panels. It is the
`rigid-pleat` model made symmetric: 6 copies of the circuit (4 for more than 8 gates) are
arranged round a central twist. The links are pleats, strips of the same paper: golden when
they carry 1, grey when they carry 0. The middle of a gate is red when its value is 1, blue when
it is 0. Every copy gets the same inputs, so the pleats reaching the centre agree, which is
exactly when a twist can fold: **its middle goes up if the formula is true, down if it is false**.

The twist (`tools/design_twist.py`) is a ring of 2m pleats with m-fold symmetry. Its turns are
all 180/m degrees and the skews of its crossings alternate between s and 180 - 360/m - s: two
consecutive crossings then multiply the fold by r and 1/r when the bits are equal, and the ring
closes. The tests list all its rigid states to check that exactly one, up to scale, has all its
pleats in agreement; they also check for every input of several formulas that the whole sheet
stays rigid. The drawings show the sheet folded in 3D, seen from above. The limits of the
`rigid-pleat` model remain: input pleats are folded by hand, alike for a same variable, folds
get uneven in large circuits, and a layout is not guaranteed to exist for every formula.
