"""Public API of the triage subsystem."""

from __future__ import annotations

from importlib import import_module
from typing import Any

from forecastability.domain.models.demand_pattern import (
    DemandPatternReport,
    classify_demand_pattern,
)
from forecastability.domain.results.input_screen import DriverScreenRow, InputScreenResult
from forecastability.domain.results.significance_correction import SignificanceProvenance
from forecastability.domain.value_objects.availability import DriverAvailability
from forecastability.triage.batch_models import (
    FAILURE_TABLE_COLUMNS,
    SUMMARY_TABLE_COLUMNS,
    BatchFailureRow,
    BatchSeriesRequest,
    BatchSummaryRow,
    BatchTriageExecution,
    BatchTriageExecutionItem,
    BatchTriageItemResult,
    BatchTriageRequest,
    BatchTriageResponse,
)
from forecastability.triage.complexity_band import ComplexityBandResult
from forecastability.triage.events import (
    TriageError,
    TriageEvent,
    TriageStageCompleted,
    TriageStageStarted,
)
from forecastability.triage.extended_forecastability import (
    ClassicalStructureResult,
    ExtendedForecastabilityAnalysisResult,
    ExtendedForecastabilityFingerprint,
    ExtendedForecastabilityProfile,
    MemoryStructureResult,
    OrdinalComplexityResult,
    SpectralForecastabilityResult,
)
from forecastability.triage.forecastability_profile import ForecastabilityProfile
from forecastability.triage.lag_aware_mod_mrmr import (
    BlockedLagAwareFeature,
    ForecastSafeLagCandidate,
    KnownFutureProvenance,
    LagAwareModMRMRConfig,
    LagAwareModMRMRResult,
    LagLegalityLabel,
    NormalizationStrategy,
    PairwiseScorerSpec,
    RejectedLagAwareFeature,
    RejectionReason,
    ScorerDiagnostics,
    SelectedLagAwareFeature,
    SignificanceMethod,
)
from forecastability.triage.lyapunov import LargestLyapunovExponentResult
from forecastability.triage.models import (
    AnalysisGoal,
    MethodPlan,
    ReadinessReport,
    ReadinessStatus,
    ReadinessWarning,
    TriageRequest,
    TriageResult,
)
from forecastability.triage.predictive_info_learning_curve import PredictiveInfoLearningCurve
from forecastability.triage.readiness import assess_readiness
from forecastability.triage.result_bundle import (
    TriageBundleProvenance,
    TriageBundleWarning,
    TriageConfigSnapshot,
    TriageInputMetadata,
    TriageNumericOutputs,
    TriageResultBundle,
    TriageVersions,
    build_triage_result_bundle,
)
from forecastability.triage.router import plan_method
from forecastability.triage.spectral_predictability import SpectralPredictabilityResult
from forecastability.triage.theoretical_limit_diagnostics import TheoreticalLimitDiagnostics
from forecastability.utils.types import (
    CovariateRecommendation,
    FamilyRecommendation,
    ForecastPrepBundle,
    ForecastPrepConfidence,
    ForecastPrepContract,
    ForecastPrepContractConfidence,
    ForecastPrepCovariateRole,
    ForecastPrepFamilyTier,
    ForecastPrepLagRole,
    LagRecommendation,
)

_LAZY_EXPORT_MAP: dict[str, tuple[str, str | None]] = {
    "run_extended_forecastability_analysis": (
        "forecastability.use_cases",
        "_run_extended_forecastability_analysis_public",
    ),
    "run_lag_aware_mod_mrmr": (
        "forecastability.use_cases.lag_aware_mod_mrmr",
        None,
    ),
    # Relocated to keep this facade free of static import edges into the
    # adapters/services/use-case layers (hexagonal boundary; v0.5.0).
    "load_result_bundle": ("forecastability.adapters.result_bundle_io", None),
    "save_result_bundle": ("forecastability.adapters.result_bundle_io", None),
    "save_triage_result_bundle": ("forecastability.adapters.result_bundle_io", None),
    "forecast_prep_contract_to_lag_table": (
        "forecastability.services.forecast_prep_export",
        None,
    ),
    "forecast_prep_contract_to_markdown": (
        "forecastability.services.forecast_prep_export",
        None,
    ),
    "build_forecast_prep_contract": (
        "forecastability.use_cases.build_forecast_prep_contract",
        None,
    ),
    "rank_batch_items": ("forecastability.use_cases.run_batch_triage", None),
    "run_batch_triage": ("forecastability.use_cases.run_batch_triage", None),
    "run_batch_triage_with_details": (
        "forecastability.use_cases.run_batch_triage",
        None,
    ),
    "generate_demand_driver_panel": ("forecastability.utils.synthetic", None),
    "run_input_screen": ("forecastability.use_cases.run_input_screen", None),
    "run_triage": ("forecastability.use_cases.run_triage", None),
}


