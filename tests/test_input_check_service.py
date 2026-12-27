"""Every check on a pasted table, and the largest lag a short table allows."""

from __future__ import annotations

import tracemalloc
from typing import Any

import numpy as np
import pytest

from forecastability import run_input_screen
from forecastability.domain.models.table_screen import TableColumn, TableScreenRequest
from forecastability.domain.results.input_checks import (
    InputCheckCode,
    InputCheckFinding,
    InputCheckReport,
)
from forecastability.domain.value_objects.availability import DriverAvailability
from forecastability.services.input_check_service import (
    TrendRemoval,
    check_table,
    reduced_max_lag,
)

N = 300
MAX_LAG = 10
Column = list[float | None]


def _noise(seed: int, n: int = N) -> Column:
    return [*np.random.default_rng(seed).normal(10, 2, n).tolist()]


def _with(values: Column, changes: dict[int, float | None]) -> Column:
    return [changes.get(row, value) for row, value in enumerate(values)]


def _check(
    target: Column,
    driver: Column,
    # Any: settings of several types are passed on as keywords.
    **settings: Any,
) -> InputCheckReport:
    defaults = {
        "horizon": 2,
        "max_lag": MAX_LAG,
        "availability": {"x": DriverAvailability(), "ok": DriverAvailability(role="known_future")},
    }
    return check_table(
        TableScreenRequest(
            columns=(
                TableColumn(name="y", values=tuple(target)),
                TableColumn(name="x", values=tuple(driver)),
                TableColumn(name="ok", values=tuple(_noise(99, max(len(target), len(driver))))),
            ),
            target="y",
            **(defaults | settings),
        )
    )


def _finding(report: InputCheckReport, code: InputCheckCode) -> InputCheckFinding:
    (found,) = [item for item in report.findings if item.code == code]
    return found


_FLAT: Column = [0.1 for _ in range(N)]
_STEP_EARLY: Column = [*map(float, range(27)), *([5.0] * (N - 27))]
_LINE: Column = [5.0 + 0.3 * row for row in range(N)]
_COLUMN_CASES: list[tuple[InputCheckCode, Column, TrendRemoval, dict[str, float]]] = [
    (
        "missing_values",
        _with(_noise(1), {4: None, 9: None}),
        "none",
        {"count": 2, "share": 2 / N, "first_position": 4},
    ),
    (
        "non_finite_values",
        _with(_noise(1), {7: float("inf"), 8: float("nan")}),
        "none",
        {"count": 2, "share": 2 / N, "first_position": 7},
    ),
    ("constant_column", _FLAT, "none", {}),
    ("constant_column", _FLAT, "trailing_mean", {}),
    ("constant_column", _STEP_EARLY, "trailing_mean", {}),
    ("length_mismatch", _noise(1, N - 5), "none", {"count": N - 5, "requested": N}),
    ("only_a_trend", _LINE, "trailing_mean", {}),
]


@pytest.mark.parametrize("scope", ["target", "driver"])
@pytest.mark.parametrize(
    ("code", "values", "trend_removal", "numbers"),
    _COLUMN_CASES,
    ids=[f"{case[0]}-{index}" for index, case in enumerate(_COLUMN_CASES)],
)
def test_each_code(
    code: InputCheckCode,
    values: Column,
    trend_removal: TrendRemoval,
    numbers: dict[str, float],
    scope: str,
) -> None:
    columns = {"target": _noise(0), "driver": _noise(1)} | {scope: values}
    report = _check(columns["target"], columns["driver"], trend_removal=trend_removal)
    found = _finding(report, code)
    assert (found.scope, found.severity) == (scope, "blocking")
    assert found.column == {"target": "y", "driver": "x"}[scope]
    assert found.model_dump(include=set(numbers)) == pytest.approx(numbers)
    if scope == "target":
        assert found.action == "refused_run"
        assert not report.runnable
        assert report.screened_drivers == ()
    else:
        assert found.action == "withheld_driver"
        assert (report.screened_drivers, report.withheld_drivers) == (("ok",), ("x",))
        assert report.runnable


@pytest.mark.parametrize("values", [_STEP_EARLY, _LINE], ids=["step", "line"])
def test_what_removal_leaves_is_not_judged_without_removal(values: Column) -> None:
    assert _check(_noise(0), values).withheld_drivers == ()


