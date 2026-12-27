"""One estimator serves the observed curve and every surrogate."""

from __future__ import annotations

import numpy as np
import pytest

from forecastability.metrics.metrics import compute_ami, resolve_ami_estimator
from forecastability.services.diagnostics.surrogates import (
    compute_significance_bands,
    phase_surrogates,
)


@pytest.fixture
def tie_heavy_series() -> np.ndarray:
    return np.random.default_rng(7).poisson(0.6, size=400).astype(float)


@pytest.mark.filterwarnings("ignore:compute_ami. series has only")
def test_tie_heavy_null_uses_the_observed_estimator(tie_heavy_series: np.ndarray) -> None:
    assert resolve_ami_estimator(tie_heavy_series) == "gcmi"
    surrogates = phase_surrogates(tie_heavy_series, n_surrogates=99, random_state=42)
    # The surrogates alone would resolve differently, which is the mismatch under test.
    assert {resolve_ami_estimator(row) for row in surrogates} == {"ksg2"}

    expected = np.vstack([compute_ami(row, 6, estimator="gcmi") for row in surrogates])
    lower, upper = compute_significance_bands(
        tie_heavy_series, metric_name="ami", max_lag=6, n_surrogates=99
    )
    assert np.array_equal(lower, np.percentile(expected, 2.5, axis=0))
    assert np.array_equal(upper, np.percentile(expected, 97.5, axis=0))


def test_continuous_series_keep_the_requested_estimator() -> None:
    series = np.random.default_rng(7).normal(size=400)
    assert resolve_ami_estimator(series) == "ksg2"
    assert resolve_ami_estimator(series, "ksg1_sklearn") == "ksg1_sklearn"
