"""Checks on a table before it is screened. Nothing is filled in and no row is dropped."""

from __future__ import annotations

import math
from collections import Counter
from typing import Literal

import numpy as np

from forecastability.domain.models.demand_pattern import classify_demand_pattern
from forecastability.domain.models.table_screen import TableColumn, TableScreenRequest
from forecastability.domain.results.input_checks import (
    InputCheckCode,
    InputCheckFinding,
    InputCheckReport,
    InputCheckScope,
)
from forecastability.services.tie_break_service import break_ties
from forecastability.services.trend_removal_service import prepare_column, trend_window

TrendRemoval = Literal["none", "trailing_mean"]

_MIN_REDUCED_MAX_LAG = 7
# run_input_screen needs 50 aligned pairs at the largest lag, and 10 per lag for retention.
_ROWS_BEYOND_MAX_LAG = 51
_ROWS_PER_LAG_FOR_RETENTION = 11


def reduced_max_lag(
    n: int, *, requested: int, horizon: int, trend_removal: TrendRemoval
) -> int | None:
    """Return the largest lag that *n* rows allow, at most *requested*.

    It depends on the length of the table only, so every driver gets the same value.

    Args:
        n: Rows in the table.
        requested: Largest lag asked for. It is used as it is if the rows allow it.
        horizon: Forecast horizon; a reduced value is not below ``max(horizon, 7)``.
        trend_removal: Trend removal drops rows, so it allows fewer lags.

    Returns:
        The largest usable lag, or None if the table is too short.
    """
    smallest = _smallest_max_lag(requested, horizon=horizon)
    candidates = range(min(requested, n), smallest - 1, -1)
    return next(
        (lag for lag in candidates if _rows_needed(lag, trend_removal=trend_removal) <= n), None
    )


def check_table(request: TableScreenRequest) -> InputCheckReport:
    """Check every column of a table and decide which drivers can be screened.

    A column that is missing values, has infinite values, is shorter than the table,
    or leaves nothing to test refuses the run if it is the target and is withheld if
    it is a driver. With trend removal on, the last check uses the rows and values
    left after the removal. For a driver it also covers only the rows that some legal
    lag reaches.

    Args:
        request: The table and its settings.

    Returns:
        The findings, the drivers to screen, and the largest lag to test.
    """
    n_rows = max(len(column.values) for column in request.columns)
    max_lag = reduced_max_lag(
        n_rows,
        requested=request.max_lag,
        horizon=request.horizon,
        trend_removal=request.trend_removal,
    )
    removes_trend = request.trend_removal == "trailing_mean"
    window = trend_window(max_lag) if removes_trend and max_lag is not None else None

    target_findings = _check_target(request, n_rows=n_rows, max_lag=max_lag, window=window)
    driver_findings = {
        column.name: _check_driver(request, column, n_rows=n_rows, max_lag=max_lag, window=window)
        for column in request.driver_columns
    }
    refused = any(finding.severity == "blocking" for finding in target_findings)
    usable = () if refused else tuple(name for name, found in driver_findings.items() if not found)
    return InputCheckReport(
        findings=(
            *target_findings,
            *(item for found in driver_findings.values() for item in found),
        ),
        runnable=bool(usable),
        n_observations=n_rows,
        requested_max_lag=request.max_lag,
        effective_max_lag=max_lag,
        screened_drivers=usable,
        withheld_drivers=tuple(name for name, found in driver_findings.items() if found),
    )


def _smallest_max_lag(requested: int, *, horizon: int) -> int:
    return min(requested, max(horizon, _MIN_REDUCED_MAX_LAG))


def _rows_dropped(max_lag: int, *, trend_removal: TrendRemoval) -> int:
    return trend_window(max_lag) - 1 if trend_removal == "trailing_mean" else 0


def _rows_needed(max_lag: int, *, trend_removal: TrendRemoval) -> int:
    return _rows_dropped(max_lag, trend_removal=trend_removal) + max_lag + _ROWS_BEYOND_MAX_LAG


def _check_target(
    request: TableScreenRequest, *, n_rows: int, max_lag: int | None, window: int | None
) -> list[InputCheckFinding]:
    column = request.target_column
    findings = _check_values(column, "target", n_rows=n_rows, window=window)
    if max_lag is None:
        smallest = _smallest_max_lag(request.max_lag, horizon=request.horizon)
        findings.append(
            _blocking(
                "history_too_short",
                column,
                "target",
                count=n_rows,
                requested=_rows_needed(smallest, trend_removal=request.trend_removal),
            )
        )
    if findings or max_lag is None:
        return findings
    if not _is_separable(column, window=window, random_state=request.random_state):
        return [_blocking("inseparable_values", column, "target")]
    return _describe_target(request, n_rows=n_rows, max_lag=max_lag)


