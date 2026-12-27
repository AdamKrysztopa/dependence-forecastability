<!-- type: reference -->

# v0.6.0 — Demand-Ready Triage: Ultimate Release Plan

**Plan type:** Actionable release plan — a one-call driver screen, availability-aware lags, a demand-pattern diagnostic, and a worked example
**Audience:** Maintainer, reviewer, statistician reviewer, Jr. developer
**Target release:** `0.6.0` — headline minor release; standalone
**Current released version:** `0.6.0`
**Branch:** `feat/v0.6.0-demand-ready-triage`
**Status:** Implemented; publication awaits maintainer approval (Phase 6, step 9)
**Last reviewed:** 2026-12-27

> [!IMPORTANT]
> **Scope (binding).** This release ships: `run_input_screen`, a one-call screen that returns a verdict per candidate driver; a typed driver-availability model honoured across the lag-selection surfaces; a demand-pattern diagnostic; an explicit significance contract for `run_triage`; a synthetic demand-panel generator with known ground truth; a worked example and an estimator notes page; Python 3.13 and 3.14 support; a lighter import and a faster surrogate path; and routine maintenance of the runtime, adapters, and release chain.
>
> It does **not** ship: any change to default numeric output; new estimators beyond the opt-in stretch items; benchmark studies; any forecasting-framework dependency; any file, dataset, figure, number, or wording from unpublished manuscripts.
> Driver document: [aux_documents/developer_instruction_repo_scope.md](../aux_documents/developer_instruction_repo_scope.md).

> [!NOTE]
> **Cross-release ordering.** Standalone. It consumes the acyclic layer graph from v0.5.1 and the correction service from v0.5.0. It bequeaths to v0.7.0 the decision on two defaults that this release only makes explicit and opt-in: family-wise correction in `run_triage`, and the per-lag horizon rule in the profile.

**Companion refs:**

- [v0.5.1 — Finish the Hexagonal Migration](v0_5_1_finish_hex_migration_plan.md) — shipped before
- [v0.5.0 — Review-Driven Hardening Plan](v0_5_0_review_hardening_ultimate_plan.md) — introduced `SignificanceCorrectionService`
- [planning_template.md](../planning_template.md) — section ordering
- [acceptance_criteria.md](../acceptance_criteria.md) — non-negotiable invariants

**Builds on:**

- implemented `0.3.2` `run_lagged_exogenous_triage` from `src/forecastability/use_cases/run_lagged_exogenous_triage.py`
- implemented `0.3.4` `build_forecast_prep_contract(..., known_future_drivers=...)` from `src/forecastability/use_cases/build_forecast_prep_contract.py`
- implemented `run_covariant_analysis` (`cross_ami`, `cross_pami`, per-lag `significance`) from `src/forecastability/use_cases/run_covariant_analysis.py`
- implemented `0.4.3` `LagAwareModMRMRConfig.availability_margin` from `src/forecastability/services/lag_aware_mod_mrmr.py`
- implemented `0.5.0` `compute_significance_bands(..., correction=...)` and `SignificanceCorrectionService`
- implemented `directness_ratio` and its `0.3` mediation boundary
- implemented `0.5.1` boundary test `tests/test_architecture_boundaries.py`

---

## 1. Why this plan exists

The package already holds every measure a practitioner needs to decide which inputs a model may see: cross-AMI for signal, cross-pAMI for what survives the target's own history, surrogate bands for significance, and a hand-off contract. What it lacks is the step that turns those measures into a decision. Today a user must call three use cases, write the lag-legality rule by hand for each driver, compute the retained share, and map the result to a verdict. That orchestration is the method; it belongs in the library.

This release makes the screen a first-class, typed, one-call surface, gives it an honest notion of *when each input becomes known*, teaches the readiness gate to recognise demand data that the estimators cannot handle, and shows all of it on one worked example with known ground truth.

> The release should let a downstream consumer answer two crisp questions:
>
> 1. For this horizon, which candidate inputs should a model see, and why?
> 2. Which lags of each input are actually known when the forecast is made?

