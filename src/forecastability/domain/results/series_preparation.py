"""Provenance of the preparation a screen applies to its series before testing."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

TrendOperation = Literal["ratio", "difference", "unchanged"]


class TieBreakProvenance(BaseModel):
    """How repeated values of the target were separated before the tests."""

    model_config = ConfigDict(frozen=True)

    method: Literal["uniform_cell_jitter"] = Field(
        default="uniform_cell_jitter",
        description="Seeded uniform noise that fills the rounding cell of each value.",
    )
    n_repeated: int = Field(ge=2, description="Observations whose value occurs more than once.")
    share_repeated: float = Field(
        gt=0.0, le=1.0, description="n_repeated over the length of the series."
    )
    half_width: float = Field(
        gt=0.0,
        description=(
            "Largest change to any value, in units of the series: half the smallest gap between "
            "distinct values, but at least 0.001 standard deviations."
        ),
    )
    random_state: int = Field(description="Seed of the noise.")
    centred: bool = Field(
        default=False,
        description=(
            "Whether the middle distinct value was subtracted first, because the noise is too "
            "small to change values of this size."
        ),
    )


class DriverTrendOperation(BaseModel):
    """What trend removal did to one driver."""

    model_config = ConfigDict(frozen=True)

    driver: str = Field(description="Driver name.")
    operation: TrendOperation = Field(
        description=(
            "'ratio': divided by its trailing mean. 'difference': trailing mean subtracted. "
            "'unchanged': values as given, because it has few distinct values."
        )
    )


class TrendRemovalProvenance(BaseModel):
    """How slow trends were removed from the series before the tests."""

    model_config = ConfigDict(frozen=True)

    method: Literal["trailing_mean"] = Field(
        default="trailing_mean",
        description="Each value against the mean of the latest values, its own included.",
    )
    window: int = Field(ge=1, description="Values in each trailing mean.")
    rows_dropped: int = Field(
        ge=0, description="First rows dropped from every series, which lack a full window."
    )
    target_operation: TrendOperation = Field(description="What was done to the target.")
    driver_operations: tuple[DriverTrendOperation, ...] = Field(
        description="What was done to each driver, in input order."
    )


__all__ = [
    "DriverTrendOperation",
    "TieBreakProvenance",
    "TrendOperation",
    "TrendRemovalProvenance",
]
