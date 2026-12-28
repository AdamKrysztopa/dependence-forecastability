"""The input screen against the ground truth of the synthetic demand panel."""

from __future__ import annotations

import ast
import inspect
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from forecastability import (
    DriverAvailability,
    InputScreenResult,
    TriageRequest,
    build_forecast_prep_contract,
    generate_covariant_benchmark,
    generate_demand_driver_panel,
    run_input_screen,
    run_triage,
)
from forecastability.adapters.rendering.input_screen import (
    _CAUTIONS,
    _REASONS,
    build_input_screen_figure,
)
from forecastability.domain.results.input_screen import ScreenCaution, ScreenReason
from forecastability.domain.results.series_preparation import TrendRemovalProvenance
from forecastability.services.tie_break_service import break_ties
from forecastability.services.trend_removal_service import remove_slow_trend
from forecastability.use_cases import run_input_screen as _public_use_case
from forecastability.utils.synthetic import DemandPanelTruth

EXPECTED = Path("docs/fixtures/input_screen/expected/demand_panel_screen.json")
BENCHMARK_VERDICTS = {
    "driver_direct": "use",
    "driver_mediated": "use",
    "driver_noise": "exclude",
}
ESTIMATES = {"cross_ami", "cross_pami", "retention", "evidence"}


def _screen(
    panel: pd.DataFrame,
    truth: DemandPanelTruth,
    *,
    drivers: list[str] | None = None,
    n_surrogates: int = 99,
    n_jobs: int = 2,
) -> InputScreenResult:
    names = drivers or [driver.name for driver in truth.drivers]
    availability = truth.availability()
    return run_input_screen(
        panel[truth.target_name].to_numpy(),
        {name: panel[name].to_numpy() for name in names},
        horizon=truth.horizon,
        availability={name: availability[name] for name in names},
        max_lag=truth.max_lag,
        n_surrogates=n_surrogates,
        n_jobs=n_jobs,
    )


@pytest.fixture(scope="module")
def panel() -> tuple[pd.DataFrame, DemandPanelTruth]:
    return generate_demand_driver_panel(random_state=42)


@pytest.fixture(scope="module")
def result() -> InputScreenResult:
    """The frozen screen of the panel; ``test_ground_truth_at_99_surrogates`` checks it."""
    return InputScreenResult.model_validate_json(EXPECTED.read_text(encoding="utf-8"))


def _decisions(result: InputScreenResult) -> dict[str, tuple[str, str]]:
    return {row.driver: (row.verdict, row.reason) for row in result.rows}


def _truth(truth: DemandPanelTruth) -> dict[str, tuple[str, str]]:
    return {d.name: (d.expected_verdict, d.expected_reason) for d in truth.drivers}


def test_ground_truth_at_99_surrogates(
    panel: tuple[pd.DataFrame, DemandPanelTruth], result: InputScreenResult
) -> None:
    fresh = _screen(*panel)
    assert _decisions(fresh) == _truth(panel[1])
    # Same decisions on every platform; the values may differ in the last digits.
    for new, frozen in zip(fresh.rows, result.rows, strict=True):
        assert new.model_dump(exclude=ESTIMATES) == frozen.model_dump(exclude=ESTIMATES)
        assert [item.cross_ami for item in new.evidence] == pytest.approx(
            [item.cross_ami for item in frozen.evidence], abs=1e-6
        )
        assert [item.cross_pami for item in new.evidence] == pytest.approx(
            [item.cross_pami for item in frozen.evidence], abs=1e-6
        )


@pytest.mark.slow
def test_ground_truth_at_999_surrogates(panel: tuple[pd.DataFrame, DemandPanelTruth]) -> None:
    assert _decisions(_screen(*panel, n_surrogates=999, n_jobs=-1)) == _truth(panel[1])


def test_cleared_drivers_peak_at_the_lag_the_generator_built_in(
    panel: tuple[pd.DataFrame, DemandPanelTruth], result: InputScreenResult
) -> None:
    effects = {driver.name: driver.effect_lag for driver in panel[1].drivers}
    cleared = result.drivers("use", "use_with_caution")
    assert len(cleared) == 3
    for row in result.rows:
        if row.driver in cleared:
            assert row.peak_lag == effects[row.driver]


