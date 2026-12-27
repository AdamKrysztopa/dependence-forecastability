"""Provenance of the preparation a screen applies to its series before testing."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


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


__all__ = ["TieBreakProvenance"]
