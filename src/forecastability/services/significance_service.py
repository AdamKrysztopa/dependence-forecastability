"""Surrogate-based significance band computation for generic scorers."""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from typing import cast

import numpy as np

from forecastability.domain.results.significance_correction import SignificanceCorrection
from forecastability.metrics import _scale_series
from forecastability.metrics.scorers import DependenceScorer, ScorerInfo
from forecastability.services.diagnostics.predictive_information_gain import (
    compute_predictive_information_gain_curve,
)
from forecastability.services.diagnostics.surrogates import (
    bands_from_surrogates,
    map_in_workers,
    phase_surrogates,
)
from forecastability.services.partial_curve_service import (
    _compute_partial_curve_prescaled,
)
from forecastability.services.raw_curve_service import (
    _compute_raw_curve_prescaled,
    _resolve_lag_range,
)

_MIN_SIGNIFICANCE_SURROGATES = 99


def _validate_significance_surrogate_count(n_surrogates: int) -> None:
    if n_surrogates < _MIN_SIGNIFICANCE_SURROGATES:
        raise ValueError("n_surrogates must be >= 99")


def _validate_n_jobs(n_jobs: int) -> None:
    if n_jobs != -1 and n_jobs < 1:
        raise ValueError("n_jobs must be -1 or >= 1")


def _runs_in_a_worker(scorer: DependenceScorer) -> bool:
    """Whether a worker process is sure to score like this process.

    A worker imports the scorer's module afresh. A caller's module may not be
    importable there, or may hold state set at run time, so only this package's
    module-level functions qualify.
    """
    module = getattr(scorer, "__module__", None) or ""
    name = getattr(scorer, "__qualname__", "<locals>")
    return module.startswith("forecastability.") and "<locals>" not in name


def _score_curve(
    item: tuple[np.ndarray, int],
    *,
    scaled_exog: np.ndarray | None,
    which: str,
    max_lag: int,
    scorer: DependenceScorer,
    min_pairs: int,
    lag_range: tuple[int, int] | None,
) -> np.ndarray:
    """Score one ``(target, seed)`` pair; module-level so workers can unpickle it."""
    target, seed = item
    scaled_target = _scale_series(target)
    predictor = scaled_exog if scaled_exog is not None else scaled_target
    if which == "raw":
        return _compute_raw_curve_prescaled(
            scaled_target,
            predictor,
            max_lag,
            scorer,
            min_pairs=min_pairs,
            random_state=seed,
            lag_range=lag_range,
        )
    return _compute_partial_curve_prescaled(
        scaled_target,
        predictor,
        max_lag,
        scorer,
        exog_present=scaled_exog is not None,
        min_pairs=min_pairs,
        random_state=seed,
        lag_range=lag_range,
    )


