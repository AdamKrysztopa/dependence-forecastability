"""Tie-breaking: untouched without ties, bounded and seeded with them."""

from __future__ import annotations

import numpy as np
import pytest

from forecastability.services.tie_break_service import break_ties


def _counts() -> np.ndarray:
    return np.random.default_rng(0).poisson(2, 300).astype(float)


def test_tie_free_target_is_same_object(monkeypatch: pytest.MonkeyPatch) -> None:
    series = np.random.default_rng(0).normal(size=300)
    before = series.copy()

    def no_draw(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("a tie-free series must not draw random numbers")

    monkeypatch.setattr(np.random, "default_rng", no_draw)
    prepared, provenance = break_ties(series, random_state=42)
    assert prepared is series
    assert provenance is None
    np.testing.assert_array_equal(series, before)


@pytest.mark.parametrize("scale", [1.0, 0.1, 250.0])
def test_jitter_stays_inside_cell(scale: float) -> None:
    series = _counts() * scale
    before = series.copy()
    prepared, provenance = break_ties(series, random_state=42)
    assert provenance is not None
    rounding = 4 * np.spacing(np.abs(series).max())
    assert np.abs(prepared - series).max() <= provenance.half_width + rounding
    assert np.unique(prepared).size == series.size
    levels = np.unique(series)
    for lower, upper in zip(levels[:-1], levels[1:], strict=True):
        assert prepared[series == lower].max() <= prepared[series == upper].min() + rounding
    np.testing.assert_array_equal(series, before)


def test_jitter_follows_the_documented_stream() -> None:
    series = _counts()
    stream = np.random.SeedSequence(7, spawn_key=(1,))
    u = np.random.default_rng(stream).random(series.size)
    prepared, _ = break_ties(series, random_state=7)
    np.testing.assert_array_equal(prepared, series + 0.5 * (2 * u - 1))


def test_seed_decides_the_jitter() -> None:
    first, _ = break_ties(_counts(), random_state=1)
    again, _ = break_ties(_counts(), random_state=1)
    other, _ = break_ties(_counts(), random_state=2)
    np.testing.assert_array_equal(first, again)
    assert not np.array_equal(first, other)


def test_tiny_gap_falls_back_to_a_share_of_the_spread() -> None:
    series = np.append(_counts(), 2.0 + 1e-9)
    prepared, provenance = break_ties(series, random_state=42)
    assert provenance is not None
    assert provenance.half_width == 1e-3 * series.std()
    assert np.unique(prepared).size == series.size


def test_provenance_describes_the_jitter() -> None:
    _, provenance = break_ties(np.array([0.0, 0.0, 0.0, 4.0, 4.0, 10.0, 12.0]), random_state=3)
    assert provenance is not None
    assert provenance.model_dump() == {
        "method": "uniform_cell_jitter",
        "n_repeated": 5,
        "share_repeated": 5 / 7,
        "half_width": 1.0,
        "random_state": 3,
        "centred": False,
    }


def test_constant_series_is_rejected() -> None:
    with pytest.raises(ValueError, match="constant"):
        break_ties(np.full(10, 0.1), random_state=42)


def test_ties_near_a_large_level_are_separated_around_the_middle_value() -> None:
    upper = float(np.nextafter(1e12, np.inf))
    series = np.tile([1e12, upper], 60)
    prepared, provenance = break_ties(series, random_state=7)
    assert provenance is not None
    assert provenance.centred
    assert np.unique(prepared).size == series.size
    u = np.random.default_rng(np.random.SeedSequence(7, spawn_key=(1,))).random(series.size)
    np.testing.assert_array_equal(prepared, (series - upper) + provenance.half_width * (2 * u - 1))


def test_values_that_cannot_be_separated_are_rejected() -> None:
    with pytest.raises(ValueError, match="cannot be separated"):
        break_ties(np.tile([0.0, 5e-324], 60), random_state=42)
