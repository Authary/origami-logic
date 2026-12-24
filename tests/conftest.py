import shutil

import pytest


@pytest.fixture(autouse=True)
def _branch_needs_node(request):
    """Skip the tests of the models written in JavaScript where there is nothing to run it."""
    params = getattr(getattr(request.node, "callspec", None), "params", {})
    if {"branch", "mosaic"} & {v for v in params.values() if isinstance(v, str)} and not (shutil.which("node") or shutil.which("nodejs")):
        pytest.skip("needs Node.js")
