# Changelog

All notable changes to this project are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

<!-- markdownlint-disable MD024 -->

## [Unreleased]

## [0.7.0] - 2026-12-27

> **v0.7.0 — Screen it in your browser.** You can now screen inputs without
> uploading your table. This release also fixes a problem with repeated target
> values and lets you remove slow trends. See the
> [release notes](docs/releases/v0.7.0.md) and the
> [migration guide](docs/migration/v0.6.x_to_v0.7.0.md).

### Added

- **Screen inputs in your browser** at <https://adamkrysztopa.github.io/dependence-forecastability/> (beta). Paste a table from Excel or open a CSV file. Say when each input is known. The page gives a verdict and a reason for every input it can test. The "Correlation against verdict" block shows the reason next to each verdict. It runs the same open-source Python package in your browser tab without uploading your table. Try the built-in example with known answers. You can download a checklist, save the result as JSON, and copy the Python call. See [Screen inputs in your browser](docs/how-to/screen_in_your_browser.md).
- **`run_input_screen(trend_removal="trailing_mean")`** compares each value with the trailing mean of its own series before testing. This helps the screen distinguish a signal from a trend shared by two growing series. Trend removal is off by default in Python and on by default in the browser.
- **The page checks your table before testing.** It explains when missing values, constant columns, columns with only a trend, or too little history prevent a verdict. It never fills in missing values or drops rows because a value is missing. If the table is short, the page reduces the largest lag and tells you.
- **`InputScreenResult.tie_break`** and **`InputScreenResult.trend_removal`** record how the screen prepared the series. Both are `None` if the screen made no changes.
- New pages include [Screen inputs in your browser](docs/how-to/screen_in_your_browser.md) and the [migration guide](docs/migration/v0.6.x_to_v0.7.0.md).

### Changed

- **Default results change only for targets with repeated values.** If any target value repeats, `run_input_screen` adds seeded noise to the target before testing. The maximum adjustment is half the smallest gap between distinct values, with a minimum of 0.001 standard deviations. The numbers differ from v0.6.0, and a verdict can change. All other default numeric results match v0.6.0. A byte-by-byte comparison with the v0.6.0 wheel for targets without repeats gave equal results in 11 of 11 tables (the built-in example and 10 made-up tables, with the same NumPy, SciPy, and scikit-learn versions on both sides, on Apple silicon).

### Fixed

- **Too many unrelated inputs passed when target values repeated.** With whole-number sales, v0.6.0 let 12 of 40 unrelated yes/no inputs through (`max_lag=40`, horizon 7), compared with 0 of 40 for a continuous target. The v0.7.0 results for continuous, whole-number, count, and zero-heavy targets were 0, 0, 1, and 1 of 40, in that order. For whole-number targets at `max_lag=40`, the count was 0 of 40.

### Deferred

- Deprecated import paths scheduled for removal in v0.7.0 will remain available until v0.8.0.
- Two changes to the defaults are now planned for v0.8.0. They affect the family-wise correction in `run_triage` and the per-lag rule for `informative_horizons`.

### Known limits

- "Exclude" means the screen found no signal. The input may still have an effect. The screen doesn’t run a back-test or establish cause and effect.
- **The screen misses many moderate effects.** In tests with an effect of about two thirds of a standard deviation on 15% of days, the screen detected it in 19 of 40 runs with whole-number targets and 20 of 40 with continuous targets. It detected a larger effect (+14 with a standard deviation of about 12) in 40 of 40 runs. For counts with a mean of about 2, it detected a 60% increase in 10 of 40 runs.
- For very low counts or a yes/no target, the added noise can be large relative to the spread of the values. We didn’t measure retention in those cases.
- Trend removal leaves weekly and yearly patterns in place. An input that follows the same calendar as the target can still pass. We haven’t tested trend removal at `max_lag` values from 7 to 9.
- The page handles one series at a time. Paste cells from Excel or open a CSV file. The page can’t open an `.xlsx` file. The full tests run in Chromium. Tests in Firefox and WebKit cover a complete run and privacy. We haven’t tested phones.
- The verdicts match the known answers in the built-in example. This demonstration alone can’t tell you how the screen will perform on other tables.

## [0.6.0] - 2026-12-27

> **v0.6.0 — Demand-ready triage.** Decide which drivers a forecasting model
> should see, using only lags that are known when the forecast is made. See the
> [migration guide](docs/migration/v0.5.x_to_v0.6.0.md).

### Added

- **`run_input_screen`** screens candidate drivers for a forecast horizon in one call. Each driver gets a verdict (`use`, `use_with_caution`, `borderline`, `exclude`), a reason code, and the evidence per lag. A driver is cleared when any significant lag keeps its signal after the target's own history, not only the strongest lag. The result renders as a Markdown table or a figure, and `build_forecast_prep_contract(input_screen=...)` exports the cleared drivers.
- **`DriverAvailability`** states when a driver becomes known: `known_future`, `past_only`, `delayed` with a publication delay, or `forecast_proxy`. The screen, `run_lagged_exogenous_triage`, `LagAwareModMRMRConfig`, and `build_forecast_prep_contract` accept it and never select a lag that is not known at the forecast origin.
- **`classify_demand_pattern`** reports smooth, erratic, intermittent, or lumpy demand (Syntetos–Boylan–Croston). The readiness report and the routing now warn about intermittent and lumpy series, for which the estimators are unreliable.
- **`TriageRequest.significance_correction`** selects per-lag, Romano–Wolf, Benjamini–Hochberg, or Benjamini–Yekutieli decisions. `TriageResult.significance` records what was used, and `ForecastabilityProfile.significant_horizons` lists the horizons above their own band.
- **`TriageRequest.n_jobs`** sets the number of surrogate workers. It never changes a result.
- **`generate_demand_driver_panel`** builds a synthetic demand panel with seven drivers and a known right answer for each.
- **Python 3.13 and 3.14** are supported.
- New pages: [Screen candidate drivers](docs/how-to/screen_candidate_drivers.md) and [Estimator notes](docs/reference/estimator_notes.md). New example: `examples/input_screen/screen_demand_drivers.py`.

