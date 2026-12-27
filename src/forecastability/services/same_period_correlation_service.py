"""Pearson correlation whose bits do not depend on the platform."""

from __future__ import annotations

import math

import numpy as np

# math.fsum: BLAS and pairwise summation round differently in native and WebAssembly builds.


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
    da, db = a - exact_mean(a), b - exact_mean(b)
    scale = math.sqrt(math.fsum((da * da).tolist())) * math.sqrt(math.fsum((db * db).tolist()))
    return math.fsum((da * db).tolist()) / scale if scale > 0 else 0.0


__all__ = ["exact_mean", "pearson_correlation"]
