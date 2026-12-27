"""The same-period correlation must be the number a spreadsheet gives."""

from __future__ import annotations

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