def test_panel_covers_every_verdict_and_misleads_correlation(
    panel: tuple[pd.DataFrame, DemandPanelTruth],
) -> None:
    frame, truth = panel
    verdicts = Counter(driver.expected_verdict for driver in truth.drivers)
    assert set(verdicts) == {"use", "use_with_caution", "borderline", "exclude"}
    correlations = frame.corr()[truth.target_name].drop(truth.target_name).abs()
    strongest = str(correlations.idxmax())
    assert {d.name: d.expected_verdict for d in truth.drivers}[strongest] == "exclude"


def test_no_legal_lag_precedes_the_forecast_origin(result: InputScreenResult) -> None:
    for row in result.rows:
        if row.availability.role != "known_future":
            assert min(row.legal_lags) >= result.horizon + row.availability.publication_delay
        assert {item.lag for item in row.evidence if item.significant is None} == set(
            row.blocked_lags
        )


def test_verdict_does_not_depend_on_other_drivers_or_workers() -> None:
    rng = np.random.default_rng(1)
    target = _ar1(rng, 150, 0.6)
    drivers = {name: _ar1(rng, 150, 0.6) for name in ("a", "b")}

    def screen(names: tuple[str, ...], n_jobs: int) -> InputScreenResult:
        return run_input_screen(
            target,
            {name: drivers[name] for name in names},
            horizon=2,
            availability=dict.fromkeys(names, DriverAvailability()),
            max_lag=5,
            n_jobs=n_jobs,
        )

    alone = screen(("b",), 1)
    assert screen(("a", "b"), 2).rows[1] == alone.rows[0]
    assert screen(("b",), 1) == alone


def _ar1(rng: np.random.Generator, n: int, phi: float) -> np.ndarray:
    series = np.zeros(n)
    for t in range(1, n):
        series[t] = phi * series[t - 1] + rng.normal()
    return series


def _benchmark_verdicts(seed: int) -> dict[str, str]:
    frame = generate_covariant_benchmark(n=1500, seed=seed)
    result = run_input_screen(
        frame["target"].to_numpy(),
        {name: frame[name].to_numpy() for name in BENCHMARK_VERDICTS},
        horizon=1,
        availability=dict.fromkeys(BENCHMARK_VERDICTS, DriverAvailability()),
        max_lag=10,
        n_jobs=2,
    )
    return {row.driver: row.verdict for row in result.rows}


def test_covariant_benchmark_parents_are_used() -> None:
    assert _benchmark_verdicts(42) == BENCHMARK_VERDICTS


@pytest.mark.slow
def test_covariant_benchmark_across_seeds() -> None:
    runs = [_benchmark_verdicts(seed) for seed in (42, *range(1, 10))]
    for name, verdict in BENCHMARK_VERDICTS.items():
        assert sum(run[name] == verdict for run in runs) >= 9, name


def test_noisy_copy_of_the_target_is_rarely_cleared() -> None:
    """Over 40 seeds, 1 copy is cleared and 5 are borderline, all on noise at the peak lag."""
    verdicts = []
    for seed in range(8):
        rng = np.random.default_rng(seed)
        target = _ar1(rng, 600, 0.9)
        result = run_input_screen(
            target,
            {"copy": target + 0.4 * target.std() * rng.normal(size=600)},
            horizon=4,
            availability={"copy": DriverAvailability()},
            max_lag=8,
        )
        verdicts.append(result.rows[0].verdict)
    assert verdicts.count("use") <= 1
    assert verdicts.count("exclude") >= 6


def test_lag_one_signal_counts_as_kept_with_a_caution() -> None:
    rng = np.random.default_rng(0)
    driver = rng.normal(size=300)
    target = np.concatenate([[0.0], driver[:-1]]) + 0.3 * rng.normal(size=300)
    row = run_input_screen(
        target, {"x": driver}, horizon=1, availability={"x": DriverAvailability()}, max_lag=5
    ).rows[0]
    assert (row.peak_lag, row.retention) == (1, None)
    assert (row.verdict, row.reason) == ("use", "no_history_in_between")
    assert row.cautions == ("possible_copy_of_target",)


