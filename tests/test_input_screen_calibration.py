"""Error rates of the input screen on targets with repeated values and with slow trends.

The ten-seed items run in every gate and only catch regressions. The items marked
``calibration`` run all 40 seeds and carry the evidence. Both read one per-seed cache.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Literal

import numpy as np
import pytest

from forecastability import (
    DriverAvailability,
    generate_demand_driver_panel,
    run_input_screen,
)

N_OBSERVATIONS = 730
GATE_SEEDS = 10
FULL_SEEDS = 40
SHAPES = ("continuous", "integer", "counts", "zero_heavy")
TRENDS = ("linear", "walk", "growth")
ROLES = ("known_future", "past_only")

pytestmark = pytest.mark.slow


def _tiers(*, gate: int, full: int) -> pytest.MarkDecorator:
    """Run a test on both tiers, each with its own bound on the count."""
    return pytest.mark.parametrize(
        ("n_seeds", "bound"),
        [
            pytest.param(GATE_SEEDS, gate, id="gate"),
            pytest.param(FULL_SEEDS, full, id="full", marks=pytest.mark.calibration),
        ],
    )


NotExcluded = Callable[[str, int, int], bool]
Remember = Callable[[str, Callable[[], bool]], bool]
Role = Literal["known_future", "past_only"]
TrendRemoval = Literal["none", "trailing_mean"]


def _ar1(rng: np.random.Generator) -> np.ndarray:
    burn_in = 200
    noise = rng.normal(size=N_OBSERVATIONS + burn_in)
    series = np.zeros_like(noise)
    for t in range(1, series.size):
        series[t] = 0.6 * series[t - 1] + noise[t]
    return series[burn_in:]


def _target(shape: str, rng: np.random.Generator) -> np.ndarray:
    level = _ar1(rng)
    weekly = 100 + 10 * np.sin(2 * np.pi * np.arange(N_OBSERVATIONS) / 7) + 8 * level
    if shape == "continuous":
        return weekly
    if shape == "integer":
        return np.round(weekly)
    if shape == "counts":
        return rng.poisson(np.exp(0.7 + 0.35 * level)).astype(float)
    sizes = np.round(np.exp(3 + 0.5 * rng.normal(size=N_OBSERVATIONS)))
    return np.where(rng.random(N_OBSERVATIONS) < 0.45, sizes, 0.0)


def _is_not_excluded(shape: str, seed: int, max_lag: int) -> bool:
    rng = np.random.default_rng(seed)
    flag = (rng.random(N_OBSERVATIONS) < 0.15).astype(float)
    result = run_input_screen(
        _target(shape, rng),
        {"flag": flag},
        horizon=7,
        availability={"flag": DriverAvailability(role="known_future")},
        max_lag=max_lag,
        random_state=42 + seed,
    )
    return result.rows[0].verdict != "exclude"


@pytest.fixture(scope="module")
def remember(tmp_path_factory: pytest.TempPathFactory) -> Remember:
    """Run a screen, or read the answer another test or xdist worker already has.

    Without a lock two workers may screen the same seed; both get the same answer.
    """
    base = tmp_path_factory.getbasetemp()
    shared = base.parent if "PYTEST_XDIST_WORKER" in os.environ else base
    folder = shared / "input_screen_calibration"
    folder.mkdir(exist_ok=True)

    def lookup(key: str, screen: Callable[[], bool]) -> bool:
        path = folder / key
        if not path.exists():
            _write_atomically(path, str(int(screen())))
        return path.read_text(encoding="utf-8") == "1"

    return lookup


@pytest.fixture(scope="module")
def not_excluded(remember: Remember) -> NotExcluded:
    def lookup(shape: str, seed: int, max_lag: int) -> bool:
        return remember(f"{shape}-{max_lag}-{seed}", lambda: _is_not_excluded(shape, seed, max_lag))

    return lookup


def _write_atomically(path: Path, text: str) -> None:
    partial = path.with_name(f"{path.name}.{os.getpid()}")
    partial.write_text(text, encoding="utf-8")
    partial.replace(path)


def _count(not_excluded: NotExcluded, shape: str, *, max_lag: int, seeds: Iterable[int]) -> int:
    return sum(not_excluded(shape, seed, max_lag) for seed in seeds)


@_tiers(gate=1, full=2)
@pytest.mark.parametrize("shape", SHAPES)
def test_tied_target_null(shape: str, n_seeds: int, bound: int, not_excluded: NotExcluded) -> None:
    """At a true rate of 1%, more than 2 of 40 has a probability of 0.75%."""
    count = _count(not_excluded, shape, max_lag=14, seeds=range(n_seeds))
    print(f"{shape}, max_lag=14: {count} of {n_seeds} not excluded")
    assert count <= bound


@pytest.mark.calibration
@pytest.mark.parametrize("first_seed", [0, 10, 20, 30])
def test_tied_target_null_at_max_lag_40(first_seed: int, not_excluded: NotExcluded) -> None:
    """Every item checks all 40 seeds; the different starts let xdist workers share them."""
    seeds = (*range(first_seed, FULL_SEEDS), *range(first_seed))
    count = _count(not_excluded, "integer", max_lag=40, seeds=seeds)
    print(f"integer, max_lag=40: {count} of {len(seeds)} not excluded")
    assert count <= 2


@_tiers(gate=2, full=5)
def test_tied_target_null_over_all_shapes(
    n_seeds: int, bound: int, not_excluded: NotExcluded
) -> None:
    """At a true rate of 1%, more than 5 of 160 has a probability of 0.57%."""
    # Backwards, so that this test meets the per-shape tests halfway instead of repeating them.
    counts = {
        shape: _count(not_excluded, shape, max_lag=14, seeds=reversed(range(n_seeds)))
        for shape in reversed(SHAPES)
    }
    print(f"{counts} of {n_seeds} each")
    assert sum(counts.values()) <= bound


def _unit_ar1(rng: np.random.Generator, n: int) -> np.ndarray:
    noise = rng.standard_normal(n + 300)
    series = np.zeros_like(noise)
    for t in range(1, series.size):
        series[t] = 0.6 * series[t - 1] + noise[t]
    return series[300:] * np.sqrt(1 - 0.6**2)


def _trending(case: str, rng: np.random.Generator, n: int) -> np.ndarray:
    time = np.arange(n) / n
    if case == "linear":
        return _unit_ar1(rng, n) + rng.uniform(3, 6) * time * rng.choice([-1, 1])
    if case == "walk":
        return np.cumsum(rng.standard_normal(n))
    return 100 * np.exp(rng.uniform(0.8, 1.6) * time + 0.12 * _unit_ar1(rng, n))


def _is_significant(
    target: np.ndarray,
    driver: np.ndarray,
    *,
    role: Role,
    seed: int,
    max_lag: int,
    trend_removal: TrendRemoval,
) -> bool:
    result = run_input_screen(
        target,
        {"x": driver},
        horizon=7,
        availability={"x": DriverAvailability(role=role)},
        max_lag=max_lag,
        trend_removal=trend_removal,
        random_state=42 + seed,
    )
    # Not the verdict: for past-only drivers the redundancy rule hides most false signals.
    return result.rows[0].significant


def _count_trending(
    remember: Remember,
    case: str,
    role: Role,
    *,
    n_seeds: int,
    max_lag: int = 21,
    n: int = N_OBSERVATIONS,
    trend_removal: TrendRemoval = "trailing_mean",
    backwards: bool = False,
) -> int:
    def screen(seed: int) -> bool:
        rng = np.random.default_rng([seed, TRENDS.index(case), 7])
        target, driver = _trending(case, rng, n), _trending(case, rng, n)
        return _is_significant(
            target, driver, role=role, seed=seed, max_lag=max_lag, trend_removal=trend_removal
        )

    seeds = reversed(range(n_seeds)) if backwards else range(n_seeds)
    prefix = f"{case}-{role}-{trend_removal}-{n}-{max_lag}"
    count = sum(remember(f"{prefix}-{seed}", lambda seed=seed: screen(seed)) for seed in seeds)
    print(f"{prefix}: {count} of {n_seeds} significant")
    return count


def _count_all_trends(
    remember: Remember, role: Role, *, n_seeds: int, max_lag: int = 21, n: int = N_OBSERVATIONS
) -> int:
    # Backwards, to meet the per-case tests halfway.
    return sum(
        _count_trending(remember, case, role, n_seeds=n_seeds, max_lag=max_lag, n=n, backwards=True)
        for case in reversed(TRENDS)
    )


@_tiers(gate=1, full=3)
@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("case", TRENDS)
def test_trending_null(case: str, role: Role, n_seeds: int, bound: int, remember: Remember) -> None:
    """At a true rate of 1%, more than 3 of 40 has a probability of 0.07%."""
    assert _count_trending(remember, case, role, n_seeds=n_seeds) <= bound


@_tiers(gate=2, full=5)
@pytest.mark.parametrize("role", ROLES)
def test_trending_null_over_all_cases(
    role: Role, n_seeds: int, bound: int, remember: Remember
) -> None:
    """At a true rate of 1%, more than 5 of 120 has a probability of 0.14%."""
    assert _count_all_trends(remember, role, n_seeds=n_seeds) <= bound


# 88 rows is the shortest table that max_lag=10 allows with trend removal.
@pytest.mark.calibration
@pytest.mark.parametrize("n", [N_OBSERVATIONS, 88])
@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("case", TRENDS)
def test_trending_null_at_small_max_lag(case: str, role: Role, n: int, remember: Remember) -> None:
    assert _count_trending(remember, case, role, n_seeds=FULL_SEEDS, max_lag=10, n=n) <= 3


@pytest.mark.calibration
@pytest.mark.parametrize("n", [N_OBSERVATIONS, 88])
@pytest.mark.parametrize("role", ROLES)
def test_trending_null_at_small_max_lag_over_all_cases(
    role: Role, n: int, remember: Remember
) -> None:
    assert _count_all_trends(remember, role, n_seeds=FULL_SEEDS, max_lag=10, n=n) <= 5


@_tiers(gate=6, full=31)
@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("case", ["linear", "growth"])
def test_trending_null_fails_without_removal(
    case: str, role: Role, n_seeds: int, bound: int, remember: Remember
) -> None:
    """Without removal the same pairs look related, so the tests above can fail."""
    count = _count_trending(remember, case, role, n_seeds=n_seeds, trend_removal="none")
    assert count >= bound


@pytest.mark.calibration
@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("trend", ["additive", "multiplicative"])
def test_step_flag_null(trend: str, role: Role) -> None:
    """A ratio on the additive trend, or a difference on the other, relates to the flag."""
    count = 0
    for seed in range(FULL_SEEDS):
        rng = np.random.default_rng([seed, 99])
        time = np.arange(N_OBSERVATIONS) / N_OBSERVATIONS
        slope = rng.uniform(3, 6) * rng.choice([-1, 1])
        level = _unit_ar1(rng, N_OBSERVATIONS)
        target = (
            100 + 10 * (level + slope * time)
            if trend == "additive"
            else 100 * np.exp(0.25 * slope * time + 0.1 * level)
        )
        flag = (np.arange(N_OBSERVATIONS) > rng.integers(200, 530)).astype(float)
        count += _is_significant(
            np.round(target),
            flag,
            role=role,
            seed=seed,
            max_lag=21,
            trend_removal="trailing_mean",
        )
    print(f"step flag, {trend}, {role}: {count} of {FULL_SEEDS} significant")
    assert count <= 3


@pytest.mark.parametrize("max_lag", [21, 40])
@pytest.mark.parametrize("trended", [False, True], ids=["plain", "trended"])
def test_panel_verdicts_with_trend_removal(trended: bool, max_lag: int) -> None:
    panel, truth = generate_demand_driver_panel(random_state=42)
    columns = {name: panel[name].to_numpy() for name in panel.columns}
    if trended:
        rng = np.random.default_rng(942)
        time = np.linspace(0, 1, len(panel))
        for name in columns:
            slope = (
                0.6 if name == truth.target_name else rng.uniform(0.3, 0.8) * rng.choice([-1, 1])
            )
            columns[name] = columns[name] * np.exp(slope * time)
    result = run_input_screen(
        columns[truth.target_name],
        {driver.name: columns[driver.name] for driver in truth.drivers},
        horizon=truth.horizon,
        availability=truth.availability(),
        max_lag=max_lag,
        trend_removal="trailing_mean",
    )
    for row in result.rows:
        print(row.driver, row.verdict, row.reason, row.peak_lag, row.retention)
    assert {row.driver: row.verdict for row in result.rows} == {
        driver.name: driver.expected_verdict for driver in truth.drivers
    }