### Changed

- **One default result changes.** For a series with fewer than 10% distinct values, the AMI bands now score the surrogates with the same Gaussian-copula estimator as the series. Before, the two used different estimators and the comparison was not valid. All other default numeric results are identical to v0.5.1.
- For intermittent and lumpy series the readiness status is now `warning`, and planning and routing add a caution.
- The reference triage (1000 points, 24 lags, 99 surrogates) takes 3.2 s instead of 4.9 s, about 1.5 times faster, with identical curves. `import forecastability` takes about half as long, because scikit-learn, matplotlib, and `scipy.stats` load on first use.
- The deprecated import paths announced for removal in v0.6.0 stay until v0.7.0.

### Fixed

- The documentation said that `run_triage` corrects for multiple lags by default. It does not, and did not in v0.5.x: each lag is tested alone. The pages now say so.
- A top-level `run_triage` call in a plain script failed on platforms that start workers with `spawn`. Workers now use joblib's loky backend, which also works without an `if __name__ == "__main__"` guard. With 99 surrogates on the reference series, the old pool took 4.5 s, loky 2.1–2.4 s, serial 5.4 s, and four threads 1.8 s; with 999, the pool took 10.5 s, loky 8.6 s, and threads 17.1 s.
- Settings hold API keys as `SecretStr`; read them with `.get_secret_value()`.
- The HTTP API rejects requests above 10,000 observations, 200 lags, or 1,999 surrogates with status 422. The limits are settings.
- The Tigramite adapters no longer change the global NumPy random state.
- `joblib` and `threadpoolctl` are declared dependencies.
- `bh` and `by` warn when there are too few surrogates to flag any single lag.
- Release workflow: pinned actions, one build for PyPI and the GitHub release, and a dependency audit.

## [0.5.1] - 2026-06-18

> **v0.5.1 — Hexagonal-migration hardening (internal structure only).**
> Completes the Strangler-Fig hexagonal migration. See the implemented plan
> [`docs/plan/implemented/v0_5_1_finish_hex_migration_plan.md`](docs/plan/implemented/v0_5_1_finish_hex_migration_plan.md).
> **No public-API change** — `api/__init__.py` is byte-stable and `__all__` is
> unchanged — and **no numeric or estimator change.**

### Architecture

- The top-level layer graph is now **acyclic** and enforced by
  `tests/test_architecture_boundaries.py`: `domain`/`ports` import only
  `domain`/`ports` (plus numpy/pandas/pydantic) among first-party packages,
  and no cross-layer import cycles remain.

### Internal

- Relocated legacy import paths into the hexagonal ring layers behind
  `DeprecationWarning` shims (removal in v0.6.0):
  `forecastability.diagnostics.*`, `forecastability.pipeline.*`,
  `forecastability.triage.*`, `forecastability.utils.*`,
  `forecastability.metrics.scorers`, and
  `forecastability.reporting.interpretation`.  The shims are **additive**;
  existing imports continue to work and emit a deprecation notice.

## [0.5.0] - 2026-05-25

> **v0.5.0 — Review-driven hardening: math honesty, architecture realignment,
> efficiency reset.**
> See the full migration guide at
> [`docs/migration/v0.4.x_to_v0.5.0.md`](docs/migration/v0.4.x_to_v0.5.0.md).

### Breaking changes

- **Default AMI estimator changed from KSG-I to KSG-II.**  `compute_ami`,
  `compute_pami_linear_residual`, `compute_ami_information_geometry`, and all
  surrogate-band scorers now use the unified Chebyshev `KSG2CurveKernel` by
  default.  Results will differ from v0.4.3 by a few percent on typical
  inputs.  Pass `estimator='ksg1_sklearn'` to reproduce v0.4.3 numerics
  exactly.

- **`compute_transfer_entropy` removed.**  Importing it now raises
  `ImportError`.  Replacements: `compute_transfer_entropy_ksg` (true Schreiber
  TE via Frenzel-Pompe KSG-CMI) and `compute_predictive_information_gain`
  (legacy residual-MI under an honest name).

- **Significance correction defaults to Romano-Wolf FWER** in
  `SignificanceCorrectionService`, `compute_significance_bands_corrected`, and
  the AMI information geometry.  Pass `correction='none'` to reproduce v0.4.3
  per-lag uncorrected behaviour.  *(Corrected in v0.6.0: `run_triage` and
  `compute_significance_bands` kept the per-lag bands.)*

- **`n_surrogates` default raised from 99 to 999.**  Code relying on the old
  default runtime cost must now pass `n_surrogates=99` explicitly.  The
  `ge=99` validation floor is unchanged.

- **`signal_to_noise` renamed to `informative_mass_fraction`.**  Affected
  types: `AmiInformationGeometry`, `ForecastabilityFingerprint`.  The caution
  flag value `"low_signal_to_noise"` is now `"low_informative_mass_fraction"`.
  Accessing the old attribute name raises `AttributeError` with a migration
  message.

