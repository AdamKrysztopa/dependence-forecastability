<!-- type: reference -->

# v0.7.0 — Screen It in Your Browser: Ultimate Release Plan

**Plan type:** Actionable release plan — the input screen as a static web page, a fix for targets with repeated values, and optional slow-trend removal
**Audience:** Maintainer, reviewer, statistician reviewer, Jr. developer
**Target release:** `0.7.0` — headline minor release; standalone
**Current released version:** `0.6.0`
**Branch:** `feat/v0.7.0-screen-in-browser`
**Status:** Implemented and verified on `065a75f` (2026-12-28); awaiting owner sign-off for publication
**Last reviewed:** 2026-12-28

> [!IMPORTANT]
> **Scope (binding).** This release ships: a static page that runs `run_input_screen` in the visitor's browser; a seeded tie-break for targets with repeated values; an opt-in `trend_removal` keyword on `run_input_screen`; typed input checks and a table use case behind the page; the site build, its tests, and a GitHub Pages workflow; and the release documents.
>
> It does **not** ship: any other change to a default numeric result; a new top-level export; the removal of any deprecated import path; a server, accounts, or storage; forecasting or model fitting; any material from unpublished manuscripts.
> Driver document: `docs/plan/aux_documents/developer_instruction_repo_scope.md` (kept locally; git ignores that folder).

> [!NOTE]
> **Cross-release ordering.** Standalone. It consumes the input screen, driver availability, demand-pattern diagnostic, and synthetic panel from v0.6.0, and the acyclic layer graph from v0.5.1. It bequeaths three items to v0.8.0: the removal of import shims whose notices say v0.7.0, and the two default changes that v0.6.0 deferred to this release (family-wise correction in `run_triage`, and the per-lag rule for `informative_horizons`).

**Companion refs:**

- [v0.6.0 — Demand-Ready Triage](v0_6_0_demand_ready_triage_ultimate_plan.md) — shipped before
- [v0.5.1 — Finish the Hexagonal Migration](v0_5_1_finish_hex_migration_plan.md) — layer graph and boundary tests
- [planning_template.md](../planning_template.md) and [acceptance_criteria.md](../acceptance_criteria.md) — structure and invariants

**Builds on:**

- implemented `0.6.0` `run_input_screen` from `src/forecastability/use_cases/run_input_screen.py`, and its result models in `domain/results/input_screen.py`
- implemented `0.6.0` `detect_driver_signal` and `classify_demand_pattern` from `src/forecastability/services/`
- implemented `0.6.0` `DriverAvailability` from `src/forecastability/domain/value_objects/availability.py`
- implemented `0.6.0` verdict, reason, and caution texts in `src/forecastability/adapters/rendering/input_screen.py`
- implemented `0.6.0` `generate_demand_driver_panel` from `src/forecastability/utils/synthetic.py`
- implemented `0.5.1` boundary tests in `tests/test_architecture_boundaries.py`

## 1. Why this plan exists

v0.6.0 gave the package a one-call answer to "which inputs should this forecast see?". The people who most need that answer work in Excel and will not install Python to find out whether it is useful. This release puts the same screen on a web page: paste a table, say when each input is known, read a verdict per input. The data stays in the browser tab.

Raw pasted data also exposes two weaknesses that a careful Python user could work around. Sales are whole numbers, and repeated values in the target make the current test pass unrelated inputs far too often: 12 of 40 unrelated yes/no inputs were not excluded, against 0 of 40 with a continuous target. And two columns that both grow look related: 29 of 30 unrelated pairs with a linear trend passed. We fix the first for everyone and offer a visible, tested option for the second.

> The release should let a visitor answer two crisp questions:
>
> 1. Which of my inputs should my demand forecast see, given when each one is known?
> 2. What did the tool check and change in my table before it answered?

> [!IMPORTANT]
> **Largest semantic risk: a verdict read as more than it is.** "Exclude" means "no usable signal found", not "no effect". The built-in example (panel seed 42) agrees with its known answers, but that is a **demonstration, not an accuracy rate**: one of its inputs, `filters_invoiced`, is right on only 4 of 8 other panel seeds in 0.6.0. No page text, document, or post may present seven out of seven as accuracy. The screen shows availability, association, and redundancy. It does not show cause, and it is not a back-test.

### 1.1. The announcement: the yardstick

The release is judged against this text. Every claim must be true and tested. Final wording belongs to the owner's writer.

> Which inputs should your demand forecast actually see?
> Drop in a spreadsheet with your sales and candidate inputs, and say when each input is known.
> About a minute later every input has a verdict: use, use with caution, borderline, or exclude, with the reason.
> Nothing is uploaded. The analysis runs inside your browser and runs the same open-source Python package.

| # | Claim | Proof | Condition on the wording |
| --- | --- | --- | --- |
| C1 | "Drop in a spreadsheet" | `parse_table.test.mjs` › `excel paste with decimal comma equals decimal dot`; `e2e.test.mjs` › `dropped csv reaches the preview` | The page takes a paste from Excel or a CSV file, not an `.xlsx` file. The writer must make this clear, or the claim is false. |
| C2 | "say when each input is known" | `e2e.test.mjs` › `availability options reach the request` | None |
| C3 | "About a minute later" | Measurement M3 | Kept only if M3 supports it (item 3 of the reviewer block). |
| C4 | "every input has a verdict ... with the reason" | `test_table_screen_rendering.py::test_every_screened_row_has_verdict_and_reason`; `test_table_screen.py::test_withheld_driver_has_finding_and_no_verdict` | True for every input that is tested and usable. An input that fails a check gets a plain message instead. |
| C5 | "Nothing is uploaded" | The three privacy tests in `tests/site/e2e.test.mjs` | None |
| C6 | "runs inside your browser" | `parity.test.mjs` › `example matches native on one worker` | None |
| C7 | "runs the same open-source Python package" | `test_build_site.py::test_build_json_matches_wheel`; `parity.test.mjs` | Never "to the last digit", unless M2 shows bit-identical results on Linux x86-64. Even then the claim names the example. |

### Planning principles

| Principle | Implication |
| --- | --- |
| Thin page | Everything statistical or textual lives in the wheel. JavaScript never merges, ranks, or words a result. |
| Default numerics are frozen | Only targets with repeated values change. All other default results match 0.6.0. |
| Calibration before convenience | Tie-breaking and trend removal ship with false-alarm tests that fail on the old behaviour. |
| Invalid input gets a message, not a verdict | No imputation and no dropping of rows with missing values. A missing value refuses the run (target) or withholds the input (driver). |
| Known in time by construction | A processed value at $t$ uses only values up to $t$. |
| Privacy that can be checked | Everything is served from one origin, a policy enforces it, and a positive control proves the policy works. |
| Additive only | No public name is added at the top level, renamed, or removed. |
| Honest numbers | Counts and times are reported with their conditions, also when they do not impress. |
| Hexagonal + SOLID | Services compute, use cases compose and return codes, adapters turn codes into text. |

### Architecture rules

- The core package stays **framework-agnostic**: no `darts`, `mlforecast`, `statsforecast`, or `nixtla` imports.
- New result models are **frozen Pydantic models** with closed `Literal` labels; requests use `extra="forbid"`; no `dict[str, Any]`.
- `forecastability.__all__` and `forecastability.api.__all__` do not change. `use_cases/run_table_screen.py` and `adapters/browser_bridge.py` are documented as **internal**; the page is **beta**; the keyword and the two result fields are **stable**.
- Use cases return codes. Only `adapters/rendering/` holds wording. No new `import_module` hop.
- `random_state: int` only; `n_surrogates >= 99`; serial and parallel runs are bit-identical.
- New arithmetic avoids BLAS and `Generator.uniform`. Measured between native and WebAssembly: `np.corrcoef` differed for 6 of 7 example drivers, `math.fsum` for none; `Generator.uniform` differed.
- Workers start only from `blob:` URLs, because a page policy does not govern a worker started from an ordinary URL. `site/` holds no Markdown, no Python, and no version number in JavaScript.
- No content from unpublished manuscripts enters the repository, its history, CI logs, or release notes. pAMI and cross-pAMI are called a linear approximation to conditional MI wherever they are named.

### Feature inventory

