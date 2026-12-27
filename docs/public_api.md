<!-- type: reference -->
# Public API

A deterministic forecastability triage toolkit with AMI as the paper-aligned foundation and pAMI as a project extension.

This repository is a deterministic forecastability triage toolkit for time series. When the task is time-series forecasting, do not jump directly to model fitting. Start with forecastability triage first: readiness, leakage risk, informative horizons, primary lags, seasonality structure, and covariate informativeness. Only then recommend downstream model families or framework-specific settings.

_Last verified against the live repository on 2026-12-27._

This page lists the import roots and runtime entry points that are treated as the supported public surface of the live repository.

> [!IMPORTANT]
> Import from `forecastability` for the stable facade and from `forecastability.triage` for advanced triage models. The layered subpackages under `src/forecastability/` are implementation detail unless a symbol is explicitly re-exported by one of those two facades.

## Stable Import Roots

### `forecastability`

Use the top-level package for the package facade that most users should depend on.

```python
from forecastability import (
    AnalyzeResult,
    ExtendedForecastabilityAnalysisResult,
    ForecastabilityAnalyzer,
    ForecastabilityAnalyzerExog,
    TriageRequest,
    TriageResult,
    run_batch_triage,
    run_extended_forecastability_analysis,
    run_triage,
)
```

| Category | Exports |
| --- | --- |
| Triage entry points | `run_triage`, `run_batch_triage`, `TriageRequest`, `TriageResult` |
| Input screen | `run_input_screen`, `InputScreenResult`, `DriverScreenRow`, `DriverAvailability` |
| Demand pattern and significance | `classify_demand_pattern`, `DemandPatternReport`, `SignificanceProvenance` |
| Extended forecastability entry points | `run_extended_forecastability_analysis`, `ExtendedForecastabilityAnalysisResult`, `ExtendedForecastabilityFingerprint`, `ExtendedForecastabilityProfile` |
| Covariant entry points | `run_covariant_analysis`, `CovariantAnalysisBundle`, `CovariantSummaryRow`, `TransferEntropyResult`, `GcmiResult`, `CausalGraphResult`, `PcmciAmiResult`, `Phase0MiScore`, `LaggedExogBundle`, `LaggedExogProfileRow`, `LaggedExogSelectionRow`, `LagRoleLabel`, `TensorRoleLabel`, `LagSelectorLabel`, `LagSignificanceSource` |
| Fingerprint entry points | `run_forecastability_fingerprint`, `run_batch_forecastability_workbench`, `run_ami_geometry_csv_batch`, `FingerprintBundle`, `ForecastabilityFingerprint`, `AmiInformationGeometry`, `AmiGeometryCurvePoint`, `BatchForecastabilityWorkbenchResult`, `ForecastingNextStepPlan`, `CsvGeometryBatchItem`, `CsvGeometryBatchResult` |
| Routing-validation entry points | `run_routing_validation`, `RoutingValidationBundle`, `RoutingValidationCase`, `RoutingPolicyAudit`, `RoutingValidationOutcome`, `RoutingValidationSourceKind`, `RoutingPolicyAuditConfig` |
| Analyzer facade | `ForecastabilityAnalyzer`, `ForecastabilityAnalyzerExog`, `AnalyzeResult` |
| Extension helpers | `compute_target_baseline_by_horizon`, `TargetBaselineCurves` |
| Lag-Aware ModMRMR surface | `run_lag_aware_mod_mrmr`, `LagAwareModMRMRConfig`, `LagAwareModMRMRResult`, `ForecastSafeLagCandidate`, `SelectedLagAwareFeature`, `RejectedLagAwareFeature`, `BlockedLagAwareFeature`, `PairwiseScorerSpec`, `ScorerDiagnostics`, `KnownFutureProvenance`, `LagLegalityLabel`, `NormalizationStrategy`, `SignificanceMethod`, `RejectionReason` |
| Diagnostic and result models | `ForecastabilityProfile`, `PredictiveInfoLearningCurve`, `SpectralPredictabilityResult`, `SpectralForecastabilityResult`, `OrdinalComplexityResult`, `ClassicalStructureResult`, `MemoryStructureResult`, `InterpretationResult`, `Diagnostics`, `MetricCurve`, `CanonicalExampleResult`, `CanonicalSummary`, `SeriesEvaluationResult`, `ForecastResult`, `BackendComparisonResult`, `ExogenousBenchmarkResult`, `RobustnessStudyResult`, `SampleSizeStressResult` |
| Config models | `BenchmarkDataConfig`, `CMIConfig`, `ExogenousBenchmarkConfig`, `MetricConfig`, `ModelConfig`, `OutputConfig`, `RobustnessStudyConfig`, `RollingOriginConfig`, `SensitivityConfig`, `UncertaintyConfig` |
| Dataset helpers | `generate_ar1`, `generate_white_noise`, `ar1_theoretical_ami`, `generate_demand_driver_panel`, `generate_lagged_exog_panel`, `generate_known_future_calendar_pair`, `generate_contemporaneous_only_pair` |
| Registry and validation helpers | `DependenceScorer`, `ScorerInfo`, `ScorerRegistry`, `default_registry`, `validate_time_series` |