- **`adapters/pydantic_ai_agent.py` shim removed.**  Importing from the old
  shim path raises `ImportError`.  Agent adapter paths have moved to
  `adapters/agents/{payloads,runtime}/`.

- **Dead DTOs removed.**  `use_cases/requests.py` and `use_cases/responses.py`
  are deleted.  `extensions.py` and `exog_benchmark.py` are moved into
  `use_cases/`.

- **Domain module import paths changed.**  18 modules are now under
  `src/forecastability/domain/`.  Deep internal imports will break.  Use the
  stable `forecastability` facade; see migration guide section 4.

### Added

- `compute_transfer_entropy_ksg` — true Schreiber transfer entropy via the
  Frenzel-Pompe KSG-CMI estimator
  (`src/forecastability/diagnostics/cmi_ksg.py`).
- `compute_predictive_information_gain` — honest rename of the legacy
  residual-MI estimator.
- `SignificanceCorrectionService` — Romano-Wolf step-down,
  Benjamini-Hochberg, and Benjamini-Yekutieli corrections across lags
  (`src/forecastability/services/significance_correction_service.py`).
- `RoutingConfidenceCalibrationAudit` frozen Pydantic model; calibration
  thresholds now derived from a stated precision target
  (`docs/calibration/v0_5_0_routing_confidence.md`).
- Physical `src/forecastability/domain/` package replaces the
  allowlist-virtual layer; architecture boundary tests now use structural
  directory walks.
- `forecastability.api` — curated ~25-name public surface;
  `forecastability._legacy` emits `DeprecationWarning` for notebook-compat
  names.

### Performance

- Vectorized hot loops: phase-randomization batching (single batched FFT call
  for all surrogates), ordinal pattern indexing, Theiler-window filter, DFA
  fluctuation (RVH-F04).
- Incremental QR partial-curve residualization replaces the previous
  loop-per-lag approach (RVH-F05).
- Request-scoped memoization in `run_triage` for `_scale_series`, Welch PSD,
  and AMI curve (RVH-F06).
- PBE-F28/29/30 performance budget tests added; budgets stored in
  `tests/perf_budgets.yml`.

### Architecture

- Physical `src/forecastability/domain/{models,value_objects,scoring_protocols}/`
  package created; 18 modules migrated from allowlist-virtual paths.
- `triage/comparison_report.py` split into domain model
  (`domain/models/comparison_report.py`) and renderer
  (`reporting/comparison_report_plots.py`).
- `adapters/agents/` and `adapters/llm/` merged into
  `adapters/agents/{payloads,runtime}/`.
- All PydanticAI tool return types converted to frozen Pydantic models
  (no `dict[str, Any]` on public boundaries).

### Fixed

- Fixed Frenzel-Pompe cutoff calculation in
  `compute_conditional_mutual_information_ksg` (Chebyshev radius was computed
  on the wrong axis; commit 6bdd532).
- Welch `nperseg` clamped to series length to prevent zero-division on short
  series (RVH-F07).
- Lyapunov exponent estimation switched to linear-window fit, eliminating
  noise sensitivity in the nonlinear oscillator branch (RVH-F07).
- `compute_pami_linear_residual` now emits `UserWarning` on low-cardinality
  inputs instead of silently computing on inappropriate data (RVH-F21).

### Internal

- Numerical golden tests: Gaussian-MI round-trip and KSG-II vs KSG-I
  regression-fixture diff (`tests/test_gaussian_mi_golden.py`,
  `tests/test_v0_5_0_regression_fixtures.py`).
- `n_surrogates >= 99` floor asserted inside
  `KSG2CurveKernel.estimate_surrogate_band`.
- Surrogate self-exclusion slot-0 assertion added in `KSG2CurveKernel`
  (RVH-F19).
- CMI sample-size rule updated to `N >= k^(d+2)` (RVH-F20).
- All public docstrings audited: pAMI linear-approximation disclosure,
  geometry-threshold heuristic disclosure, overstatement cleanup (RVH-F22).

## [0.4.3] - 2026-05-05

> **Lag-Aware ModMRMR sparse covariate-lag selection and release-surface hardening.**
> This release packages the now-landed lag-aware selector surface for
> forecast-safe covariate-lag triage ahead of the framework-neutral
> `ForecastPrepContract` hand-off. It remains a deterministic core-repo
> release: no model fitting, no downstream framework adapters, and no
> notebook-first implementation are added here.

### Added

- `run_lag_aware_mod_mrmr(...)` as the public lag-aware sparse selector on the
  stable `forecastability` facade and `forecastability.triage`, together with
  the frozen typed surface (`LagAwareModMRMRConfig`,
  `LagAwareModMRMRResult`, `ForecastSafeLagCandidate`,
  `SelectedLagAwareFeature`, `RejectedLagAwareFeature`,
  `BlockedLagAwareFeature`, `PairwiseScorerSpec`, and
  `ScorerDiagnostics`).
- Deterministic core showcase scripts
  `scripts/run_showcase_lag_aware_mod_mrmr.py` and
  `scripts/run_showcase_lag_aware_catt_mod_mrmr.py`, each writing JSON,
  tables, figures, and markdown summaries with bounded `--smoke` mode.