def compute_significance_bands_generic(
    series: np.ndarray,
    n_surrogates: int,
    random_state: int,
    max_lag: int,
    info: ScorerInfo,
    which: str,
    *,
    exog: np.ndarray | None = None,
    min_pairs: int,
    n_jobs: int,
    lag_range: tuple[int, int] | None = None,
    alpha: float = 0.05,
    correction: SignificanceCorrection = "none",
    one_sided: bool = False,
) -> tuple[np.ndarray, np.ndarray]:
    """Compute surrogate significance bands for any scorer.

    This package's own nonlinear scorers run in worker processes, because threads
    give kNN scorers no speed-up. Cheap scorers and custom scorers use threads.

    Args:
        series: Cached time series (target).
        n_surrogates: Number of phase-randomised surrogates.
        random_state: Base random seed.
        max_lag: Number of lags to evaluate.
        info: Scorer metadata from the registry.
        which: ``"raw"`` or ``"partial"``.
        exog: Optional cached exogenous series.
        min_pairs: Minimum sample pairs per horizon.
        n_jobs: Workers.  ``-1`` = all CPUs.  ``1`` = serial.
        lag_range: Optional inclusive lag bounds passed to curve computation.
            ``None`` preserves legacy ``1..max_lag`` behavior. Use
            ``(0, max_lag)`` to include a lag-0 surrogate band.
        alpha: Level of the band; the upper tail is ``alpha / 2``.
        correction: Multiplicity correction across the evaluated lags. Lags it
            rejects get an upper band of ``+inf``.
        one_sided: Give the upper tail the whole of ``alpha``.

    Returns:
        ``(lower_band, upper_band)`` arrays aligned to the evaluated lag range.
    """
    if which not in {"raw", "partial"}:
        raise ValueError(f"which must be 'raw' or 'partial', got {which!r}")
    if max_lag < 0:
        raise ValueError(f"max_lag must be >= 0, got {max_lag}")
    if min_pairs < 1:
        raise ValueError(f"min_pairs must be >= 1, got {min_pairs}")
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must be in (0, 1)")
    _validate_n_jobs(n_jobs)
    if exog is not None and exog.shape != series.shape:
        raise ValueError("exog must match series shape for significance bands")
    _validate_significance_surrogate_count(n_surrogates)
    lag_start, lag_end = _resolve_lag_range(max_lag=max_lag, lag_range=lag_range)
    curve_size = max(lag_end - lag_start + 1, 0)

    surr = phase_surrogates(series, n_surrogates=n_surrogates, random_state=random_state)
    bivariate_scorer = cast(DependenceScorer, info.scorer)
    curve = partial(
        _score_curve,
        # Scaled once per band call; every surrogate target is scaled on its own.
        scaled_exog=_scale_series(exog) if exog is not None else None,
        which=which,
        max_lag=max_lag,
        scorer=bivariate_scorer,
        min_pairs=min_pairs,
        lag_range=lag_range,
    )
    items = [(surr[idx], random_state + idx + 1) for idx in range(n_surrogates)]
    if n_jobs == 1 or (info.family == "nonlinear" and _runs_in_a_worker(bivariate_scorer)):
        rows = map_in_workers(curve, items, n_jobs=n_jobs)
    else:
        # Cheap scorers do not repay the start of a worker.
        n_workers = (os.cpu_count() or 1) if n_jobs == -1 else n_jobs
        with ThreadPoolExecutor(max_workers=min(n_workers, n_surrogates)) as pool:
            rows = list(pool.map(curve, items))
    result = np.vstack(rows).reshape(n_surrogates, curve_size)

    return bands_from_surrogates(
        result,
        alpha=alpha,
        correction=correction,
        observed=lambda: curve((series, random_state)),
        one_sided=one_sided,
    )


def compute_significance_bands_transfer_entropy(
    series: np.ndarray,
    n_surrogates: int,
    random_state: int,
    max_lag: int,
    *,
    source: np.ndarray | None = None,
    min_pairs: int,
    n_jobs: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Compute surrogate significance bands for directional transfer entropy.

    The TE curve is evaluated directly at each lag on full source/target
    series (or surrogate targets), preserving lag semantics:

    ``TE(X -> Y | lag=h) = I(Y_t ; X_{t-h} | Y_{t-1}, ..., Y_{t-h+1})``.

    Args:
        series: Target series ``Y``.
        n_surrogates: Number of phase-randomized surrogates.
        random_state: Base random seed.
        max_lag: Maximum lag to evaluate.
        source: Optional source series ``X``. When ``None``, uses each
            surrogate as both source and target (auto-TE setting).
        min_pairs: Minimum aligned pairs per lag.
        n_jobs: Thread-pool workers. ``-1`` = all CPUs. ``1`` = serial.

    Returns:
        ``(lower_band, upper_band)`` arrays of shape ``(max_lag,)``.
    """
    if max_lag < 1:
        raise ValueError(f"max_lag must be >= 1, got {max_lag}")
    if min_pairs < 1:
        raise ValueError(f"min_pairs must be >= 1, got {min_pairs}")
    _validate_n_jobs(n_jobs)
    if source is not None and source.shape != series.shape:
        raise ValueError("source must match target shape for TE significance bands")
    _validate_significance_surrogate_count(n_surrogates)

    surr = phase_surrogates(series, n_surrogates=n_surrogates, random_state=random_state)
    n_workers = (os.cpu_count() or 1) if n_jobs == -1 else n_jobs

    def _eval(idx: int) -> np.ndarray:
        seed = random_state + idx + 1
        surrogate_target = surr[idx]
        surrogate_source = source if source is not None else surrogate_target
        return compute_predictive_information_gain_curve(
            surrogate_source,
            surrogate_target,
            max_lag=max_lag,
            min_pairs=min_pairs,
            random_state=seed,
        )

    n_surr = surr.shape[0]
    result = np.empty((n_surr, max_lag), dtype=float)
    if n_workers == 1:
        for i in range(n_surr):
            result[i] = _eval(i)
    else:
        with ThreadPoolExecutor(max_workers=min(n_workers, n_surr)) as pool:
            for i, row in enumerate(pool.map(_eval, range(n_surr))):
                result[i] = row

    lower = np.percentile(result, 2.5, axis=0)
    upper = np.percentile(result, 97.5, axis=0)
    return lower, upper
