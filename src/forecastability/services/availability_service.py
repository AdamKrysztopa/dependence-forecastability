"""Legal lags of each driver, from its availability and the forecast horizon."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from forecastability.domain.value_objects.availability import DriverAvailability


def require_availability(
    drivers: Iterable[str],
    availability: Mapping[str, DriverAvailability],
) -> None:
    """Reject an availability mapping that does not name exactly *drivers*.

    A driver without a declaration would have to be guessed, and a wrong guess
    lets a model see the future.
    """
    names = set(drivers)
    missing = sorted(names - set(availability))
    unknown = sorted(set(availability) - names)
    if missing:
        raise ValueError(f"availability is missing drivers: {missing}")
    if unknown:
        raise ValueError(f"availability names unknown drivers: {unknown}")


def partition_lags(
    availability: DriverAvailability,
    *,
    horizon: int,
    max_lag: int,
) -> tuple[tuple[int, ...], tuple[int, ...]]:
    """Split the tested lags into ``(legal, blocked)``.

    A known-future driver is tested from lag 0, its value at the forecast target;
    every other driver from lag 1.
    """
    if max_lag < 1:
        raise ValueError(f"max_lag must be >= 1, got {max_lag}")
    minimum = availability.minimum_legal_lag(horizon)
    legal = tuple(range(minimum, max_lag + 1))
    blocked = tuple(range(1, min(minimum, max_lag + 1)))
    return legal, blocked


__all__ = ["partition_lags", "require_availability"]