## Input Screen Surface (v0.6.0+)

Use `run_input_screen` to decide which candidate drivers a model for a given
horizon should see. Every driver needs a `DriverAvailability` entry.

```python
from forecastability import DriverAvailability, generate_demand_driver_panel, run_input_screen

panel, truth = generate_demand_driver_panel(random_state=42)
result = run_input_screen(
    panel["filter_demand"].to_numpy(),
    {"units_commissioned": panel["units_commissioned"].to_numpy()},
    horizon=7,
    availability={
        "units_commissioned": DriverAvailability(role="delayed", publication_delay=3)
    },
    max_lag=21,
)
```

Key returned objects:

- `result.rows[*]`: verdict, reason code, cautions, legal and blocked lags, peak lag, cross-AMI, cross-pAMI, the highest retention and its lag, and per-lag evidence
- `result.drivers("use", "use_with_caution")`: names of the drivers with these verdicts
- `result.demand_pattern`: demand class of the target
- `result.significance`: how significance was decided
- `result.to_markdown()`: the verdict table

- `result.tie_break` (v0.7.0+): `TieBreakProvenance`, how repeated target values were separated; `None` if no value repeats
- `result.trend_removal` (v0.7.0+): `TrendRemovalProvenance`, how slow trends were removed; `None` if they were not

The keyword `trend_removal` (v0.7.0+) takes `"none"`, the default, or `"trailing_mean"`. The keyword and the two result fields are stable. Read the two provenance objects from the result; their classes are not exported at the top level.

The same `DriverAvailability` mapping is accepted by `run_lagged_exogenous_triage(horizon=..., availability=...)`, `LagAwareModMRMRConfig(availability=...)`, and `build_forecast_prep_contract(availability=...)`.

The screen measures association and redundancy. It is not a back-test and does not establish cause. See [how-to/screen_candidate_drivers.md](how-to/screen_candidate_drivers.md) and [reference/estimator_notes.md](reference/estimator_notes.md).

## Extended Forecastability Surface

Use `run_extended_forecastability_analysis` when you want the additive AMI-first
extended fingerprint and deterministic routing profile in one result.

```python
from forecastability import generate_ar1, run_extended_forecastability_analysis

series = generate_ar1(n_samples=300, phi=0.8, random_state=42)
result = run_extended_forecastability_analysis(series, max_lag=24)
```

Key returned objects:

- `result.fingerprint`: AMI geometry plus additive spectral, ordinal, classical, and memory blocks
- `result.profile`: deterministic `ExtendedForecastabilityProfile` derived from the fingerprint
- `result.routing_metadata`: JSON-safe execution metadata including whether the output is descriptive-only

Operational notes:

- `include_ami_geometry=False` or infeasible AMI geometry keeps the result descriptive-only. In that mode `recommended_model_families` and `avoid_model_families` stay empty and `result.routing_metadata["descriptive_only"]` is `True`.
- `run_triage(request, include_extended_fingerprint=True)` additively attaches `extended_forecastability_analysis` to `TriageResult` for non-exogenous routes only. Blocked runs and `goal="exogenous"` keep the additive field omitted from serialized output.
- CLI equivalent: `forecastability extended --csv data.csv --col value --format json`. Supported formats are `json`, `markdown`, and `brief`; the current non-JSON renderer is the same executive-style brief for `markdown` and `brief`.
- The profile provides descriptive family direction only. It does not fit models or integrate downstream frameworks.

