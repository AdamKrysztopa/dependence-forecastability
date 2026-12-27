"""Domain models for the triage subsystem."""

from __future__ import annotations

from enum import StrEnum

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, field_validator

from forecastability.domain.models.analyze_result import AnalyzeResult
from forecastability.domain.models.complexity_band import ComplexityBandResult
from forecastability.domain.models.extended_forecastability import (
    ExtendedForecastabilityAnalysisResult,
)
from forecastability.domain.models.forecastability_profile import ForecastabilityProfile
from forecastability.domain.models.lyapunov import LargestLyapunovExponentResult
from forecastability.domain.models.theoretical_limit_diagnostics import TheoreticalLimitDiagnostics
from forecastability.domain.results.significance_correction import (
    SignificanceCorrection,
    SignificanceProvenance,
)
from forecastability.domain.value_objects.types import InterpretationResult


class AnalysisGoal(StrEnum):
    """High-level intent of a triage request.

    ``comparison`` was removed in E9 (AGT-022) because no second reference
    series exists in :class:`TriageRequest`.  Multi-scorer comparison remains
    on the backlog as AGT-017 (re-opened, Could Have).
    """

    univariate = "univariate"
    exogenous = "exogenous"


class ReadinessStatus(StrEnum):
    """Outcome of the readiness gate."""

    blocked = "blocked"
    warning = "warning"
    clear = "clear"


class TriageRequest(BaseModel):
    """Inbound triage request.

    Attributes:
        series: Univariate target time series.
        exog: Optional exogenous series, must match ``series`` length.
        goal: Analysis goal, controls method routing.
        max_lag: Maximum lag to evaluate.
        n_surrogates: Number of surrogates for significance estimation.
        random_state: Seed for deterministic execution.
        n_jobs: Surrogate workers; never changes a numeric result.
        significance_correction: Multiplicity correction across lags.
    """

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    series: np.ndarray
    exog: np.ndarray | None = None
    goal: AnalysisGoal = AnalysisGoal.univariate
    max_lag: int = 40
    n_surrogates: int = Field(
        default=999,
        ge=99,
        description=(
            "Number of phase-randomised surrogates for significance estimation. "
            "Default raised to 999 in v0.5.0 (was 99 in v0.4.3); the ge=99 floor "
            "is unchanged. Note: phase-randomization preserves the power spectrum "
            "but destroys higher-order moments; the surrogate null distribution is "
            "only approximately exchangeable with the observed statistic."
        ),
    )
    random_state: int = 42
    n_jobs: int = Field(
        default=-1,
        ge=-1,
        description=(
            "Workers for surrogate evaluation: -1 uses all CPUs, 1 runs serially. "
            "Results are bit-identical for every value."
        ),
    )
    significance_correction: SignificanceCorrection = Field(
        default="none",
        description=(
            "Correction across lags. 'none' keeps the per-lag bands; 'romano_wolf' controls "
            "the family-wise error rate; 'bh' and 'by' control the false discovery rate. "
            "Use n_surrogates >= 999 with a correction; 'by' needs more, about 3400 for 40 lags."
        ),
    )

    @field_validator("n_jobs")
    @classmethod
    def _reject_zero_jobs(cls, value: int) -> int:
        if value == 0:
            raise ValueError("n_jobs must be -1 or >= 1")
        return value


class ReadinessWarning(BaseModel):
    """A single readiness warning.

    Attributes:
        code: Machine-readable warning code (e.g. ``"LAG_FEASIBILITY"``).
        message: Human-readable description of the warning.
    """

    model_config = ConfigDict(frozen=True)

    code: str
    message: str


class ReadinessReport(BaseModel):
    """Outcome from the readiness gate.

    Attributes:
        status: Overall readiness status.
        warnings: List of individual warnings, may be empty.
    """

    model_config = ConfigDict(frozen=True)

    status: ReadinessStatus
    warnings: list[ReadinessWarning]


class MethodPlan(BaseModel):
    """Compute path selected by the method router.

    Attributes:
        route: Selected route identifier.
        compute_surrogates: Whether to run surrogate significance estimation.
        assumptions: List of assumptions made when selecting this route.
        rationale: Human-readable explanation of the routing decision.
    """

    model_config = ConfigDict(frozen=True)

    route: str
    compute_surrogates: bool
    assumptions: list[str]
    rationale: str


class TriageResult(BaseModel):
    """Full composite result from a triage run.

    Attributes:
        request: Original triage request.
        readiness: Readiness gate outcome.
        method_plan: Selected compute path; ``None`` when blocked.
        analyze_result: :class:`~forecastability.pipeline.analyzer.AnalyzeResult` from
            the analyzer; ``None`` when blocked (AGT-025).
        interpretation: :class:`~forecastability.utils.types.InterpretationResult`;
            ``None`` when blocked (AGT-025).
        recommendation: Human-readable triage recommendation string.
        blocked: Convenience flag, ``True`` when readiness status is blocked.
        narrative: Optional LLM-generated explanation; always ``None`` for
            deterministic ``run_triage()`` runs (owned by agent adapter,
            AGT-028).
        timing: Per-stage wall-clock durations in milliseconds when an
            ``event_emitter`` is active; ``None`` otherwise.
        forecastability_profile: Derived forecastability profile with
            informative horizons and actionable recommendations; ``None``
            when blocked or when no analyze result is available.
        theoretical_limit_diagnostics: Information-theoretic ceiling on
            predictive improvement per horizon, derived from the AMI curve;
            ``None`` when blocked or when no analyze result is available.
        extended_forecastability_analysis: Optional opt-in Phase 2 extended
            fingerprint and routing bundle; omitted from serialization when the
            opt-in path is disabled.
        complexity_band: Entropy-based complexity classification for the
            target series (F6); ``None`` when blocked.
        largest_lyapunov_exponent: Estimated largest Lyapunov exponent from
            Rosenstein algorithm (F5, experimental); ``None`` when blocked or
            when estimation is skipped.
        significance: How significant lags were decided; ``None`` when surrogates
            were not computed.
    """

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    request: TriageRequest
    readiness: ReadinessReport
    method_plan: MethodPlan | None = None
    analyze_result: AnalyzeResult | None = None
    interpretation: InterpretationResult | None = None
    recommendation: str | None = None
    blocked: bool
    narrative: str | None = None
    timing: dict[str, float] | None = None  # stage_name -> duration_ms (AGT-013)
    forecastability_profile: ForecastabilityProfile | None = None
    theoretical_limit_diagnostics: TheoreticalLimitDiagnostics | None = None
    extended_forecastability_analysis: ExtendedForecastabilityAnalysisResult | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    complexity_band: ComplexityBandResult | None = None
    largest_lyapunov_exponent: LargestLyapunovExponentResult | None = None
    significance: SignificanceProvenance | None = Field(
        default=None,
        description="Significance provenance; None when surrogates were not computed.",
    )
