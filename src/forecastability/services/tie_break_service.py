"""Seeded jitter that separates the repeated values of a series."""

from __future__ import annotations

import numpy as np

from forecastability.domain.results.series_preparation import TieBreakProvenance

_MIN_HALF_WIDTH_IN_SD = 1e-3


def break_ties(
    series: np.ndarray, *, random_state: int
) -> tuple[np.ndarray, TieBreakProvenance | None]:
    """Spread repeated values uniformly inside their rounding cell.

    Phase surrogates of a series are continuous, so ties in the series itself make
    the nearest-neighbour estimate differ from its null without any dependence.

    Args:
        series: One-dimensional finite series.
        random_state: Seed of the jitter.

    Returns:
        The same array object and ``None`` when no value repeats; otherwise a
        jittered copy and how it was made.

    Raises:
        ValueError: If the series is constant, or its repeated values cannot be separated.
    """
    distinct, counts = np.unique(series, return_counts=True)
    if distinct.size == series.size:
        return series, None
    if distinct.size == 1:
        raise ValueError("Time series is constant.")
    half_width = max(
        float(np.diff(distinct).min()) / 2, _MIN_HALF_WIDTH_IN_SD * float(series.std())
    )
    # The surrogate phases use default_rng(random_state); the spawn key keeps this stream apart.
    # Generator.uniform is avoided: its bits differ between native and WebAssembly builds.
    stream = np.random.SeedSequence(random_state, spawn_key=(1,))
    u = np.random.default_rng(stream).random(series.size)
    jitter = half_width * (2 * u - 1)
    separated = series + jitter
    centred = _has_ties(separated)
    if centred:
        # Near a large level the jitter is below the float spacing and rounds away.
        separated = (series - distinct[distinct.size // 2]) + jitter
        if _has_ties(separated):
            raise ValueError("Repeated values of the time series cannot be separated.")
    n_repeated = int(counts[counts > 1].sum())
    return separated, TieBreakProvenance(
        n_repeated=n_repeated,
        share_repeated=n_repeated / series.size,
        half_width=half_width,
        random_state=random_state,
        centred=centred,
    )


def _has_ties(values: np.ndarray) -> bool:
    return np.unique(values).size < values.size


__all__ = ["break_ties"]
