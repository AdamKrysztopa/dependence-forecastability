"""When each driver becomes known, relative to the forecast origin."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

DriverRole = Literal["known_future", "past_only", "delayed", "forecast_proxy"]


class DriverAvailability(BaseModel):
    """Availability of one driver at the forecast origin."""

    model_config = ConfigDict(frozen=True)

    role: DriverRole = Field(
        default="past_only",
        description=(
            "'known_future': values over the horizon are fixed in advance (calendar, schedule). "
            "'past_only': observed up to the origin. "
            "'delayed': observed, but published 'publication_delay' periods late. "
            "'forecast_proxy': production feeds a forecast of the driver, not its realised value."
        ),
    )
    publication_delay: int = Field(
        default=0,
        ge=0,
        description="Periods between a value's timestamp and the moment it is known.",
    )

    @model_validator(mode="after")
    def _delay_matches_role(self) -> DriverAvailability:
        if self.role == "delayed" and self.publication_delay == 0:
            raise ValueError("role='delayed' needs publication_delay >= 1; use 'past_only' for 0")
        if self.role in {"known_future", "past_only"} and self.publication_delay > 0:
            raise ValueError(
                f"role={self.role!r} cannot have a publication_delay; "
                "use role='delayed' for a series that is published late"
            )
        return self

    def minimum_legal_lag(self, horizon: int) -> int:
        """Return the smallest lag of this driver that is known *horizon* steps ahead.

        A direct forecast of ``y[t]`` is issued at ``t - horizon``, so ``x[t - k]`` is
        known when ``k >= horizon + publication_delay``. A known-future driver is
        known at every lag, including 0.
        """
        if horizon < 1:
            raise ValueError(f"horizon must be >= 1, got {horizon}")
        return 0 if self.role == "known_future" else horizon + self.publication_delay


__all__ = ["DriverAvailability", "DriverRole"]
