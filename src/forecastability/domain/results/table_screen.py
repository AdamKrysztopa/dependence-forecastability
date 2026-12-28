"""Settings and result of the table screen. Internal: not part of the public API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from forecastability.domain.results.input_checks import InputCheckReport
from forecastability.domain.results.input_screen import InputScreenResult
from forecastability.domain.value_objects.availability import DriverAvailability

_MAX_SEED = 2**32 - 1  # Limit of scikit-learn.


class TableScreenSettings(BaseModel):
    """Everything that is asked of a table, apart from its values."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    target: str = Field(description="Name of the column to forecast.")
    horizon: int = Field(ge=1, le=400, description="Forecast horizon in periods.")
    availability: dict[str, DriverAvailability] = Field(
        min_length=1, description="When each driver becomes known, by column name."
    )
    max_lag: int = Field(default=40, ge=1, le=400, description="Largest lag asked for.")
    n_surrogates: int = Field(default=99, ge=99, le=1999, description="Surrogates per driver.")
    alpha: float = Field(default=0.01, gt=0.0, lt=1.0, description="Error rate, one-sided.")
    significance_correction: Literal["romano_wolf", "none"] = Field(
        default="romano_wolf", description="Correction over the legal lags of a driver."
    )
    trend_removal: Literal["none", "trailing_mean"] = Field(
        default="none", description="Whether slow trends are removed before the tests."
    )
    random_state: int = Field(default=42, ge=0, le=_MAX_SEED, description="Seed of the run.")

    @model_validator(mode="after")
    def _alpha_is_attainable(self) -> TableScreenSettings:
        smallest = 1.0 / (self.n_surrogates + 1)
        if self.alpha < smallest:
            raise ValueError(
                f"alpha must be at least 1 / (n_surrogates + 1) = {smallest:g}, got {self.alpha:g}"
            )
        return self

    @model_validator(mode="after")
    def _derived_seeds_are_valid(self) -> TableScreenSettings:
        # Each surrogate and lag adds its number to the seed.
        largest = _MAX_SEED - self.n_surrogates - self.max_lag
        if self.random_state > largest:
            raise ValueError(
                f"random_state must be at most {largest} with these settings, "
                f"got {self.random_state}"
            )
        return self


class DriverCorrelation(BaseModel):
    """Same-period correlation of one driver with the target, as supplied."""

    model_config = ConfigDict(frozen=True)

    driver: str = Field(description="Driver name.")
    same_period: float = Field(
        description="Pearson correlation over all rows, before any preparation."
    )


class TableScreenResult(BaseModel):
    """Checks on a table and, unless it was refused, the screen of its usable drivers."""

    model_config = ConfigDict(frozen=True)

    status: Literal["screened", "refused"] = Field(description="Whether any driver was screened.")
    settings: TableScreenSettings = Field(description="Settings as requested.")
    target_fingerprint: str = Field(
        description="SHA-256 of the target as supplied, which ties parts to one table."
    )
    checks: InputCheckReport = Field(description="What was found before the screen.")
    correlations: tuple[DriverCorrelation, ...] = Field(
        description="One per screened driver, in the same order."
    )
    screen: InputScreenResult | None = Field(description="The screen; None if refused.")

    @model_validator(mode="after")
    def _no_verdict_from_invalid_input(self) -> TableScreenResult:
        if (self.status == "refused") != (self.screen is None):
            raise ValueError("a table is refused exactly when it has no screen")
        rows = self.screen.rows if self.screen else ()
        if tuple(row.driver for row in rows) != self.checks.screened_drivers:
            raise ValueError("the screen must have one row per usable driver, in order")
        if tuple(item.driver for item in self.correlations) != self.checks.screened_drivers:
            raise ValueError("there must be one correlation per usable driver, in order")
        return self


__all__ = ["DriverCorrelation", "TableScreenResult", "TableScreenSettings"]
