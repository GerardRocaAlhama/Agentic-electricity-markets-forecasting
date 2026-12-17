"""Live registry: only native 15-min models (plus the naives) run live."""

import importlib.util

import pytest

from aem.models.registry import REFERENCE_MODEL, live_models

HAS_LGBM = importlib.util.find_spec("lightgbm") is not None


@pytest.mark.skipif(not HAS_LGBM, reason="lightgbm not installed (extra gbm)")
def test_live_models_are_the_native_qh_models_with_stable_names():
    names = [m.name for m in live_models()]
    assert names == ["naive_similar_day", "naive_d1", "naive_d7", "arx_prices_qh", "arx_qh",
                     "bayes_arx_qh", "lgbm_qh"]
    assert names[0] == REFERENCE_MODEL


def test_no_legacy_hourly_model_runs_live():
    """Building and running the live set never imports ``aem.legacy`` (fresh interpreter)."""
    import subprocess
    import sys

    code = ("import sys; from aem.models.registry import live_models; live_models(); "
            "import aem.evaluation.live, aem.evaluation.scoreboard; "
            "print(any(m.startswith('aem.legacy') for m in sys.modules))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         check=True).stdout.strip()
    assert out == "False"
