"""Demand classification and what the readiness gate and router do with it."""

from __future__ import annotations

from importlib import import_module

import numpy as np
import pytest

from forecastability import TriageRequest, classify_demand_pattern
from forecastability.domain.models.readiness import assess_readiness
from forecastability.domain.models.router import plan_method
from forecastability.use_cases import run_forecastability_fingerprint


def _demand(*, every: int, sizes: list[float], n: int = 240) -> np.ndarray:
    """Demand in one of *every* periods, cycling through *sizes*."""
    series = np.zeros(n)
    occurrences = np.arange(0, n, every)
    series[occurrences] = np.resize(sizes, occurrences.size)
    return series


def _mostly_active(sizes: list[float]) -> np.ndarray:
    series = np.resize(np.array(sizes, dtype=float), 240)
    series[::10] = 0.0
    return series


STEADY = [9.0, 10.0, 11.0]
SPIKY = [1.0, 1.0, 1.0, 20.0]


@pytest.mark.parametrize(
    ("series", "pattern"),
    [
        (_mostly_active(STEADY), "smooth"),
        (_mostly_active(SPIKY), "erratic"),
        (_demand(every=3, sizes=STEADY), "intermittent"),
        (_demand(every=3, sizes=SPIKY), "lumpy"),
        (np.arange(1.0, 100.0), "not_applicable"),
        (np.sin(np.arange(100.0)), "not_applicable"),
        (np.eye(1, 50)[0], "not_applicable"),
    ],
)
def test_classes(series: np.ndarray, pattern: str) -> None:
    assert classify_demand_pattern(series).pattern == pattern


def test_statistics_match_their_definitions() -> None:
    report = classify_demand_pattern(np.array([0.0, 2.0, 0.0, 4.0, 0.0, 6.0]))
    assert report.average_demand_interval == 2.0
    assert report.cv_squared == pytest.approx((2.0 / 4.0) ** 2)
    assert report.zero_share == 0.5


def test_statistics_are_absent_when_undefined() -> None:
    signed = classify_demand_pattern(np.array([-1.0, 0.0, 2.0]))
    assert signed.average_demand_interval is None and signed.cv_squared is None


def test_cutoffs_belong_to_the_upper_class() -> None:
    series = np.zeros(132)
    series[:100] = np.resize(STEADY, 100)
    report = classify_demand_pattern(series)
    assert report.average_demand_interval == pytest.approx(1.32)
    assert report.pattern == "intermittent"


@pytest.mark.parametrize(
    ("series", "warns"),
    [
        (_demand(every=3, sizes=STEADY), True),
        (_demand(every=3, sizes=SPIKY), True),
        (_mostly_active(STEADY), False),
        (_mostly_active(SPIKY), False),
    ],
)
def test_readiness_and_plan_warn_for_intermittent_and_lumpy(
    series: np.ndarray, warns: bool
) -> None:
    request = TriageRequest(series=series, max_lag=10)
    readiness = assess_readiness(request)
    assert ("DEMAND_PATTERN" in {warning.code for warning in readiness.warnings}) is warns
    plan = plan_method(request, readiness)
    assert any("intermittent" in item for item in plan.assumptions) is warns


def test_routing_adds_a_caution_without_changing_confidence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rng = np.random.default_rng(3)
    series = np.where(rng.random(400) < 0.4, rng.integers(5, 9, size=400), 0).astype(float)
    flagged = run_forecastability_fingerprint(series, target_name="parts", max_lag=8)
    assert "intermittent_demand" in flagged.recommendation.caution_flags

    # The package attribute of this name is the function, so the module needs its full path.
    module = import_module("forecastability.use_cases.run_forecastability_fingerprint")
    monkeypatch.setattr(module, "classify_demand_pattern", lambda _series: None)
    plain = run_forecastability_fingerprint(series, target_name="parts", max_lag=8)
    assert "intermittent_demand" not in plain.recommendation.caution_flags
    assert plain.recommendation.confidence_label == flagged.recommendation.confidence_label
    assert plain.recommendation.primary_families == flagged.recommendation.primary_families