## Lag-Aware ModMRMR Surface

> [!NOTE]
> ModMRMR is a project-defined mRMR variant proposed by Adam Krysztopa.
> It modifies the redundancy part of mRMR-style greedy selection by using
> multiplicative maximum-similarity suppression against already-selected features.

Use `run_lag_aware_mod_mrmr()` when you need forecast-safe sparse
covariate-lag selection before the `ForecastPrepContract` hand-off.

```python
from forecastability import (
    LagAwareModMRMRConfig,
    LagAwareModMRMRResult,
    PairwiseScorerSpec,
    run_lag_aware_mod_mrmr,
)
```

The same entry point and frozen models are also re-exported from
`forecastability.triage`.

`run_lag_aware_mod_mrmr()` is the live public use case. It orchestrates the
forecast-safe lag-domain builder and the deterministic greedy selector, then
returns `LagAwareModMRMRResult`.

The models below are the **frozen Pydantic result contracts** that define the
typed input and output surface for that use case.

| Model | Purpose |
| --- | --- |
| `run_lag_aware_mod_mrmr` | Public use case for the lag-aware sparse selector; returns `LagAwareModMRMRResult`. |
| `LagAwareModMRMRConfig` | Configuration: horizon, margin, candidate lags, scorer specs, relevance floor. |
| `ForecastSafeLagCandidate` | Single lagged covariate after legality assessment (legal or blocked). |
| `SelectedLagAwareFeature` | Selected candidate with relevance, max redundancy, final score, and diagnostics. |
| `RejectedLagAwareFeature` | Legal candidate not selected; preserves scores and rejection reason. |
| `BlockedLagAwareFeature` | Candidate blocked before scoring due to lag-cutoff violation. |
| `LagAwareModMRMRResult` | Full result payload: config, selected, rejected, blocked, scorer specs, notes. |
| `PairwiseScorerSpec` | Scorer specification: name, backend, normalization, significance method. |
| `ScorerDiagnostics` | Per-pair scorer diagnostics: raw value, normalized value, p-values, n_pairs, warnings. |

Key type aliases:

- `KnownFutureProvenance`: `"calendar"`, `"schedule"`, `"contractual"`, `"forecasted_input"`
- `LagLegalityLabel`: `"legal"`, `"blocked_lag_too_small"`, `"blocked_known_future"`, `"legal_known_future"`
- `NormalizationStrategy`: `"rank_percentile"`, `"surrogate_effect_clip"`, `"nmi_min_entropy"`, `"nmi_mean_entropy"`, `"none"`
- `SignificanceMethod`: `"none"`, `"upper_tail_mi_surrogate"`, `"bh_fdr_adjustment"`
- `RejectionReason`: `"below_relevance_floor"`, `"zero_final_score"`, `"max_features_reached"`, `"dominated_by_selected"`

Forecast-safe eligibility rule for ordinary measured covariates:

```text
k >= forecast_horizon + availability_margin
```

Known-future covariates bypass this filter only when declared with valid provenance
(`calendar`, `schedule`, `contractual`, or `forecasted_input`). Realized future
observations are never a valid bypass and must not be entered as known-future.

Operational notes:

- `LagAwareModMRMRResult.selected`, `rejected`, and `blocked` preserve the full
    decision surface rather than only the winners.
- `LagAwareModMRMRConfig.target_history_scorer` enables the optional
    target-history novelty penalty; if omitted, the selector uses the two-term
    `relevance * (1 - max_redundancy)` score.
- When a lag-aware result is passed into `build_forecast_prep_contract`, the
    hand-off surface preserves sparse lag rows in `ForecastPrepContract.covariate_rows`.

Related docs:

- [theory/lag_aware_mod_mrmr.md](theory/lag_aware_mod_mrmr.md)
- [code/lag_aware_mod_mrmr.md](code/lag_aware_mod_mrmr.md)
- [recipes/forecast_prep_to_external_frameworks.md](recipes/forecast_prep_to_external_frameworks.md)

## Fingerprint Surface

