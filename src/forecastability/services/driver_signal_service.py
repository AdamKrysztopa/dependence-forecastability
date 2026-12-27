"""Joint surrogate test of a driver against a target and the target's innovations."""

from __future__ import annotations

from dataclasses import dataclass
from functools import partial

import numpy as np

from forecastability.metrics import _scale_series
from forecastability.metrics.scorers import DependenceScorer, default_registry
from forecastability.services.diagnostics.surrogates import map_in_workers, phase_surrogates
from forecastability.services.raw_curve_service import _compute_raw_curve_prescaled
from forecastability.services.significance_correction_service import (
    CorrectionMode,
    SignificanceCorrectionService,
)

_MIN_PAIRS = 30


@dataclass(frozen=True)
class DriverSignal:
    """Decisions per tested lag; every array follows the order of the lags."""

    significant_cross_ami: np.ndarray
    """Whether the cross-AMI with the target stands above the null."""
    innovation_ami: np.ndarray | None
    """Cross-AMI with the target's innovations; ``None`` when too few values remain."""
    significant_innovation: np.ndarray
    """Whether the cross-AMI with the innovations stands above the null."""
    noise_level: np.ndarray
    """Cross-AMI that the surrogates exceed with probability alpha."""


def detect_driver_signal(
    target: np.ndarray,
    driver: np.ndarray,
    *,
    lags: tuple[int, ...],
    horizon: int,
    max_lag: int,
    n_surrogates: int,
    alpha: float,
    correction: CorrectionMode,
    random_state: int,
    n_jobs: int = 1,
) -> DriverSignal:
    """Test one driver at consecutive *lags*, before and after the target's known history.

    The innovations are the residual of the target on an intercept and its values at
    lags ``horizon .. horizon + p - 1``, with ``p = min(max_lag, n // 20)``. A driver
    whose effect is small next to the target's own memory is visible only there.

    Both sets of statistics come from the same phase surrogates of the target, and
    the regression is refitted on each one. ``"romano_wolf"`` steps down over the two
    sets together, so *alpha* holds for the driver as a whole.
    """
    order = min(max_lag, max(1, target.size // 20))
    curves = partial(
        _signal_curves,
        scaled_driver=_scale_series(driver),
        lags=lags,
        horizon=horizon,
        order=order,
        scorer=default_registry().get("mi").scorer,
    )
    surrogates = phase_surrogates(target, n_surrogates=n_surrogates, random_state=random_state)
    items = [(row, random_state + i + 1) for i, row in enumerate(surrogates)]
    null = np.stack(map_in_workers(curves, items, n_jobs=n_jobs))
    observed = curves((target, random_state))

    correct = SignificanceCorrectionService(correction=correction, alpha=alpha).correct
    if correction == "none":
        masks = [
            correct(null[:, family], observed[family]).corrected_mask
            for family in range(len(observed))
        ]
        noise = null[:, 0]
    else:
        # The observed maximum belongs to the scale: without it the observed curve
        # would be standardised differently from the surrogates it is ranked with.
        maxima = np.vstack([observed.max(axis=1), null.max(axis=2)])
        spread = maxima.std(axis=0)
        centre, scale = maxima.mean(axis=0), np.where(spread > 0.0, spread, 1.0)
        joint = correct(
            ((null - centre[:, None]) / scale[:, None]).reshape(n_surrogates, -1),
            ((observed - centre[:, None]) / scale[:, None]).ravel(),
        )
        masks = list(joint.corrected_mask.reshape(observed.shape))
        noise = np.repeat(null[:, 0].max(axis=1, keepdims=True), len(lags), axis=1)

    has_innovations = len(observed) == 2
    exceedances = int(alpha * (n_surrogates + 1) + 1e-9) - 1
    return DriverSignal(
        significant_cross_ami=masks[0],
        innovation_ami=observed[1] if has_innovations else None,
        significant_innovation=masks[1] if has_innovations else np.zeros(len(lags), dtype=bool),
        noise_level=np.sort(noise, axis=0)[::-1][exceedances],
    )


def _signal_curves(
    item: tuple[np.ndarray, int],
    *,
    scaled_driver: np.ndarray,
    lags: tuple[int, ...],
    horizon: int,
    order: int,
    scorer: DependenceScorer,
) -> np.ndarray:
    """Score one ``(target, seed)`` pair; module-level so workers can unpickle it."""
    target, seed = item
    score = partial(
        _compute_raw_curve_prescaled,
        max_lag=lags[-1],
        scorer=scorer,
        min_pairs=_MIN_PAIRS,
        random_state=seed,
        lag_range=(lags[0], lags[-1]),
    )
    curves = [score(_scale_series(target), scaled_driver)]
    # The first value with a full history is at `start`; dropping only what the
    # smallest lag does not drop anyway keeps every usable pair.
    start = horizon + order - 1
    offset = max(start - lags[0], 0)
    if target.size - offset - lags[-1] >= _MIN_PAIRS:
        innovations = np.zeros(target.size)
        innovations[start:] = _scale_series(_innovations(target, horizon=horizon, order=order))
        curves.append(score(innovations[offset:], scaled_driver[offset:]))
    return np.stack(curves)


def _innovations(target: np.ndarray, *, horizon: int, order: int) -> np.ndarray:
    start = horizon + order - 1
    history = np.column_stack(
        [np.ones(target.size - start)]
        + [target[start - lag : target.size - lag] for lag in range(horizon, horizon + order)]
    )
    coefficients, *_ = np.linalg.lstsq(history, target[start:], rcond=None)
    return target[start:] - history @ coefficients


__all__ = ["DriverSignal", "detect_driver_signal"]
