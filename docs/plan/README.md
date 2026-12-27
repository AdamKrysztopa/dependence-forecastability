<!-- type: reference -->
# Plan Docs

Baseline framing, invariants, and mathematical definitions still live in the main documentation set:
- [README.md](../../README.md)
- [docs/theory/foundations.md](../theory/foundations.md)

## Planning surface

| File | Purpose | Status |
|---|---|---|
| [v0_2_x_triage_extension_development_plan.md](implemented/v0_2_x_triage_extension_development_plan.md) | Phased development plan for the triage extension epic | **Complete** |
| [acceptance_criteria.md](acceptance_criteria.md) | Done criteria shared by all roadmap items | Complete |
| **[v0_2_x_cleaning_hexagonal_realignment_plan.md](implemented/v0_2_x_cleaning_hexagonal_realignment_plan.md)** | **Hexagonal realignment, type-check cleanup, packaging** | **Complete** |
| **[v0_2_x_pypi_publication_plan.md](implemented/v0_2_x_pypi_publication_plan.md)** | **PyPI publication: naming, metadata, artifact validation, Trusted Publishing** | **Complete** |
| **[v0_3_4_forecast_prep_contract_ultimate_plan.md](implemented/v0_3_4_forecast_prep_contract_ultimate_plan.md)** | **v0.3.4 — forecast-prep contract: framework-agnostic full plan (consolidated; absorbs the earlier 2026-04-24 scope-revision overlay)** | **Shipped (v0.3.4)** |
| [aux_documents/v0_3_4_forecast_prep_contract_ultimate_plan.md](aux_documents/v0_3_4_forecast_prep_contract_ultimate_plan.md) | v0.3.4 — original draft with framework runners and `[darts]` / `[mlforecast]` extras | Superseded — audit trail |
| **[v0_3_5_documentation_quality_improvement_revision_2026_04_24.md](implemented/v0_3_5_documentation_quality_improvement_revision_2026_04_24.md)** | **v0.3.5 — docs hygiene + reorganization: Invariant E, notebook transition banner, `docs/` Diátaxis bucketing, markdownlint + lychee CI** | **Shipped (v0.3.5)** |
| **[v0_4_0_examples_repo_split_ultimate_plan.md](implemented/v0_4_0_examples_repo_split_ultimate_plan.md)** | **v0.4.0 — library-first slim release: notebook migration to sibling examples repo, cross-repo CI handshake, sprint-showcase notebooks** | **Shipped (v0.4.0)** |
| **[v0_4_1_performance_bottleneck_elimination_ultimate_plan.md](implemented/v0_4_1_performance_bottleneck_elimination_ultimate_plan.md)** | **v0.4.1 — performance hardening, benchmark visibility, and fast-screening controls** | **Shipped (v0.4.1)** |
| **[v0_4_2_forecastability_structure_expansion_ultimate_plan.md](implemented/v0_4_2_forecastability_structure_expansion_ultimate_plan.md)** | **v0.4.2 — AMI-first forecastability structure expansion: spectral, ordinal, classical, and memory diagnostics with extended routing** | **Shipped (v0.4.2)** |
| **[v0_4_3_lag_aware_catt_mod_mrmr_plan_template_aligned.md](implemented/v0_4_3_lag_aware_catt_mod_mrmr_plan_template_aligned.md)** | **v0.4.3 — Lag-Aware ModMRMR sparse covariate-lag selection with Catt-style scoring and release-surface hardening** | **Shipped (v0.4.3)** |
| **[v0_5_0_review_hardening_ultimate_plan.md](implemented/v0_5_0_review_hardening_ultimate_plan.md)** | **v0.5.0 — review-driven hardening: math honesty, architecture realignment, efficiency reset** | **Shipped (v0.5.0)** |
| **[v0_5_1_finish_hex_migration_plan.md](implemented/v0_5_1_finish_hex_migration_plan.md)** | **v0.5.1 (patch) — finish the hexagonal migration: Strangler-Fig cycle removal (HEX-*), first-party boundary test + cycle detection, `utils/` leaf split. Structure-only; additive deprecations, public surface byte-stable.** | **Shipped (v0.5.1; landed on `main`; layer graph acyclic, boundary test enforced)** |
| **[v0_6_0_demand_ready_triage_ultimate_plan.md](implemented/v0_6_0_demand_ready_triage_ultimate_plan.md)** | **v0.6.0 — demand-ready triage: one-call driver screen, availability-aware lags, demand-pattern diagnostic, explicit significance contract, Python 3.13 and 3.14** | **Implemented (v0.6.0, current version)** |
| **[v0_7_0_screen_in_browser_ultimate_plan.md](v0_7_0_screen_in_browser_ultimate_plan.md)** | **v0.7.0 — screen it in your browser: the input screen as a static page, a tie-break for targets with repeated values, opt-in slow-trend removal** | **Signed off by `statistician` and `software_architect` (2026-12-27); implementation in progress** |
| [aux_documents/developer_instruction_repo_scope.md](../plan/aux_documents/developer_instruction_repo_scope.md) | Reviewer scope directive (driver document for v0.3.4 revision, v0.3.5 revision, v0.4.0) | Reference |

## Completed — triage extension epic

All nine feature groups (F1–F9) from the development plan have been implemented and verified:

- **F1** Forecastability profile & complexity bands
- **F2** Information limits & compression diagnostics
- **F3** Entropy–complexity plane mapping
- **F4** Spectral predictability & Lyapunov exponents
- **F5** Predictive-information learning curves
- **F6** Exogenous driver analysis & redundancy screening
- **F7** Batch triage ranking & multi-signal diagnostics
- **F8** Agent adapters (MCP server, dashboard, CLI)
- **F9** Robustness study & benchmark panel

Supporting deliverables: univariate examples (`examples/univariate/`), covariant-informative examples (`examples/covariant_informative/`), sibling walkthrough notebooks in `forecastability-examples`, theory docs (`docs/theory/`), and end-to-end agent integration.

## Source epic

The math-grounded feature backlog that fed the development plan:
- (source epic file removed; the development plan captures the full feature inventory)

## Planning policy

- The triage extension epic is **complete**; the current version is **v0.6.0**.
- The [finish-hex-migration plan](implemented/v0_5_1_finish_hex_migration_plan.md) shipped as **v0.5.1** (landed on `main` via branch `refactor/finish-hex-migration`). It was structure-only (Strangler-Fig cycle removal) and shipped as a patch release with additive `DeprecationWarning` shims only; the top-level layer graph is now acyclic, `domain`/`ports` are first-party-closed, and `tests/test_architecture_boundaries.py` enforces no first-party leaks and no layer cycles behind a byte-stable public surface.
- The [cleaning plan](implemented/v0_2_x_cleaning_hexagonal_realignment_plan.md) tracks hexagonal realignment and type-checker compliance (complete).
- The [PyPI release plan](implemented/v0_2_x_pypi_publication_plan.md) tracks naming, metadata, artifact validation, and Trusted Publishing (complete).
- The [v0.4.3 Lag-Aware ModMRMR plan](implemented/v0_4_3_lag_aware_catt_mod_mrmr_plan_template_aligned.md) now lives under `implemented/` because the core-repo selector, showcase, API, and release-surface work landed here; sibling-repo notebooks remain a follow-up outside this repo.
- All paper functionality from arXiv:2601.10006 is preserved as a non-negotiable baseline.
- Extensions do not weaken or replace the paper-aligned workflow.
- High-risk estimators remain behind explicit experimental flags.
