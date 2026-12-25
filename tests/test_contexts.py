import itertools
import random

import pytest

from origami_logic.logic import contexts
from origami_logic.cli import main
from origami_logic.models.flat.circuit import OrigamiCircuit
from origami_logic.logic.formula import evaluate, parse

CXT = """B

6
4

1
2
3
4
6
9
even
odd
prime
square
.XX.
X.X.
.XX.
X..X
X...
.X.X
"""


def proper_premises_by_definition(ctx):
    """A -> A• for every A with A• = A'' minus A and the (A minus a)'' non-empty."""
    n = len(ctx.attributes)
    out = {}
    for a in range(1 << n):
        below = 0
        for i in range(n):
            if a >> i & 1:
                below |= ctx.closure(a & ~(1 << i))
        dot = ctx.closure(a) & ~(a | below)
        if dot:
            out[a] = dot
    return out


def random_contexts(count, seed=0):
    rng = random.Random(seed)
    for _ in range(count):
        n, g = rng.randint(1, 7), rng.randint(0, 9)
        yield contexts.Context([f"g{i}" for i in range(g)], [f"m{i}" for i in range(n)],
                          [rng.getrandbits(n) for _ in range(g)])


def test_parse_cxt():
    ctx = contexts.parse_cxt(CXT)
    assert ctx.objects == ["1", "2", "3", "4", "6", "9"]
    assert ctx.attributes == ["even", "odd", "prime", "square"]
    assert ctx.names(ctx.rows[3]) == ["even", "square"]
    assert contexts.parse_cxt(contexts.to_cxt(ctx)) == ctx


@pytest.mark.parametrize("text", [
    "B\nname\n1\n2\n\ng\na\nb\nX.\n",       # with a name
    "B\n1\n2\n\ng\na\nb\nx.\n",              # name line omitted, lowercase x
    "B\r\n\r\n1\r\n2\r\n\r\ng\r\na\r\nb\r\nX.\r\n\r\n",   # CRLF, trailing blank lines
])
def test_parse_cxt_variants(text):
    ctx = contexts.parse_cxt(text)
    assert (ctx.objects, ctx.attributes, ctx.rows) == (["g"], ["a", "b"], [1])


@pytest.mark.parametrize("text", ["A\n", "B\n\n1\n2\n\ng\na\nb\nX\n", "B\n\n1\n2\n\ng\na\nb\nXo\n"])
def test_parse_cxt_errors(text):
    with pytest.raises(ValueError):
        contexts.parse_cxt(text)


def test_minimal_transversals():
    assert contexts.minimal_transversals([]) == [0]
    assert contexts.minimal_transversals([0b11, 0]) == []
    assert sorted(contexts.minimal_transversals([0b011, 0b110])) == [0b010, 0b101]


def test_numbers_basis():
    ctx = contexts.parse_cxt(CXT)
    basis = [contexts.format_implication(ctx, i) for i in contexts.proper_premise_basis(ctx)]
    assert basis == ["{even, odd} → {prime, square}", "{prime, square} → {even, odd}"]


def test_proper_premises_match_definition():
    for ctx in random_contexts(300):
        basis = contexts.proper_premise_basis(ctx)
        assert {i.premise: i.conclusion for i in basis} == proper_premises_by_definition(ctx)


def test_basis_is_complete_and_formula_models_are_intents():
    for ctx in random_contexts(300, seed=1):
        basis = contexts.proper_premise_basis(ctx)
        names = contexts.identifiers(ctx.attributes)
        f = parse(contexts.basis_formula(ctx, basis, names))
        for a in range(1 << len(ctx.attributes)):
            assert contexts.close(a, basis) == ctx.closure(a)
            env = {v: bool(a >> i & 1) for i, v in enumerate(names)}
            assert evaluate(f, env) == ctx.is_intent(a)


def test_identifiers():
    assert contexts.identifiers(["été", "and", "2 legs", "a-b", "a b", "TRUE"]) == \
        ["ete", "and_", "m_2_legs", "a_b", "a_b_2", "TRUE_"]


def test_origami_of_a_context():
    ctx = contexts.parse_cxt(CXT)
    circ = OrigamiCircuit(contexts.basis_formula(ctx, contexts.proper_premise_basis(ctx)))
    for vals in itertools.product((False, True), repeat=len(circ.variables)):
        env = dict(zip(circ.variables, vals))
        r = circ.fold(env)
        assert r.output_forced and r.output == ctx.is_intent(ctx.mask(k for k, v in env.items() if v))


def test_cli(tmp_path, capsys):
    path = tmp_path / "numbers.cxt"
    path.write_text(CXT)
    assert main(["--cxt", str(path), "even", "prime", "-o", str(tmp_path / "n")]) == 0
    out = capsys.readouterr().out
    assert "{prime, square} → {even, odd}" in out
    assert "output wire: True" in out          # {even, prime} = {2}' ' is an intent
    assert (tmp_path / "n_folded.fold").exists()