> [!IMPORTANT]
> **Largest semantic risk: silent numeric drift.** Existing downstream work was computed with v0.5.1 defaults. Every change in this plan that would alter a default-argument result ships as an explicit opt-in. A default flip is a v0.7.0 decision, never a side effect. The second risk is over-reading a verdict: the screen establishes availability, association, and redundancy. It does not establish cause, and it is not a back-test.

### Planning principles

| Principle | Implication |
| --- | --- |
| Compose, do not re-estimate | `run_input_screen` orchestrates existing use cases. It adds no estimator. |
| Default numerics are frozen | A default-argument call to any existing function returns v0.5.1 numbers. |
| Availability before evidence | A lag that is not known at the forecast origin is never scored as usable, whatever its signal. |
| Verdicts carry reasons | Every verdict has a closed `Literal` reason code; human wording is rendered from it, never stored as free text. |
| Honest abstention | Where an estimator is not valid (heavy ties, intermittent demand) the result says so. |
| Fixes first | Fixes are done before new tools; each lands first as a failing test, then as a fix. |
| Additive only | New fields have defaults; no public symbol or field is renamed or removed. |
| Safe by default | The default call works in a plain script on every supported platform and Python version. |
| Hexagonal + SOLID | The screen is a use case; verdict logic is a pure service; rendering is an adapter. |

### Architecture rules

- The core package remains **framework-agnostic**: no `darts`, `mlforecast`, `statsforecast`, or `nixtla` imports at any tier.
- All new result models are **frozen Pydantic models** with closed `Literal` label fields and explicit `Field(...)` descriptions; no `dict[str, Any]` on a result type.
- New public symbols are **additively re-exported** from `forecastability` and `forecastability.triage`.
- New services live in `src/forecastability/services/`; new use cases in `src/forecastability/use_cases/`; no new top-level package.
- `random_state: int` only; serial and parallel runs are bit-identical; `n_surrogates >= 99` at every entry point.
- `directness_ratio > 1.0` stays a warning boundary, not positive evidence; the same holds for retention.
- pAMI and cross-pAMI are described as a linear approximation to conditional MI wherever they are named.
- No content from unpublished manuscripts enters the repository, its history, CI logs, or release notes.
- No new `# TODO` exclusion in `tests/test_architecture_boundaries.py`.

### Feature inventory

| ID | Feature | Phase | Priority | Status |
| --- | --- | --- | --- | --- |
| DRT-F00 | Typed contracts: `DriverAvailability`, `DriverScreenRow`, `InputScreenResult`, `DemandPatternReport`, `SignificanceProvenance` | 0 | P0 | Done |
| DRT-F01 | Availability service: legal lags from role, horizon, and publication delay | 1 | P0 | Done |
| DRT-F02 | `run_input_screen` use case and verdict service | 1 | P0 | Done |
| DRT-F03 | Availability honoured by `run_lagged_exogenous_triage`, `build_forecast_prep_contract`, `LagAwareModMRMRConfig` | 1 | P0 | Done |
| DRT-F04 | Demand-pattern diagnostic in readiness and routing | 1 | P0 | Done |
| DRT-F05 | Significance contract: `significance_correction`, provenance, `significant_horizons` | 1 | P0 | Done |
| DRT-F06 | Safe default call: `n_jobs` on `TriageRequest`, start-method-independent execution | 1 | P0 | Done |
| DRT-F07 | `generate_demand_driver_panel`: synthetic panel with ground-truth verdicts | 1 | P0 | Done |
| DRT-F08 | Screen rendering: Markdown table and one figure | 2 | P0 | Done |
| DRT-F09 | Worked example, how-to page, estimator notes page | 3 | P0 | Done |
| DRT-F10 | Tests and regression fixtures | 4 | P0 | Done |
| DRT-F11 | Python 3.13 and 3.14 support | 5 | P0 | Done |
| DRT-F12 | Lazy heavy imports | 1 | P1 | Done |
| DRT-F13 | Surrogate-band throughput | 1 | P1 | Done |
| DRT-F14 | Fixes: same-estimator null, adapters, packaging, CI and publish chain, gates | 2, 5 | P0 | Done |
| DRT-F15 | Docs and release engineering | 6 | P0 | Done |
| DRT-F16 | Stretch, opt-in: IAAFT surrogates; ARCH-LM volatility flag | 1 | P2 | Cut; not started |

