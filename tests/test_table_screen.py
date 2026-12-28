"""The table screen: refusals, withheld drivers, and joining single-driver runs."""

from __future__ import annotations

import hashlib
import struct
import sys
from typing import Any, Literal

import numpy as np
import pytest
from pydantic import ValidationError

from forecastability import run_input_screen
from forecastability.domain.models.table_screen import TableColumn, TableScreenRequest
from forecastability.domain.results.table_screen import TableScreenResult
from forecastability.domain.value_objects.availability import DriverAvailability
from forecastability.use_cases.run_table_screen import combine_table_screens, run_table_screen

table_screen_module = sys.modules["forecastability.use_cases.run_table_screen"]

N = 110


def _column(name: str, values: np.ndarray, *, missing: tuple[int, ...] = ()) -> TableColumn:
    return TableColumn(
        name=name,
        values=tuple(None if row in missing else v for row, v in enumerate(values.tolist())),
    )


# Any: settings of several types are passed on as keywords.
def _request(**changes: Any) -> TableScreenRequest:
    """Whole-number sales that grow, a trending driver, a flag, and a column with a gap."""
    rng = np.random.default_rng(4)
    level = np.linspace(50, 90, N)
    booked = rng.normal(size=N)
    values: dict[str, Any] = {
        "columns": (
            _column("price", level + rng.normal(size=N)),
            _column("sales", np.round(level + 5 * booked)),
            _column("gap", rng.normal(size=N), missing=(3, 8)),
            _column("booked", 20 + booked),
            _column("promo", (rng.random(N) < 0.3).astype(float)),
        ),
        "target": "sales",
        "horizon": 2,
        "availability": {
            "price": DriverAvailability(),
            "gap": DriverAvailability(),
            "booked": DriverAvailability(role="known_future"),
            "promo": DriverAvailability(role="delayed", publication_delay=1),
        },
        "max_lag": 8,
    }
    return TableScreenRequest(**(values | changes))


def _only(request: TableScreenRequest, *names: str) -> TableScreenRequest:
    kept = [column for column in request.columns if column.name in {request.target, *names}]
    availability = {name: request.availability[name] for name in names}
    return request.model_copy(update={"columns": tuple(kept), "availability": availability})


def _parts(request: TableScreenRequest) -> list[TableScreenResult]:
    return [run_table_screen(_only(request, column.name)) for column in request.driver_columns]


