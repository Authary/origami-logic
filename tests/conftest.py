import shutil

import pytest


@pytest.fixture(autouse=True)
def _branch_needs_node(request):
    """Skip the tests of the model written in JavaScript where there is nothing to run it."""
    params = getattr(getattr(request.node, "callspec", None), "params", {})
    if "branch" in params.values() and not (shutil.which("node") or shutil.which("nodejs")):
        pytest.skip("needs Node.js")