**Order of work.** Fixes land first: DRT-F06, DRT-F05, DRT-F14, and DRT-F11, each preceded by its failing test. The new tools (DRT-F00–F04, F07–F10) build on the fixed base. P1 follows. P2 starts only when every P0 and P1 item is green.

### Deviations from the plan

Decided during implementation, each with its reason:

- **Significance over legal lags.** The screen uses a one-sided Romano–Wolf decision over the legal lags of each driver. The per-lag band of section 2.2 flagged 36–41% of unrelated autoregressive pairs; this decision flagged 1 of 60 at `alpha = 0.01`. `significance_correction="none"` gives the per-lag rule.
- **Retention that cannot be measured.** Below 10 observations per removed lag the regression also removes genuine signal. The verdict is then `use_with_caution` with the reason `target_history_not_conditioned`.
- **Intermittent and lumpy targets** cap the verdict at `use_with_caution`.
- **Known-future drivers** are tested from lag 0, not lag 1, because a booking or a holiday usually acts on its own day.
- **One call per driver**, so a verdict does not depend on which other candidates are screened.
- **Any significant lag can clear a driver**, not only the peak. With an autoregressive target the peak falls after the true effect, where the target's history already carries the driver; on `generate_covariant_benchmark` a true parent was excluded. A lag other than the strongest counts only if its cross-pAMI clears the surrogate noise. Lag 1 has no history in between and counts as kept.
- **A second test, on the target's innovations**, shares the family-wise error rate with the first. Without it `driver_nonlin_sq` was significant in 3 of 10 seeds. It replaces "adds no estimator" with one regression on known history. The rule was settled after seeing the benchmark seeds, so those seeds are not independent evidence for it.

### Baseline observations

Measured on `v0.5.1` (`904fa30`), Apple-silicon laptop, Python 3.12.16. These size the fixes; release messaging names them in one factual line.

| # | Observation | Where |
| --- | --- | --- |
| B1 | Docs describe Romano–Wolf as the default; the `run_triage` path uses per-lag bands | `CHANGELOG.md:58`; `use_cases/analyzer.py:282`; `services/diagnostics/surrogates.py:167` |
| B2 | Profile horizons come from one threshold, $\varepsilon = \min$ AMI over significant lags | `services/forecastability_profile_service.py:29-31` |
| B3 | A top-level `run_triage` call in a plain script fails under `spawn`; `TriageRequest` has no `n_jobs` | `surrogates.py:126`; `analyzer.py:482`. Python 3.14 makes `forkserver` the Linux default |
| B4 | `requires-python = ">=3.11,<3.13"`; core dependencies resolve on 3.13 and 3.14 | `pyproject.toml` |
| B5 | `import forecastability` takes 1.13 s; `sklearn` is 0.51 s of it | `services/diagnostics/cmi.py:9-12` |
| B6 | Reference triage ($n=1000$, `max_lag=24`, 99 surrogates): 10.7 s; serial AMI band 7.4 s, pAMI band 9.3 s | `kernels/ksg2_curve_kernel.py` |
| B7 | No per-driver publication delay; one global `availability_margin` | `services/lag_aware_mod_mrmr.py` |
| B8 | No ADI, CV², or zero-share diagnostic | `src/` |
| B9 | Workflow actions use tag refs; two tag workflows build separately; the publish gate includes `perf_budget` tests; Dependabot auto-merge has no semver limit | `.github/workflows/` |
| B10 | `joblib` imported but undeclared; API keys are plain `str`; tigramite adapters seed the global RNG without restoring it; HTTP request has no upper bounds | `pyproject.toml`; `adapters/` |
| B11 | `ty check` reports 20 unused `type: ignore`; 3 files fail `ruff format --check`; README announces v0.5.0 | `tests/`; `README.md:30` |

The full suite passes on this baseline: `uv run pytest -q -ra -n auto`, 7 min 31 s, 5 skips.

---

### Reviewer acceptance block

`0.6.0` is successful only if all of the following are visible together:

1. **Typed surface**
   - `DriverAvailability`, `DriverScreenRow`, `InputScreenResult`, `DemandPatternReport`, and `SignificanceProvenance` are frozen Pydantic models with closed `Literal` labels.
   - `from forecastability import run_input_screen, DriverAvailability, InputScreenResult, classify_demand_pattern, generate_demand_driver_panel` resolves; the same names resolve from `forecastability.triage`.
   - `DriverAvailability` rejects a negative `publication_delay` and a non-zero delay on a `known_future` driver.
