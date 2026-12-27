"""Driver availability and the lags it makes legal."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from forecastability import DriverAvailability
from forecastability.domain.value_objects.availability import DriverRole
from forecastability.services.availability_service import partition_lags, require_availability


@pytest.mark.parametrize(
    ("role", "delay"),
    [("delayed", -1), ("known_future", 2), ("past_only", 1), ("delayed", 0)],
)
def test_contradictory_declarations_are_rejected(role: DriverRole, delay: int) -> None:
    with pytest.raises(ValidationError):
        DriverAvailability(role=role, publication_delay=delay)


@pytest.mark.parametrize("horizon", [1, 3, 7])
@pytest.mark.parametrize(
    ("role", "delay"),
    [("past_only", 0), ("delayed", 1), ("delayed", 4), ("forecast_proxy", 0)],
)
def test_no_look_ahead(role: DriverRole, delay: int, horizon: int) -> None:
    availability = DriverAvailability(role=role, publication_delay=delay)
    legal, blocked = partition_lags(availability, horizon=horizon, max_lag=12)
    assert min(legal) == horizon + delay
    assert blocked == tuple(range(1, horizon + delay))
    # x[t - k] is published at t - k + delay, and the forecast is issued at t - horizon.
    assert all(-lag + delay <= -horizon for lag in legal)
    assert all(-lag + delay > -horizon for lag in blocked)


def test_known_future_is_legal_from_lag_zero() -> None:
    legal, blocked = partition_lags(DriverAvailability(role="known_future"), horizon=5, max_lag=3)
    assert (legal, blocked) == ((0, 1, 2, 3), ())


def test_no_tested_lag_may_be_legal() -> None:
    late = DriverAvailability(role="delayed", publication_delay=9)
    assert partition_lags(late, horizon=4, max_lag=6) == ((), (1, 2, 3, 4, 5, 6))


def test_every_driver_must_be_declared() -> None:
    entry = DriverAvailability()
    with pytest.raises(ValueError, match="missing drivers: \\['b'\\]"):
        require_availability(["a", "b"], {"a": entry})
    with pytest.raises(ValueError, match="unknown drivers: \\['c'\\]"):
        require_availability(["a"], {"a": entry, "c": entry})