Use `run_forecastability_fingerprint` when you want the compact forecastability
fingerprint, AMI information geometry, and deterministic routing in one bundle.

```python
from forecastability import generate_fingerprint_archetypes, run_forecastability_fingerprint

series = generate_fingerprint_archetypes(n=320, seed=42)["seasonal_periodic"]
bundle = run_forecastability_fingerprint(
    series,
    target_name="seasonal_periodic",
    max_lag=24,
    n_surrogates=99,
    random_state=42,
)
```

Key returned objects:

- `bundle.geometry`: corrected-profile geometry, `signal_to_noise`, geometry structure, geometry horizon
- `bundle.fingerprint`: compact fingerprint fields (`information_mass`, `information_horizon`, `information_structure`, `nonlinear_share`, `signal_to_noise`)
- `bundle.recommendation`: deterministic model-family guidance and caution flags

> [!NOTE]
> `bundle.recommendation.confidence_label` is widened additively in v0.3.3.
> The original `high`, `medium`, and `low` meanings remain unchanged, and the
> new `abstain` value is emitted only when the routing policy returns zero
> primary families.

## Routing Validation Surface (v0.3.3+)

Use `run_routing_validation` when you need a typed audit of deterministic
family routing across the synthetic validation panel and, optionally, the
real-series sanity panel.

```python
from forecastability import RoutingPolicyAuditConfig, run_routing_validation

bundle = run_routing_validation(
    n_per_archetype=200,
    real_panel_path=None,
    config=RoutingPolicyAuditConfig(),
)
```

Key returned objects:

- `bundle.cases[*]`: per-case expected families, observed families, outcome, calibrated confidence label, threshold margin, and rule-stability
- `bundle.audit`: aggregate `pass` / `downgrade` / `fail` / `abstain` counts
- `bundle.config`: frozen versioned scalars used for the audit and calibration run

Operational notes:

- `RoutingValidationBundle` is additive on the stable `forecastability` facade.
- `RoutingValidationCase.confidence_label` and routed recommendation confidence labels now admit the additive `abstain` value.
- The canonical clean-checkout report command is `uv run python scripts/run_routing_validation_report.py --smoke --no-real-panel`.
- The report script writes the canonical markdown report to `outputs/reports/routing_validation/report.md`; the saved JSON bundle and report manifest live under `outputs/json/routing_validation/`.
- The deterministic-first agent example is `examples/univariate/agents/routing_validation_agent_review.py`; it recomputes a fresh deterministic bundle, and the saved report artifacts are authoritative for exact smoke-report counts.
- The optional live path remains downstream of the deterministic bundle.

For the outcome semantics and calibration math, see
[docs/theory/routing_validation.md](theory/routing_validation.md).

## CSV Geometry Batch Surface

Use `run_ami_geometry_csv_batch` when you want the deterministic fingerprint
workflow over a one-series-per-column CSV file with adapter-owned summary and
artifact writing.

```python
from pathlib import Path

from forecastability import run_ami_geometry_csv_batch

result = run_ami_geometry_csv_batch(
    Path("outputs/examples/ami_geometry_csv/inputs/synthetic_fingerprint_panel.csv"),
    output_root=Path("outputs/examples/ami_geometry_csv"),
    max_lag=24,
    n_surrogates=99,
    random_state=42,
)
```

Key returned objects:

- `result.items[*].bundle`: full deterministic bundle when the series is analyzable
- `result.items[*].skip_reason`: stable reason when a series is skipped conservatively
- `result.summary_csv_path`, `result.figure_path`, `result.markdown_path`: emitted adapter artifacts

## Batch Forecastability Workbench

Use `run_batch_forecastability_workbench` when you want one deterministic batch
pass that combines:

- triage ranking
- geometry-backed fingerprint routing
- per-series next-step forecasting plans
- batch-level technical and executive reporting inputs

```python
from forecastability import (
    generate_fingerprint_archetypes,
    run_batch_forecastability_workbench,
)
from forecastability.triage import BatchSeriesRequest, BatchTriageRequest

series_map = generate_fingerprint_archetypes(n=320, seed=42)
request = BatchTriageRequest(
    items=[
        BatchSeriesRequest(series_id=name, series=series.tolist())
        for name, series in series_map.items()
    ],
    max_lag=24,
    n_surrogates=99,
    random_state=42,
)
result = run_batch_forecastability_workbench(request, top_n=2)
```