2. **The screen**
   - `run_input_screen(target, drivers, *, horizon, availability, max_lag=40, n_surrogates=99, alpha=0.01, random_state=42, n_jobs=1) -> InputScreenResult`.
   - Each `DriverScreenRow` carries role, legal and blocked lags, peak legal cross-AMI and its lag, cross-pAMI at that lag, retention, significance over legal lags, verdict, and reason.
   - The screen imports no estimator directly: an AST test asserts it calls only existing use cases and the new pure services.
3. **Ground truth**
   - On `generate_demand_driver_panel(random_state=42)` the screen returns the generator's declared verdict for every driver, at 99 and at 999 surrogates.
   - The panel contains at least one driver per verdict and one driver whose raw correlation is the highest while its verdict is `exclude`.
4. **Availability**
   - No lag with $k < H + \delta_d$ is reported legal for a non-known-future driver, in the screen, the lagged-exogenous bundle, or the contract.
   - With availability omitted, every existing fixture is unchanged.
5. **Demand pattern**
   - `classify_demand_pattern(series) -> DemandPatternReport` is public and pure NumPy.
   - `ReadinessReport` warns for `intermittent` and `lumpy`; routing adds a caution and never raises confidence for those classes; `InputScreenResult.demand_pattern` is populated.
6. **Significance contract**
   - `TriageRequest.significance_correction: Literal["none", "romano_wolf", "bh", "by"] = "none"` reaches `compute_significance_bands`.
   - `TriageResult.significance` is a `SignificanceProvenance`, or `None` when surrogates were not computed.
   - The profile exposes `significant_horizons` beside the unchanged `informative_horizons`.
   - `tests/test_significance_contract.py` (marked `slow`) shows on white noise a per-lag false-positive rate near $\alpha$ for `"none"` and a family-wise rate within Monte-Carlo error of $\alpha$ for `"romano_wolf"`.
7. **Frozen default numerics**
   - Every existing fixture under `docs/fixtures/` is byte-identical, or its diff is listed and justified in the changelog.
   - The maintainer-local reproducibility gate (Phase 6, step 4) passes.
8. **Safe default call**
   - `tests/test_unguarded_script.py` runs a top-level `run_triage` script and a top-level `run_input_screen` script in subprocesses under `spawn` and `forkserver`; exit code 0.
   - Serial and parallel results satisfy `np.array_equal`.
9. **Rendering and example**
   - `InputScreenResult.to_markdown()` renders one row per driver; wording comes from reason codes.
   - `python examples/input_screen/screen_demand_drivers.py` runs on a fresh install with no extras and writes the table and one figure under `outputs/`.
   - `docs/how-to/screen_candidate_drivers.md` walks through the same example; `docs/reference/estimator_notes.md` covers the estimator, the surrogate null and per-lag bars, the units, and the linear approximation in pAMI.
10. **Python support**
    - CI is green on 3.11, 3.12, 3.13, and 3.14; classifiers, badge, and `requires-python` agree.
11. **Import and throughput**
    - `tests/test_import_surface.py`: after `import forecastability` in a fresh interpreter, `sklearn`, `matplotlib`, and `statsmodels` are absent from `sys.modules`.
    - `scripts/run_performance_baseline.py` records the reference triage before and after; the release notes state the measured ratio. Target: at least 1.5× end to end, with `np.array_equal` curves.
12. **Maintenance**
    - A tie-heavy test asserts one estimator for the observed statistic and all surrogates, or documents that the mismatch does not reproduce.
    - Every `uses:` line is pinned to a 40-character SHA; one tag workflow builds once and feeds both PyPI and the GitHub release; the publish gate runs `-m "not perf_budget"`; auto-merge is limited to patch and minor updates; `SECURITY.md` exists; a dependency-audit job runs.
    - `joblib` is declared; API keys are `SecretStr`; a test asserts `np.random.get_state()` is unchanged after a tigramite adapter call; `TriageHTTPRequest` rejects oversize inputs with HTTP 422.