def __getattr__(name: str) -> Any:
    """Resolve heavier triage exports on first attribute access."""
    target = _LAZY_EXPORT_MAP.get(name)
    if target is None:
        raise AttributeError(f"module 'forecastability.triage' has no attribute {name!r}")
    module_name, attr_name = target
    module = import_module(module_name)
    value: Any = getattr(module, attr_name or name)
    globals()[name] = value
    return value


__all__ = [
    "DemandPatternReport",
    "DriverAvailability",
    "DriverScreenRow",
    "InputScreenResult",
    "SignificanceProvenance",
    "classify_demand_pattern",
    "generate_demand_driver_panel",
    "run_input_screen",
    "AnalysisGoal",
    "BatchSeriesRequest",
    "BatchTriageRequest",
    "BatchTriageItemResult",
    "BatchSummaryRow",
    "BatchFailureRow",
    "BatchTriageResponse",
    "BatchTriageExecutionItem",
    "BatchTriageExecution",
    "SUMMARY_TABLE_COLUMNS",
    "FAILURE_TABLE_COLUMNS",
    "ReadinessStatus",
    "ReadinessWarning",
    "ReadinessReport",
    "MethodPlan",
    "TriageRequest",
    "TriageResult",
    "TriageBundleWarning",
    "TriageInputMetadata",
    "TriageConfigSnapshot",
    "TriageVersions",
    "TriageNumericOutputs",
    "TriageBundleProvenance",
    "TriageResultBundle",
    "TriageStageStarted",
    "TriageStageCompleted",
    "TriageError",
    "TriageEvent",
    "ForecastPrepBundle",
    "ForecastPrepConfidence",
    "ForecastPrepContract",
    "ForecastPrepContractConfidence",
    "ForecastPrepCovariateRole",
    "ForecastPrepFamilyTier",
    "ForecastPrepLagRole",
    "LagRecommendation",
    "CovariateRecommendation",
    "FamilyRecommendation",
    "ClassicalStructureResult",
    "ExtendedForecastabilityAnalysisResult",
    "ExtendedForecastabilityFingerprint",
    "ExtendedForecastabilityProfile",
    "ForecastabilityProfile",
    "ComplexityBandResult",
    "LargestLyapunovExponentResult",
    "MemoryStructureResult",
    "OrdinalComplexityResult",
    "PredictiveInfoLearningCurve",
    "SpectralForecastabilityResult",
    "SpectralPredictabilityResult",
    "TheoreticalLimitDiagnostics",
    # Lag-Aware ModMRMR domain contracts (v0.4.3)
    "BlockedLagAwareFeature",
    "ForecastSafeLagCandidate",
    "KnownFutureProvenance",
    "LagAwareModMRMRConfig",
    "LagAwareModMRMRResult",
    "LagLegalityLabel",
    "NormalizationStrategy",
    "PairwiseScorerSpec",
    "RejectedLagAwareFeature",
    "RejectionReason",
    "ScorerDiagnostics",
    "SelectedLagAwareFeature",
    "SignificanceMethod",
    "assess_readiness",
    "plan_method",
    "build_forecast_prep_contract",
    "forecast_prep_contract_to_lag_table",
    "forecast_prep_contract_to_markdown",
    "rank_batch_items",
    "run_batch_triage",
    "run_batch_triage_with_details",
    "run_extended_forecastability_analysis",
    "run_lag_aware_mod_mrmr",
    "run_triage",
    "build_triage_result_bundle",
    "save_result_bundle",
    "load_result_bundle",
    "save_triage_result_bundle",
]
