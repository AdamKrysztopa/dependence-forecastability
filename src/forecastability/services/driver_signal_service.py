"""Surrogate test of a driver's cross-AMI with the target."""

from __future__ import annotations

from dataclasses import dataclass
from functools import partial

import numpy as np

from forecastability.metrics import _scale_series
from forecastability.metrics.scorers import default_registry
from forecastability.services.diagnostics.surrogates import map_in_workers, phase_surrogates
from forecastability.services.significance_correction_service import (
    CorrectionMode,
    SignificanceCorrectionService,
)
from forecastability.services.significance_service import _score_curve

_MIN_PAIRS = 30


@dataclass(frozen=True)
class DriverSignal:
    """Decisions per tested lag; both arrays follow the order of the lags."""

    significant: np.ndarray
    """Whether the cross-AMI stands above the null."""
    noise_level: np.ndarray
    """Cross-AMI that the surrogates exceed with probability alpha."""


def detect_driver_signal(
    target: np.ndarray,
    driver: np.ndarray,
    *,
    lags: tuple[int, ...],
    n_surrogates: int,
    alpha: float,
    correction: CorrectionMode,
    random_state: int,
    n_jobs: int = 1,
) -> DriverSignal:
    """Test one driver at consecutive *lags* against phase surrogates of the target.

    ``"romano_wolf"`` holds *alpha* over all the lags, and the noise level is then
    that of the largest surrogate value over the lags. ``"none"`` judges each lag
    alone.
    """
    curve = partial(
        _score_curve,
        scaled_exog=_scale_series(driver),
        which="raw",
        max_lag=lags[-1],
        scorer=default_registry().get("mi").scorer,
        min_pairs=_MIN_PAIRS,
        lag_range=(lags[0], lags[-1]),
    )
    surrogates = phase_surrogates(target, n_surrogates=n_surrogates, random_state=random_state)
    items = [(row, random_state + i + 1) for i, row in enumerate(surrogates)]
    null = np.stack(map_in_workers(curve, items, n_jobs=n_jobs))
    decision = SignificanceCorrectionService(correction=correction, alpha=alpha).correct(
        null, curve((target, random_state))
    )
    noise = null
    if correction != "none":
        noise = np.repeat(null.max(axis=1, keepdims=True), len(lags), axis=1)
    exceedances = int(alpha * (n_surrogates + 1) + 1e-9) - 1
    return DriverSignal(
        significant=decision.corrected_mask,
        noise_level=np.sort(noise, axis=0)[::-1][exceedances],
    )


__all__ = ["DriverSignal", "detect_driver_signal"]