- Dedicated theory and code-map docs for the lag-aware selector surface in
  `docs/theory/lag_aware_mod_mrmr.md` and `docs/code/lag_aware_mod_mrmr.md`.

### Changed

- `README.md`, `docs/public_api.md`, `docs/examples_index.md`, and
  `docs/recipes/forecast_prep_to_external_frameworks.md` now document the
  lag-aware selector as a forecast-safe sparse covariate-lag step before the
  framework-neutral `ForecastPrepContract` hand-off.
- Smoke parity now includes both lag-aware showcase commands in
  `.github/workflows/smoke.yml`, keeping the fast-scorer and Catt-style
  selector paths aligned with the existing showcase smoke surface.
- Release-doc hardening now carries the lag-aware showcase commands through
  `docs/releases/release_checklist.md`, keeps lychee-offline checking explicit
  as CI-only when unavailable locally, and aligns the versioned release-prep
  surfaces for `0.4.3`.

### Notes

- mRMR and lag-aware / temporal mRMR-style selection are established.
  ModMRMR is a project-defined mRMR variant proposed by Adam Krysztopa. In
  this project, the variant is the forecast-safe lag-domain construction plus
  multiplicative maximum-similarity suppression against already-selected
  features.
- The core package remains framework-agnostic. This release does not add
  `darts`, `mlforecast`, `statsforecast`, `nixtla`, or any supported
  `to_<framework>_spec()` / `fit_<framework>()` helper.
- Rich walkthrough notebooks for this surface remain maintained as sibling-repo
  follow-up in `forecastability-examples`; no new core-repo notebook files are
  claimed here.

## [0.4.2] - 2026-05-04

> **AMI-first forecastability structure expansion.**
> This release extends the univariate forecastability fingerprint with additive
> spectral, ordinal, classical, and memory diagnostics, plus an extended
> routing/profile surface and CLI entry point. It remains a deterministic
> triage release: no model fitting, no framework-specific training helpers,
> and no causal-discovery expansion are added here.

### Added

- `run_extended_forecastability_analysis(...)` as the direct public entry point
  for the extended univariate fingerprint.
- `ExtendedForecastabilityAnalysisResult`,
  `ExtendedForecastabilityFingerprint`, and
  `ExtendedForecastabilityProfile` on the stable public facade and
  `forecastability.triage`.
- Additive spectral, ordinal, classical, and memory diagnostic blocks around
  the existing AMI-first fingerprint.
- `forecastability extended` CLI output surface for `json`, `markdown`, and
  `brief` rendering.
- Theory and usage docs for spectral forecastability, ordinal complexity,
  classical structure features, memory diagnostics, and the extended profile.

### Changed

- `run_triage(..., include_extended_fingerprint=True)` can now attach
  `extended_forecastability_analysis` for non-exogenous requests without
  changing the default triage contract.
- Deterministic routing now exposes `predictability_sources`,
  `recommended_model_families`, `avoid_model_families`, `signal_strength`, and
  `noise_risk` on `ExtendedForecastabilityProfile`.
- When AMI geometry is disabled or unavailable, the extended router switches to
  descriptive-only mode instead of emitting routing-grade family
  recommendations from secondary diagnostics alone.

### Notes

- The extended surface is **AMI-first**. The secondary diagnostics explain why
  a series may be forecastable; they do not replace lagged-information
  analysis.
- No downstream model fitting, forecasting-framework integration, or causal
  expansion ships in this release.

## [0.4.1] - 2026-05-03

> **Performance hardening, benchmark visibility, and fast-screening controls.**
> This release ships measurement infrastructure, correctness guards for significance services,
> work-avoidance for explicit method subsets, validation/scaling hygiene, a reduced eager import
> surface, and user-visible significance controls.  It does not yet eliminate the dominant
> surrogate/significance bottlenecks; those are identified and scoped for the next cycle.
>
> PCMCI and PCMCI-AMI remain supported but are explicitly defocused as confirmatory tools
> due to prohibitive runtime in practice.  Prefer `methods=["cross_ami", "gcmi"]` for
> fast initial screening; use `pcmci_ami_ci_test="parcorr"` when causal discovery is needed.

### Added

- `n_jobs_significance: int = 1` parameter on `run_covariant_analysis` — passes through to
  `compute_significance_bands_generic` so callers can opt into parallel surrogate evaluation.
- `yfinance` optional extra `[data]` — move `yfinance>=0.2` out of core dependencies into
  `pip install "dependence-forecastability[data]"` to reduce mandatory install weight.
- PCMCI/PCMCI-AMI defocus note in `docs/quickstart.md` and `docs/public_api.md` — explicitly
  documents confirmatory role, expense, and `parcorr` fast-path recommendation.

### Changed

- `n_surrogates` floor check in `run_covariant_analysis` and `run_lagged_exogenous_triage` now
  only enforces ≥ 99 when `significance_mode="phase"`; `significance_mode="none"` silently
  skips the check.
- `src/forecastability/__init__.py` reduced eager import surface: only the canonical core
  symbols (`run_triage`, `run_covariant_analysis`, `run_lagged_exogenous_triage`,
  `build_forecast_prep_contract`, primary request/result types, and `generate_ar1` /
  `generate_white_noise`) are imported at load time.  All other `__all__` symbols resolve
  lazily via `__getattr__`.
- Release title renamed from "Performance Bottleneck Elimination" to "Performance hardening,
  benchmark visibility, and fast-screening controls" to accurately reflect the delivered scope.
- Plan branch reference corrected from `feat/v0.4.1-performance-bottleneck-elimination` to
  `feat/performance-improvement`.