13. **Clean gates**
    - `uv run ruff check .`, `uv run ruff format --check .`, `uv run ty check`, and `uv run pytest -q -ra -n auto -m "not perf_budget"` exit 0, with no `ty` warnings.
14. **Documentation**
    - README leads with the screen and its first example, which runs unchanged as `python example.py`.
    - `CHANGELOG.md` and `docs/releases/v0.6.0.md` lead with the new tools; maintenance sits in one short "Fixed" list, stated factually.
    - Pages that describe the significance default match the code.

---

## 2. Theory-to-code map

> [!IMPORTANT]
> Every junior developer MUST read this section before writing any code.
> This release is small in new mathematics but high in semantic risk: a wrong legality rule lets a model see the future, and a well-meant correction that changes a default breaks reproducibility for every existing user.

### 2.1. Notation

- $y_t$ — target; $x_{d,t}$ — driver $d$; $H \ge 1$ — forecast horizon; `horizon`.
- $\delta_d \ge 0$ — publication delay of driver $d$: $x_{d,s}$ becomes known at time $s + \delta_d$; `DriverAvailability.publication_delay`.
- $C_d(k)$ — cross-AMI between $x_{d,t-k}$ and $y_t$; $\tilde C_d(k)$ — cross-pAMI, the same after linearly removing the target's own intermediate past.
- $U_d(k)$ — per-lag surrogate upper band for $C_d(k)$.
- $\mathcal{L}_d$ — legal lags of driver $d$; `DriverScreenRow.legal_lags`.
- $k_d^\star = \arg\max_{k \in \mathcal{L}_d} C_d(k)$ — peak legal lag; `peak_lag`.
- $\rho_d = \tilde C_d(k_d^\star) / C_d(k_d^\star)$ — retention; `DriverScreenRow.retention`.
- $I_h$, $U_h$ — AMI of the target at lag $h$ and its per-lag band; $\mathcal{S} = \{h : I_h > U_h\}$.
- $\varepsilon = \min_{h \in \mathcal{S}} I_h$; $\mathcal{H}_\varepsilon = \{h : I_h \ge \varepsilon\}$ is `informative_horizons`.
- $N$ periods, $N_{+}$ with $y_t > 0$, mean $m_{+}$ and standard deviation $s_{+}$ of the positive values; $\mathrm{ADI} = N / N_{+}$, $\mathrm{CV}^2 = (s_{+}/m_{+})^2$.

### 2.2. Core algorithm

1. **Legal lags (F01).** A direct forecast of $y_t$ issued at $t - H$ may use $x_{d,t-k}$ iff $t - k + \delta_d \le t - H$. By role, over the tested range $1..K$:
   - `known_future`: $\mathcal{L}_d = \{1..K\}$; future values are supplied, so the history check does not govern.
   - `past_only`: $\mathcal{L}_d = \{k : k \ge H\}$.
   - `delayed`: $\mathcal{L}_d = \{k : k \ge H + \delta_d\}$.
   - `forecast_proxy`: evidence is read on realised values at $k \ge H$; the verdict is capped at `use_with_caution`, because production feeds a forecast of the driver.
2. **Evidence (F02).** One call to `run_covariant_analysis` with `methods=["cross_ami", "cross_pami"]` gives $C_d$, $\tilde C_d$, and the per-lag significance flag. `significant` $= \exists k \in \mathcal{L}_d : C_d(k) > U_d(k)$.
3. **Verdict (F02).** With `retention_hold = 0.30` (the existing mediation boundary) and `retention_floor = 0.10`, first match wins:

   | Condition | Verdict | Reason code |
   | --- | --- | --- |
   | $\mathcal{L}_d = \emptyset$ | `exclude` | `no_legal_lag` |
   | not `significant` | `exclude` | `no_significant_signal` |
   | role `known_future` | `use` | `known_future_signal` |
   | $\rho_d \ge$ hold, role `forecast_proxy` | `use_with_caution` | `forecast_proxy_holds` |
   | $\rho_d \ge$ hold | `use` | `holds_beyond_target_history` |
   | floor $\le \rho_d <$ hold | `borderline` | `weak_beyond_target_history` |
   | $\rho_d <$ floor | `exclude` | `redundant_with_target_history` |

