"""Check a table, then screen its usable drivers. Internal: not part of the public API."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence

import numpy as np

from forecastability.domain.models.table_screen import TableColumn, TableScreenRequest
from forecastability.domain.results.input_checks import InputCheckReport
from forecastability.domain.results.input_screen import InputScreenResult
from forecastability.domain.results.table_screen import (
    DriverCorrelation,
    TableScreenResult,
    TableScreenSettings,
)
from forecastability.services.input_check_service import check_table
from forecastability.services.same_period_correlation_service import pearson_correlation
from forecastability.use_cases.run_input_screen import run_input_screen


def run_table_screen(request: TableScreenRequest, *, n_jobs: int = 1) -> TableScreenResult:
    """Check a table and screen every driver that passes the checks.

    Args:
        request: The table and its settings.
        n_jobs: Worker processes; ``-1`` uses all CPUs. Results do not depend on it.

    Returns:
        The findings and one verdict per usable driver. The status is ``"refused"``,
        with no verdicts, if the target or every driver has a blocking finding.
    """
    checks = check_table(request)
    settings = TableScreenSettings.model_validate(request.model_dump(exclude={"columns"}))
    target = _to_array(request.target_column)
    fingerprint = _fingerprint(target)
    if checks.effective_max_lag is None or not checks.runnable:
        return TableScreenResult(
            status="refused",
            settings=settings,
            target_fingerprint=fingerprint,
            checks=checks,
            correlations=(),
            screen=None,
        )
    drivers = {
        column.name: _to_array(column)
        for column in request.driver_columns
        if column.name in checks.screened_drivers
    }
    return TableScreenResult(
        status="screened",
        settings=settings,
        target_fingerprint=fingerprint,
        checks=checks,
        correlations=tuple(
            DriverCorrelation(driver=name, same_period=pearson_correlation(values, target))
            for name, values in drivers.items()
        ),
        screen=run_input_screen(
            target,
            drivers,
            horizon=request.horizon,
            availability={name: request.availability[name] for name in drivers},
            max_lag=checks.effective_max_lag,
            n_surrogates=request.n_surrogates,
            alpha=request.alpha,
            significance_correction=request.significance_correction,
            trend_removal=request.trend_removal,
            random_state=request.random_state,
            n_jobs=n_jobs,
        ),
    )


def combine_table_screens(parts: Sequence[TableScreenResult]) -> TableScreenResult:
    """Join screens of the same table that each cover some of its drivers.

    The result equals one run over all the drivers, in the order of *parts*. Withheld
    drivers need a part too, or their findings are lost.

    Args:
        parts: Results of :func:`run_table_screen` with the same target and settings.

    Returns:
        One result over all drivers.

    Raises:
        ValueError: If there is no part, a driver occurs twice, or the parts come from
            different targets or settings.
    """
    if not parts:
        raise ValueError("there are no parts to combine")
    availability = {
        name: value for part in parts for name, value in part.settings.availability.items()
    }
    if len(availability) != sum(len(part.settings.availability) for part in parts):
        raise ValueError("a driver occurs in more than one part")
    _require_same_run(parts)

    screen = _combine_screens([part.screen for part in parts if part.screen is not None])
    return TableScreenResult(
        status="refused" if screen is None else "screened",
        settings=parts[0].settings.model_copy(update={"availability": availability}),
        target_fingerprint=parts[0].target_fingerprint,
        checks=_combine_checks([part.checks for part in parts]),
        correlations=tuple(item for part in parts for item in part.correlations),
        screen=screen,
    )


def _to_array(column: TableColumn) -> np.ndarray:
    return np.array(column.values, dtype=float)


def _fingerprint(target: np.ndarray) -> str:
    # Little-endian on every platform; np.array turns a missing value into NaN.
    return hashlib.sha256(
        target.size.to_bytes(8, "little") + target.astype("<f8").tobytes()
    ).hexdigest()


def _require_same_run(parts: Sequence[TableScreenResult]) -> None:
    screens = [part.screen for part in parts if part.screen is not None]
    shared: dict[str, list[object]] = {
        "settings": [part.settings.model_copy(update={"availability": {}}) for part in parts],
        "table length": [part.checks.n_observations for part in parts],
        "largest lag": [
            (part.checks.requested_max_lag, part.checks.effective_max_lag) for part in parts
        ],
        "target findings": [_target_findings(part.checks) for part in parts],
        "tie-break": [screen.tie_break for screen in screens],
        "target trend removal": [_without_drivers(screen).trend_removal for screen in screens],
        "screen of the target": [_without_drivers(screen) for screen in screens],
        "target values": [part.target_fingerprint for part in parts],
    }
    for label, values in shared.items():
        if any(value != values[0] for value in values):
            raise ValueError(f"the parts do not belong to one run: they differ in {label}")


def _target_findings(checks: InputCheckReport) -> tuple[object, ...]:
    return tuple(finding for finding in checks.findings if finding.scope == "target")


def _without_drivers(screen: InputScreenResult) -> InputScreenResult:
    return _with_drivers(screen, [])


def _with_drivers(
    screen: InputScreenResult, sources: Sequence[InputScreenResult]
) -> InputScreenResult:
    """Return *screen* with the driver rows and driver operations of *sources*."""
    trend = screen.trend_removal
    if trend is not None:
        operations = tuple(
            operation
            for source in sources
            if source.trend_removal is not None
            for operation in source.trend_removal.driver_operations
        )
        trend = trend.model_copy(update={"driver_operations": operations})
    rows = tuple(row for source in sources for row in source.rows)
    return screen.model_copy(update={"rows": rows, "trend_removal": trend})


def _combine_screens(screens: Sequence[InputScreenResult]) -> InputScreenResult | None:
    return _with_drivers(screens[0], screens) if screens else None


def _combine_checks(checks: Sequence[InputCheckReport]) -> InputCheckReport:
    first = checks[0]
    drivers = tuple(
        finding for report in checks for finding in report.findings if finding.scope == "driver"
    )
    screened = tuple(name for report in checks for name in report.screened_drivers)
    return InputCheckReport(
        findings=(*(item for item in first.findings if item.scope == "target"), *drivers),
        runnable=bool(screened),
        n_observations=first.n_observations,
        requested_max_lag=first.requested_max_lag,
        effective_max_lag=first.effective_max_lag,
        screened_drivers=screened,
        withheld_drivers=tuple(name for report in checks for name in report.withheld_drivers),
    )


__all__ = ["combine_table_screens", "run_table_screen"]
