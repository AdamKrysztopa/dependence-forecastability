"""Result contracts of the input screen."""

from __future__ import annotations

from importlib import import_module
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from forecastability.domain.models.demand_pattern import DemandPatternReport
from forecastability.domain.results.significance_correction import SignificanceProvenance
from forecastability.domain.value_objects.availability import DriverAvailability

ScreenVerdict = Literal["use", "use_with_caution", "borderline", "exclude"]

ScreenReason = Literal[
    "no_legal_lag",
    "no_significant_signal",
    "known_future_signal",
    "forecast_proxy_holds",
    "target_history_not_conditioned",
    "holds_beyond_target_history",
    "signal_beyond_target_history",
    "no_history_in_between",
    "weak_beyond_target_history",
    "redundant_with_target_history",
    "intermittent_target",
]

ScreenCaution = Literal[
    "retention_above_one",
    "conditioning_spans_forecast_gap",
    "possible_copy_of_target",
    "few_observations_per_lag",
]


class DriverLagEvidence(BaseModel):
    """Evidence for one driver at one lag."""

    model_config = ConfigDict(frozen=True)

    lag: int = Field(ge=0, description="Lag k: the driver at t - k against the target at t.")
    legal: bool = Field(description="Whether the value is known when the forecast is made.")
    cross_ami: float = Field(description="Cross-AMI in nats.")
    cross_pami: float = Field(
        description=(
            "Cross-AMI after linearly removing the target's values at lags 1..k-1 from the "
            "target. A linear approximation to conditional mutual information."
        )
    )
    innovation_ami: float | None = Field(
        default=None,
        description=(
            "Cross-AMI, in nats, with the part of the target that its own values known at the "
            "forecast origin do not explain linearly. None for a blocked lag, and when too few "
            "observations remain."
        ),
    )
    significant_cross_ami: bool | None = Field(
        description="Decision on the cross-AMI; None for a blocked, untested lag."
    )
    significant_innovation: bool | None = Field(
        description="Decision on the innovation cross-AMI; None for a blocked, untested lag."
    )
    retention: float | None = Field(
        default=None,
        description=(
            "Cross-pAMI over cross-AMI. None unless the cross-AMI is significant, the lag is "
            "above 1, there are 10 observations per removed lag, and the cross-pAMI stands above "
            "the surrogate noise level or the lag is the peak."
        ),
    )
    too_few_observations: bool = Field(
        default=False,
        description="Whether a significant lag has under 10 observations per removed lag.",
    )

    @property
    def significant(self) -> bool | None:
        """Whether either test finds a signal; ``None`` for a blocked, untested lag."""
        if self.significant_cross_ami is None:
            return None
        return self.significant_cross_ami or bool(self.significant_innovation)


class DriverScreenRow(BaseModel):
    """Verdict on one candidate driver."""

    model_config = ConfigDict(frozen=True)

    driver: str = Field(description="Driver name.")
    availability: DriverAvailability = Field(description="When the driver becomes known.")
    horizon: int = Field(ge=1, description="Forecast horizon the lags were judged against.")
    legal_lags: tuple[int, ...] = Field(description="Tested lags known at the forecast origin.")
    blocked_lags: tuple[int, ...] = Field(description="Lags not yet known at the forecast origin.")
    significant_lags: tuple[int, ...] = Field(
        description=(
            "Legal lags with a significant cross-AMI, before or after the target's known history."
        )
    )
    peak_lag: int | None = Field(description="Legal lag with the highest cross-AMI.")
    cross_ami: float | None = Field(description="Cross-AMI at the peak legal lag, in nats.")
    cross_pami: float | None = Field(
        description="Cross-pAMI at the peak legal lag, in nats; a linear approximation."
    )
    retention: float | None = Field(
        description=(
            "Highest share of cross-AMI, over the significant lags, remaining after linearly "
            "removing from the target its values at lags 1..k-1. The driver is not adjusted, the "
            "target value at the driver's own timestamp is not removed, and for horizons above 1 "
            "some removed values are unknown at the forecast origin. A heuristic, not incremental "
            "forecast skill. None when it did not decide: for a known-future driver, without a "
            "significant lag above 1, or when another lag settled the verdict."
        )
    )
    retention_lag: int | None = Field(
        default=None, description="Lag at which the retention was measured."
    )
    verdict: ScreenVerdict = Field(description="Decision for this driver.")
    reason: ScreenReason = Field(description="Rule that produced the verdict.")
    cautions: tuple[ScreenCaution, ...] = Field(
        default=(), description="Limits on how the retention may be read."
    )
    evidence: tuple[DriverLagEvidence, ...] = Field(
        default=(), description="Per-lag evidence, blocked lags included."
    )

    @property
    def significant(self) -> bool:
        """Whether any legal lag stands above the surrogate null."""
        return bool(self.significant_lags)

    @model_validator(mode="after")
    def _no_look_ahead(self) -> DriverScreenRow:
        minimum = self.availability.minimum_legal_lag(self.horizon)
        early = [lag for lag in self.legal_lags if lag < minimum]
        if early:
            raise ValueError(
                f"{self.driver}: lags {early} are not known at the forecast origin; "
                f"the smallest legal lag is {minimum}"
            )
        if not set(self.significant_lags) <= set(self.legal_lags):
            raise ValueError(f"{self.driver}: significant_lags must be a subset of legal_lags")
        if self.peak_lag is not None and self.peak_lag not in self.legal_lags:
            raise ValueError(f"{self.driver}: peak_lag must be a legal lag")
        if (self.retention is None) != (self.retention_lag is None):
            raise ValueError(f"{self.driver}: retention and retention_lag go together")
        if self.retention_lag is not None and self.retention_lag not in self.significant_lags:
            raise ValueError(f"{self.driver}: retention_lag must be a significant lag")
        return self


class InputScreenResult(BaseModel):
    """Verdict per candidate driver for one target and horizon.

    The screen establishes availability, association, and redundancy. It does not
    establish cause, and it is not a back-test.
    """

    model_config = ConfigDict(frozen=True)

    horizon: int = Field(ge=1, description="Forecast horizon in periods.")
    max_lag: int = Field(ge=1, description="Largest lag tested.")
    n_observations: int = Field(ge=1, description="Length of the target.")
    rows: tuple[DriverScreenRow, ...] = Field(description="One row per driver, in input order.")
    demand_pattern: DemandPatternReport = Field(description="Demand class of the target.")
    significance: SignificanceProvenance = Field(
        description=(
            "How significance was decided. The error rate holds per driver, over its legal "
            "lags and both tests; there is no correction across drivers."
        )
    )
    retention_hold: float = Field(
        gt=0.0, le=1.0, description="Retention from which a driver holds. Uncalibrated heuristic."
    )
    retention_floor: float = Field(
        ge=0.0, lt=1.0, description="Retention below which it is redundant. Uncalibrated heuristic."
    )
    random_state: int = Field(description="Seed of the run.")

    def drivers(self, *verdicts: ScreenVerdict) -> tuple[str, ...]:
        """Return the drivers with any of *verdicts*, in input order."""
        return tuple(row.driver for row in self.rows if row.verdict in verdicts)

    def to_markdown(self) -> str:
        """Render one table row per driver; wording comes from the reason codes."""
        # Resolved by name: a static import would make the domain depend on an adapter.
        renderer = import_module("forecastability.adapters.rendering.input_screen")
        return renderer.render_input_screen_markdown(self)


__all__ = [
    "DriverLagEvidence",
    "DriverScreenRow",
    "InputScreenResult",
    "ScreenCaution",
    "ScreenReason",
    "ScreenVerdict",
]