4. **Demand pattern (F04).** Syntetos–Boylan–Croston cut-offs (2005): `smooth` ($\mathrm{ADI} < 1.32$, $\mathrm{CV}^2 < 0.49$), `erratic` ($\mathrm{ADI} < 1.32$, $\mathrm{CV}^2 \ge 0.49$), `intermittent` ($\mathrm{ADI} \ge 1.32$, $\mathrm{CV}^2 < 0.49$), `lumpy` (both above). `not_applicable` when any $y_t < 0$, when no $y_t = 0$, or when $N_{+} < 2$.
5. **Significance contract (F05).** `run_triage` passes `significance_correction` to `compute_significance_bands`. `"none"` yields $\mathcal{S}$; `"romano_wolf"` yields the step-down family-wise set. `significant_horizons` is that set; `informative_horizons` stays $\mathcal{H}_\varepsilon$.

### 2.3. Mathematical invariants

> [!IMPORTANT]
> Invariant A — no look-ahead: for every non-known-future driver, $\min \mathcal{L}_d \ge H + \delta_d$.
> Enforced by: a model validator on `DriverScreenRow` and on the lagged-covariate export.

> [!IMPORTANT]
> Invariant B — default equivalence: with new arguments omitted, every existing public function returns v0.5.1 output, at any `n_jobs`.
> Enforced by: existing fixtures plus `tests/test_significance_contract.py::test_default_matches_v0_5_1`.

> [!IMPORTANT]
> Invariant C — nesting: $\mathcal{S}_{\text{romano\_wolf}} \subseteq \mathcal{S}_{\text{none}} \subseteq \mathcal{H}_\varepsilon$.
> Enforced by: a property test over seeded synthetic series.

> [!IMPORTANT]
> Invariant D — retention is bounded evidence: $\rho_d$ is reported as computed; $\rho_d > 1$ sets a warning flag and is treated as $1$ by the verdict rule.
> Enforced by: `tests/test_input_screen_verdicts.py`.

> [!IMPORTANT]
> Invariant E — verdict totality and determinism: every (role, significance, retention) triple maps to exactly one row of the verdict table; identical inputs and `random_state` give identical results.
> Enforced by: an exhaustive table test and a rerun-equality test.

> [!IMPORTANT]
> Invariant F — one estimator per test: the estimator resolved for the observed series is used for every surrogate.
> Enforced by: `tests/test_same_estimator_null.py`.

---

## 3. Phased delivery

### Phase 0 — Domain contracts

**Scope.** DRT-F00. Types only, under `src/forecastability/domain/`.

**Acceptance criteria:**

- Reviewer item 1 passes.
- `TriageRequest` gains `significance_correction` and `n_jobs` with defaults that preserve Invariant B.
- `uv run python scripts/check_docs_contract.py --import-contract` and the boundary test pass.

### Phase 1 — Build logic

```mermaid
flowchart LR
    T["target, drivers, horizon"] --> AV["availability_service"]
    A["DriverAvailability per driver"] --> AV
    T --> CA["run_covariant_analysis"]
    T --> DP["demand_pattern_service"]
    AV --> VS["screen_verdict_service"]
    CA --> VS
    VS --> UC["run_input_screen"]
    DP --> UC
    UC --> R["InputScreenResult"]
    R --> MD["to_markdown / figure"]
    R --> FP["build_forecast_prep_contract"]
```

**Scope.** DRT-F01–F07, F12, F13, F16. Statistician sign-off is required on F01, F02, F04, and F05 before merge. `performance_engineer` owns F06, F12, and F13.

**Acceptance criteria:**

- Reviewer items 2–8 and 11 pass.
- `services/availability_service.py`, `services/screen_verdict_service.py`, and `services/demand_pattern_service.py` are pure and import nothing above `domain`.
- `generate_demand_driver_panel` returns the panel and a frozen ground-truth record (role, delay, and expected verdict per driver). Its scenario, driver names, and parameters are new to this repository.
- F06: the backend choice is recorded in the changelog with its measurement.
- F13: if 1.5× cannot be reached with bit-identical curves, ship the best bit-identical result and record the floor.

### Phase 2 — Exporters and adapters

**Scope.** DRT-F08 and the adapter and packaging part of F14.

**Acceptance criteria:**

