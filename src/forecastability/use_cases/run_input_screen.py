"""One-call screen of candidate drivers for a forecast horizon."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

import numpy as np

from forecastability.domain.models.demand_pattern import DemandPatternReport
from forecastability.domain.results.input_screen import (
    DriverLagEvidence,
    DriverScreenRow,
    InputScreenResult,
    ScreenCaution,
)
from forecastability.domain.results.significance_correction import SignificanceProvenance
from forecastability.domain.value_objects.availability import DriverAvailability
from forecastability.domain.value_objects.types import CovariantSummaryRow
from forecastability.domain.value_objects.validation import validate_time_series
from forecastability.services.availability_service import partition_lags, require_availability
from forecastability.services.demand_pattern_service import classify_demand_pattern
from forecastability.services.driver_signal_service import DriverSignal, detect_driver_signal
from forecastability.services.screen_verdict_service import (
    RETENTION_FLOOR,
    RETENTION_HOLD,
    check_history,
    decide_verdict,
)
from forecastability.services.tie_break_service import break_ties
from forecastability.services.trend_removal_service import remove_slow_trend, trend_window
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
    trend_removal: Literal["none", "trailing_mean"] = "none",
    random_state: int = 42,
    n_jobs: int = 1,
) -> InputScreenResult:
    """Decide which candidate drivers a model for *horizon* should see, and why.

    For each driver the screen keeps the lags that are known when the forecast is
    made and tests their cross-AMI against phase-randomised targets. A driver is
    cleared when any significant lag keeps its signal after the target's own
    history. The screen establishes availability, association, and redundancy. It
    does not establish cause, and it is not a back-test.

    The test assumes stationary series: two unrelated trending series look related
    unless ``trend_removal="trailing_mean"`` is set or the trends are removed first. In
    a rolling-origin evaluation, pass the training window only. This also holds for
    trend removal, because its choice between ratio and difference reads the whole
    column.

    If any target value repeats, as in counts or rounded data, the tests use a
    target with seeded noise of up to half the smallest gap between its values (at
    least 0.001 standard deviations), so usually plus or minus 0.5 for whole numbers;
    ``tie_break`` on the result records it. With trend removal on, this applies to the
    target after removal. Drivers never get noise, and the demand pattern always uses
    the target as given.

    Args:
        target: One-dimensional target series.
        drivers: Driver name to series; each is aligned with the target by the
            period its values describe, not by when they were published.
        horizon: Forecast horizon in periods.
        availability: When each driver becomes known. Every driver needs an entry.
        max_lag: Largest lag to test. The target needs ``max_lag + 51`` values, and
            about ``11 * max_lag`` for retention to be measurable at every lag. Trend
            removal needs ``max(2 * max_lag, 28) - 1`` more, which it drops.
        n_surrogates: Phase-randomised targets per driver; at least 99.
        alpha: Error rate of the significance decision, one-sided. It must be at
            least ``1 / (n_surrogates + 1)``.
        significance_correction: ``"romano_wolf"`` holds *alpha* over all legal lags
            of a driver. ``"none"`` tests each lag alone, so a driver without any
            signal passes far more often than *alpha*.
        trend_removal: ``"trailing_mean"`` compares each value with the mean of the
            latest ``max(2 * max_lag, 28)`` values, its own included, by ratio or by
            difference. Drivers with 12 or fewer distinct values keep their values.
            Weekly and yearly patterns stay. ``trend_removal`` on the result records it.
        random_state: Seed. A verdict does not depend on which other drivers are
            screened with it.
        n_jobs: Worker processes; ``-1`` uses all CPUs. Results do not depend on it.

    Returns:
        One verdict per driver, with its evidence.

    Raises:
        ValueError: If the inputs, the availability mapping, or the settings are
            invalid, if trend removal leaves nothing to test in a column, or if the
            repeated values of the target cannot be separated.
    """
    _require_valid_settings(
        horizon=horizon,
        n_surrogates=n_surrogates,
        alpha=alpha,
        significance_correction=significance_correction,
        trend_removal=trend_removal,
        n_jobs=n_jobs,
    )
    if not drivers:
        raise ValueError("drivers must contain at least one candidate series")
    require_availability(drivers, availability)
    removes_trend = trend_removal == "trailing_mean"
    needed = max_lag + _MIN_PAIRS + 1
    if removes_trend:
        needed += trend_window(max_lag) - 1
    if np.size(target) < needed:
        raise ValueError(
            f"target needs at least {needed} values for max_lag={max_lag} and "
            f"trend_removal={trend_removal!r}, got {np.size(target)}"
        )
    validated_target = validate_time_series(target, min_length=needed)
    # Classified before any preparation: jittered zeros would no longer count as zero demand.
    demand_pattern = classify_demand_pattern(validated_target)
    trend = remove_slow_trend(validated_target, drivers, max_lag=max_lag) if removes_trend else None
    prepared_target, tie_break = break_ties(
        trend.target if trend else validated_target, random_state=random_state
    )

    rows = tuple(
        _screen_driver(
            prepared_target,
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
        for name, series in (trend.drivers if trend else drivers).items()
    )
    return InputScreenResult(
        horizon=horizon,
        max_lag=max_lag,
        n_observations=int(prepared_target.size),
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
        tie_break=tie_break,
        trend_removal=trend.provenance if trend else None,
    )


def _require_valid_settings(
    *,
    horizon: int,
    n_surrogates: int,
    alpha: float,
    significance_correction: str,
    trend_removal: str,
    n_jobs: int,
) -> None:
    if horizon < 1:
        raise ValueError(f"horizon must be >= 1, got {horizon}")
    if significance_correction not in {"romano_wolf", "none"}:
        raise ValueError(
            "significance_correction must be 'romano_wolf' or 'none', "
            f"got {significance_correction!r}"
        )
    if trend_removal not in {"none", "trailing_mean"}:
        raise ValueError(f"trend_removal must be 'none' or 'trailing_mean', got {trend_removal!r}")
    if n_surrogates < 99:
        raise ValueError(f"n_surrogates must be >= 99, got {n_surrogates}")
    if not 1.0 / (n_surrogates + 1) <= alpha < 1.0:
        raise ValueError(
            f"alpha must be in [1 / (n_surrogates + 1), 1), got alpha={alpha} "
            f"with n_surrogates={n_surrogates}"
        )
    if n_jobs != -1 and n_jobs < 1:
        raise ValueError("n_jobs must be -1 or >= 1")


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
    bundle = run_covariant_analysis(
        target,
        {name: series},
        max_lag=max_lag,
        methods=["cross_ami", "cross_pami"],
        random_state=random_state,
        significance_mode="none",
        include_lag_zero=availability.role == "known_future",
    )
    # Every driver gets the same seed, so one candidate cannot change another's verdict.
    signal = (
        detect_driver_signal(
            target,
            np.asarray(series, dtype=float),
            lags=legal_lags,
            n_surrogates=n_surrogates,
            alpha=alpha,
            correction=correction,
            random_state=random_state,
            n_jobs=n_jobs,
        )
        if legal_lags
        else None
    )
    evidence = _collect_evidence(
        sorted(bundle.summary_table, key=lambda row: row.lag),
        legal_lags=legal_lags,
        signal=signal,
        n_observations=int(target.size),
    )
    legal = [item for item in evidence if item.legal]
    significant_lags = tuple(item.lag for item in legal if item.significant)
    peak = max(legal, key=lambda item: (item.cross_ami, -item.lag), default=None)
    history = check_history(legal)

    verdict, reason = decide_verdict(
        role=availability.role,
        has_legal_lag=bool(legal_lags),
        significant=bool(significant_lags),
        history=history,
        intermittent_target=demand_pattern.is_intermittent,
    )
    # The verdict on a known-future driver does not depend on the target's history.
    decided_by = history.decided_by if availability.role != "known_future" else None
    retention = history.retention if decided_by == "retention" else None
    cautions: list[ScreenCaution] = []
    if retention is not None and retention > 1.0:
        cautions.append("retention_above_one")
    if retention is not None and horizon > 1:
        cautions.append("conditioning_spans_forecast_gap")
    if decided_by == "adjacent_lag":
        cautions.append("possible_copy_of_target")
    if reason == "target_history_not_conditioned":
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
        retention_lag=history.retention_lag if retention is not None else None,
        verdict=verdict,
        reason=reason,
        cautions=tuple(cautions),
        evidence=evidence,
    )


def _collect_evidence(
    rows: Sequence[CovariantSummaryRow],
    *,
    legal_lags: tuple[int, ...],
    signal: DriverSignal | None,
    n_observations: int,
) -> tuple[DriverLagEvidence, ...]:
    position = {lag: index for index, lag in enumerate(legal_lags)}
    significant = [
        row
        for row in rows
        if signal is not None and row.lag in position and signal.significant[position[row.lag]]
    ]
    strongest = max(significant, key=lambda row: row.cross_ami or 0.0, default=None)
    return tuple(
        _lag_evidence(
            row,
            index=position.get(row.lag),
            signal=signal,
            strongest=row is strongest,
            n_observations=n_observations,
        )
        for row in rows
    )


def _lag_evidence(
    row: CovariantSummaryRow,
    *,
    index: int | None,
    signal: DriverSignal | None,
    strongest: bool,
    n_observations: int,
) -> DriverLagEvidence:
    if row.cross_ami is None or row.cross_pami is None:
        raise RuntimeError(f"covariant analysis returned no evidence for lag {row.lag}")
    if signal is None or index is None:
        return DriverLagEvidence(
            lag=row.lag,
            legal=False,
            cross_ami=row.cross_ami,
            cross_pami=row.cross_pami,
            significant=None,
        )
    significant = bool(signal.significant[index])
    # Lags 0 and 1 have no intermediate target value to remove.
    needs_removal = significant and row.lag > 1
    too_few = needs_removal and n_observations - row.lag < _PAIRS_PER_REMOVED_LAG * (row.lag - 1)
    # At a weak lag the ratio is noise over noise, so it must first clear the null.
    counts = strongest or row.cross_pami > signal.noise_level[index]
    return DriverLagEvidence(
        lag=row.lag,
        legal=True,
        cross_ami=row.cross_ami,
        cross_pami=row.cross_pami,
        significant=significant,
        retention=(
            row.cross_pami / row.cross_ami if needs_removal and not too_few and counts else None
        ),
        too_few_observations=too_few,
    )


__all__ = ["run_input_screen"]
