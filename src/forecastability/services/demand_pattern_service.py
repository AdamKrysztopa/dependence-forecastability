"""Demand-pattern diagnostic. The rule lives in the domain, where the readiness gate uses it."""

from __future__ import annotations

from forecastability.domain.models.demand_pattern import (
    DemandPatternReport,
    classify_demand_pattern,
)

__all__ = ["DemandPatternReport", "classify_demand_pattern"]