def test_short_sample_does_not_call_a_genuine_driver_redundant() -> None:
    rng = np.random.default_rng(0)
    driver = rng.normal(size=91)
    target = 0.2 * rng.normal(size=91)
    target[35:] += driver[:-35]
    row = run_input_screen(
        target, {"x": driver}, horizon=1, availability={"x": DriverAvailability()}, max_lag=40
    ).rows[0]
    assert (row.peak_lag, row.retention) == (35, None)
    assert (row.verdict, row.cautions) == ("use_with_caution", ("few_observations_per_lag",))


def test_driver_published_too_late_has_no_legal_lag() -> None:
    rng = np.random.default_rng(0)
    row = run_input_screen(
        _ar1(rng, 120, 0.5),
        {"x": _ar1(rng, 120, 0.5)},
        horizon=2,
        availability={"x": DriverAvailability(role="delayed", publication_delay=9)},
        max_lag=5,
    ).rows[0]
    assert (row.verdict, row.reason, row.legal_lags) == ("exclude", "no_legal_lag", ())


def test_intermittent_target_is_flagged_and_capped() -> None:
    rng = np.random.default_rng(5)
    booked = rng.normal(size=400)
    target = np.where(booked > 0.4, np.round(10 + 4 * booked), 0.0)
    result = run_input_screen(
        target,
        {"booked": booked},
        horizon=2,
        availability={"booked": DriverAvailability(role="known_future")},
        max_lag=4,
    )
    assert result.demand_pattern.pattern == "intermittent"
    assert (result.rows[0].verdict, result.rows[0].reason) == (
        "use_with_caution",
        "intermittent_target",
    )
    assert "intermittent demand" in result.to_markdown()


@pytest.mark.parametrize("seed", [3, 13, 15])
def test_unrelated_flag_is_excluded_for_count_target(seed: int) -> None:
    """Version 0.6.0 cleared the flag for these seeds because the target has ties."""
    rng = np.random.default_rng(seed)
    target = rng.poisson(2, 300).astype(float)
    flag = (rng.random(300) < 0.15).astype(float)
    result = run_input_screen(
        target,
        {"flag": flag},
        horizon=1,
        availability={"flag": DriverAvailability(role="known_future")},
        max_lag=5,
    )
    assert result.rows[0].verdict == "exclude"
    assert result.tie_break is not None