Key returned objects:

- `result.items[*].triage_item`: ranked batch triage outcome
- `result.items[*].fingerprint_bundle`: geometry + fingerprint + routing when analyzable
- `result.items[*].next_step`: deterministic next-step forecasting plan
- `result.summary`: batch counts plus technical/executive summary strings

## Covariant Method Surface

Use `run_covariant_analysis` when you need a unified lag-by-driver table across pairwise, directional, and causal-discovery methods.

```python
from forecastability import generate_covariant_benchmark, run_covariant_analysis

df = generate_covariant_benchmark(n=1200, seed=42)
target = df["target"].to_numpy()
drivers = {name: df[name].to_numpy() for name in df.columns if name != "target"}

bundle = run_covariant_analysis(
  target,
  drivers,
  max_lag=5,
  methods=["cross_ami", "cross_pami", "te", "gcmi"],
  n_surrogates=99,
  random_state=42,
)
```

| Method token | What it computes | Conditioning scope tag |
| --- | --- | --- |
| `cross_ami` | Pairwise lagged CrossAMI curve | `none` |
| `cross_pami` | Target-history-conditioned lagged CrosspAMI curve | `target_only` |
| `te` | Transfer entropy curve (lagged directional dependence) | `target_only` |
| `gcmi` | Gaussian copula mutual information curve | `none` |
| `pcmci` | PCMCI+ parent graph (optional) | `full_mci` |
| `pcmci_ami` | PCMCI-AMI-Hybrid result (optional) | `full_mci` |

> [!CAUTION]
> `pcmci` and `pcmci_ami` are **computationally expensive** optional causal
> methods — a single run can take several minutes to hours depending on sample
> size, lag range, and CI-test backend.  They are designed for _confirmatory_
> causal screening after a fast pairwise pass, not as a default first step.
> Prefer `methods=["cross_ami", "gcmi"]` for fast initial screening.
>
> When causal discovery is required, set `pcmci_ami_ci_test="parcorr"` for a
> 50–200× speedup over the `"knn_cmi"` default.

> [!IMPORTANT]
> `n_surrogates` must be at least 99 for covariant runs because the bundle includes phase-surrogate significance semantics for CrossAMI rows.

## Lagged-Exogenous Triage Surface (v0.3.2+)

Use `run_lagged_exogenous_triage` when you need to classify each exogenous
driver as contemporaneous (multivariate diagnostic) or predictively useful at
specific lags, and to obtain a sparse lag map for forecasting tensor construction.

```python
from forecastability import generate_lagged_exog_panel, run_lagged_exogenous_triage

df = generate_lagged_exog_panel(n=1500, seed=42)
target = df["target"].to_numpy()
drivers = {name: df[name].to_numpy() for name in df.columns if name != "target"}

bundle = run_lagged_exogenous_triage(
    target,
    drivers,
    target_name="target",
    max_lag=6,
    n_surrogates=99,
    random_state=42,
)

# Inspect the sparse selected lags
for row in bundle.selected_lags:
    if row.selected_for_tensor:
        print(f"  {row.driver} @ lag={row.lag}  tensor_role={row.tensor_role}")
```

Known-future opt-in (e.g. calendar features whose $k=0$ value is available at prediction time):

```python
bundle = run_lagged_exogenous_triage(
    target,
    drivers,
    target_name="target",
    max_lag=6,
    n_surrogates=99,
    random_state=42,
    known_future_drivers={"holiday_flag": True},
)
```

CLI equivalent (smoke run):

```bash
MPLBACKEND=Agg uv run scripts/run_showcase_lagged_exogenous.py --smoke
```

| Type | Description |
| --- | --- |
| `LaggedExogBundle` | Composite typed output: profile rows, selection rows, driver list, known-future list |
| `LaggedExogProfileRow` | One lag-domain diagnostic row — correlation, cross_ami, cross_pami, lag_role, tensor_role, significance |
| `LaggedExogSelectionRow` | One sparse selection row — `selected_for_tensor`, `selector_name`, `tensor_role` |
| `LagRoleLabel` | `Literal["instant", "predictive"]` — chronological role at this lag |
| `TensorRoleLabel` | `Literal["diagnostic", "predictive", "known_future"]` — tensor-eligibility classification |
| `LagSelectorLabel` | `Literal["xcorr_top_k", "xami_sparse"]` — which selector produced the row |
| `LagSignificanceSource` | `Literal["phase_surrogate_xami", "phase_surrogate_xcorr", "not_computed"]` |

