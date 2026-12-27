"""Method router: deterministic compute-path selection for triage requests."""

from __future__ import annotations

from forecastability.domain.models.readiness import DEMAND_PATTERN_CODE
from forecastability.domain.models.triage import (
    AnalysisGoal,
    MethodPlan,
    ReadinessReport,
    ReadinessStatus,
    TriageRequest,
)

_SIG_FEASIBILITY_CODE = "SIGNIFICANCE_FEASIBILITY"


def plan_method(request: TriageRequest, readiness: ReadinessReport) -> MethodPlan:
    """Select the compute path for a triage request.

    Raises:
        ValueError: If ``readiness.status`` is ``blocked``.

    Args:
        request: Inbound triage request.
        readiness: Readiness gate outcome for the same request.

    Returns:
        MethodPlan: Selected route with compute flags and rationale.
    """
    if readiness.status == ReadinessStatus.blocked:
        raise ValueError("Cannot plan method for blocked request")

    sig_infeasible = any(w.code == _SIG_FEASIBILITY_CODE for w in readiness.warnings)
    demand_cautions = (
        ["Demand is intermittent or lumpy: MI estimates and surrogate bands are unreliable."]
        if any(w.code == DEMAND_PATTERN_CODE for w in readiness.warnings)
        else []
    )
    is_exog = request.goal == AnalysisGoal.exogenous or request.exog is not None

    if is_exog:
        return MethodPlan(
            route="exogenous",
            compute_surrogates=not sig_infeasible,
            assumptions=[
                "Exogenous series is available and length-matched.",
                "Cross-MI captures directional predictive information.",
                *demand_cautions,
            ],
            rationale=(
                "Exogenous goal or a non-None exog array was detected. "
                "Computing raw and partial cross-MI curves. "
                + (
                    "Significance estimation skipped (series too short)."
                    if sig_infeasible
                    else "Surrogate significance bands will be computed."
                )
            ),
        )

    if sig_infeasible:
        return MethodPlan(
            route="univariate_no_significance",
            compute_surrogates=False,
            assumptions=[
                "Series length is insufficient for stable surrogate bands.",
                "AMI and pAMI curves will be reported without significance thresholds.",
                *demand_cautions,
            ],
            rationale=(
                "Series length < 200 makes surrogate significance bands unreliable. "
                "Returning raw AMI / pAMI curves only."
            ),
        )

    return MethodPlan(
        route="univariate_with_significance",
        compute_surrogates=True,
        assumptions=[
            "Series is long enough for stable surrogate significance estimation.",
            "Phase-randomised FFT surrogates preserve the linear autocorrelation structure.",
            *demand_cautions,
        ],
        rationale=(
            "Standard univariate AMI / pAMI analysis with surrogate significance bands. "
            f"n_surrogates={request.n_surrogates}, random_state={request.random_state}."
        ),
    )