def test_each_code_that_needs_a_short_table() -> None:
    long_lags = {"max_lag": 40, "horizon": 2}
    short = _check(_noise(0, 57), _noise(1, 57), **long_lags)
    found = _finding(short, "history_too_short")
    assert (found.scope, found.severity, found.action) == ("target", "blocking", "refused_run")
    assert (found.count, found.requested) == (57, 58)
    assert (short.effective_max_lag, short.runnable) == (None, False)

    delays = {
        "x": DriverAvailability(role="delayed", publication_delay=18),
        "ok": DriverAvailability(role="known_future"),
    }
    reduced = _check(_noise(0, 70), _noise(1, 70), availability=delays, **long_lags)
    found = _finding(reduced, "max_lag_reduced")
    assert (found.scope, found.severity, found.action) == ("target", "adjusted", "reduced_max_lag")
    assert (found.requested, found.used) == (40, 19)
    assert (reduced.requested_max_lag, reduced.effective_max_lag) == (40, 19)
    found = _finding(reduced, "no_lag_after_reduction")
    assert (found.scope, found.column, found.action) == ("driver", "x", "withheld_driver")
    assert (found.requested, found.used) == (40, 19)
    assert reduced.screened_drivers == ("ok",)


def test_a_delay_beyond_the_requested_lag_is_left_to_the_verdict() -> None:
    delays = {
        "x": DriverAvailability(role="delayed", publication_delay=50),
        "ok": DriverAvailability(),
    }
    report = _check(_noise(0, 70), _noise(1, 70), availability=delays, max_lag=40)
    assert report.effective_max_lag == 19
    assert report.screened_drivers == ("x", "ok")


@pytest.mark.parametrize(
    ("trend_removal", "needed"), [("none", 11 * 40), ("trailing_mean", 79 + 11 * 40)]
)
def test_each_code_that_describes_the_target(trend_removal: TrendRemoval, needed: int) -> None:
    settings = {"max_lag": 40, "trend_removal": trend_removal}
    report = _check(_noise(0, needed - 1), _noise(1, needed - 1), **settings)
    found = _finding(report, "retention_not_measurable")
    assert (found.scope, found.severity, found.action) == ("target", "notice", "none")
    assert (found.count, found.requested) == (needed - 1, needed)
    assert _check(_noise(0, needed), _noise(1, needed), **settings).findings == ()

    rng = np.random.default_rng(3)
    sales = np.where(rng.random(N) < 0.5, 0.0, 10 + rng.normal(size=N))
    report = _check(sales.tolist(), _noise(1))
    n_zero = int((sales == 0).sum())
    for code in ("repeated_values", "zero_heavy_target"):
        found = _finding(report, code)
        assert (found.scope, found.severity, found.action) == ("target", "notice", "none")
        assert (found.count, found.share) == (n_zero, pytest.approx(n_zero / N))
    assert report.runnable