def test_evidence_and_significance_use_the_same_prepared_target(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rng = np.random.default_rng(4)
    target = rng.poisson(2, 100).astype(float)
    driver = rng.poisson(2, 100).astype(float)
    raw_driver = driver.copy()
    module = inspect.getmodule(_public_use_case)
    assert module is not None
    analyse, detect = module.run_covariant_analysis, module.detect_driver_signal
    targets: dict[str, np.ndarray] = {}
    drivers: dict[str, np.ndarray] = {}

    def spy_analyse(
        target: np.ndarray, drivers_in: dict[str, np.ndarray], **settings: object
    ) -> object:
        targets["evidence"], drivers["evidence"] = target.copy(), drivers_in["x"].copy()
        return analyse(target, drivers_in, **settings)

    def spy_detect(target: np.ndarray, driver_in: np.ndarray, **settings: object) -> object:
        targets["significance"], drivers["significance"] = target.copy(), driver_in.copy()
        return detect(target, driver_in, **settings)

    monkeypatch.setattr(module, "run_covariant_analysis", spy_analyse)
    monkeypatch.setattr(module, "detect_driver_signal", spy_detect)
    run_input_screen(
        target,
        {"x": driver},
        horizon=1,
        availability={"x": DriverAvailability()},
        max_lag=2,
        random_state=9,
    )
    prepared, _ = break_ties(target, random_state=9)
    assert not np.array_equal(prepared, target)
    assert set(targets) == {"evidence", "significance"}
    for step in targets:
        np.testing.assert_array_equal(targets[step], prepared)
        np.testing.assert_array_equal(drivers[step], raw_driver)


def test_tied_target_is_deterministic_across_workers() -> None:
    rng = np.random.default_rng(2)
    target = rng.poisson(2, 150).astype(float)
    drivers = {"a": _ar1(rng, 150, 0.6), "b": rng.poisson(2, 150).astype(float)}

    def screen(n_jobs: int) -> InputScreenResult:
        return run_input_screen(
            target,
            drivers,
            horizon=2,
            availability=dict.fromkeys(drivers, DriverAvailability()),
            max_lag=5,
            n_jobs=n_jobs,
        )

    serial = screen(1)
    assert serial.tie_break is not None
    assert screen(1) == serial
    assert screen(2) == serial


def test_trend_removal_is_recorded_and_equals_screening_the_processed_series() -> None:
    rng = np.random.default_rng(6)
    level = np.linspace(0, 100, 150)
    target = np.round(200 + level + 5 * _ar1(rng, 150, 0.6))
    drivers = {
        "price": 50 + level + _ar1(rng, 150, 0.6),
        "flag": (rng.random(150) < 0.2).astype(float),
    }
    settings = {
        "horizon": 2,
        "availability": dict.fromkeys(drivers, DriverAvailability()),
        "max_lag": 5,
    }
    result = run_input_screen(target, drivers, trend_removal="trailing_mean", **settings)  # ty: ignore[invalid-argument-type]
    processed = remove_slow_trend(target, drivers, max_lag=5)
    assert result.trend_removal == processed.provenance
    assert result.trend_removal is not None
    assert (result.trend_removal.window, result.trend_removal.rows_dropped) == (28, 27)
    assert result.trend_removal.driver_operations[1].operation == "unchanged"
    assert result.n_observations == 150 - 27
    assert InputScreenResult.model_validate_json(result.model_dump_json()) == result

    again = run_input_screen(processed.target, processed.drivers, **settings)  # ty: ignore[invalid-argument-type]
    assert again.rows == result.rows
    assert again.tie_break == result.tie_break


def test_trend_removal_keeps_the_intermittent_cap() -> None:
    rng = np.random.default_rng(5)
    booked = rng.normal(size=400)
    result = run_input_screen(
        np.where(booked > 0.4, np.round(10 + 4 * booked), 0.0),
        {"booked": booked},
        horizon=2,
        availability={"booked": DriverAvailability(role="known_future")},
        max_lag=4,
        trend_removal="trailing_mean",
    )
    assert result.demand_pattern.pattern == "intermittent"
    assert result.rows[0].reason == "intermittent_target"


@pytest.mark.slow
def test_family_wise_error_on_unrelated_drivers() -> None:
    """At a true rate of 0.05, more than 6 of 40 has a probability of 0.3%."""
    rng = np.random.default_rng(11)
    flagged = 0
    for _ in range(40):
        row = run_input_screen(
            _ar1(rng, 90, 0.6),
            {"x": _ar1(rng, 90, 0.6)},
            horizon=3,
            availability={"x": DriverAvailability()},
            max_lag=8,
            alpha=0.05,
            random_state=int(rng.integers(1_000_000)),
        ).rows[0]
        flagged += row.significant
    assert flagged <= 6


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"horizon": 0}, "horizon"),
        ({"availability": {}}, "missing drivers"),
        ({"n_surrogates": 98}, "n_surrogates"),
        ({"alpha": 0.005}, "alpha"),
        ({"max_lag": 60}, "at least 111"),
        ({"n_jobs": 0}, "n_jobs"),
        ({"significance_correction": "bh"}, "significance_correction"),
        ({"trend_removal": "centred_mean"}, "trend_removal"),
        ({"trend_removal": "trailing_mean", "max_lag": 23}, "at least 119"),
    ],
)
def test_invalid_settings_are_rejected(changes: dict[str, object], message: str) -> None:
    series = np.random.default_rng(0).normal(size=100)
    settings: dict[str, object] = {
        "horizon": 2,
        "availability": {"x": DriverAvailability()},
        "max_lag": 5,
    }
    with pytest.raises(ValueError, match=message):
        run_input_screen(series, {"x": series[::-1].copy()}, **(settings | changes))  # ty: ignore[invalid-argument-type]


def test_screen_composes_use_cases_and_pure_services_only() -> None:
    """The screen must orchestrate; it may not import an estimator."""
    source = inspect.getsource(inspect.getmodule(_public_use_case))  # ty: ignore[invalid-argument-type]
    imported = {
        node.module
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.ImportFrom) and node.module and "forecastability" in node.module
    }
    outside_domain = {name for name in imported if not name.startswith("forecastability.domain.")}
    assert outside_domain == {
        "forecastability.services.availability_service",
        "forecastability.services.demand_pattern_service",
        "forecastability.services.driver_signal_service",
        "forecastability.services.screen_verdict_service",
        "forecastability.services.tie_break_service",
        "forecastability.services.trend_removal_service",
        "forecastability.use_cases.run_covariant_analysis",
    }


