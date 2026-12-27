"""One-call screen of candidate drivers for a forecast horizon."""

from __future__ import annotations

from typing import Literal

import numpy as np

from forecastability.domain.models.demand_pattern import DemandPatternReport
from forecastability.domain.results.input_screen import (
    DriverLagEvidence,
    DriverScreenRow,
    InputScreenResult,
    ScreenCaution,
)
from forecastability.domain.results.significance_correction import (
    SignificanceProvenance,
    SurrogateBandConfig,
)
from forecastability.domain.value_objects.availability import DriverAvailability
from forecastability.domain.value_objects.types import CovariantSummaryRow
from forecastability.domain.value_objects.validation import validate_time_series
from forecastability.services.availability_service import partition_lags, require_availability
from forecastability.services.demand_pattern_service import classify_demand_pattern
from forecastability.services.screen_verdict_service import (
    RETENTION_FLOOR,
    RETENTION_HOLD,
    decide_verdict,
)
from forecastability.use_cases.run_covariant_analysis import run_covariant_analysis

# cross-pAMI returns 0 below 50 aligned pairs, which would read as "redundant".
_MIN_PAIRS = 50
# Below 10 pairs per removed lag the regression also fits the driver's own signal:
# at 3 pairs a driver with nothing in common with the target's history kept 20-60%.
_PAIRS_PER_REMOVED_LAG = 10


def run_input_screen(
    target: np.ndarray,
    drivers: dict[str, np.ndarray],
    *,
    horizon: int,
    availability: dict[str, DriverAvailability],
    max_lag: int = 40,
    n_surrogates: int = 99,
    alpha: float = 0.01,
    significance_correction: Literal["romano_wolf", "none"] = "romano_wolf",
    random_state: int = 42,
    n_jobs: int = 1,
) -> InputScreenResult:
    """Decide which candidate drivers a model for *horizon* should see, and why.

    For each driver the screen keeps the lags that are known when the forecast is
    made, tests their cross-AMI against phase-randomised targets, and measures how
    much of the peak signal is left after the target's own history. It establishes
    availability, association, and redundancy. It does not establish cause, and it
    is not a back-test.

    The test assumes stationary series: remove trends first, or two unrelated
    trending series look related. In a rolling-origin evaluation, pass the training
    window only.

    Args:
        target: One-dimensional target series.
        drivers: Driver name to series; each is aligned with the target by the
            period its values describe, not by when they were published.
        horizon: Forecast horizon in periods.
        availability: When each driver becomes known. Every driver needs an entry.
        max_lag: Largest lag to test. The target needs ``max_lag + 51`` values, and
            about ``11 * max_lag`` for retention to be measurable at every lag.
        n_surrogates: Phase-randomised targets per driver; at least 99.
        alpha: Error rate of the significance decision, one-sided. It must be at
            least ``1 / (n_surrogates + 1)``.
        significance_correction: ``"romano_wolf"`` holds *alpha* over all legal lags
            of a driver. ``"none"`` tests each lag alone, so a driver without any
            signal passes far more often than *alpha*.
        random_state: Seed. A verdict does not depend on which other drivers are
            screened with it.
        n_jobs: Worker processes; ``-1`` uses all CPUs. Results do not depend on it.

    Returns:
        One verdict per driver, with its evidence.

    Raises:
        ValueError: If the inputs, the availability mapping, or the surrogate
            settings are invalid.
    """
    if horizon < 1:
        raise ValueError(f"horizon must be >= 1, got {horizon}")
    if not drivers:
        raise ValueError("drivers must contain at least one candidate series")
    if significance_correction not in {"romano_wolf", "none"}:
        raise ValueError(
            "significance_correction must be 'romano_wolf' or 'none', "
            f"got {significance_correction!r}"
        )
    if n_surrogates < 99:
        raise ValueError(f"n_surrogates must be >= 99, got {n_surrogates}")
    if not 1.0 / (n_surrogates + 1) <= alpha < 1.0:
        raise ValueError(
            f"alpha must be in [1 / (n_surrogates + 1), 1), got alpha={alpha} "
            f"with n_surrogates={n_surrogates}"
        )
    if n_jobs != -1 and n_jobs < 1:
        raise ValueError("n_jobs must be -1 or >= 1")
    require_availability(drivers, availability)
    needed = max_lag + _MIN_PAIRS + 1
    if np.size(target) < needed:
        raise ValueError(
            f"target needs at least {needed} values for max_lag={max_lag}, got {np.size(target)}"
        )
    validated_target = validate_time_series(target, min_length=needed)
    demand_pattern = classify_demand_pattern(validated_target)

    rows = tuple(
        _screen_driver(
            validated_target,
            name,
            series,
            availability=availability[name],
            horizon=horizon,
            max_lag=max_lag,
            n_surrogates=n_surrogates,
            alpha=alpha,
            correction=significance_correction,
            random_state=random_state,
            n_jobs=n_jobs,
            demand_pattern=demand_pattern,
        )
        for name, series in drivers.items()
    )
    return InputScreenResult(
        horizon=horizon,
        max_lag=max_lag,
        n_observations=int(validated_target.size),
        rows=rows,
        demand_pattern=demand_pattern,
        significance=SignificanceProvenance.for_run(
            correction=significance_correction,
            alpha=alpha,
            n_surrogates=n_surrogates,
            estimator="ksg1_sklearn",
            one_sided=True,
        ),
        retention_hold=RETENTION_HOLD,
        retention_floor=RETENTION_FLOOR,
        random_state=random_state,
    )