| ID | Deliverable | Phase | Priority | Owner | Files | Status |
| --- | --- | --- | --- | --- | --- | --- |
| SIB-F00 | Typed contracts: request, checks, preparation provenance, table result | 0 | P0 | `coder` | `domain/models/table_screen.py`, `domain/results/{input_checks,series_preparation,table_screen,input_screen}.py` | Done |
| SIB-F01 | Tie-break service and wiring (W1) | 1 | P0 | `coder` | `services/tie_break_service.py`, `use_cases/run_input_screen.py` | Done |
| SIB-F02 | Slow-trend removal and keyword (W2) | 1 | P0 | `coder` | `services/trend_removal_service.py`, `use_cases/run_input_screen.py` | Done |
| SIB-F03 | Input checks and `max_lag` reduction (W2) | 1 | P0 | `coder` | `services/input_check_service.py` | Done |
| SIB-F04 | Same-period correlation (W2) | 1 | P0 | `coder` | `services/same_period_correlation_service.py` | Done |
| SIB-F05 | Table use case and `combine_table_screens` (W2) | 1 | P0 | `coder` | `use_cases/run_table_screen.py` | Done |
| SIB-F06 | Presenter: labels, texts, checklist, Python call (W2) | 2 | P0 | `coder` | `adapters/rendering/{input_screen,table_screen}.py` | Done |
| SIB-F07 | JSON bridge (W2) | 2 | P0 | `coder` | `adapters/browser_bridge.py` | Done |
| SIB-F08 | The page (W3) | 3 | P0 | general-purpose agent | `site/` | Done |
| SIB-F09 | Site build with pinned, verified runtime (W3) | 3 | P0 | `devops` | `scripts/build_site.py`, `site/runtime.lock.json`, `tests/test_build_site.py` | Done |
| SIB-F10 | Package tests: unit, regression, calibration (W1, W2) | 4 | P0 | `coder`, audited by `statistician` | `tests/` (named below) | Done |
| SIB-F11 | Browser tests: parsing, parity, end to end, privacy (W4) | 4 | P0 | `coder` | `tests/site/` | Done |
| SIB-F12 | Measurements: calibration counts, real data, timings (W4) | 4 | P0 | `analyst` | section 6 of this plan; `docs/releases/v0.7.0.md` | Done |
| SIB-F13 | CI site job, Pages workflow, Dependabot (W5) | 5 | P0 | `devops` | `.github/workflows/{ci,pages}.yml`, `.github/dependabot.yml` | Done; not yet run on GitHub |
| SIB-F14 | Shim notices moved to v0.8.0 (W5) | 6 | P0 | `coder` | about 60 files under `src/`; find with `git grep "v0\.7\.0" src` | Done |
| SIB-F15 | README, CHANGELOG, release notes, how-to, migration guide, screenshot (W5) | 6 | P0 | `documenter` | see section 3, Phase 6 | Done |
| SIB-F16 | Writer pass on all user-facing wording | 6 | P0 | lead routes to writer | `site/js/strings.mjs`, rendering texts, F15 files | Done |
| SIB-F17 | Version bump, plan move, final gates (W5) | 6 | P0 | `devops`, `tester` | version files, this plan | Done |

Paths without a prefix are under `src/forecastability/`.

### Reviewer acceptance block

`0.7.0` is successful only if all of the following hold together. "M" numbers refer to the measurement record in section 6. Test files without a folder are in `tests/`; `.mjs` files are in `tests/site/`.

1. **Example on the page**
   - Seven verdicts equal both the package's known answers and the documented table: `e2e.test.mjs` › `example shows the seven expected verdicts`.
   - The page and the documents call it a demonstration: `e2e.test.mjs` › `example carries the demonstration note`, and a check in the final review.
2. **Parity**
   - Zero differing floats between the page's worker and native `browser_bridge` output: `parity.test.mjs` › `example matches native on one worker`, `... on the worker pool`, `... with trend removal on and off`, `tied target matches native`.
   - Floats are compared by their bits. The strict comparison is a release gate on Apple silicon. On Linux x86-64 the job records the number of differing floats as M2, and requires identical decisions and floats within `1e-6`, the repository's existing cross-platform tolerance. If M2 is zero, the strict comparison becomes the gate there too.
3. **Time**
   - M3 records the example end to end in headless Chromium, on one worker and on the pool, with the machine named, and with and without runtime start. Files served locally hide download time; the record says so.
   - "About a minute" stays only if the cold-start median of three runs on the pool is at most 75 s. Otherwise the post states the measured time.
4. **Privacy**
   - `e2e.test.mjs` › `positive control: a worker cannot reach a second origin`. The second server must log nothing.
   - `e2e.test.mjs` › `no request carries table data`. Every request is a same-origin `GET` without query or body, and no sentinel number or name appears.
   - `e2e.test.mjs` › `nothing is stored after a run`: no cookies, `localStorage`, `sessionStorage`, or IndexedDB entries.
   - The first two also run in Firefox and WebKit. If one fails, the page must refuse to run in that browser before release.
5. **Paste and files**
   - `parse_table.test.mjs` › `excel paste with decimal comma equals decimal dot`, `semicolon csv`, `thousands separators`, `ambiguous number format stops`, `date column with gaps, duplicates or wrong order stops`, `xlsx file is refused with instructions`.
6. **Ties**
   - `test_input_screen_calibration.py::test_tied_target_null` meets the bounds in section 2.4. The `calibration` tier proves the 40-seed bounds; the every-gate tier checks only its own 10-seed bounds. The integer case at `max_lag=40`, horizon 7 allows at most 2 of 40, against 12 of 40 in 0.6.0.
   - `test_input_screen.py::test_unrelated_flag_is_excluded_for_count_target` (fast) covers seeds 3, 13, and 15, which 0.6.0 gets wrong.
   - `test_input_screen.py::test_evidence_and_significance_use_the_same_prepared_target` (fast) asserts that the evidence and the significance test receive the same prepared target.
7. **Tie-free results are bit-identical to 0.6.0**
   - `test_tie_break_service.py::test_tie_free_target_is_same_object`: the same object returns, with `None`, and nothing is drawn.
   - `docs/fixtures/input_screen/expected/demand_panel_screen.json` has an empty diff against `main`.
   - M1: the 0.6.0 wheel and the branch, on one machine, over the example and at least five tie-free series; `model_dump_json(exclude={"tie_break", "trend_removal"})` equal as bytes.
8. **Trend removal**
   - `test_input_screen_calibration.py::test_trending_null`, `::test_step_flag_null`, and `::test_trending_null_fails_without_removal` meet the bounds in section 2.4. The `calibration` tier proves the 40-seed bounds; the every-gate tier checks only its own 10-seed bounds. All three count `row.significant`, for the roles in 2.4.
   - `::test_trending_null_at_small_max_lag` (`calibration` tier only) meets the same bounds at `max_lag=10`. If n = 730 misses its bound, the `max_lag` floor is raised; if only n = 88 misses, the minimum row count is raised. This plan is then amended.
   - `::test_panel_verdicts_with_trend_removal` gives 7 of 7 on seed 42 at `max_lag` 21 and 40, plain and trended.
   - `test_trend_removal_service.py::test_processed_values_are_causal` passes.
9. **Invalid input never yields a verdict**
   - `test_input_check_service.py::test_each_code` covers every code in section 2.2 for each column it applies to.
   - `test_table_screen.py::test_blocking_target_finding_refuses_run`, `::test_withheld_driver_has_finding_and_no_verdict`, and `test_table_screen_rendering.py::test_every_check_code_has_wording` pass.
   - `test_tie_break_service.py::test_ties_near_a_large_level_are_separated_around_the_middle_value`, `::test_values_that_cannot_be_separated_are_rejected`, `test_input_check_service.py::test_target_that_cannot_be_separated_refuses_the_run`, `::test_driver_that_is_flat_where_the_forecast_can_use_it`, and `::test_a_huge_requested_lag_builds_no_lags` pass.
10. **Splitting drivers across workers changes nothing**
    - `test_table_screen.py::test_combined_parts_equal_one_run` (trend removal on and off, one withheld driver) and `::test_combine_rejects_mismatched_parts` pass; `::test_combine_rejects_other_target_values` covers the fingerprint.
    - `e2e.test.mjs` › `the engine joins the results, not the page`: the final view comes from one `present` call with every input in column order.
11. **Typed surface and boundaries**
    - `InputScreenResult.tie_break: TieBreakProvenance | None` and `.trend_removal: TrendRemovalProvenance | None`, both `None` by default: `test_input_screen.py::test_provenance_fields_default_to_none`.
    - `test_public_api_contract.py` passes unchanged.
    - `test_architecture_boundaries.py` treats `browser_bridge` as a transport adapter and also scans `adapters/rendering/`.
    - `test_import_surface.py` shows that importing the bridge loads none of `pydantic_settings`, `statsmodels`, or `matplotlib`.