## [0.4.0] - 2026-04-29

> **Library-first slim release.** This release migrates all walkthrough and tutorial notebooks
> out of the core repository and into the companion
> [`forecastability-examples`](https://github.com/AdamKrysztopa/forecastability-examples)
> repository. The Python API is unchanged; no public symbol is removed or renamed.
> Rationale: [docs/plan/aux_documents/developer_instruction_repo_scope.md](docs/plan/aux_documents/developer_instruction_repo_scope.md).
>
> The v0.3.4 `ForecastPrepContract` sprint is demonstrated in the sibling repo's launch
> notebook
> [`walkthroughs/05_forecast_prep_to_models.ipynb`](https://github.com/AdamKrysztopa/forecastability-examples/blob/main/walkthroughs/05_forecast_prep_to_models.ipynb).

### Added

- Root `AGENTS.md` for Codex/agent-style coding tools — navigation order, routing rules, editing rules, and validation commands.
- `.github/copilot-instructions.md` for repo-wide GitHub Copilot guidance — triage-first routing rules and entry-point anchors.
- Path-specific instruction surfaces under `.github/instructions/` targeting Python source, notebooks, and planning docs.
- Expanded `llms.txt` as a concise routing surface for generic LLM consumers with an explicit forecasting-task routing rule.
- `examples/forecasting_triage_first.py` and `examples/forecasting_triage_then_handoff.md` — agent-facing triage-first examples that branch on `blocked` results.
- `scripts/run_triage_handoff_demo.py` — runnable triage-first demo with downstream hand-off framing.
- `docs/maintenance/llm_visibility_eval.md` — LLM-visibility evaluation harness with 5 benchmark prompts and pass/fail criteria.
- `forecastability-examples` sibling repository bootstrapped at <https://github.com/AdamKrysztopa/forecastability-examples> with its own `pyproject.toml`, locked `uv.lock`, two-axis CI matrix (`python ∈ {3.11, 3.12}` × `source ∈ {pinned, unpinned-main}`), and 15 migrated notebooks (git history preserved via `git filter-repo`).
- `docs/examples_index.md` — index of all migrated notebooks with destination URLs, issues table, and cross-references.
- `RELEASES.md` — paired release index listing sibling repo release tags alongside core release tags.
- `docs/development/local_workspace.md` and `scripts/bootstrap_local_workspace.sh` — documented local two-repo developer workflow.
- `forecastability.extensions` module: `TargetBaselineCurves`, `compute_target_baseline_by_horizon`, and `compute_k_sensitivity` — framework-agnostic causal-rivers analysis surface re-exported from the top-level `forecastability` namespace.
- `scripts/run_causal_rivers_analysis.py` and `configs/causal_rivers_analysis.yaml` — deterministic causal-rivers forecastability-triage script.
- `scripts/rebuild_causal_rivers_fixtures.py` — regression-fixture rebuild for the extensions surface.

### Changed

- README updated to include "Use this before model search" section framing downstream frameworks as post-triage consumers; adds "Tutorials, walkthroughs, and integrations" section pointing at the sibling repo.
- `pyproject.toml` keywords expanded with forecastability-triage, diagnostics, covariate, and hand-off discovery terms; `notebooks/` removed from sdist exclude list.
- `llms.txt`, `AGENTS.md`, and `.github/copilot-instructions.md` "Start Here" anchors updated: notebook entry removed, `docs/recipes/` and `docs/examples_index.md` added.
- `docs/reference/implementation_status.md` and `docs/explanation/surface_guide.md` notebook rows updated to sibling-repo links.
- `docs/recipes/forecast_prep_to_external_frameworks.md` gains forward-link table to sibling repo notebooks EX-NB-01 / EX-NB-02.

### Removed

- `notebooks/` directory — migrated to `forecastability-examples` with git history preserved.
- `outputs/notebook_runs/` directory — migrated and removed.
- `scripts/check_notebook_contract.py` and associated notebook-contract test files.
- Notebook CI plumbing (transition-banner sub-check and notebook-execution steps).

### Notes

- **Migration:** Notebook walkthroughs previously at `notebooks/walkthroughs/` and `notebooks/triage/` are now at <https://github.com/AdamKrysztopa/forecastability-examples>. Install and run them with `uv sync --frozen && uv run jupyter nbconvert --to notebook --execute walkthroughs/*.ipynb`.
- No runtime API-breaking changes. All v0.3.x public surfaces remain available under the same import paths.
- pAMI and all F1–F9 diagnostics remain project extensions, not paper-native guarantees.

## [0.3.6] - 2026-04-25

### Added

- `repo_contract.yaml` as the single machine-readable release-truth/docs-integrity contract surface.
- `scripts/check_repo_contract.py` and `scripts/sync_repo_contract.py --write` for deterministic contract validation and rewrites.
- `scripts/check_markdown_links.py` and `scripts/check_readme_surface.py` for internal docs-integrity and landing-surface policy checks.
- `scripts/check_published_release.py` for post-publish verification of PyPI version visibility and GitHub release-tag presence.
- `.github/workflows/repo-autofix.yml` for schedule/dispatch contract sync with PR-only write path.

### Changed

- CI now runs a dedicated `repo-contract` job with release-truth/docs-integrity checks.
- Release workflow now enforces tag/version parity, release-notes presence, and release-tag contract verification.
- PyPI publish workflow now executes post-publish verification using `scripts/check_published_release.py`.
- Regression fixtures/tests were expanded for repository-contract drift detection, idempotent sync behavior, and end-to-end checker smoke coverage.
- Root README landing surface and dependency-group naming now follow library-first contract policy (`notebook` -> `examples`).

### Notes

- This is a release-integrity automation update; no runtime API-breaking changes are introduced.

## [0.3.4] - 2026-04-24

### Added

- `ForecastPrepContract`, `LagRecommendation`, `CovariateRecommendation`,
  `FamilyRecommendation`, and `ForecastPrepBundle` typed result models
  (additive on `forecastability.utils.types`).
- `build_forecast_prep_contract(triage_result, *, horizon, target_frequency, ...)`
  use case (re-exported from `forecastability` and `forecastability.triage`).
- Framework-agnostic exporters `forecast_prep_contract_to_markdown(contract)` and
  `forecast_prep_contract_to_lag_table(contract)` (re-exported from `forecastability`
  and `forecastability.triage`). Pydantic `model_dump()` / `model_dump_json()` are
  documented as the canonical Python-dict and JSON export surfaces.
- Deterministic calendar feature service: `add_calendar_features=True` injects
  `_calendar__dayofweek`, `_calendar__month`, `_calendar__quarter`,
  `_calendar__is_weekend`, `_calendar__is_business_day`, and (when `calendar_locale`
  is set with the optional `[calendar]` extra installed) `_calendar__is_holiday`.
- Optional dependency extra: `[calendar]` (`holidays>=0.50`).
- Showcase script `scripts/run_showcase_forecast_prep.py` with a `--smoke` flag.
- Theory doc `docs/reference/forecast_prep_contract.md`.
- External-recipes doc `docs/recipes/forecast_prep_to_external_frameworks.md`
  with illustrative Darts / MLForecast / Nixtla mappings.

### Changed

- README install section documents the new `[calendar]` extra alongside the
  existing `[agent]`, `[causal]`, and `[transport]` extras.

### Notes

- The package remains **framework-agnostic**. No `darts`, `mlforecast`,
  `statsforecast`, or `nixtla` runtime, optional, dev, or CI dependency is
  introduced. Framework usage examples ship as illustrative recipes in
  `docs/recipes/**` and (from v0.4.0) in the sibling
  `forecastability-examples` repository. Rationale:
  [docs/plan/aux_documents/developer_instruction_repo_scope.md](docs/plan/aux_documents/developer_instruction_repo_scope.md).
- Existing public Pydantic field shapes are preserved. The Forecast Prep
  Contract is an additive surface.

## [0.3.3] - 2026-04-23

### Added

- `RoutingValidationCase`, `RoutingPolicyAudit`, `RoutingValidationBundle`, `RoutingValidationOutcome`, `RoutingValidationSourceKind`, and `RoutingPolicyAuditConfig` as additive typed routing-validation surfaces on `forecastability`.
- `run_routing_validation()` as the additive public routing-validation use case.
- `scripts/run_routing_validation_report.py` as the routing-validation markdown/JSON report generator, with `--smoke` and `--no-real-panel` flags.
- `docs/theory/routing_validation.md` covering the four audit outcomes, threshold-distance margin, rule-stability grid, calibrated confidence labels, and versioned scalars.

### Changed

- Routing confidence labels are widened additively so `abstain` is available alongside the existing `high`, `medium`, and `low` values. The new label is emitted only when the routing policy returns zero primary families.
- README, quickstart, and public API docs now document the routing-validation surface, the clean-checkout smoke report path, and the deterministic-first agent review example.

### Notes

- No v0.3.1 routing-rule semantics change is documented in this release. Any future change to `services/routing_policy_service.py` must be accompanied by a fixture refresh under `docs/fixtures/routing_validation_regression/expected/`.

## [0.3.2] - 2026-04-21

### Added

- `run_lagged_exogenous_triage()` — first-class lagged-exogenous triage facade classifying each
  exogenous driver by lag role and emitting a typed sparse lag map for forecasting tensor
  construction.
- `generate_lagged_exog_panel()` — synthetic panel generator for the lagged-exogenous triage
  surface (instantaneous, predictive-lagged, and uncorrelated driver archetypes).
- `LaggedExogBundle` — composite typed result: profile rows, selection rows, driver registry,
  and known-future driver list.
- `LaggedExogProfileRow` — one lag-domain diagnostic row covering standard cross-correlation,
  cross_ami (extended to `lag=0`), cross_pami, lag_role, tensor_role, and significance source.
- `LaggedExogSelectionRow` — one sparse selection row carrying `selected_for_tensor`,
  `selector_name`, and `tensor_role`.
- `LagRoleLabel` typed alias: `Literal["instant", "predictive"]` — chronological role at a lag.
- `TensorRoleLabel` typed alias: `Literal["diagnostic", "predictive", "known_future"]` —
  tensor-eligibility classification.
- `LagSelectorLabel` typed alias: `Literal["xcorr_top_k", "xami_sparse"]` — which selector
  produced the row.
- `LagSignificanceSource` typed alias: `Literal["phase_surrogate_xami",
  "phase_surrogate_xcorr", "not_computed"]`.
- `known_future_drivers` parameter on `run_lagged_exogenous_triage()` for explicit `lag=0`
  opt-in for features whose contemporaneous value is legitimately available at prediction time.
- Zero-lag ban enforced by default: `selected_for_tensor=True` is structurally impossible at
  `lag=0` without the `known_future_drivers` opt-in.
- Showcase script `scripts/run_showcase_lagged_exogenous.py` with `--smoke` and `--quiet` flags
  and strict agent-layer verification.
- CI smoke step added to `.github/workflows/smoke.yml` for the lagged-exogenous showcase.
- Release checklist extended with lagged-exogenous triage invariant checks.
- Theory document `docs/theory/lagged_exogenous_triage.md` covering role taxonomy, method
  semantics, sparse selector algorithm, known-future opt-in, and DTW omission rationale.
- Walkthrough notebook `notebooks/walkthroughs/03_lagged_exogenous_triage_showcase.ipynb`.

### Changed

- `cross_ami` lag profile extended to include `lag=0` so the contemporaneous MI diagnostic is
  visible alongside the predictive profile.
- README updated to present lagged-exogenous triage as a first-class workflow alongside
  univariate, covariant, and fingerprint surfaces.
- Public API and quickstart docs refreshed with lagged-exogenous triage entry points,
  known-future opt-in semantics, and cross-links.

### Migration notes

- No breaking import changes. All v0.3.0 and v0.3.1 surfaces remain unchanged.
- Integrators can adopt lagged-exogenous triage incrementally through
  `run_lagged_exogenous_triage()` without changing existing `run_triage()` or
  `run_covariant_analysis()` usage.
- `cross_ami` at `lag=0` is now included in the profile but was not emitted in v0.3.0/v0.3.1
  covariant bundles; existing integrations that skip `lag=0` rows are unaffected.

## [0.3.1] - 2026-04-19

### Added

- Geometry-backed fingerprint core for the v0.3.1 workflow: typed `AmiInformationGeometry` / `AmiGeometryCurvePoint` outputs, KSG-II + shuffle-surrogate AMI geometry service, and `signal_to_noise` as a first-class deterministic metric.
- Canonical `generate_fingerprint_archetypes()` helper for the shared univariate synthetic panel used by fingerprint examples and tests.
- Batch forecastability workbench surface: `run_batch_forecastability_workbench()`, typed next-step planning models, technical markdown output, and executive brief rendering for manager/product-owner workflows.

### Changed

- Refactored `run_forecastability_fingerprint()` to execute geometry first, build the fingerprint from corrected-profile outputs, and then route deterministically from the geometry-backed fingerprint.
- Extended fingerprint summaries, agent payloads, and live-agent strict fallback so geometry, fingerprint, and routing fields stay aligned across typed objects, markdown/JSON output, and agent-facing contracts.
- Added a batch example that runs triage, fingerprint routing, and deterministic A1/A3 agent handoff together from the shared synthetic panel.
- Updated theory/public API/quickstart/agent-layer docs to describe the geometry-backed fingerprint semantics and the new batch forecasting workbench.
- Clarified geometry horizon resolution semantics so explicit `max_horizon` is authoritative and `max_lag_frac` is only a fallback when explicit cap is absent.
- Extended `run_forecastability_fingerprint()` summary output with `evaluated_max_horizon` to distinguish requested lag cap from evaluated horizon count.

### Fixed

- Enforced directness-ratio range validation (`[0, 1]`, finite only) at both use-case and fingerprint-service entry seams to keep routing-threshold assumptions consistent.
- Added deterministic acceptance-mask algebra tests to lock strict `I_c(h) > m * tau(h)` behavior and prevent threshold-regression drift.

## [0.3.0] - 2026-04-17

### Added

- First-class covariant analysis facade in the stable package surface via `run_covariant_analysis` and covariant result models (`CovariantAnalysisBundle`, `CovariantSummaryRow`, `TransferEntropyResult`, `GcmiResult`, `CausalGraphResult`, `PcmciAmiResult`, `Phase0MiScore`).
- Unified covariant summary-table workflow covering `cross_ami`, `cross_pami`, `te`, `gcmi`, and optional causal methods (`pcmci`, `pcmci_ami`) with conditioning-scope metadata.
- Covariant showcase and walkthrough documentation path for benchmark-driven method comparison and interpretation.

### Changed

- README updated to present univariate triage and covariant-informative analysis as parallel first-class workflows.
- Public API and quickstart docs refreshed for v0.3.0 covariant entry points, method tokens, and optional causal install path.
- CI/release docs alignment extended for v0.3.0 covariant validation expectations.

### Fixed

- Replaced docs badge that relied on a missing GitHub Pages deployment environment with a stable in-repo docs badge.
- Replaced single-paper "based on" badge language with repository-consistent multi-paper plus original-method wording.

### Migration notes

- No breaking import changes for existing univariate triage integrations.
- Integrators can adopt covariant workflows incrementally through `run_covariant_analysis` without changing existing `run_triage` usage.

## [0.2.0] - 2026-04-14

### Changed

- Major source layout cleanup (hexagonal architecture preserved)
- Examples/scripts/notebooks reorganized and de-duplicated
- Full documentation sync with current code
- README total renovation (multi-paper triage focus)
- CI/CD hardened for PyPI releases

## [0.1.0] - 2026-04-13

### Release support contract

First PyPI release: `pip install dependence-forecastability` (distribution name `dependence-forecastability`; import namespace `forecastability` is unchanged).

| Surface | Support status |
| --- | --- |
| Deterministic core (`run_triage`, `run_batch_triage`, `ForecastabilityAnalyzer`, scorers) | **Stable** — primary public API |
| CLI (`forecastability triage`, `forecastability list-scorers`) | Supported |
| Dashboard (`forecastability-dashboard`) | Supported (optional) |
| FastAPI transport (`[transport]` extra) | Beta |
| Agent narration (`[agent]` extra) | Experimental |
| MCP server (`[transport]` extra) | Experimental |

pAMI and all F1–F9 diagnostics are project extensions, not paper-native guarantees.
F5 (Largest Lyapunov Exponent) is gated behind `experimental: true` and excluded from composite triage scores.

### Added

- Core AMI and pAMI forecastability analysis package with horizon-specific dependence curves and surrogate significance bands.
- Canonical and benchmark execution scripts with report artifact generation.
- Deterministic interpretation pipeline with Pattern A-E classification and recommendation outputs.
- Exogenous dependence analysis and scorer registry for multiple dependence metrics.
- Optional adapter surface for CLI, HTTP API/SSE, MCP server, and agent-based narration.
- **F1 — Forecastability Profile & Informative Horizon Set**: `ForecastabilityProfile` model and `ForecastabilityProfileService` — horizon-wise profile from AMI curve, surrogate-anchored informative horizons, non-monotone shape detection, model-selection recommendations (Catt 2026, arXiv:2603.27074).
- **F2 — Information-Theoretic Limit Diagnostics**: `TheoreticalLimitDiagnostics` model and service — MI ceiling under log loss, compression and DPI warnings; exploitation ratio reserved as schema placeholder (`supported: False`) (Catt 2026, arXiv:2603.27074).
- **F3 — Predictive Information Learning Curves**: `PredictiveInfoLearningCurve` model and `PredictiveInfoLearningCurveService` — EvoRate-style lookback curve via kNN MI in embedding dimension k, plateau detection, lookback recommendation, reliability warnings (Morawski et al. 2025, arXiv:2510.10744).
- **F4 — Spectral Predictability**: `SpectralPredictabilityScorer` implementing `SeriesDiagnosticScorer` — Welch PSD → spectral entropy → normalised predictability Ω (Wang et al. 2025, arXiv:2507.13556).
- **F5 — Largest Lyapunov Exponent** (experimental): `LyapunovExponentScorer` — Rosenstein LLE via delay embedding; gated behind `experimental: true`, never included in composite triage score (Wang et al. 2025, arXiv:2507.13556).
- **F6 — Entropy-Based Complexity Triage**: `PermutationEntropyScorer` + `SpectralEntropyScorer` implementing `SeriesDiagnosticScorer`, plus `ComplexityBandService` mapping (PE, SE) → complexity band (Ponce-Flores et al. 2020; Bandt & Pompe 2002).
- **F7 — Batch Multi-Signal Ranking**: Extended `run_batch_triage()` with optional diagnostic columns (spectral_predictability, permutation_entropy, complexity_band) from Phase 2 scorers (ForeCA-inspired; Goerg 2013).
- **F8 — Enhanced Exogenous Screening**: Inter-driver redundancy penalty with configurable `redundancy_alpha` + Benjamini-Hochberg FDR correction across drivers × horizons (CATS-inspired; Lu et al. 2024).
- **F9 — Benchmark & Reproducibility Expansion**: Diagnostic regression fixtures for F1-F6 (7 deterministic fixture series), frozen expected outputs with tolerance-aware comparison, rebuild/verify scripts, batch triage regression, exogenous benchmark extension for F8 fields.
- `SeriesDiagnosticScorer` protocol for univariate diagnostic scorers (spectral, entropy, Lyapunov), alongside existing `DependenceScorer`.
- Shared PSD/FFT utility `spectral_utils.py` — deterministic Welch PSD helper for spectral predictability and spectral entropy scorers.
- Triage extension examples (`examples/triage/`): 12 example scripts covering F1-F8 features and A1-A3 agent adapter demos.
- Triage extension notebooks (`notebooks/triage/`): 6 Jupyter notebooks — forecastability profile walkthrough, information limits, predictive info learning curves, spectral & entropy diagnostics, batch & exogenous workbench, agent-ready triage interpretation.
- Agent payload adapters: `triage_agent_payload_models.py` (9 Pydantic payload models + 9 factory functions), `triage_summary_serializer.py` (serialisation envelope with schema version), `triage_agent_interpretation_adapter.py` (deterministic interpretation + warning/experimental handling).
- Theory documentation for forecastability profiles, spectral predictability, entropy-based complexity, predictive information learning curves, and largest Lyapunov exponent.
- Release documentation: repeatable release checklist, v0.1.0 user-facing release notes, and PyPI publication flow guide.

### Changed

- Established the initial project baseline around paper-aligned AMI plus project-extension pAMI workflows.
- `run_triage()` output now includes forecastability profile, theoretical limit diagnostics, and (when enabled) spectral/entropy/learning-curve diagnostics.
- `TriageResult` model extended with optional diagnostic fields for F1-F6 outputs.
- `ScorerRegistry` now supports both `DependenceScorer` and `SeriesDiagnosticScorer` types with a `kind` discriminator.
- `BatchSummaryRow` extended with optional columns for new diagnostic scorers.
- `ExogenousScreeningWorkbenchConfig` extended with `redundancy_alpha` parameter.

### Fixed

- No fixes in the initial release.

### Deprecated

- No deprecations in the initial release.

### Removed

- No removals in the initial release.

### Migration notes

- No migration required for v0.1.0.
- Upgrade notes: [docs/releases/v0.1.0.md](docs/releases/v0.1.0.md)
