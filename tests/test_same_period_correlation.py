"""The same-period correlation must be the number a spreadsheet gives."""

from __future__ import annotations

import math
from typing import Literal

import numpy as np
import pytest

from forecastability import generate_demand_driver_panel
from forecastability.domain.models.table_screen import TableColumn, TableScreenRequest
from forecastability.domain.value_objects.availability import DriverAvailability
from forecastability.services.same_period_correlation_service import pearson_correlation
from forecastability.use_cases.run_table_screen import run_table_screen


@pytest.mark.parametrize("trend_removal", ["none", "trailing_mean"])
def test_matches_pearson_on_raw_columns(trend_removal: Literal["none", "trailing_mean"]) -> None:
    """Trend removal and the tie-break must not reach the reported correlation."""
    panel, _ = generate_demand_driver_panel(n=600)
    growth = np.linspace(1, 3, 100)
    columns = {
        "y": np.round(panel["filter_demand"].to_numpy()[:100] * growth),
        "invoiced": panel["filters_invoiced"].to_numpy()[:100] * growth,
        "signups": panel["newsletter_signups"].to_numpy()[:100],
    }
    result = run_table_screen(
        TableScreenRequest(
            columns=tuple(
                TableColumn(name=n, values=tuple(v.tolist())) for n, v in columns.items()
            ),
            target="y",
            horizon=1,
            availability=dict.fromkeys(("invoiced", "signups"), DriverAvailability()),
            max_lag=7,
            trend_removal=trend_removal,
        )
    )
    assert result.screen is not None
    assert result.screen.trend_removal or result.screen.tie_break, "the target must be changed"
    assert [item.driver for item in result.correlations] == ["invoiced", "signups"]
    for item in result.correlations:
        expected = np.corrcoef(columns[item.driver], columns["y"])[0, 1]
        assert item.same_period == pytest.approx(expected, abs=1e-12)


def test_constant_column_has_no_correlation() -> None:
    assert pearson_correlation(np.full(5, 0.1), np.arange(5.0)) == 0.0


def _former_arithmetic(a: np.ndarray, b: np.ndarray) -> float:
    da = a - math.fsum(a.tolist()) / a.size
    db = b - math.fsum(b.tolist()) / b.size
    scale = math.sqrt(math.fsum((da * da).tolist())) * math.sqrt(math.fsum((db * db).tolist()))
    return math.fsum((da * db).tolist()) / scale


def test_ordinary_columns_keep_their_exact_bits() -> None:
    rng = np.random.default_rng(0)
    for _ in range(600):
        n = int(rng.integers(20, 200))
        common = rng.normal(size=n)
        a, b = (
            10.0 ** rng.uniform(-6, 9) * (rng.uniform(-50, 50) + common + rng.normal(size=n))
            for _ in range(2)
        )
        assert pearson_correlation(a, b) == _former_arithmetic(a, b)


def test_opposite_steps_of_one_float_do_not_cancel() -> None:
    upper = float(np.nextafter(1e12, np.inf))
    a, b = np.tile([1e12, upper], 60), np.tile([upper, 1e12], 60)
    assert pearson_correlation(a, b) == pytest.approx(-1.0, abs=1e-12)
    assert pearson_correlation(a, a) == pytest.approx(1.0, abs=1e-12)


@pytest.mark.parametrize("scale", [1e-200, 1e200])
def test_scale_of_a_column_does_not_matter(scale: float) -> None:
    a, b = np.random.default_rng(1).normal(size=(2, 100))
    assert pearson_correlation(a * scale, b) == pytest.approx(pearson_correlation(a, b), abs=1e-12)