def _screen_driver(
    target: np.ndarray,
    name: str,
    series: np.ndarray,
    *,
    availability: DriverAvailability,
    horizon: int,
    max_lag: int,
    n_surrogates: int,
    alpha: float,
    correction: Literal["romano_wolf", "none"],
    random_state: int,
    n_jobs: int,
    demand_pattern: DemandPatternReport,
) -> DriverScreenRow:
    legal_lags, blocked_lags = partition_lags(availability, horizon=horizon, max_lag=max_lag)
    # One call per driver: the bundle seeds by position, so screening drivers
    # together would let one candidate change another's verdict.
    bundle = run_covariant_analysis(
        target,
        {name: series},
        max_lag=max_lag,
        methods=["cross_ami", "cross_pami"],
        n_surrogates=n_surrogates,
        random_state=random_state,
        significance_mode="phase" if legal_lags else "none",
        n_jobs_significance=n_jobs,
        significance_band=SurrogateBandConfig(
            alpha=alpha,
            correction=correction,
            one_sided=True,
            min_lag=legal_lags[0] if legal_lags else None,
        ),
        include_lag_zero=availability.role == "known_future",
    )
    evidence = tuple(
        _lag_evidence(row, legal=row.lag in legal_lags)
        for row in sorted(bundle.summary_table, key=lambda row: row.lag)
    )
    legal = [item for item in evidence if item.legal]
    significant_lags = tuple(item.lag for item in legal if item.significant)
    peak = max(legal, key=lambda item: (item.cross_ami, -item.lag), default=None)
    n_observations = int(target.size)
    retention = _retention(peak, n_observations)

    verdict, reason = decide_verdict(
        role=availability.role,
        has_legal_lag=bool(legal_lags),
        significant=bool(significant_lags),
        retention=retention,
        intermittent_target=demand_pattern.is_intermittent,
    )
    cautions: list[ScreenCaution] = []
    if retention is not None and retention > 1.0:
        cautions.append("retention_above_one")
    if retention is not None and horizon > 1 and availability.role != "known_future":
        cautions.append("conditioning_spans_forecast_gap")
    # One lag past the true effect, the target's history already carries the driver,
    # so a peak displaced by noise can make a genuine driver look redundant.
    if reason in {"weak_beyond_target_history", "redundant_with_target_history"} and any(
        (_retention(item, n_observations) or 0.0) >= RETENTION_HOLD
        for item in legal
        if item.significant
    ):
        cautions.append("retained_at_another_lag")
    if reason == "target_history_not_conditioned" and peak is not None and peak.lag > 1:
        cautions.append("few_observations_per_lag")

    return DriverScreenRow(
        driver=name,
        availability=availability,
        horizon=horizon,
        legal_lags=legal_lags,
        blocked_lags=blocked_lags,
        significant_lags=significant_lags,
        peak_lag=peak.lag if peak else None,
        cross_ami=peak.cross_ami if peak else None,
        cross_pami=peak.cross_pami if peak else None,
        retention=retention,
        verdict=verdict,
        reason=reason,
        cautions=tuple(cautions),
        evidence=evidence,
    )


def _lag_evidence(row: CovariantSummaryRow, *, legal: bool) -> DriverLagEvidence:
    if row.cross_ami is None or row.cross_pami is None:
        raise RuntimeError(f"covariant analysis returned no evidence for lag {row.lag}")
    return DriverLagEvidence(
        lag=row.lag,
        legal=legal,
        cross_ami=row.cross_ami,
        cross_pami=row.cross_pami,
        significant=row.significance == "above_band" if legal else None,
    )


def _retention(peak: DriverLagEvidence | None, n_observations: int) -> float | None:
    # At lags 0 and 1 there is no intermediate target value to remove, so
    # cross-pAMI equals cross-AMI and a ratio of 1 would carry no information.
    if peak is None or peak.lag <= 1 or peak.cross_ami <= 0.0:
        return None
    if n_observations - peak.lag < _PAIRS_PER_REMOVED_LAG * (peak.lag - 1):
        return None
    return peak.cross_pami / peak.cross_ami


__all__ = ["run_input_screen"]