def _is_separable(column: TableColumn, *, window: int | None, random_state: int) -> bool:
    """Return whether the tie-break of the screen can separate the prepared target."""
    values = np.array(column.values, dtype=float)
    if window is not None:
        values = prepare_column(values, window=window, is_target=True).values
    try:
        break_ties(values, random_state=random_state)
    except ValueError:
        return False
    return True


def _describe_target(
    request: TableScreenRequest, *, n_rows: int, max_lag: int
) -> list[InputCheckFinding]:
    """Return what a visitor should know about a usable target."""
    column = request.target_column
    findings: list[InputCheckFinding] = []
    if max_lag < request.max_lag:
        findings.append(
            InputCheckFinding(
                code="max_lag_reduced",
                scope="target",
                column=column.name,
                severity="adjusted",
                action="reduced_max_lag",
                requested=request.max_lag,
                used=max_lag,
            )
        )
    rows_for_retention = (
        _rows_dropped(max_lag, trend_removal=request.trend_removal)
        + _ROWS_PER_LAG_FOR_RETENTION * max_lag
    )
    if n_rows < rows_for_retention:
        findings.append(
            _notice("retention_not_measurable", column, count=n_rows, requested=rows_for_retention)
        )
    n_repeated = sum(count for count in Counter(column.values).values() if count > 1)
    if n_repeated:
        findings.append(
            _notice("repeated_values", column, count=n_repeated, share=n_repeated / n_rows)
        )
    pattern = classify_demand_pattern(np.array(column.values, dtype=float))
    if pattern.is_intermittent:
        findings.append(
            _notice(
                "zero_heavy_target",
                column,
                count=column.values.count(0.0),
                share=pattern.zero_share,
            )
        )
    return findings


def _check_driver(
    request: TableScreenRequest,
    column: TableColumn,
    *,
    n_rows: int,
    max_lag: int | None,
    window: int | None,
) -> list[InputCheckFinding]:
    findings = _check_values(column, "driver", n_rows=n_rows, window=window)
    if max_lag is None:
        return findings
    minimum = request.availability[column.name].minimum_legal_lag(request.horizon)
    if minimum <= max_lag:
        start = 0 if window is None else window - 1
        if not findings and len(set(column.values[start : n_rows - minimum])) == 1:
            findings.append(_blocking("constant_column", column, "driver"))
    elif minimum <= request.max_lag:
        findings.append(
            _blocking(
                "no_lag_after_reduction",
                column,
                "driver",
                requested=request.max_lag,
                used=max_lag,
            )
        )
    return findings


def _check_values(
    column: TableColumn, scope: InputCheckScope, *, n_rows: int, window: int | None
) -> list[InputCheckFinding]:
    values = column.values
    findings: list[InputCheckFinding] = []
    if len(values) != n_rows:
        findings.append(
            _blocking("length_mismatch", column, scope, count=len(values), requested=n_rows)
        )
    missing = [row for row, value in enumerate(values) if value is None]
    infinite = [
        row for row, value in enumerate(values) if value is not None and not math.isfinite(value)
    ]
    positions: tuple[tuple[InputCheckCode, list[int]], ...] = (
        ("missing_values", missing),
        ("non_finite_values", infinite),
    )
    for code, rows in positions:
        if rows:
            findings.append(
                _blocking(
                    code,
                    column,
                    scope,
                    count=len(rows),
                    share=len(rows) / len(values),
                    first_position=rows[0],
                )
            )
    if findings or not values:
        return findings
    nothing_left = _nothing_to_test(
        np.array(values, dtype=float), window=window, is_target=scope == "target"
    )
    return [_blocking(nothing_left, column, scope)] if nothing_left else []


def _nothing_to_test(
    values: np.ndarray, *, window: int | None, is_target: bool
) -> InputCheckCode | None:
    if values.min() == values.max():
        return "constant_column"
    if window is None:
        return None
    status = prepare_column(values, window=window, is_target=is_target).status
    if status == "constant":
        return "constant_column"
    return "only_a_trend" if status == "only_a_trend" else None


def _blocking(
    code: InputCheckCode,
    column: TableColumn,
    scope: InputCheckScope,
    *,
    count: int | None = None,
    share: float | None = None,
    first_position: int | None = None,
    requested: int | None = None,
    used: int | None = None,
) -> InputCheckFinding:
    return InputCheckFinding(
        code=code,
        scope=scope,
        column=column.name,
        severity="blocking",
        action="refused_run" if scope == "target" else "withheld_driver",
        count=count,
        share=share,
        first_position=first_position,
        requested=requested,
        used=used,
    )


def _notice(
    code: InputCheckCode,
    column: TableColumn,
    *,
    count: int,
    share: float | None = None,
    requested: int | None = None,
) -> InputCheckFinding:
    return InputCheckFinding(
        code=code,
        scope="target",
        column=column.name,
        severity="notice",
        action="none",
        count=count,
        share=share,
        requested=requested,
    )


__all__ = ["check_table", "reduced_max_lag"]
