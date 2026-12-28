"""Slow-trend removal: causal, one operation per column, nothing silently left to test."""

from __future__ import annotations

import numpy as np
import pytest

from forecastability.services.trend_removal_service import (
    PreparedColumn,
    prepare_column,
    remove_slow_trend,
    trend_window,
)

N = 300
WINDOW = 28


def _noise(seed: int = 0) -> np.ndarray:
    return np.random.default_rng(seed).normal(size=N)


def _steady_spread() -> np.ndarray:
    """Positive, growing, with noise of constant size."""
    return 100 + np.linspace(0, 200, N) + 3 * _noise()


def _growing_spread() -> np.ndarray:
    """Positive, growing, with noise in proportion to the level."""
    return 100 * np.exp(np.linspace(0, 1.5, N) + 0.05 * _noise())


def _prepare(values: np.ndarray, *, is_target: bool = False) -> PreparedColumn:
    return prepare_column(values, window=WINDOW, is_target=is_target)


def _means(values: np.ndarray) -> np.ndarray:
    return np.lib.stride_tricks.sliding_window_view(values, WINDOW).mean(axis=1)


@pytest.mark.parametrize(("max_lag", "window"), [(1, 28), (14, 28), (15, 30), (21, 42), (40, 80)])
def test_trend_window(max_lag: int, window: int) -> None:
    assert trend_window(max_lag) == window


@pytest.mark.parametrize("operation", ["ratio", "difference"])
@pytest.mark.parametrize("t0", [WINDOW, 150, N - 1])
def test_processed_values_are_causal(operation: str, t0: int) -> None:
    values = _growing_spread() if operation == "ratio" else _steady_spread()
    changed = values.copy()
    changed[t0:] *= 1 + 0.01 * np.random.default_rng(1).random(N - t0)
    before, after = _prepare(values), _prepare(changed)
    assert before.operation == after.operation == operation
    first_changed = t0 - (WINDOW - 1)
    np.testing.assert_array_equal(before.values[:first_changed], after.values[:first_changed])
    assert before.values[first_changed] != after.values[first_changed]


def test_ratio_when_the_spread_grows_with_the_level() -> None:
    values = _growing_spread()
    column = _prepare(values)
    assert (column.operation, column.status) == ("ratio", "ok")
    np.testing.assert_allclose(column.values, values[WINDOW - 1 :] / _means(values), rtol=1e-12)


def test_difference_when_the_spread_is_steady() -> None:
    values = _steady_spread()
    column = _prepare(values)
    assert (column.operation, column.status) == ("difference", "ok")
    np.testing.assert_allclose(column.values, values[WINDOW - 1 :] - _means(values), atol=1e-10)


@pytest.mark.parametrize("value", [0.0, -1.0])
def test_difference_when_any_value_is_not_positive(value: float) -> None:
    values = _growing_spread()
    values[0] = value
    assert _prepare(values).operation == "difference"


def test_choice_does_not_depend_on_the_unit() -> None:
    values = _growing_spread()
    for scale in (1e-6, 1e12):
        column = _prepare(values * scale)
        assert (column.operation, column.status) == ("ratio", "ok")


def test_driver_with_few_levels_keeps_its_values() -> None:
    months = np.arange(N) // 25 % 12 + 1.0
    assert np.unique(months).size == 12
    column = _prepare(months)
    assert (column.operation, column.status) == ("unchanged", "ok")
    np.testing.assert_array_equal(column.values, months[WINDOW - 1 :])


def test_thirteen_levels_and_targets_are_processed() -> None:
    assert _prepare(np.arange(N) % 13 + 1.0).operation != "unchanged"
    flag = (np.arange(N) % 5 == 0).astype(float)
    assert _prepare(flag, is_target=True).operation == "difference"


def test_constant_means_the_kept_rows() -> None:
    steps_early = np.zeros(N)
    steps_early[: WINDOW - 1] = np.arange(WINDOW - 1)
    assert _prepare(steps_early).status == "constant"
    flag_early = (np.arange(N) < 5).astype(float)
    assert _prepare(flag_early).status == "constant"
    assert _prepare(np.full(N, 0.1), is_target=True).status == "constant"


@pytest.mark.parametrize(
    ("values", "operation"),
    [
        (5.0 + 0.3 * np.arange(N), "difference"),
        (-5.0 - 0.3 * np.arange(N), "difference"),
        (100 * 1.01 ** np.arange(N), "ratio"),
    ],
    ids=["line", "falling line below zero", "steady growth"],
)
def test_only_a_trend(values: np.ndarray, operation: str) -> None:
    column = _prepare(values)
    assert (column.status, column.operation) == ("only_a_trend", operation)


def test_input_is_not_modified() -> None:
    values = _growing_spread()
    before = values.copy()
    _prepare(values)
    np.testing.assert_array_equal(values, before)


def test_column_shorter_than_the_window_is_rejected() -> None:
    with pytest.raises(ValueError, match="at least 28"):
        _prepare(_noise()[:27])


def test_all_columns_stay_aligned_and_are_described() -> None:
    flag = (_noise(3) > 1).astype(float)
    drivers = {"growth": _growing_spread(), "flag": flag}
    outcome = remove_slow_trend(_steady_spread(), drivers, max_lag=20)
    assert {outcome.target.size, *(d.size for d in outcome.drivers.values())} == {N - 39}
    np.testing.assert_array_equal(outcome.drivers["flag"], flag[39:])
    assert outcome.provenance.model_dump() == {
        "method": "trailing_mean",
        "window": 40,
        "rows_dropped": 39,
        "target_operation": "difference",
        "driver_operations": (
            {"driver": "growth", "operation": "ratio"},
            {"driver": "flag", "operation": "unchanged"},
        ),
    }


def test_a_driver_does_not_depend_on_the_others() -> None:
    drivers = {"a": _growing_spread(), "b": _noise(1)}
    joint = remove_slow_trend(_steady_spread(), drivers, max_lag=20)
    for index, name in enumerate(drivers):
        alone = remove_slow_trend(_steady_spread(), {name: drivers[name]}, max_lag=20)
        np.testing.assert_array_equal(alone.drivers[name], joint.drivers[name])
        assert alone.provenance.driver_operations == (joint.provenance.driver_operations[index],)


@pytest.mark.parametrize(
    ("bad", "reason"),
    [
        (np.full(N, 3.0), "constant"),
        (np.arange(N, dtype=float), "only a trend"),
        (np.where(np.arange(N) == 9, np.nan, 1.0), "NaN"),
        (np.ones(N - 1), "299 values"),
    ],
    ids=["constant", "only_a_trend", "missing", "short"],
)
def test_error_names_the_column(bad: np.ndarray, reason: str) -> None:
    with pytest.raises(ValueError, match=f"driver 'price'.*{reason}"):
        remove_slow_trend(_noise(), {"ok": _noise(1), "price": bad}, max_lag=5)


def test_error_names_the_target() -> None:
    with pytest.raises(ValueError, match="target is only a trend"):
        remove_slow_trend(np.arange(N, dtype=float), {"x": _noise()}, max_lag=5)
