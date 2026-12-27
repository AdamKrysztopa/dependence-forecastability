"""Pearson correlation whose bits do not depend on the platform."""

from __future__ import annotations

import math

import numpy as np

# math.fsum: BLAS and pairwise summation round differently in native and WebAssembly builds.

_NEARLY_CONSTANT = 1e-6


def exact_mean(values: np.ndarray) -> float:
    """Return the mean of *values* from a correctly rounded sum."""
    return math.fsum(values.tolist()) / values.size


def pearson_correlation(a: np.ndarray, b: np.ndarray) -> float:
    """Return the Pearson correlation of two aligned finite columns.

    Args:
        a: One-dimensional column.
        b: Column of the same length.

    Returns:
        The correlation; 0 if either column is constant.
    """
    if a.min() == a.max() or b.min() == b.max():
        return 0.0
    da, db = _scaled_deviations(a), _scaled_deviations(b)
    scale = math.sqrt(math.fsum((da * da).tolist())) * math.sqrt(math.fsum((db * db).tolist()))
    return math.fsum((da * db).tolist()) / scale if scale > 0 else 0.0


def _scaled_deviations(values: np.ndarray) -> np.ndarray:
    """Return the deviations from the mean, times a power of two that brings them below 1."""
    if float(values.max()) - float(values.min()) <= _NEARLY_CONSTANT * float(np.abs(values).max()):
        # The mean of such a column can round to one of its values.
        values = values - values[0]
    deviations = values - exact_mean(values)
    # A power of two changes no digit, and the squares neither overflow nor vanish.
    _, exponent = math.frexp(float(np.abs(deviations).max()))
    return np.array([math.ldexp(value, -exponent) for value in deviations.tolist()])


__all__ = ["exact_mean", "pearson_correlation"]