def test_every_code_has_wording() -> None:
    assert set(_REASONS) == set(ScreenReason.__args__)
    assert set(_CAUTIONS) == set(ScreenCaution.__args__)


def test_markdown_has_one_row_per_driver(result: InputScreenResult) -> None:
    text = result.to_markdown()
    for row in result.rows:
        line = next(line for line in text.splitlines() if line.startswith(f"| {row.driver} |"))
        assert _REASONS[row.reason] in line
    assert not any(row.reason in text for row in result.rows)


def test_readme_row_keeps_its_wording(result: InputScreenResult) -> None:
    assert (
        "| filters_invoiced | Past values | 7–21 | 7 | 0.102 | 0% at lag 7 | Exclude "
        "| Repeats the target's own history |"
    ) in result.to_markdown().splitlines()


def test_figure_has_one_panel_per_driver(result: InputScreenResult) -> None:
    visible = [axis for axis in build_input_screen_figure(result).axes if axis.get_visible()]
    assert len(visible) == len(result.rows)


def test_result_round_trips_through_json(result: InputScreenResult) -> None:
    assert InputScreenResult.model_validate_json(result.model_dump_json()) == result


def test_provenance_fields_default_to_none(
    result: InputScreenResult, monkeypatch: pytest.MonkeyPatch
) -> None:
    frozen = EXPECTED.read_text(encoding="utf-8")
    assert "tie_break" not in frozen and "trend_removal" not in frozen
    assert result.tie_break is None
    assert result.trend_removal is None

    def not_called(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("trend removal must not run by default")

    module = inspect.getmodule(_public_use_case)
    assert module is not None
    monkeypatch.setattr(module, "remove_slow_trend", not_called)
    rng = np.random.default_rng(0)
    fresh = run_input_screen(
        rng.normal(size=100),
        {"x": rng.normal(size=100)},
        horizon=1,
        availability={"x": DriverAvailability()},
        max_lag=2,
    )
    assert fresh.tie_break is None
    assert fresh.trend_removal is None
    assert fresh.n_observations == 100


def test_contract_exports_cleared_drivers_at_legal_lags(
    panel: tuple[pd.DataFrame, DemandPanelTruth], result: InputScreenResult
) -> None:
    triage = run_triage(
        TriageRequest(series=panel[0]["filter_demand"].to_numpy()[:300], max_lag=10, n_jobs=1)
    )
    contract = build_forecast_prep_contract(
        triage, input_screen=result, add_calendar_features=False
    )
    assert contract.horizon == result.horizon
    assert contract.past_covariates == ["pollen_index", "units_commissioned"]
    assert contract.future_covariates == ["service_visits_booked"]
    assert contract.rejected_covariates == sorted(result.drivers("borderline", "exclude"))
    rows = {row.driver: row for row in result.rows}
    for covariate in contract.covariate_rows:
        assert set(covariate.selected_lags) <= set(rows[covariate.name].legal_lags)

    with pytest.raises(ValueError, match="disagrees with the covariate source"):
        build_forecast_prep_contract(triage, input_screen=result, horizon=14)


def test_contract_says_that_lags_were_cleared_without_the_trend(
    panel: tuple[pd.DataFrame, DemandPanelTruth], result: InputScreenResult
) -> None:
    triage = run_triage(
        TriageRequest(series=panel[0]["filter_demand"].to_numpy()[:300], max_lag=10, n_jobs=1)
    )
    removal = TrendRemovalProvenance(
        window=42, rows_dropped=41, target_operation="ratio", driver_operations=()
    )
    plain = build_forecast_prep_contract(triage, input_screen=result, add_calendar_features=False)
    removed = build_forecast_prep_contract(
        triage,
        input_screen=result.model_copy(update={"trend_removal": removal}),
        add_calendar_features=False,
    )
    (note,) = [item for item in removed.covariate_notes if item not in plain.covariate_notes]
    assert "slow trend removed (trailing mean over 42 periods)" in note
    assert "prepared the same way, or test the inputs again" in note
    assert not any("trend" in item for item in plain.covariate_notes)
