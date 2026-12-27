"""Significance contract of ``run_triage``."""

from __future__ import annotations

import warnings

import numpy as np
import pytest

from forecastability import TriageRequest, TriageResult, generate_ar1, run_triage
from forecastability.domain.results.significance_correction import SignificanceCorrection
from forecastability.metrics.metrics import compute_ami
from forecastability.services.diagnostics.surrogates import (
    bands_from_surrogates,
    compute_significance_bands,
    phase_surrogates,
)

V0_5_1_UPPER = [
    0.3498341010682012,
    0.18344959348757753,
    0.14930211094589166,
    0.11279144407771273,
    0.08962651738005277,
    0.0702545765831165,
]


def _triage(
    series: np.ndarray, correction: SignificanceCorrection = "none", **kwargs: object
) -> TriageResult:
    request = TriageRequest.model_validate(
        {
            "series": series,
            "max_lag": 8,
            "n_surrogates": 99,
            "significance_correction": correction,
            **kwargs,
        }
    )
    return run_triage(request)


def test_default_matches_v0_5_1() -> None:
    """The default band matches the v0.5.1 tag, and the default is the per-lag test.

    The band was recorded on macOS arm64. A KSG estimate steps with neighbour counts,
    so Linux x86-64 reproduces it to 0.7%, not bit for bit.
    """
    series = generate_ar1(n_samples=400, phi=0.8, random_state=1)
    _, upper = compute_significance_bands(series, metric_name="ami", max_lag=6)
    np.testing.assert_allclose(upper, V0_5_1_UPPER, rtol=2e-2)
    default, per_lag = _triage(series), _triage(series, "none")
    assert default.analyze_result is not None
    assert per_lag.analyze_result is not None
    assert (
        default.analyze_result.sig_raw_lags.tolist() == per_lag.analyze_result.sig_raw_lags.tolist()
    )


def test_provenance_describes_the_decision() -> None:
    series = generate_ar1(n_samples=300, phi=0.8, random_state=1)
    per_lag = _triage(series).significance
    assert per_lag is not None
    assert (per_lag.correction, per_lag.error_rate) == ("none", "per_lag")
    assert per_lag.upper_tail_rate == pytest.approx(0.025)
    family = _triage(series, "romano_wolf").significance
    assert family is not None
    assert (family.error_rate, family.upper_tail_rate) == ("family_wise", 0.05)
    assert family.min_attainable_p == pytest.approx(0.01)


def test_provenance_absent_without_surrogates() -> None:
    result = _triage(generate_ar1(n_samples=120, random_state=1))
    assert result.significance is None
    assert result.forecastability_profile is not None
    assert result.forecastability_profile.significant_horizons is None


@pytest.mark.parametrize("seed", range(4))
def test_significant_sets_are_nested(seed: int) -> None:
    series = generate_ar1(n_samples=300, phi=0.2 + 0.2 * seed, random_state=seed)
    plain = _triage(series).forecastability_profile
    corrected = _triage(series, "romano_wolf").forecastability_profile
    assert plain is not None and corrected is not None
    assert plain.significant_horizons is not None and corrected.significant_horizons is not None
    assert set(corrected.significant_horizons) <= set(plain.significant_horizons)
    assert set(plain.significant_horizons) <= set(plain.informative_horizons)


def test_correction_reaches_the_exogenous_route() -> None:
    rng = np.random.default_rng(5)
    target, driver = rng.normal(size=(2, 300))
    plain = _triage(target, exog=driver, goal="exogenous", max_lag=20)
    corrected = _triage(target, "romano_wolf", exog=driver, goal="exogenous", max_lag=20)
    assert plain.analyze_result is not None and corrected.analyze_result is not None
    assert set(corrected.analyze_result.sig_raw_lags) <= set(plain.analyze_result.sig_raw_lags)
    assert corrected.significance is not None
    assert corrected.significance.error_rate == "family_wise"


def _false_positives(seed: int) -> tuple[float, bool]:
    series = np.random.default_rng(seed).normal(size=200)
    observed = compute_ami(series, 10)
    matrix = np.vstack([compute_ami(row, 10) for row in phase_surrogates(series, n_surrogates=99)])
    per_lag, family = (
        observed
        > bands_from_surrogates(
            matrix, alpha=0.05, correction=correction, observed=lambda: observed
        )[1]
        for correction in ("none", "romano_wolf")
    )
    return float(per_lag.mean()), bool(family.any())


@pytest.mark.slow
def test_white_noise_error_rates() -> None:
    """Per-lag upper tail is alpha / 2; Romano-Wolf holds the family-wise rate at alpha."""
    from joblib import Parallel, delayed

    n_series = 300
    outcomes = Parallel(n_jobs=4)(delayed(_false_positives)(seed) for seed in range(n_series))
    per_lag = np.mean([rate for rate, _ in outcomes])
    family_wise = np.mean([flagged for _, flagged in outcomes])
    assert 0.015 <= per_lag <= 0.045
    assert family_wise <= 0.05 + 3.0 * np.sqrt(0.05 * 0.95 / n_series)
    assert family_wise >= 0.01


def test_false_discovery_rules_warn_when_surrogates_cannot_resolve_one_lag() -> None:
    rng = np.random.default_rng(0)
    matrix = rng.normal(size=(99, 24))
    observed = np.zeros(24)
    observed[11] = 50.0

    def flagged(correction: SignificanceCorrection, surrogates: np.ndarray) -> list[int]:
        _, upper = bands_from_surrogates(
            surrogates, alpha=0.05, correction=correction, observed=lambda: observed
        )
        return np.flatnonzero(observed > upper).tolist()

    with pytest.warns(UserWarning, match="at least 479 surrogates"):
        assert flagged("bh", matrix) == []
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert flagged("bh", rng.normal(size=(479, 24))) == [11]
        assert flagged("romano_wolf", matrix) == [11]