> [!IMPORTANT]
> `selected_for_tensor=True` is impossible at `lag=0` by default. Use `known_future_drivers`
> to opt in for features whose contemporaneous value is legitimately available at prediction time.
> [!NOTE]
> `lag_role="instant"` rows at `lag=0` are diagnostic. They document contemporaneous association
> but do not enter forecasting tensors without the `known_future_drivers` opt-in.

For method semantics, DTW omission rationale, and the sparse selector algorithm, see
[docs/theory/lagged_exogenous_triage.md](theory/lagged_exogenous_triage.md).

For the migrated walkthrough notebook, open
[`walkthroughs/03_lagged_exogenous_triage_showcase.ipynb`](https://github.com/AdamKrysztopa/forecastability-examples/blob/main/walkthroughs/03_lagged_exogenous_triage_showcase.ipynb)
in the sibling `forecastability-examples` repository.

> [!NOTE]
> Optional causal methods (`pcmci`, `pcmci_ami`) are skipped when causal dependencies are unavailable; the bundle records skipped methods in `metadata`.  These methods are confirmatory tools for targeted causal screening — they are not recommended for routine forecastability triage.

### `forecastability.triage`

Use the triage namespace when you need advanced batch, readiness, event, or bundle types that are intentionally grouped around the triage subsystem.

```python
from forecastability.triage import (
    BatchTriageRequest,
    BatchTriageResponse,
    ExtendedForecastabilityAnalysisResult,
    ReadinessReport,
    TriageEvent,
    TriageResultBundle,
    run_batch_triage_with_details,
    run_extended_forecastability_analysis,
)
```

| Category | Exports |
| --- | --- |
| Single-run models and helpers | `AnalysisGoal`, `ReadinessStatus`, `ReadinessWarning`, `ReadinessReport`, `MethodPlan`, `TriageRequest`, `TriageResult`, `assess_readiness`, `plan_method`, `run_triage` |
| Batch triage | `BatchSeriesRequest`, `BatchTriageRequest`, `BatchTriageItemResult`, `BatchSummaryRow`, `BatchFailureRow`, `BatchTriageResponse`, `BatchTriageExecutionItem`, `BatchTriageExecution`, `SUMMARY_TABLE_COLUMNS`, `FAILURE_TABLE_COLUMNS`, `run_batch_triage`, `run_batch_triage_with_details`, `rank_batch_items` |
| Extended forecastability models and helpers | `ExtendedForecastabilityAnalysisResult`, `ExtendedForecastabilityFingerprint`, `ExtendedForecastabilityProfile`, `ClassicalStructureResult`, `MemoryStructureResult`, `OrdinalComplexityResult`, `SpectralForecastabilityResult`, `run_extended_forecastability_analysis` |
| Diagnostic result models | `ForecastabilityProfile`, `PredictiveInfoLearningCurve`, `SpectralPredictabilityResult`, `ComplexityBandResult`, `LargestLyapunovExponentResult` |
| Event contract | `TriageEvent`, `TriageStageStarted`, `TriageStageCompleted`, `TriageError` |
| Result bundle contract | `TriageBundleWarning`, `TriageInputMetadata`, `TriageConfigSnapshot`, `TriageVersions`, `TriageNumericOutputs`, `TriageBundleProvenance`, `TriageResultBundle`, `build_triage_result_bundle`, `save_result_bundle`, `load_result_bundle`, `save_triage_result_bundle` |

> [!NOTE]
> `LargestLyapunovExponentResult` is part of the exported namespace but remains experimental and is excluded from automated triage decisions.

## Forecast Prep Contract (v0.3.4+)

After triage, use `build_forecast_prep_contract` to convert triage outputs into a typed,
machine-readable hand-off contract for downstream model families.

```python
from forecastability import ForecastPrepContract
from forecastability import LagRecommendation
from forecastability import CovariateRecommendation
from forecastability import FamilyRecommendation
from forecastability import build_forecast_prep_contract
from forecastability import forecast_prep_contract_to_markdown
from forecastability import forecast_prep_contract_to_lag_table
from forecastability.triage import ForecastPrepBundle
```

| Symbol | Description |
| --- | --- |
| `ForecastPrepContract` | Top-level typed result container for a completed forecast prep triage hand-off. Stable Pydantic model; use `.model_dump()` / `.model_dump_json()` as the canonical Python-dict and JSON export surfaces. |
| `LagRecommendation` | Typed lag recommendation row: driver name, lag offset, tensor role, and significance source. |
| `CovariateRecommendation` | Typed covariate recommendation: driver name, recommended role, and supporting evidence. |
| `FamilyRecommendation` | Typed model-family recommendation: family name, confidence label, and caution flags. |
| `build_forecast_prep_contract` | Use case that accepts a `TriageResult` plus horizon, frequency, and calendar options and returns a `ForecastPrepContract`. Re-exported from `forecastability` and `forecastability.triage`. |
| `forecast_prep_contract_to_markdown` | Framework-agnostic Markdown exporter for a `ForecastPrepContract`. Re-exported from `forecastability` and `forecastability.triage`. |
| `forecast_prep_contract_to_lag_table` | Framework-agnostic lag-table exporter for a `ForecastPrepContract`. Re-exported from `forecastability` and `forecastability.triage`. |
| `ForecastPrepBundle` | Composite bundle wrapping a `TriageResult` and the derived `ForecastPrepContract`. Available from `forecastability.triage`. |

> [!IMPORTANT]
> The contract is a **hand-off boundary**. It never imports any downstream library.
> Framework-specific wiring belongs in `docs/recipes/**` and (from v0.4.0) in the sibling
> `forecastability-examples` repository.

## Runtime Entry Points

These are the live repo entry points for non-import surfaces.

| Surface | Entry point | Notes |
| --- | --- | --- |
| CLI | `forecastability` | Packaged command wired to `forecastability.adapters.cli:main`; includes `triage`, `extended`, `triage-batch`, and `list-scorers` |
| Dashboard | `forecastability-dashboard` | Packaged command wired to `forecastability.adapters.dashboard:main` |
| HTTP API | `forecastability.adapters.api:app` | FastAPI application used with Uvicorn |
| CSV script | `scripts/run_ami_information_geometry_csv.py` | Repo script for one-series-per-column CSV batch geometry runs |
| Fingerprint showcase script | `scripts/run_showcase_fingerprint.py` | Canonical v0.3.1 prepared-archetype showcase with strict A1/A2/A3 verification |
| Routing validation report script | `scripts/run_routing_validation_report.py` | Canonical v0.3.3 report surface; use `--smoke --no-real-panel` for the clean-checkout path |

## Causal Discovery (v0.3.0+)

Causal structure recovery for multivariate time series requires the optional `tigramite`
dependency:

```bash
pip install "dependence-forecastability[causal]"
```

```python
from forecastability.adapters.tigramite_adapter import TigramiteAdapter
from forecastability.ports import CausalGraphPort
from forecastability.utils.types import CausalGraphResult
from forecastability.utils.synthetic import generate_covariant_benchmark, generate_directional_pair
```

| Symbol | Description |
|---|---|
| `TigramiteAdapter` | Wraps PCMCI+ from `tigramite` behind `CausalGraphPort`. Accepts `ci_test` of `"parcorr"` (default), `"gpdc"`, or `"cmiknn"`. Requires the `tigramite` optional extra. |
| `CausalGraphPort` | `@runtime_checkable` Protocol defining the `discover(data, var_names, *, max_lag, alpha, random_state)` contract. Use for type annotations and `isinstance` checks. |
| `CausalGraphFullPort` | `@runtime_checkable` Protocol extending the causal-discovery boundary with `discover_full(...) -> PcmciAmiResult` for the PCMCI-AMI hybrid path while still supporting `discover(...)`. |
| `CausalGraphResult` | Pydantic result model holding `parents`, `link_matrix`, `val_matrix`, and `metadata` from a completed PCMCI+ run. |
| `generate_covariant_benchmark` | Generates an 8-variable ground-truth system with known linear, mediated, redundant, contemporaneous, and nonlinear structural links. Primary fixture for adapter and covariant-model tests. |
| `generate_directional_pair` | Generates a simple $X \to Y$ directional pair for TE and GCMI validation. |

> [!WARNING]
> `CausalGraphPort` and `CausalGraphFullPort` live under `ports/` and `TigramiteAdapter` under `adapters/` —
> namespaces otherwise marked internal. These causal discovery symbols are the
> explicit exception: they are part of the Phase 1 covariant surface and intended
> for direct import. `generate_covariant_benchmark` and `generate_directional_pair`
> are now also part of the stable facade surface via top-level `forecastability`
> re-exports (with `forecastability.utils.synthetic` remaining valid).

## Schema Stability

Stable result models are Pydantic models, and their JSON field names are part of the contract.

- `.model_dump()` and `.model_dump_json()` on stable models are treated as compatibility-sensitive.
- Adding optional fields with safe defaults is backward-compatible.
- Removing fields, renaming fields, or changing types is a breaking change and requires migration notes in [reference/versioning.md](reference/versioning.md) and [../CHANGELOG.md](../CHANGELOG.md).

## Internal Namespaces

The layered tree under `src/forecastability/` is real and important for contributors, but it is not the primary import contract for integrators.

| Namespace | Role | Public import contract |
| --- | --- | --- |
| `forecastability.adapters.*` | CLI, dashboard, API, MCP, agent, settings, checkpoint, and presenter adapters | No, except the packaged commands and `forecastability.adapters.api:app` runtime entry point |
| `forecastability.bootstrap.*` | Internal bootstrap helpers such as output-directory wiring | No |
| `forecastability.diagnostics.*` | AMI-adjacent diagnostic helpers such as surrogates, CMI backends, and spectral utilities | No |
| `forecastability.metrics.*` | Metric computation and scorer registry internals | No direct import contract; use top-level re-exports |
| `forecastability.pipeline.*` | Analyzer, rolling-origin, and canonical pipeline internals | No direct import contract; use top-level re-exports |
| `forecastability.reporting.*` | Interpretation and report builders | No direct import contract |
| `forecastability.services.*` | Internal builder and orchestration helpers used by the facades and use cases | No |
| `forecastability.use_cases.*` | Canonical use-case implementations | No direct import contract; use `forecastability` or `forecastability.triage` |
| `forecastability.utils.*` | Internal config, dataset, type, plotting, and validation modules | No direct import contract beyond top-level re-exports |

## Minimal Stable Examples

```python
from forecastability import TriageRequest, generate_ar1, run_triage

series = generate_ar1(n_samples=300, phi=0.8, random_state=42)
result = run_triage(TriageRequest(series=series, max_lag=20, n_surrogates=99, random_state=42))
```

```python
from forecastability.triage import BatchTriageRequest, BatchSeriesRequest, run_batch_triage
```

For stability levels and migration expectations, see [reference/versioning.md](reference/versioning.md).

The following are explicitly out of scope for the stability contract:

- **`adapters/pydantic_ai_agent.py`** — deprecated shim; do not use in new integrations.
- **`adapters/llm/`** — experimental LLM narration adapters.
- **`adapters/mcp_server.py`** — MCP server tool schemas; part of the experimental MCP surface.
- **`adapters/cli.py`** — CLI entrypoint internals; the user-facing commands are the stable
  surface, not the adapter code behind them.
- **`services/`** — internal pipeline orchestration; may be refactored at any time.
- **`ports/`** — port protocols and implementations; internal hexagonal boundary.
- **`use_cases/requests.py`** — internal agent seam request types; explicitly not exported.
- **`use_cases/run_table_screen.py`** — internal; checks and screens a table for the browser page.
  In Python, use `run_input_screen`.
- **`adapters/browser_bridge.py`** — internal; the JSON bridge between the browser page and the
  package. Its functions and payloads may change in any release. The
  [browser page](how-to/screen_in_your_browser.md) itself is beta.

> [!NOTE]
> CLI, API, notebooks, MCP, and agents are optional access or narration layers around the same
> deterministic outputs. The Python import API documented here is the primary integration surface
> for programmatic use.