- Reviewer item 9, first bullet; the figure function lives in the rendering adapter and imports `matplotlib` lazily.
- `build_forecast_prep_contract` accepts an `InputScreenResult` and exports only `use` and `use_with_caution` drivers at legal lags.
- Reviewer item 12, third bullet. HTTP bounds are settings with documented defaults.

### Phase 3 — Examples and showcase

**Scope.** DRT-F09.

**Acceptance criteria:**

- Reviewer item 9, second and third bullets.
- The example prints the verdict table next to plain correlations, so a reader sees where the two disagree.
- The how-to page states the boundaries: descriptive, association and redundancy only, not a back-test.

### Phase 4 — Tests and fixtures

**Scope.** DRT-F10.

**Acceptance criteria:**

- Test files named in the reviewer block exist and pass.
- New fixtures live under `docs/fixtures/input_screen/` with a rebuild script; existing fixtures are untouched.

### Phase 5 — CI

**Scope.** DRT-F11 and the workflow part of F14. Owned by `devops`.

**Acceptance criteria:**

- Reviewer items 10, 12 (second bullet), and 13 pass.
- Extras that do not resolve on 3.14 carry environment markers and a changelog note.

### Phase 6 — Docs and release

**Scope.** DRT-F15. Owned by `documenter` and `devops`.

**Release-deployment checklist:**

1. All gates in reviewer item 13 green locally and in CI on the four Python versions.
2. Version bumps: `pyproject.toml`, `__version__`, `CITATION.cff`, `repo_contract.yaml`, `README.md`, `llms.txt`.
3. `CHANGELOG.md`, `docs/releases/v0.6.0.md`, `docs/migration/v0.5.x_to_v0.6.0.md`, `RELEASES.md`.
4. **Maintainer-local reproducibility gate.** The maintainer reruns a frozen private study against the release candidate and compares with its stored outputs at relative tolerance $10^{-12}$. The gate, its inputs, and its outputs stay outside this repository. v0.5.1 passes it; the candidate must too.
5. Fixture rebuild scripts run clean; no unexpected diff.
6. `uv build`, `twine check`, wheel smoke test on 3.11 and 3.14.
7. Diff scan: nothing from unpublished manuscripts in the branch.
8. Independent review of the full diff; findings closed.
9. **Maintainer approval.** Nothing below happens without it.
10. Squash-merge to `main`; tag `v0.6.0`.
11. PyPI publish through Trusted Publishing; GitHub release from the same artifacts.
12. Smoke install from PyPI on 3.11 and 3.14.
13. Sibling `forecastability-examples` pin bump and notebook.
14. Announcement.
15. Move this plan to `docs/plan/implemented/`; update `docs/plan/README.md`.

**Repository settings for the maintainer** (not code; each needs approval): enable Dependabot alerts and secret scanning; protect `main` with the required CI checks; close superseded Dependabot PRs #30 and #37.

---

## 4. Out of scope

- Flipping the `run_triage` default to family-wise correction, or `informative_horizons` to the per-lag rule — v0.7.0, after one release of notice.
- Validation against fev-bench or GIFT-Eval — large; belongs in the sibling examples repository.
- A foundation-model routing label — the supporting evidence was not verified for this plan.
- Theiler window for KSG, rolling or structural-break stability, further entropy measures — next minor.
- Multivariate transfer entropy, partial information decomposition, joint multivariable forecastability — research track.
- Discrete or mixed-data MI estimators — this release detects and abstains; estimation follows once validated.
- A hosted documentation site.
- Any reference to, or material from, unpublished manuscripts. Citation metadata and companion material are added only after publication.
- Framework adapters and framework extras.

---

## 5. Open questions

1. **Parallel default (F06).** Serial default with explicit `n_jobs`, or a start-method-independent process backend kept as default? Recommended: decide by measurement after F12 and F13; serial if the reference call is under 5 s.
2. **Python upper bound (F11).** Recommended: no upper cap; CI defines what is supported.
3. **Routing label for intermittent demand (F04).** Recommended: caution only in 0.6.0; a new closed-`Literal` label changes fixtures for every consumer.
4. **`retention_floor`.** `0.10` is proposed; the statistician confirms it on the ground-truth panel across seeds.
