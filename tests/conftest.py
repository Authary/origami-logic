import shutil

import pytest

from origami_logic.models import MODELS, get_model

NODE = shutil.which("node") or shutil.which("nodejs")


@pytest.fixture(autouse=True)
def _models_in_javascript_need_node(request):
    """Skip the tests of the models written in JavaScript where there is nothing to run it."""
    params = getattr(getattr(request.node, "callspec", None), "params", {})
    names = [v for v in params.values() if isinstance(v, str) and v in MODELS]
    names += [m.name for m in [getattr(request.module, "model", None)] if hasattr(m, "name")]
    if not NODE and any(get_model(name).in_javascript for name in names):
        pytest.skip("needs Node.js")