def test_notices_are_not_given_on_a_refused_target() -> None:
    report = _check(_with([*([1.0, 2.0] * (N // 2))], {0: None}), _noise(1))
    assert [item.code for item in report.findings] == ["missing_values"]


def test_all_drivers_withheld_is_not_runnable() -> None:
    report = check_table(
        TableScreenRequest(
            columns=(
                TableColumn(name="y", values=tuple(_noise(0))),
                TableColumn(name="x", values=(1.0,) * N),
            ),
            target="y",
            horizon=1,
            availability={"x": DriverAvailability()},
            max_lag=MAX_LAG,
        )
    )
    assert not report.runnable
    assert report.withheld_drivers == ("x",)


@pytest.mark.parametrize(
    ("n", "requested", "horizon", "trend_removal", "expected"),
    [
        (91, 40, 7, "none", 40),
        (90, 40, 7, "none", 39),
        (58, 40, 7, "none", 7),
        (57, 40, 7, "none", None),
        (170, 40, 7, "trailing_mean", 40),
        (169, 40, 7, "trailing_mean", 39),
        (88, 40, 7, "trailing_mean", 10),
        (85, 40, 7, "trailing_mean", 7),
        (84, 40, 7, "trailing_mean", None),
        (84, 40, 1, "trailing_mean", None),
        (91, 40, 14, "trailing_mean", None),
        (92, 40, 14, "trailing_mean", 14),
        (54, 3, 7, "none", 3),
        (53, 3, 7, "none", None),
        (0, 40, 7, "none", None),
        (100, 10**9, 7, "none", 49),
    ],
)
def test_reduced_max_lag_boundaries(
    n: int, requested: int, horizon: int, trend_removal: TrendRemoval, expected: int | None
) -> None:
    actual = reduced_max_lag(n, requested=requested, horizon=horizon, trend_removal=trend_removal)
    assert actual == expected


def test_reduced_max_lag_follows_the_closed_form() -> None:
    for n in range(85, 260):
        plain = reduced_max_lag(n, requested=400, horizon=7, trend_removal="none")
        removed = reduced_max_lag(n, requested=400, horizon=7, trend_removal="trailing_mean")
        assert plain == n - 51
        assert removed == min(n - 78, (n - 50) // 3)


@pytest.mark.parametrize("trend_removal", ["none", "trailing_mean"])
def test_the_screen_accepts_exactly_what_the_reduction_allows(trend_removal: TrendRemoval) -> None:
    n = 100
    max_lag = reduced_max_lag(n, requested=80, horizon=1, trend_removal=trend_removal)
    assert max_lag is not None
    rng = np.random.default_rng(0)
    target, driver = rng.normal(size=n), rng.normal(size=n)

    def screen(largest: int) -> int:
        return run_input_screen(
            target,
            {"x": driver},
            horizon=1,
            availability={"x": DriverAvailability()},
            max_lag=largest,
            trend_removal=trend_removal,
        ).max_lag

    assert screen(max_lag) == max_lag
    with pytest.raises(ValueError, match="target needs at least"):
        screen(max_lag + 1)


def test_a_huge_requested_lag_builds_no_lags() -> None:
    delays = {
        "x": DriverAvailability(role="delayed", publication_delay=60),
        "ok": DriverAvailability(),
    }
    request = TableScreenRequest(
        columns=tuple(
            TableColumn(name=name, values=tuple(_noise(seed, 100)))
            for seed, name in enumerate(("y", "x", "ok"))
        ),
        target="y",
        horizon=2,
        availability=delays,
    )
    # model_copy skips the limit of the request, so the service is tested on its own.
    tracemalloc.start()
    report = check_table(request.model_copy(update={"max_lag": 10**7}))
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert peak < 10**6
    assert report.effective_max_lag == 49
    found = _finding(report, "no_lag_after_reduction")
    assert (found.column, found.requested, found.used) == ("x", 10**7, 49)


@pytest.mark.parametrize("trend_removal", ["none", "trailing_mean"])
def test_driver_that_is_flat_where_the_forecast_can_use_it(trend_removal: TrendRemoval) -> None:
    # At lag 2 and later the last two rows are never used, and removal drops the first 27.
    start = 0 if trend_removal == "none" else 27
    flat = _with([*([5.0] * N)], {**{row: 1.0 * row for row in range(start)}, N - 1: 9.0})
    flat[N - 2] = 7.0
    report = _check(_noise(0), flat, trend_removal=trend_removal)
    found = _finding(report, "constant_column")
    assert (found.column, found.action) == ("x", "withheld_driver")
    assert report.screened_drivers == ("ok",)

    for row in (start, N - 3):
        varied = _check(_noise(0), _with(flat, {row: 6.0}), trend_removal=trend_removal)
        assert varied.withheld_drivers == ()

    known = {"x": DriverAvailability(role="known_future"), "ok": DriverAvailability()}
    known_report = _check(_noise(0), flat, trend_removal=trend_removal, availability=known)
    assert known_report.withheld_drivers == ()


def test_flat_driver_without_a_legal_lag_is_left_to_the_verdict() -> None:
    late = {
        "x": DriverAvailability(role="delayed", publication_delay=MAX_LAG),
        "ok": DriverAvailability(),
    }
    flat = _with([*([5.0] * N)], {N - 1: 9.0})
    assert _check(_noise(0), flat, availability=late).withheld_drivers == ()


def test_target_that_cannot_be_separated_refuses_the_run() -> None:
    steps: Column = [row % 2 * 5e-324 for row in range(N)]
    report = _check(steps, _noise(1))
    (found,) = report.findings
    assert (found.code, found.scope, found.action) == (
        "inseparable_values",
        "target",
        "refused_run",
    )
    assert not report.runnable