12. **Accessibility, layout, and recovery**
    - `e2e.test.mjs` › `keyboard alone completes the example`, `usable at 390 px`, `verdict chips have text labels`. Light and dark screenshots are reviewed by the lead.
    - `e2e.test.mjs` › `a stopped run can be repeated`, `one failed download does not end the run`, `one worker is left after a run`.
    - `parity.test.mjs` › `the copied Python call replays an imported table`: the call runs on the downloaded table, starting from a semicolon CSV with decimal commas, and gets the same result.
13. **Honest limits are visible**
    - The page, the how-to, and the release notes state the figures in section 2.5 and the sentence "'Exclude' means no signal was found, not that there is no effect" or the writer's equivalent.
14. **Gates**
    - `uv run ruff check .`, `uv run ruff format --check .`, `uv run ty check`, `uv run pytest -q -ra -n auto -m "not perf_budget and not calibration"`, `uv run pytest -q -ra -n auto -m calibration` (final revision and the triggers in section 2.4), and `uv run pytest -q -ra -m perf_budget` (serial) exit 0 on the final revision. Environment: `uv sync --python 3.12 --dev --all-extras`. Pytest output is never piped.
    - `npm --prefix tests/site test` exits 0 on the final revision.
    - Owner-run local reproduction gates (outside the repository) pass on the final revision.

## 2. Theory-to-code map

> [!IMPORTANT]
> Every junior developer MUST read this section before writing any code.
> The new arithmetic is short, but its order matters: breaking ties before the demand pattern is classified removes a safety cap, and a window that depends on the drivers makes the page and the package disagree.

### 2.1. Notation

- $y_t$ — target; $x_{d,t}$ — driver $d$; $n$ — rows in the table; `InputCheckReport.n_observations`.
- $H$ — `horizon`; $L$ — effective `max_lag`; `InputCheckReport.effective_max_lag`.
- $\Delta$ — smallest gap between distinct target values; $s_y$ — `y.std()`.
- $a = \max(\Delta / 2,\ 10^{-3} s_y)$ — half-width of the jitter; `TieBreakProvenance.half_width`.
- $W = \max(2L, 28)$ — trend window; `TrendRemovalProvenance.window`.
- $m_t = \frac{1}{W} \sum_{i=0}^{W-1} x_{t-i}$ — trailing mean, current value included.
- $k$ — lag; $\alpha$ — error rate; $p$ — max-statistic p-value over the tested lags.

### 2.2. Core algorithm

Order inside `run_input_screen` (fixed): validate settings; validate the raw target; `classify_demand_pattern` on the raw target; optional trend removal; tie-break; tests. The one prepared target feeds both `run_covariant_analysis` and `detect_driver_signal`.

1. **Tie-break (F01).** `break_ties(series, *, random_state) -> tuple[np.ndarray, TieBreakProvenance | None]`.
   - Trigger: any repeated value in the series the tests will use. No repeats: return the same object and `None`.
   - Otherwise $y'_t = y_t + a(2u_t - 1)$, with $u_t$ from `np.random.default_rng(np.random.SeedSequence(random_state, spawn_key=(1,))).random(n)`. It is drawn once, before the driver loop and before any worker starts.
   - Fallback: if any value still repeats after this step, the jitter is applied in centred coordinates, $(y_t - r) + a(2u_t - 1)$, with the same $a$ and $u_t$ and $r$ = `distinct[distinct.size // 2]`; `centred` is then `True`. If values still repeat, `ValueError` is raised; in the table screen this is the finding `inseparable_values`. Results without leftover ties are bit-identical to the audited form above.
   - Do not use `Generator.uniform`, and do not use `SeedSequence.spawn(1)[0]`, which gives a different stream. The surrogate phases use `default_rng(random_state)` with no spawn key, so the streams are separate.
   - Drivers are never jittered. There is no switch: this is a correctness fix.
   - `TieBreakProvenance`: `method: Literal["uniform_cell_jitter"]`, `n_repeated`, `share_repeated`, `half_width`, `random_state`, `centred: bool = False`.
2. **Trend removal (F02).** `trend_removal: Literal["none", "trailing_mean"] = "none"`; the page sends `"trailing_mean"`.
   - Drop the first $W - 1$ rows of every column, so all columns stay aligned. `InputScreenResult.n_observations` is the number of rows tested; `TrendRemovalProvenance.rows_dropped` holds $W - 1$.
   - Target: always processed. A driver with 12 or fewer distinct values: values untouched. Every other driver: processed.
   - A column with a value $\le 0$ uses the difference, $x_t - m_t$. For a strictly positive column, compute $r_t = x_t / m_t$ and $e_t = x_t - m_t$. Use the ratio if $|\mathrm{corr}(m, |r - 1|)| < |\mathrm{corr}(m, |e|)|$, else the difference. A correlation with a constant counts as 0.
   - Window means and these correlations use `math.fsum`, so that the ratio-or-difference choice cannot flip between platforms.
   - If the spread after removal is below $10^{-8}$ of the raw spread, the column is "only a trend". In a direct Python call this raises a `ValueError` that names the column; in the table screen it is a finding.
   - `TrendRemovalProvenance`: `method: Literal["trailing_mean"]`, `window`, `rows_dropped`, `target_operation`, `driver_operations`; an operation is `"ratio"`, `"difference"`, or `"unchanged"`.
   - `services/trend_removal_service.py` exposes `trend_window(max_lag) -> int`, `prepare_column(values, *, window, is_target) -> PreparedColumn`, and `remove_slow_trend`. `PreparedColumn` is a frozen dataclass with `values`, `operation: TrendOperation`, and `status: Literal["ok", "constant", "only_a_trend"]`. `prepare_column` never raises for these statuses, and the checks use it. `remove_slow_trend` calls it and raises `ValueError` unless the status is `"ok"`.
3. **Input checks (F03).** `check_table(request) -> InputCheckReport`. It runs on all columns before any driver is sent to a worker. With removal on, `constant_column` is also checked on the rows left after dropping $W - 1$, before `only_a_trend`; the check uses a non-raising result from the trend service. A constant column is detected by `min == max`, not by variance. Severity is `blocking`, `adjusted`, or `notice`.

   | Code | Target | Driver |
   | --- | --- | --- |
   | `missing_values`, `non_finite_values`, `constant_column`, `length_mismatch`, `only_a_trend` | refuse | withhold |
   | `inseparable_values` (repeated values cannot be separated) | refuse | – |
   | `history_too_short` | refuse | – |
   | `max_lag_reduced` | adjusted | – |
   | `no_lag_after_reduction` | – | withhold |
   | `retention_not_measurable`, `repeated_values`, `zero_heavy_target` | notice | – |

   - A driver is also withheld as `constant_column` when it does not vary in any row the forecast could use. With $m$ its smallest legal lag and `start` $= W - 1$ (0 with removal off), this holds if $m \le L$ and the raw values `x[start : n - m]` are all equal. The wording says that the column has one value in every row the forecast could use.
   - A requested lag is never turned into a list of lags, so a very large request costs nothing.
   - `repeated_values` describes the column as supplied. Whether ties were actually broken is read only from `tie_break`, because ties are judged after trend removal.
   - If every driver is withheld, the status is `refused`.
   - `zero_heavy_target` is `classify_demand_pattern(raw target).is_intermittent`, run only when the target has no blocking finding; `share` is `zero_share`.
4. **Reduced `max_lag`.** It depends on table length only, never on a driver.
   - `input_check_service.reduced_max_lag(n, *, requested, horizon, trend_removal) -> int | None`; `None` means refuse. The floor below applies only when reducing.
   - Removal off: needs $n \ge L + 51$, so the largest value is $n - 51$.
   - Removal on: needs $n \ge W - 1 + L + 51$, so the largest value is $\min(n - 78,\ \lfloor (n - 50) / 3 \rfloor)$. For $L = 40$ that is 170 rows.
   - Use the smaller of this and the requested value. A reduced value below the floor $\max(H, 7)$ refuses the run; the window is never shortened on its own. With removal on and $H \le 7$, fewer than 85 rows are refused.
   - Retention at every lag needs about $11L$ rows without removal and $W - 1 + 11L$ with it (519 for $L = 40$). Below that, `retention_not_measurable` is reported.
   - On the page, the largest lag starts at $\max(40, H)$ and cannot be set below $\max(H, 7)$. Otherwise a long horizon would exclude every past-only input just because of a page default.
