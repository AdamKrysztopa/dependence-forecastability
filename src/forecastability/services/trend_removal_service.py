"""Removal of slow trends with a trailing mean, one column at a time."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

import numpy as np

from forecastability.domain.results.series_preparation import (
    DriverTrendOperation,
    TrendOperation,
    TrendRemovalProvenance,
)
from forecastability.services.same_period_correlation_service import (
    exact_mean,
    pearson_correlation,
)

# A judgement, not a measurement.
_MIN_WINDOW = 28
_MAX_LEVELS_LEFT_AS_GIVEN = 12
_ONLY_A_TREND_SHARE = 1e-8


@dataclass(frozen=True)
class PreparedColumn:
    """One column after trend removal, and whether anything is left to test."""

    values: np.ndarray
    """The rows from position ``window - 1`` on."""
    operation: TrendOperation
    """What was done with the trailing mean."""
    status: Literal["ok", "constant", "only_a_trend"]
    """``"constant"`` describes the kept rows as given, before the trend is removed."""


@dataclass(frozen=True)
class TrendRemovalOutcome:
    """Target and drivers after trend removal, still aligned with each other."""

    target: np.ndarray
    drivers: dict[str, np.ndarray]
    provenance: TrendRemovalProvenance


def trend_window(max_lag: int) -> int:
    """Return the length of the trailing mean for *max_lag*, in periods."""
    return max(2 * max_lag, _MIN_WINDOW)


def prepare_column(values: np.ndarray, *, window: int, is_target: bool) -> PreparedColumn:
    """Remove the trailing mean over *window* values from one column.

    The mean includes the current value, so for a fixed operation a processed value
    depends only on values up to its own row. The operation itself is chosen from the
    whole column: the ratio if the size of its deviations follows the level less than
    that of the difference, and always the difference if any value is zero or less.
    A driver with 12 or fewer distinct values keeps its values.

    Args:
        values: One-dimensional finite column.
        window: Length of the trailing mean; the first ``window - 1`` rows are dropped.
        is_target: Whether the column is the target, which is processed even if it has
            few distinct values.

    Returns:
        The kept rows, the operation, and a status. A column with nothing to test is
        reported by its status, not by an exception.

    Raises:
        ValueError: If the column is shorter than the window.
    """
    if values.size < window:
        raise ValueError(f"a window of {window} needs at least {window} values, got {values.size}")
    kept = values[window - 1 :]
    raw_spread = _spread(kept)
    if not is_target and np.unique(values).size <= _MAX_LEVELS_LEFT_AS_GIVEN:
        return PreparedColumn(kept, "unchanged", "ok" if raw_spread > 0 else "constant")

    level = _trailing_mean(values, window=window)
    difference = kept - level
    processed, operation, unit = difference, "difference", 1.0
    if (values > 0).all():
        ratio = kept / level
        if _follows_level(ratio - 1, level) < _follows_level(difference, level):
            # A ratio has no unit; the mean level makes its spread comparable with the raw one.
            processed, operation, unit = ratio, "ratio", exact_mean(level)

    if raw_spread == 0:
        status = "constant"
    elif _spread(processed) * unit < _ONLY_A_TREND_SHARE * raw_spread:
        status = "only_a_trend"
    else:
        status = "ok"
    return PreparedColumn(processed, operation, status)


def remove_slow_trend(
    target: np.ndarray, drivers: Mapping[str, np.ndarray], *, max_lag: int
) -> TrendRemovalOutcome:
    """Remove slow trends from a target and its drivers, and drop the same rows from all.

    The window depends only on *max_lag* and each operation only on its own column, so
    screening drivers one at a time gives the same series as screening them together.

    Args:
        target: One-dimensional target series.
        drivers: Driver name to series, aligned with the target.
        max_lag: Largest lag the screen tests.

    Returns:
        The processed series and how they were made.

    Raises:
        ValueError: If a column has the wrong length, has missing or infinite values, is
            constant over the kept rows, or is only a trend. The message names the column.
    """
    window = trend_window(max_lag)
    prepared_target = _prepare_named(
        target, "target", window=window, is_target=True, length=np.size(target)
    )
    prepared = {
        name: _prepare_named(
            series, f"driver {name!r}", window=window, is_target=False, length=np.size(target)
        )
        for name, series in drivers.items()
    }
    return TrendRemovalOutcome(
        target=prepared_target.values,
        drivers={name: column.values for name, column in prepared.items()},
        provenance=TrendRemovalProvenance(
            window=window,
            rows_dropped=window - 1,
            target_operation=prepared_target.operation,
            driver_operations=tuple(
                DriverTrendOperation(driver=name, operation=column.operation)
                for name, column in prepared.items()
            ),
        ),
    )


def _prepare_named(
    series: np.ndarray, label: str, *, window: int, is_target: bool, length: int
) -> PreparedColumn:
    values = np.asarray(series, dtype=float).reshape(-1)
    if values.size != length:
        raise ValueError(f"{label} has {values.size} values, but the target has {length}")
    if not np.isfinite(values).all():
        raise ValueError(f"{label} contains NaN or inf")
    column = prepare_column(values, window=window, is_target=is_target)
    if column.status == "constant":
        raise ValueError(f"{label} is constant after the first {window - 1} rows are dropped")
    if column.status == "only_a_trend":
        raise ValueError(f"{label} is only a trend: nothing is left to test once it is removed")
    return column


# math.fsum below: BLAS and pairwise summation round differently in native and WebAssembly
# builds, which could flip the choice between ratio and difference.


def _trailing_mean(values: np.ndarray, *, window: int) -> np.ndarray:
    rows = values.tolist()
    ends = range(window, len(rows) + 1)
    return np.array([math.fsum(rows[end - window : end]) / window for end in ends])


def _spread(values: np.ndarray) -> float:
    return float(values.max() - values.min())


def _follows_level(deviation: np.ndarray, level: np.ndarray) -> float:
    return abs(pearson_correlation(level, np.abs(deviation)))


__all__ = [
    "PreparedColumn",
    "TrendRemovalOutcome",
    "prepare_column",
    "remove_slow_trend",
    "trend_window",
]
