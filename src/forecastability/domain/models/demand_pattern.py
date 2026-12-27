"""Syntetos-Boylan-Croston demand classification."""

from __future__ import annotations

from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from forecastability.domain.value_objects.validation import validate_time_series

DemandPattern = Literal["smooth", "erratic", "intermittent", "lumpy", "not_applicable"]

ADI_CUTOFF = 1.32
CV_SQUARED_CUTOFF = 0.49


class DemandPatternReport(BaseModel):
    """Demand class of one series, with the two statistics that decide it."""

    model_config = ConfigDict(frozen=True)

    pattern: DemandPattern = Field(
        description=(
            "Demand class. 'not_applicable' means the scheme was not applied: the series has a "
            "negative value, no zero, or fewer than two positive values."
        )
    )
    average_demand_interval: float | None = Field(
        default=None,
        ge=1.0,
        description="Periods per period with demand (ADI); None with negatives or no demand.",
    )
    cv_squared: float | None = Field(
        default=None,
        ge=0.0,
        description=(
            "Squared coefficient of variation of the positive values (sample standard "
            "deviation); None with negatives or fewer than two positive values."
        ),
    )
    zero_share: float = Field(ge=0.0, le=1.0, description="Share of periods that are exactly 0.")
    n_periods: int = Field(ge=1, description="Length of the series.")
    n_positive: int = Field(ge=0, description="Periods with a positive value.")

    @property
    def is_intermittent(self) -> bool:
        """Whether zeros are frequent enough to undermine the kNN estimators."""
        return self.pattern in {"intermittent", "lumpy"}


def classify_demand_pattern(series: np.ndarray) -> DemandPatternReport:
    """Classify a demand series by ADI and CV² (Syntetos, Boylan and Croston, 2005).

    Args:
        series: One-dimensional, finite demand series.

    Returns:
        The demand class and its statistics.

    Raises:
        ValueError: If the series is not one-dimensional, finite, or non-constant.
    """
    values = validate_time_series(series, min_length=2)
    positive = values[values > 0.0]
    has_negative = bool(np.any(values < 0.0))
    has_zero = bool(np.any(values == 0.0))

    adi = None if has_negative or positive.size == 0 else values.size / positive.size
    cv_squared = (
        None
        if has_negative or positive.size < 2
        else float((np.std(positive, ddof=1) / np.mean(positive)) ** 2)
    )

    pattern: DemandPattern
    if adi is None or cv_squared is None or not has_zero:
        pattern = "not_applicable"
    elif adi < ADI_CUTOFF:
        pattern = "smooth" if cv_squared < CV_SQUARED_CUTOFF else "erratic"
    else:
        pattern = "intermittent" if cv_squared < CV_SQUARED_CUTOFF else "lumpy"

    return DemandPatternReport(
        pattern=pattern,
        average_demand_interval=adi,
        cv_squared=cv_squared,
        zero_share=float(np.mean(values == 0.0)),
        n_periods=int(values.size),
        n_positive=int(positive.size),
    )


__all__ = [
    "ADI_CUTOFF",
    "CV_SQUARED_CUTOFF",
    "DemandPattern",
    "DemandPatternReport",
    "classify_demand_pattern",
]