5. **Correlation (F04).** Pearson with `math.fsum` on the columns as supplied, all rows, before trend removal. It is the number the visitor gets from Excel, labelled "correlation of your columns as given" (writer's wording).
   - For each column, only if `max - min <= 1e-6 * max(abs(x))`, `x[0]` is subtracted before the mean. Deviations are always scaled by a power of two, which is exact. Ordinary columns keep their bits: `test_same_period_correlation.py::test_ordinary_columns_keep_their_exact_bits` (600 pairs).
6. **Table screen (F05).** `run_table_screen(request, *, n_jobs=1) -> TableScreenResult` returns checks, correlations, and the screen. `combine_table_screens(parts)` joins single-driver results and raises `ValueError` unless settings (ignoring availability), length, effective `max_lag`, target findings, tie-break, and target trend provenance agree. Tie-break and trend provenance are compared only between parts that have a screen. A part whose driver is withheld contributes its findings. Rows, correlations, availability and `driver_operations` are joined in request order. The page sends every tested driver, including withheld ones. Correlations cover screened drivers only.
   - `target_fingerprint` is the SHA-256 over the row count and the float64 bytes of the target as supplied. `combine_table_screens` rejects parts whose fingerprints differ.
7. **Bridge (F07).** Four `str -> str` functions, one line of delegation each: `inspect_table`, `screen_table`, `present_screens`, `example_table`. Each returns a `BridgeReply`. A refused table is `ok=True` with `status="refused"`; it is not an error.
   - `example_table` copies `name`, `description`, `expected_verdict`, and `expected_reason` from `DemandDriverTruth`, and takes the label from `verdict_label`. The request uses `truth.target_name`, `truth.horizon` (7), `truth.max_lag` (21), `truth.availability()`, and `trend_removal="trailing_mean"`; other settings keep their defaults.
8. **Presenter (F06)**, in `adapters/rendering/table_screen.py`.
   - `check_message(finding) -> CheckMessage` formats a template from `_CHECK_TEXTS: dict[tuple[InputCheckCode, scope], str]` with the finding's `column`, `count`, `share`, `first_position + 1`, `requested`, and `used`.
   - `present_table_screen(result)` sets `python_call=None` when the run is refused.
   - `render_python_call(result) -> str` reads `table = pd.read_csv("screened_table.csv", float_precision="round_trip")`, quotes names with `repr`, and includes screened drivers only. The page offers `screened_table.csv` under "Download the table as read".

### 2.3. Mathematical invariants

| Invariant | Statement | Enforced by |
| --- | --- | --- |
| A — tie-free identity | if all $y_t$ are distinct, `break_ties(y)` returns `y` itself, and with default arguments every result equals 0.6.0. | `test_tie_break_service.py::test_tie_free_target_is_same_object`, the untouched fixture, and M1. |
| B — the jitter stays inside its cell | $\lvert y'_t - y_t\rvert \le a$. In centred form, $y_t$ is replaced by $y_t - r$. When $a = \Delta / 2$, values from different levels keep their order. | `test_tie_break_service.py::test_jitter_stays_inside_cell`, which allows for floating-point rounding. |
| C — causal level | for a fixed operation, the processed value at $t$ depends only on $x_s$ with $s \le t$. | `test_trend_removal_service.py::test_processed_values_are_causal`, which changes every value from $t_0$ on and requires identical earlier output. |
| D — separability | the jitter depends only on the prepared target and `random_state`; $W$ depends only on $L$; $L$ depends only on the request and $n$; the operation depends only on its own column. So single-driver results combine to the joint result. | `test_table_screen.py::test_combined_parts_equal_one_run`. |
| E — no verdict from invalid input | `status == "refused"` if and only if `screen is None`, and the screen's rows equal `checks.screened_drivers` in order. | validators on `TableScreenResult` and `InputCheckReport`. |
| F — determinism | the same input and `random_state` give the same result at any `n_jobs`. | `test_input_screen.py::test_tied_target_is_deterministic_across_workers`. |
| G — demand pattern first | the pattern is classified on the raw target, so the intermittent cap survives tie-breaking and trend removal. | `test_input_screen.py::test_intermittent_target_is_flagged_and_capped`, unchanged. |

### 2.4. Evidence and acceptance bounds

Measured by the statistician on 2026-12-27, one macOS arm64 machine, package 0.6.0; $n = 730$, 99 surrogates, unless stated.

**Tie rule.** Unrelated yes/no driver, lags 0–14, counts at $p \le .01 / .05 / .10$. Expected for 180 seeds: 1.8 / 9 / 18.

| Target | 0.6.0 (40 seeds) | Gaussian jitter, $10^{-3}$ sd (180) | Uniform cell (180) |
| --- | --- | --- | --- |
| Integer, 63 levels | 7 / 16 / 24 | 4 / 17 / 33 | 0 / 8 / 17 |
| Counts, mean about 2 | 11 / 26 / 32 | 1 / 12 / 22 | 1 / 9 / 17 |

**Tie bounds.** 40 fixed seeds per shape, default `alpha=0.01`; shapes continuous, integer, counts, zero-heavy; yes/no driver, `known_future`. All shapes run at `max_lag=14`, as measured; the integer case also runs at `max_lag=40`, as four parametrised tests (`test_tied_target_null_at_max_lag_40`) that share a per-seed cache; each asserts the full bound.

| Bound | Chance of failing at a true 1% rate |
| --- | --- |
| Each shape: at most 2 of 40 | 0.75% per shape |
| All four together: at most 5 of 160 | 0.57% |

0.6.0 gave 5 to 11 of 40 on the tied shapes, so the test separates the two.

**Trend method.** Unrelated pairs, 30 seeds, `max_lag=21`, counts at $p \le .01 / .05 / .10$ (expected 0.3 / 1.5 / 3):

| Method | Linear | Random walk | Growth | Yearly wave |
| --- | --- | --- | --- | --- |
| None | 29 / 30 / 30 | 8 / 14 / 16 | 30 / 30 / 30 | 1 / 1 / 4 |
| Trailing mean, $2 \times$ `max_lag` | 0 / 1 / 2 | 1 / 2 / 3 | 0 / 1 / 2 | 0 / 0 / 3 |
| Centred mean, $2 \times$ `max_lag` | 0 / 1 / 2 | 0 / 1 / 2 | 0 / 2 / 3 | 1 / 2 / 3 |

Growth series were logged before the filter in this table only. Trailing and centred are equally calibrated; trailing is chosen for Invariant C, not for a measured leak.

**Trend bounds.** Removal on, 40 fixed seeds, horizon 7, `alpha=0.01`. Counted: runs with at least one significant legal lag (`row.significant`), for both roles.

| Bound | Chance of failing at a true 1% rate |
| --- | --- |
| Each case (linear, walk, growth), each role: at most 3 of 40 | 0.07% |
| Three cases together, each role: at most 5 of 120 | 0.14% |
| Step flag, both trend types, each role: at most 3 of 40 (full tier only) | 0.07% |

- Roles are `known_future` and `past_only`. With removal off, linear and growth must each exceed 30 of 40 significant at `max_lag=21`. Verdicts are not counted: for `past_only` the redundancy rule hides most false signals (2 and 10 of 40 not excluded, against 38 and 40 significant).
- Each trending case draws from its own seed stream, keyed by the case index and not by a value that two cases can share.
- Measured with removal on and independent streams, of 120 per role (`known_future` / `past_only`): 0 / 1 at `max_lag=21`, 0 / 3 at `max_lag=10`, 1 / 1 at $n = 88$. Sixty further seeds per case gave 3 / 3 of 180.
- At $n = 88$ with removal off, linear reached only 15 / 9 of 40, so that control case is weak evidence; growth reached 39 / 32.
- The main trend tests run at `max_lag=21`; the analyst records `max_lag=40` as M5. Cases are separate test parameters, so that `-n auto` spreads them.
- **Small `max_lag`.** Linear, walk, and growth, both roles, at `max_lag=10`, for $n = 730$ and for $n = 88$, the length at which the reduction gives 10. Same bounds. Values 7 to 9 are untested; the release notes say so.
- The final ratio-or-difference rule has been run on growth (1 and 0 of 40) and on step flags (2, 0, 0, and 1 of 40 not excluded). The other full-screen counts used an earlier rule, so the calibration test is the first complete check of the final one.

#### Two tiers

| Tier | Seeds and settings | Bounds |
| --- | --- | --- |
| **Every gate**, inside the standard suite | Seeds 0–9; `max_lag` 14 for the tie shapes and 21 for the trends. All fast tests and the panel test stay. | At most 1 of 10 per case; at most 2 of 40 pooled over the tie shapes; at most 2 of 30 pooled over the trends, per role; trend control at least 6 of 10 |
| **Full calibration**, pytest marker `calibration` | All 40 seeds, including `max_lag=40` and the small-`max_lag` cases | Every bound in this section |

- The every-gate tier is a regression check, not calibration evidence: with the tie fix off it catches only the counts shape (4 of 10).
- If the every-gate tier fails, run the full tier and find the cause. Do not change seeds or bounds to pass.
- The every-gate tie bound, 2 of 40 pooled, is met exactly with the fixed seeds. The statistician accepts this for a regression check.
- Full calibration runs on the final release revision; on any change to the screen, tie-break, trend, surrogate, scorer, or correction code, or to the NumPy, SciPy, or scikit-learn versions; and weekly in CI. The workflow applies the wider rule of Phase 5.

**Panel, seed 42, final rule.** 7 of 7 at `max_lag` 21 and 40. With growth or decline multiplied into every column: 5 of 7 with removal off, 7 of 7 with it on. On panel seeds 1–8 at `max_lag=21`, `filters_invoiced` was right 4 of 8 (plain, off), 5 of 8 (plain, on), 6 of 8 (trended, off), and 4 of 8 (trended, on).

### 2.5. What to tell users

Real same-period effect on 15% of days, lags 0–14, default level, detected out of 40 seeds:

| Effect | Continuous target | Integer target, uniform cell | Integer target, Gaussian |
| --- | --- | --- | --- |
| +8 (target sd about 12) | 20 | 19 | 20 |
| +14 | 40 | 40 | 40 |

For counts with mean about 2 and a 60% uplift: 10 of 40 with the uniform cell, 14 of 40 with the Gaussian.

- The screen misses about half of effects of this moderate size, and three in four of the count-data uplifts.
- A target with even one repeated value gets slightly different numbers from 0.6.0.
- For very low counts or a yes/no target, the jitter is not small next to the spread; retention there was not measured.
- Trend removal does not touch weekly or yearly patterns. An input that follows the same calendar as the target can still pass.
- Draft sentence for the page, before the writer pass: "We compared each value with its own average over the previous {W} periods, so that two columns that both grow over time do not look related just because of that. Yes/no columns and columns with only a few different values were left as they are." The window includes the current period.

## 3. Phased delivery

Phases group the work by kind. Work proceeds in the order of the routing table, and each step leaves the suite green and can be reverted alone.

| Step | Owner | Work | Gate before the next step |
| --- | --- | --- | --- |
| 1 | `release-planner` | This plan | Lead accepts the draft |
| 2 | `statistician`, `software_architect` | Sign off sections 2 and 3 | Both recorded in section 5 |
| 3 | `coder` | W1: F01 with its part of F00 and F10 | Focused tests, lint, types; fixture unchanged; `statistician` audit; `rubber_duck`; owner-run local reproduction gates |
| 4 | `coder` | W2: F02–F07 with their tests | `statistician` audits calibration; `software_architect` checks boundaries; schema frozen |
| 5a | general-purpose agent, in parallel with `devops` | W3: F08; F09 | Page runs from `outputs/site/` |
| 5b | `coder` | F11 | Parity, privacy, and paste tests green in Chromium; `rubber_duck` |
| 6 | `analyst`, `documenter`, `coder`, `devops`, in parallel | F12; F15; F14; F13 and the version part of F17 | Documents take numbers only from the analyst's report |
| 7 | lead routes to writer | F16 | No string changes after this step |
| 8 | `tester` | All gates on the final revision | Reviewer item 14, including owner-run local reproduction gates |
| 9 | owner | Sign-off, then the owner-gated steps in Phase 6 | Explicit go for each |

### Phase 0 — Domain contracts

**Scope.** SIB-F00. Types only. The provenance models land with the feature that fills them.

**Acceptance criteria:**

- `TableScreenRequest`: `columns`, `target`, `horizon`, `availability`, `max_lag=40`, `n_surrogates=99`, `alpha=0.01`, `significance_correction="romano_wolf"`, `trend_removal="none"`, `random_state=42`. Names are unique, the target is present, and the other columns equal the availability keys: `test_table_screen.py::test_request_validation`. Limits: `max_lag <= 400`, `horizon <= 400`, `n_surrogates <= 1999`.
- `None` in `TableColumn.values` means missing. A "Do not test" column is not sent.
- All models below are frozen, with sequences as tuples. Field lists:

  | Model | Fields |
  | --- | --- |
  | `InputCheckFinding` | `code: InputCheckCode` = `Literal["missing_values", "non_finite_values", "constant_column", "length_mismatch", "only_a_trend", "history_too_short", "max_lag_reduced", "no_lag_after_reduction", "retention_not_measurable", "repeated_values", "zero_heavy_target", "inseparable_values"]`; `scope: Literal["target", "driver"]`; `column: str`; `severity: Literal["blocking", "adjusted", "notice"]`; `action: Literal["refused_run", "withheld_driver", "reduced_max_lag", "none"]`; `count: int \| None`; `share: float \| None`; `first_position: int \| None` (zero-based); `requested: int \| None`; `used: int \| None` |
  | `InputCheckReport` | `findings: tuple[InputCheckFinding, ...]`; `runnable: bool`; `n_observations: int` (raw rows); `requested_max_lag: int`; `effective_max_lag: int \| None`; `screened_drivers: tuple[str, ...]`; `withheld_drivers: tuple[str, ...]` |
  | `TableScreenResult` | `status: Literal["screened", "refused"]`; `settings: TableScreenSettings` (all request fields except `columns`; `max_lag` is the requested value); `target_fingerprint: str` (required); `checks: InputCheckReport`; `correlations: tuple[DriverCorrelation, ...]` (`driver: str`, `same_period: float`); `screen: InputScreenResult \| None` |
  | `TableScreenView` (adapter) | `status`; `rows: tuple[TableScreenRowView, ...]`; `withheld: tuple[WithheldDriverView, ...]`; `check_messages: tuple[CheckMessage, ...]`; `preparation_notes: tuple[str, ...]`; `package_version: str` (from `forecastability.__version__`); `checklist_markdown: str`; `python_call: str \| None` (`None` when refused); `result: TableScreenResult` |
  | `TableScreenRowView` (adapter) | `driver`; `verdict` (code); `verdict_label`; `reason` (code); `reason_text`; `availability_text`; `caution_texts`; `same_period` |
  | `WithheldDriverView` (`adapters/rendering/table_screen.py`) | `driver: str` (column name); `availability_text: str` (from `availability_text`); `messages: tuple[str, ...]` (its blocking findings as text; validator: non-empty) |
  | `CheckMessage` (`adapters/rendering/table_screen.py`) | `code: InputCheckCode`; `scope: Literal["target", "driver"]`; `column: str`; `severity: Literal["blocking", "adjusted", "notice"]`; `text: str` (plain sentence; validator: non-empty) |
  | `ExampleTable` (`adapters/browser_bridge.py`) | `request: TableScreenRequest`; `drivers: tuple[ExampleDriver, ...]` (validator: driver names equal the availability keys, in order) |
  | `ExampleDriver` (`adapters/browser_bridge.py`) | `name: str`; `description: str`; `expected_verdict: ScreenVerdict`; `expected_verdict_label: str`; `expected_reason: ScreenReason` |
  | `BridgeReply` (adapter) | `ok: bool`; `payload_json: str \| None`; `error: BridgeError \| None` (`code: Literal["invalid_request", "internal_error"]`, `message: str`) |

- A blocking target finding implies `runnable=False` and no screened drivers. `length_mismatch` on the target means that it differs from the longest column. Charts read `result.screen.rows[*].evidence`.
- Existing screen JSON loads through the new defaults: `test_input_screen.py::test_provenance_fields_default_to_none`.

### Phase 1 — Build logic

```mermaid
flowchart LR
    RQ["TableScreenRequest"] --> CH["input_check_service"]
    CH -->|"refused"| TR["TableScreenResult"]
    CH -->|"usable drivers, effective max_lag"| IS["run_input_screen"]
    RQ --> CO["same_period_correlation_service"]
    IS --> DP["demand_pattern_service"]
    DP --> TS["trend_removal_service"]
    TS --> TB["tie_break_service"]
    TB --> EV["run_covariant_analysis + driver_signal_service"]
    EV --> SR["InputScreenResult"]
    SR --> TR
    CO --> TR
    TR --> CB["combine_table_screens"]
```

**Scope.** SIB-F01 to F05. `statistician` signs off F01, F02, and F03.

**Acceptance criteria:**

- Reviewer items 6 to 10 pass.
- Services import `domain` and NumPy only, with two exceptions: checks use `availability_service` and `trend_removal_service`, and trend removal shares the `math.fsum` correlation.
- The `run_input_screen` docstring says that trend removal belongs on the training window only in a rolling-origin evaluation, because the ratio-or-difference choice reads the whole column.
- `test_same_period_correlation.py::test_matches_pearson_on_raw_columns` passes.

### Phase 2 — Exporters and adapters

**Scope.** SIB-F06 and F07.

**Acceptance criteria:**

- `adapters/rendering/input_screen.py` gains `verdict_label`, `reason_text`, `caution_text`, and `availability_text` over the existing private dictionaries, whose names stay.
- `test_table_screen_rendering.py::test_python_call_reproduces_screen` supplies `screened_table.csv`, runs the printed call, and gets the same rows. The call uses the effective `max_lag`.
- The forecast-prep hand-off (`services/forecast_prep_availability.py`) adds a note when lags were cleared with trend removal: the model needs inputs prepared the same way, or the inputs tested again in the form the model will use.
- `test_browser_bridge.py::test_round_trip`, `::test_invalid_request_is_reported`, and `::test_refused_table_is_ok` pass.
- `test_table_screen_rendering.py::test_every_check_code_has_wording` asserts that the keys of `_CHECK_TEXTS` equal every code and scope pair allowed by the table in section 2.2, and that each pair renders non-empty text without `{`, `None`, or the raw code.
- Reviewer item 11 passes.

### Phase 3 — The page

**Scope.** SIB-F08 and F09.

```
site/   index.html  css/app.css  fonts/  runtime.lock.json
        js/{main,strings,parse_table,engine,worker,view,chart}.mjs
scripts/build_site.py  ->  outputs/site/ = site/ + pyodide/ + wheels/ + build.json
```

**Flow and look**

- Three stacked steps: "Your table", "What you forecast and when each input is known", "Verdicts". One column, at most 1040 px wide; flat sheets; one accent colour; verdict colours used only for verdicts.
- The one bold element is the **availability ruler**: each input is a band on a shared time axis, solid where the real value is known, hatched where only a forecast is, with a line where the forecast is made. Verdict rows repeat it as a small signal-by-lag strip.
- Options per input: "Known in advance", "Only as a forecast", "Only past values" (default), "Published late by N rows", "Do not test". Slow-trend removal is a visible checkbox, on by default. The largest lag sits under "Advanced".
- Results: verdict table, "What was checked and changed", correlation against verdict, then downloads (checklist as Markdown, result as JSON, and the table as read, `screened_table.csv`) and "Copy the Python call". Elapsed time and package version are in the footer.
- The parser reads date-times with a time or an offset as the date column; keeps a record of separators only, whose cells are missing; stops on malformed quoting; and leaves out empty rows at the end of a paste, with a visible note.
- The largest lag and the horizon are limited to 400. The preview shortens only fractional numbers.
- "Try the example" loads the example and starts screening at once.
- The sheet preview numbers data rows from 1 and leaves the header unnumbered, so row numbers in messages match the preview.
- Errors say what is wrong, where, and how to fix it. "Surrogate", "nats", "mutual information", and "p-value" appear only in the details view.
- Page wording lives only in `strings.mjs`; all other wording comes from the wheel.
- IBM Plex Sans is self-hosted with its licence as a text file. If the files cannot be obtained, system fonts are used and the hand-back says so.

**Engine and privacy**

- Pyodide 314.0.8 with 8 packages (numpy, scipy, scikit-learn, pandas, pydantic, joblib, threadpoolctl, pyyaml) and their dependencies: 42.2 MB raw. No PyPI request is made.
- Policy: `default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src blob:; connect-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'`. `worker-src blob:` without `'self'` is first exercised by the end-to-end test.
- Pool size is `min(3, hardwareConcurrency - 1, drivers)`, at least 1, and 1 when the browser reports 4 GB of memory or less. After a run one worker stays loaded and the others are released.
- Reason: four workers needed about 2.2 GB for the tab. Three peak at 1.74 GB and fall to 1.05 GB after the run; the example's last verdict comes at 37 s instead of 29 s (headless Chromium, 12-core Apple silicon, local files).
- Cancel terminates the workers. The runtime download starts on the first interaction, not on page load.
- The example uses `generate_demand_driver_panel(random_state=42)` with the panel's own horizon and `max_lag`, and trend removal on.

**Acceptance criteria:**

- Reviewer items 1, 2, 4, 5, and 12 pass.
- `uv run python scripts/build_site.py` writes `outputs/site/`, with a third-party licence notice, and fails on a wrong hash: `test_build_site.py::test_hash_mismatch_fails`, `::test_build_json_matches_wheel`.
- `scripts/build_site.py` copies only git-tracked files under `site/` and records them in `build.json` (`site_files`). `--check` fails on extra, missing, or edited files: `test_build_site.py::test_untracked_file_is_not_copied`, `::test_check_detects_an_extra_file`, `::test_check_detects_an_edited_page_file`.
- `view.mjs` uses `textContent`, never `innerHTML`; there is no inline script or style: `test_build_site.py::test_site_has_no_inline_code`.

### Phase 4 — Tests, fixtures, and measurements

**Scope.** SIB-F10 to F12.

**Acceptance criteria:**

- Calibration tests run in the two tiers of section 2.4. The every-gate tier is part of the standard suite; the 40-seed tests carry the `calibration` marker, registered in `pyproject.toml`, and pass on the final release revision and after any trigger listed there.
- Every test named in this plan exists and passes. No fixture is regenerated. `uv run python scripts/rebuild_input_screen_fixtures.py --verify` passes.
- Real data are run locally by the analyst with the page's defaults: two public retail datasets (Favorita, Rossmann) and the UCI bike-sharing series. The retail data may not be redistributed; no data file is committed. Section 6 is filled in.

### Phase 5 — CI

**Scope.** SIB-F13. Nothing here takes effect before the owner allows a push.

**Acceptance criteria:**

- `ci.yml` gains a site job on Linux x86-64: build the site, then run the Node, parity, and browser tests; it reports M2.
- The main CI job deselects `calibration` with `-m "not perf_budget and not calibration"`. A scheduled weekly job, which can also be started by hand, runs `uv run pytest -q -ra -n auto -m calibration`. That workflow, `calibration.yml`, also runs on a pull request when any package code outside `adapters/` changes, or the dependency files.
- `pages.yml` is separate from `publish-pypi.yml`, whose name is bound to PyPI Trusted Publishing. It builds the wheel and site from one commit, uses actions pinned by full SHA, and starts only by `workflow_dispatch`, so a merge alone publishes nothing.
- `dependabot.yml` covers npm in `/tests/site`. Pyodide updates are manual, because the pin also lives in `runtime.lock.json`.

### Phase 6 — Docs and release

**Scope.** SIB-F14 to F17.

**Existing files that need a deliberate update**

| File | Change | Reason |
| --- | --- | --- |
| `tests/test_input_screen.py::test_screen_composes_use_cases_and_pure_services_only` | Add the tie-break and trend services | It pins the exact import set |
| `tests/test_input_screen.py::test_invalid_settings_are_rejected` | Add a bad `trend_removal` value | New keyword |
| `tests/test_input_screen.py::test_intermittent_target_is_flagged_and_capped` | None expected; if it fails, `statistician` reviews before any edit | Its target has repeated values |
| `tests/test_architecture_boundaries.py` | Add `browser_bridge`; scan `adapters/rendering/` | Renderers must not import the bridge; that folder is not scanned today |
| `tests/test_import_surface.py` | Add a probe for the bridge | The page depends on these packages staying unloaded |
| `pyproject.toml` | Version; exclude `site/` and `tests/site/` from the sdist; register the `calibration` marker | Release, packaging, and test tiers |
| `.github/workflows/ci.yml`, `.github/dependabot.yml` | Site job; deselect `calibration` in the main job; weekly and manual calibration job; npm updates | Reviewer items 2, 4, 5, 6, 8 |
| `src/forecastability/_legacy/__init__.py`, `kernels/ksg1_sklearn_kernel.py`, shim comments and docstrings | v0.7.0 becomes v0.8.0 | Runtime warnings name the removal version |
| `docs/public_api.md`, `docs/reference/versioning.md` | The keyword, two fields, and tiers | Public contract |
| `README.md`, `CHANGELOG.md`, `RELEASES.md`, `llms.txt`, `CITATION.cff`, `docs/plan/README.md`, `repo_contract.yaml`, `src/forecastability/api/__init__.py` | Release text and version | Contract scripts compare them |

Unchanged on purpose: the screen fixture, `test_every_code_has_wording`, and `test_public_api_contract.py`.

**New documents:** `docs/releases/v0.7.0.md`, `docs/migration/v0.6.x_to_v0.7.0.md`, `docs/how-to/screen_in_your_browser.md`, and one screenshot of the example verdicts. The migration guide covers changed numbers for tied targets, the two new JSON keys (`null` by default), and the shim removal moving to v0.8.0.

**Release-deployment checklist:** steps 1–7 done 2026-12-28; steps 8–15 are owner-gated.

1. **Done 2026-12-28.** Analyst's report complete; section 6 filled in; documents use only those numbers.
2. **Done 2026-12-28.** Writer pass done on all user-facing wording (lead routes to writer).
3. **Done 2026-12-28.** One commit bumps the version and moves this plan to `docs/plan/implemented/`, with its relative links and `docs/plan/README.md` updated. The contract scripts need both together. `repo_contract.yaml` reads `0.7.0`, next `0.8.0`; run `sync_repo_contract.py --write`.
4. **Done 2026-12-28.** `check_repo_contract.py`, all `check_docs_contract.py` checks, `check_readme_surface.py`, and `check_markdown_links.py` pass.
5. **Done 2026-12-28.** Fixture scripts run clean with no diff; `uv build`, `twine check`, and a wheel smoke test on 3.11 and 3.14; the sdist contains no `site/`. Smoke test: the wheel built from `a6314fa` (same code as `065a75f`, documentation changes only), installed into throwaway environments, passed on Python 3.11 (numpy 2.4.6, scipy 1.17.1, scikit-learn 1.9.1, pandas 3.1.2, pydantic 2.14.4) and 3.14 (numpy 2.5.5, scipy 1.18.1, scikit-learn 1.10.0, pandas 3.1.2, pydantic 2.14.4). Version 0.7.0 was imported from the environment; a small screen with and without trend removal gave the same verdicts on both; the bridge example returned `ok: true` and inspected as runnable.
6. **Done 2026-12-28.** `tester` runs reviewer item 14 on the final revision; owner-run local reproduction gates pass.
7. **Done 2026-12-28.** Diff scan: nothing from unpublished manuscripts. Independent review closed.
8. **Owner sign-off**, including the jitter size (section 5). Every step below is **owner-gated** and waits for the owner's explicit go.
9. Push the branch and open the pull request. CI is green on all jobs; M2 recorded; the parity wording settled from it.
10. Squash-merge to `main`; tag `v0.7.0`.
11. PyPI publish through Trusted Publishing; GitHub release from the same artifacts.
12. Smoke install from PyPI on 3.11 and 3.14.
13. Confirm the Pages bandwidth limit, then run `pages.yml`. Run the example and a paste on the live page, and check the network panel.
14. Bump the pin in the sibling `forecastability-examples` repository.
15. Publish the announcement, only after step 13 passes.

## 4. Out of scope

- Fetching weather or any other external data; several series or a portfolio in one upload.
- Accounts, storage, or any server; forecasting or model fitting; new estimators.
- Reading `.xlsx` files; filling in missing values; dropping rows with missing values; translations of the page.
- Any change to a default numeric result other than the tie-break.
- Removing deprecated shims. Notices that say v0.7.0 move to v0.8.0.
- The two default changes that v0.6.0 deferred here, family-wise correction in `run_triage` and the per-lag rule for `informative_horizons`. Both are deferred again, to v0.8.0.
- Promoting `run_table_screen` to the public API; reconsidered if Python users ask.

## 5. Open questions

No technical question is open. Two items are **owner-gated**:

1. **Jitter size (confirm at release sign-off).** The owner approved a "very small" jitter. The statistician changed it to up to half the smallest gap between values, which is plus or minus 0.5 on whole-number sales. Evidence: with the very small jitter, 33 of 180 unrelated pairs still passed at $p \le .10$; with the new one, 17 of 180; 18 are expected. At the screen's default level the counts were 4 and 0 of 180, with 1.8 expected, which does not separate the two on its own. It loses no visible power on the integer target (19 against 20 of 40), and some on low counts (10 against 14 of 40). The work proceeds on the new rule. If the owner declines, F01, its bounds, and the documents change before release.
2. **Publication.** Push, merge, tag, PyPI, Pages, and the announcement each wait for the owner's explicit go.

**Notes for the owner:**

- Pushing the tag `v0.7.0` publishes to PyPI without a pause, because the `pypi` environment has no protection rule.
- The release date in `CHANGELOG.md` is 2026-12-27. Change it if the release goes out on another day.

**Sign-offs:** `statistician` — signed off 2026-12-27; `software_architect` — signed off 2026-12-27. Step-3 audit (tie-break): passed; step-4 audit (trend removal, calibration tiers): passed; boundary check (table screen, bridge): passed, schema frozen (2026-12-27).

**Independent reviews:** concern screen (5 concerns) and cross-model review (10 findings); all closed on 2026-12-27, three by statistician decision (centred tie-break fallback, extreme-magnitude correlation, withholding a driver with no visible variation). Additive schema changes after the freeze: `target_fingerprint`, `centred`, `inseparable_values`, and the request limits.

**Known and accepted, not fixed:** values near 1e308 overflow and end as an internal error.

## 6. Measurement record

Filled in by the `analyst`; the same numbers go to `docs/releases/v0.7.0.md`. Spike values are from 2026-12-27 on Apple silicon, Pyodide under Node, before the new arithmetic existed. They do not count as release evidence. Neither do values marked "interim": they come from the implementation revision, and the analyst repeats them on the final revision. Pairs are `known_future` / `past_only`; tie shapes are in the order continuous, integer, counts, zero-heavy.

| # | Measurement | Spike or interim value | Release value |
| --- | --- | --- | --- |
| M1 | Tie-free results against the 0.6.0 wheel, byte comparison | – | Equal in 11 of 11 tie-free tables (the example and 10 made-up tables; 121 to 1,200 rows, horizon 1 to 30, `max_lag` 10 to 40, all four roles); same NumPy, SciPy and scikit-learn versions on both sides; Apple silicon |
| M2 | Differing floats, page against native: Apple silicon; Linux x86-64 | Spike: 0 of 326. Interim: 0 of 695 between the page (headless Chromium, three workers) and the native bridge on Apple silicon, example with trend removal on. Linux: not measured | Apple silicon: 0 of 1,362, decisions equal (headless Chromium, `4e81e77`). Linux x86-64: not measured on `4e81e77`; measured later, 0 of 1,700 (CI run 52241976117, final-values table) |
| M3 | Example end to end in headless Chromium: one worker; pool | 61 s on one thread (53 s compute; native 31 s). Interim: last verdict at 37 s on the pool of three, 29 s with four (headless Chromium, 12-core Apple silicon, local files) | Cold, median of three, `4e81e77`, Apple M4 Pro (12 cores), local files, so no download time. Machine not idle: other jobs were running. Round 1 (load 4.2 at start): pool of three 33.3 s, one worker 58.9 s. Round 2 (load 2.3 at start, up to 11 during the round): 31.3 s and 60.5 s. Engine start, included: 4.3 to 4.4 s |
| M4 | Tied-target false alarms, four shapes, of 40 | Integer 12 of 40 in 0.6.0. Interim, not excluded: every gate 0, 0, 1, 1 of 10; full tier 0, 0, 1, 1 of 40, and 0 of 40 for integer at `max_lag=40` | Not excluded. Every gate: 0, 0, 1, 1 of 10. Full tier: 0, 0, 1, 1 of 40; integer at `max_lag=40`: 0 of 40. All bounds met |
| M5 | Trending false alarms by case and role, `max_lag` 10, 21, 40 | Interim, significant. Every gate, of 10: 0 everywhere; removal off: linear 9 / 9, growth 10 / 10. Full tier, of 40: lag 21: linear 0 / 1, walk 0 / 0, growth 0 / 0; lag 10, n = 730: 0 / 2, 0 / 0, 0 / 1; lag 10, n = 88: 0 / 1, 1 / 0, 0 / 0; removal off at lag 21: linear 39 / 38, growth 40 / 40; step flag: additive 1 / 1, multiplicative 0 / 0 | Significant, of 40, removal on. Lag 40: 0 / 0 for linear, walk and growth. Lag 21: linear 0 / 1, walk 0 / 0, growth 0 / 0. Lag 10, n = 730: 0 / 2, 0 / 0, 0 / 1; n = 88: 0 / 1, 1 / 0, 0 / 0. Step flag: additive 1 / 1, multiplicative 0 / 0. Removal off, lag 21: linear 39 / 38, growth 40 / 40. All bounds met; lag 40 has no test |
| M6 | Real data with page defaults: verdict counts with trend removal on and off | Not run with the final rules | Use / borderline / exclude, removal on; off in brackets. **Favorita**, 45 stores, closed days interpolated: `promo_items` 31/0/14 (41/0/4), `holiday` 17/0/28 (12/0/33), `payday` 2/0/43 (4/0/41), `transactions` 23/13/9 (15/13/17), `oil_price` 0/1/44 (0/0/45); 33 stores changed a verdict. **Rossmann**, 60 stores: `customers` 43/9/8 (41/16/3), `promo` 60/0/0 (59/0/1), `school_holiday` 12/0/48 (13/0/47), `state_holiday` 11/0/9 (12/0/8) and withheld as constant in 40; 24 stores changed; tie-break in 6 of 60 (60 of 60). **Bike**, blocks of 24 rows because the file has no dates: all three weather inputs excluded (same). No run refused |
| M7 | Bytes transferred on a cold visit | 42.2 MB raw | Raw bytes, local server without compression: 0.16 MB before the first click, 42.80 MB after the example, on one worker or the pool, with a normal on-disk browser cache. With an in-memory cache (a fresh Playwright context) the pool fetched the two largest files three times: 90.06 MB. `outputs/site/`: 42.98 MB, 40 files |
| M8 | Time added to the standard gate by the every-gate tier; time of the full calibration tier | Full tier before the split: trend plus tie calibration 7 min 45 s on 12 cores. Interim: every gate 2 min 1 s; full tier 9 min 33 s on 12 cores | 11 test processes, Apple M4 Pro, other jobs running. Every-gate tier alone: 1 min 54 s (load 4.7 at start). Full tier: 9 min 27 s (load 7.4 at start) |
| M9 | History check on two made-up cases, verdict counts for one past-only input, horizon 7 | – | Counts on made-up tables, not a rate on real data. Package 0.7.0 at `a6d477e` plus the uncommitted wording changes, darwin-arm64; scripts and outputs in `outputs/release_v0.7.0/checks/forecast_gap/` (git-ignored). **Gap input** (`sales[t] = 0.9*sales[t-1] + 2*x[t-6] + noise`, n = 730, 20 tables, seeds 0–19). `run_table_screen`, page settings for a pasted table (trend removal on), `page_counts.out`: `max_lag` 40: exclude 15 (8 `no_significant_signal`, 7 `redundant_with_target_history`), borderline 4, use 1; `max_lag` 21: exclude 16 (4 `no_significant_signal`, 12 `redundant_with_target_history`), borderline 4, use 0. `run_input_screen` defaults (trend removal off, `max_lag` 21, `random_state` = table number), `gap4.out`: exclude 17 (8 `no_significant_signal`, 9 `redundant_with_target_history`), borderline 2, use 1. Linear model on target lags 7–13, without and with input lags 7–13, rows from 500 on held out, `gap4.out`: holdout R2 median 0.15 without, 0.63 with; gain at least 0.35 in every table. **Weekly copy** (`y[t] = 0.7*y[t-7] + e`, `x = y + 0.3*noise`, 10 tables): `use` / `holds_beyond_target_history` in 10 of 10 with `run_table_screen`, trend removal on, `max_lag` 40 and 21 (`page_counts.out`), and with `run_input_screen` defaults (trend removal off, `max_lag` 21; `proto_copy.out`) |

The release values above were measured on `4e81e77`, before the review fixes, except where a row says otherwise. Final values:

| # | Final revision | Value |
| --- | --- | --- |
| M1 | `065a75f` | 11 of 11 tie-free tables byte-equal to the 0.6.0 wheel |
| M2 | `065a75f` | darwin-arm64 (headless Chromium 161): 0 of 1,700 floats differ, decisions equal. Covers one worker, three workers, trend removal on and off, a tied target, and the Python-call replay. Linux x86-64, measured later (CI run 52241976117, headless Chromium 161, GitHub-hosted Ubuntu runner, 4 vCPUs, Intel Xeon 6975P-C): 0 of 1,700 floats differ, largest absolute difference 0, decisions equal |
| M3 | `065a75f` | Medians of three cold runs, Apple M4 Pro, load average 4.9 before: three workers 32.3 s, one worker 60.45 s, engine start 4.35 s. Files served locally, so no download time. Under the 75 s limit, so "about a minute" stands. Linux x86-64 (CI run 52241976117, same runner as M2, headless Chromium 161), medians of three cold runs, files served locally: engine start 7.4 s, three workers 57.0 s, one worker 99.1 s. The three-worker time is under the 75 s limit |
| M4, M5 | `065a75f` | Full calibration tier, 41 tests, passed in 433 s; counts as recorded on `4e81e77`. The later fixes change arithmetic only where values still repeat after the jitter or columns are nearly constant at a huge level; both paths are covered by bit-identity tests |
| M6 | `284945f` | Every verdict count identical to the first run |
| M7 | `065a75f` | 168,571 bytes (0.17 MB, 12 requests) before the first click; 42,818,802 bytes (42.82 MB) after the example with three workers on a disk cache, 42.81 MB with one. Uncompressed. `outputs/site/` holds 41 files |
| M8 | `065a75f` | Standard suite 557 s (2,040 passed, 5 skipped); full calibration 433 s; perf budgets 57 s (3 passed, load 3.4 to 3.5); site tests 693 s (parser 28, parity 5, end to end 25) |

## 7. Risk register

| # | Risk | Mitigation | Owner |
| --- | --- | --- | --- |
| R1 | Results are bit-identical on Apple silicon only. The repository already allows for last-digit differences between platforms. | The claim is "the same open-source Python package". M2 on Linux x86-64 decides whether a stronger claim about the example is allowed. Measured (CI run 52241976117): 0 of 1,700 values differed on these two platforms (darwin-arm64, linux-x64). | `devops` |
| R2 | Privacy rests on blob workers inheriting the page policy, checked so far in Chromium only. | Positive control in three browsers; `worker-src blob:` makes an ordinary worker fail instead of escaping. | `coder` |
| R3 | Pages bandwidth. At 42.2 MB per cold visit, a limit of 100 GB a month (from memory, unconfirmed) is about 2,300 visits. | `devops` confirms the limit before the announcement; the download starts on first interaction. The fallback, a CDN, needs one more allowed host and weaker privacy wording, so it is an owner decision. | `devops` |
| R4 | Splitting drivers across workers gives a different answer from one run. | Invariant D, header checks in `combine_table_screens`, and an equality test. | `coder` |
| R5 | Trend removal leaks future values in a rolling-origin loop. | The level is causal. The remaining whole-column choice, ratio or difference, is documented with "training window only". Off by default in Python. | `statistician` |
| R6 | Browsers beyond Chromium fail or run out of memory, mainly on phones. | Privacy tests in Firefox and WebKit; pool capped at 3, and at 1 when the browser reports 4 GB of memory or less; workers released after a run (peak 1.74 GB, then 1.05 GB); the how-to names the browsers tested. | `coder` |
| R7 | Seven out of seven on seed 42 is read as an accuracy rate. | A note beside the example; reviewer items 1 and 13; the writer's brief repeats the rule. | `documenter` |
| R8 | Trend removal is not calibrated at small `max_lag`. | The `max_lag=10` test decides. If n = 730 misses its bound, the `max_lag` floor is raised; if only n = 88 misses, the minimum row count is raised. This plan is then amended. | `statistician` |
| R9 | The calibration tests make the standard gate too slow. | Two tiers (section 2.4). Every gate runs seeds 0–9 as a regression check. The `calibration` marker runs all 40 seeds and every bound on the final release revision; on any change to the screen, tie-break, trend, surrogate, scorer, or correction code, or to the NumPy, SciPy, or scikit-learn versions; and weekly in CI. | `tester` |
| R10 | Under "Only as a forecast" the screen tests only real values from at least `horizon` rows back. An input with a same-period effect can be excluded although a good forecast of it would help. Example: temperature on the bike-sharing series, correlation 0.63, verdict exclude. | The how-to explains it and suggests screening once as "Known in advance" for the best case. The page says so next to the option. | `documenter` |
| R11 | The history check conditions on target values not known at the forecast origin, so an input can be excluded although it helps the forecast (M9, gap input). | Redesign for 0.8.0: remove only target values known at the forecast origin; validate the verdict rule on fresh seeds. Design memo: `outputs/release_v0.7.0/checks/forecast_gap/design_memo.md`. No rule change in 0.7.0. | `statistician` |
