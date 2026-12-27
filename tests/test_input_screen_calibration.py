"""False-alarm rates of the input screen on targets with repeated values."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable
from pathlib import Path

import numpy as np
import pytest

from forecastability import DriverAvailability, run_input_screen

N_OBSERVATIONS = 730
SEEDS = range(40)
SHAPES = ("continuous", "integer", "counts", "zero_heavy")

pytestmark = pytest.mark.slow

NotExcluded = Callable[[str, int, int], bool]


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
def not_excluded(tmp_path_factory: pytest.TempPathFactory) -> NotExcluded:
    """Screen one seed, or read the answer another test or xdist worker already has.

    Without a lock two workers may screen the same seed; both get the same answer.
    """
    base = tmp_path_factory.getbasetemp()
    shared = base.parent if "PYTEST_XDIST_WORKER" in os.environ else base
    folder = shared / "input_screen_calibration"
    folder.mkdir(exist_ok=True)

    def lookup(shape: str, seed: int, max_lag: int) -> bool:
        path = folder / f"{shape}-{max_lag}-{seed}"
        if not path.exists():
            _write_atomically(path, str(int(_is_not_excluded(shape, seed, max_lag))))
        return path.read_text(encoding="utf-8") == "1"

    return lookup


def _write_atomically(path: Path, text: str) -> None:
    partial = path.with_name(f"{path.name}.{os.getpid()}")
    partial.write_text(text, encoding="utf-8")
    partial.replace(path)


def _count(
    not_excluded: NotExcluded, shape: str, *, max_lag: int, seeds: Iterable[int] = SEEDS
) -> int:
    return sum(not_excluded(shape, seed, max_lag) for seed in seeds)


@pytest.mark.parametrize("shape", SHAPES)
def test_tied_target_null(shape: str, not_excluded: NotExcluded) -> None:
    """At a true rate of 1%, more than 2 of 40 has a probability of 0.75%."""
    count = _count(not_excluded, shape, max_lag=14)
    print(f"{shape}, max_lag=14: {count} of {len(SEEDS)} not excluded")
    assert count <= 2


@pytest.mark.parametrize("first_seed", [0, 10, 20, 30])
def test_tied_target_null_at_max_lag_40(first_seed: int, not_excluded: NotExcluded) -> None:
    """Every item checks all 40 seeds; the different starts let xdist workers share them."""
    seeds = (*SEEDS[first_seed:], *SEEDS[:first_seed])
    count = _count(not_excluded, "integer", max_lag=40, seeds=seeds)
    print(f"integer, max_lag=40: {count} of {len(seeds)} not excluded")
    assert count <= 2


def test_tied_target_null_over_all_shapes(not_excluded: NotExcluded) -> None:
    """At a true rate of 1%, more than 5 of 160 has a probability of 0.57%."""
    # Backwards, so that this test meets the per-shape tests halfway instead of repeating them.
    counts = {
        shape: _count(not_excluded, shape, max_lag=14, seeds=reversed(SEEDS))
        for shape in reversed(SHAPES)
    }
    print(counts)
    assert sum(counts.values()) <= 5