def test_request_validation() -> None:
    request = _request()
    defaults = TableScreenRequest(
        columns=request.columns, target="sales", horizon=2, availability=request.availability
    )
    assert defaults.model_dump(exclude={"columns", "target", "horizon", "availability"}) == {
        "max_lag": 40,
        "n_surrogates": 99,
        "alpha": 0.01,
        "significance_correction": "romano_wolf",
        "trend_removal": "none",
        "random_state": 42,
    }
    with pytest.raises(ValidationError):
        request.horizon = 3


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"columns": (*_request().columns, _request().columns[0])}, "unique, repeated: .'price'"),
        ({"target": "revenue"}, "'revenue' is not among the columns"),
        ({"availability": {"price": DriverAvailability()}}, "missing: .'booked', 'gap', 'promo'"),
        (
            {"availability": _request().availability | {"tv": DriverAvailability()}},
            "unknown: .'tv'",
        ),
        ({"availability": {}}, "at least 1"),
        ({"horizon": 0}, "horizon"),
        ({"horizon": 401}, "horizon"),
        ({"max_lag": 0}, "max_lag"),
        ({"max_lag": 401}, "max_lag"),
        ({"n_surrogates": 98}, "n_surrogates"),
        ({"n_surrogates": 2000}, "n_surrogates"),
        ({"alpha": 0.005}, "alpha must be at least"),
        ({"random_state": -1}, "random_state"),
        ({"trend_removal": "centred_mean"}, "trend_removal"),
        ({"max_lags": 8}, "max_lags"),
        ({"columns": ({"name": " ", "values": [1.0]},)}, "needs a name"),
    ],
)
def test_invalid_requests_are_rejected(changes: dict[str, object], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        _request(**changes)


def test_blocking_target_finding_refuses_run(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*_: object, **__: object) -> None:
        raise AssertionError("a refused table must not be screened")

    monkeypatch.setattr(table_screen_module, "run_input_screen", fail)
    columns = list(_request().columns)
    columns[1] = _column("sales", np.arange(N, dtype=float), missing=(0,))
    result = run_table_screen(_request(columns=tuple(columns)))
    assert (result.status, result.screen, result.correlations) == ("refused", None, ())
    assert result.checks.screened_drivers == ()
    assert result.checks.findings[0].action == "refused_run"
    # The visitor sees every problem at once.
    assert result.checks.withheld_drivers == ("gap",)


def test_withheld_driver_has_finding_and_no_verdict() -> None:
    result = run_table_screen(_request())
    assert result.status == "screened"
    assert result.screen is not None
    assert [row.driver for row in result.screen.rows] == ["price", "booked", "promo"]
    assert [item.driver for item in result.correlations] == ["price", "booked", "promo"]
    (finding,) = [item for item in result.checks.findings if item.scope == "driver"]
    assert (finding.column, finding.code, finding.count) == ("gap", "missing_values", 2)
    assert result.checks.withheld_drivers == ("gap",)

    alone = run_table_screen(_only(_request(), "gap"))
    assert (alone.status, alone.screen) == ("refused", None)


def test_screen_equals_the_direct_call_with_the_effective_max_lag() -> None:
    request = _only(_request(max_lag=100), "price", "booked")
    result = run_table_screen(request)
    assert result.settings.max_lag == 100
    assert result.checks.effective_max_lag == N - 51
    columns = {column.name: np.array(column.values, dtype=float) for column in request.columns}
    target = columns.pop("sales")
    assert result.screen == run_input_screen(
        target, columns, horizon=2, availability=request.availability, max_lag=N - 51
    )


@pytest.mark.parametrize("trend_removal", ["none", "trailing_mean"])
def test_combined_parts_equal_one_run(trend_removal: Literal["none", "trailing_mean"]) -> None:
    request = _request(trend_removal=trend_removal)
    whole = run_table_screen(request)
    assert whole.checks.withheld_drivers == ("gap",)
    assert whole.screen is not None
    assert whole.screen.tie_break is not None
    assert (whole.screen.trend_removal is not None) == (trend_removal == "trailing_mean")
    combined = combine_table_screens(_parts(request))
    assert combined == whole
    # Model equality ignores the order of a mapping; the JSON does not.
    assert list(combined.settings.availability) == list(whole.settings.availability)
    assert combined.model_dump_json() == whole.model_dump_json()


def test_combined_refusals_equal_one_run() -> None:
    columns = list(_request().columns)
    columns[1] = _column("sales", np.full(N, 3.0))
    request = _request(columns=tuple(columns))
    assert combine_table_screens(_parts(request)) == run_table_screen(request)

    only_gap = run_table_screen(_only(_request(), "gap"))
    assert combine_table_screens([only_gap]) == only_gap


def test_combine_rejects_mismatched_parts() -> None:
    request = _request()
    first = run_table_screen(_only(request, "price"))
    with pytest.raises(ValueError, match="no parts"):
        combine_table_screens([])
    with pytest.raises(ValueError, match="more than one part"):
        combine_table_screens([first, first])

    def second(**changes: object) -> TableScreenResult:
        return run_table_screen(_only(_request(**changes), "booked"))

    shorter = tuple(
        TableColumn(name=column.name, values=column.values[:-1]) for column in request.columns
    )
    other_target = list(request.columns)
    other_target[1] = TableColumn(
        name="sales", values=tuple(3 * (value or 0) for value in request.columns[1].values)
    )
    distinct = _column("sales", np.random.default_rng(1).normal(size=N))
    for part, difference in (
        (second(random_state=1), "settings"),
        (second(horizon=3), "settings"),
        (second(columns=shorter), "table length"),
        (second(columns=(request.columns[0], distinct, *request.columns[2:])), "target findings"),
        (second(columns=tuple(other_target)), "tie-break"),
    ):
        with pytest.raises(ValueError, match=difference):
            combine_table_screens([first, part])

    booked = second()
    assert booked.screen is not None
    lag = booked.checks.model_copy(update={"effective_max_lag": 7})
    with pytest.raises(ValueError, match="largest lag"):
        combine_table_screens([first, booked.model_copy(update={"checks": lag})])


def test_combine_rejects_a_different_target_trend() -> None:
    request = _request(trend_removal="trailing_mean")
    first, _, second, _ = _parts(request)
    assert second.screen is not None
    assert second.screen.trend_removal is not None
    trend = second.screen.trend_removal.model_copy(update={"target_operation": "unchanged"})
    changed = second.model_copy(
        update={"screen": second.screen.model_copy(update={"trend_removal": trend})}
    )
    with pytest.raises(ValueError, match="target trend removal"):
        combine_table_screens([first, changed])


def test_result_rejects_a_verdict_without_a_usable_driver() -> None:
    result = run_table_screen(_only(_request(), "price"))
    with pytest.raises(ValidationError, match="refused exactly when"):
        TableScreenResult.model_validate(result.model_dump() | {"status": "refused"})
    with pytest.raises(ValidationError, match="one correlation per usable driver"):
        TableScreenResult.model_validate(result.model_dump() | {"correlations": ()})


def _with_target(request: TableScreenRequest, values: np.ndarray) -> TableScreenRequest:
    columns = tuple(
        _column(column.name, values) if column.name == request.target else column
        for column in request.columns
    )
    return request.model_copy(update={"columns": columns})


def test_combine_rejects_other_target_values() -> None:
    request = _request(alpha=0.05)
    sales = np.random.default_rng(1).normal(size=N)
    changed = sales.copy()
    changed[0] = np.nextafter(changed[0], np.inf)
    first = run_table_screen(_with_target(_only(request, "gap"), sales))
    same = run_table_screen(_with_target(_only(request, "booked"), sales))
    other = run_table_screen(_with_target(_only(request, "booked"), changed))
    assert (first.status, other.status) == ("refused", "screened")
    assert combine_table_screens([first, same]).target_fingerprint == same.target_fingerprint
    with pytest.raises(ValueError, match="target values"):
        combine_table_screens([first, other])


def test_fingerprint_is_the_documented_hash() -> None:
    values = (1.5, None, -2.0)
    request = TableScreenRequest(
        columns=(TableColumn(name="y", values=values), TableColumn(name="x", values=values)),
        target="y",
        horizon=1,
        availability={"x": DriverAvailability()},
    )
    expected = hashlib.sha256(struct.pack("<q3d", 3, 1.5, float("nan"), -2.0)).hexdigest()
    assert run_table_screen(request).target_fingerprint == expected


def test_target_with_the_smallest_steps_is_screened_or_refused() -> None:
    request = _only(_request(), "booked")
    upper = float(np.nextafter(1e12, np.inf))
    screened = run_table_screen(_with_target(request, np.tile([1e12, upper], N // 2)))
    assert screened.screen is not None
    assert screened.screen.tie_break is not None
    assert screened.screen.tie_break.centred

    refused = run_table_screen(_with_target(request, np.tile([0.0, 5e-324], N // 2)))
    assert (refused.status, refused.screen) == ("refused", None)
    assert [item.code for item in refused.checks.findings] == ["inseparable_values"]
