"""Surrogate generation and significance bands."""

from __future__ import annotations

import math
import os
import warnings
from collections.abc import Callable, Sequence

import numpy as np

from forecastability.domain.results.significance_correction import (
    SignificanceCorrection,
    SignificanceCorrectionResult,
)
from forecastability.metrics.metrics import (
    compute_ami,
    compute_pami_linear_residual,
    resolve_ami_estimator,
)
from forecastability.utils.validation import validate_time_series

_THREAD_VARIABLES = (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
)


def _eval_surrogate(
    args: tuple[np.ndarray, str, int, int, int, str],
) -> np.ndarray:
    """Evaluate one surrogate curve (top-level so it is picklable).

    Args:
        args: Tuple of
            ``(surrogate, metric_name, max_lag, n_neighbors, seed, estimator)``.

    Returns:
        1-D dependence curve for this surrogate.
    """
    surrogate, metric_name, max_lag, n_neighbors, seed, estimator = args
    if metric_name == "ami":
        return compute_ami(
            surrogate,
            max_lag,
            n_neighbors=n_neighbors,
            random_state=seed,
            estimator=estimator,  # type: ignore[arg-type]
        )
    return compute_pami_linear_residual(
        surrogate,
        max_lag,
        n_neighbors=n_neighbors,
        random_state=seed,
        estimator=estimator,  # type: ignore[arg-type]
    )


def _thread_limit() -> int:
    """Return the BLAS/OpenMP thread count in force in this process."""
    from threadpoolctl import threadpool_info

    variables = (os.environ.get(name, "") for name in _THREAD_VARIABLES)
    limits = [int(value) for value in variables if value.isdigit() and int(value) > 0]
    limits += [library["num_threads"] for library in threadpool_info()]
    return min(limits, default=os.cpu_count() or 1)


def map_in_workers(
    evaluate: Callable[..., np.ndarray],
    items: Sequence[object],
    *,
    n_jobs: int,
) -> list[np.ndarray]:
    """Map *evaluate* over *items* in order, in worker processes unless ``n_jobs == 1``.

    loky never re-imports ``__main__``, so an unguarded script works under every
    multiprocessing start method.
    """
    if n_jobs == 1:
        return [evaluate(item) for item in items]
    from joblib import Parallel, cpu_count, delayed, parallel_config

    # joblib's count respects container and affinity limits; os.cpu_count() does not.
    n_workers = min(cpu_count() if n_jobs == -1 else n_jobs, len(items))
    # Same BLAS thread count as the parent: threaded BLAS reductions round
    # differently per thread count, which would break serial/parallel identity.
    with parallel_config(backend="loky", inner_max_num_threads=_thread_limit()):
        return list(Parallel(n_jobs=n_workers)(delayed(evaluate)(item) for item in items))


def phase_surrogates(
    ts: np.ndarray,
    *,
    n_surrogates: int,
    random_state: int = 42,
) -> np.ndarray:
    """Generate phase-randomized surrogates preserving amplitude spectrum.

    .. note::
        Phase-randomization preserves the power spectrum (amplitude spectrum)
        but destroys higher-order moments (skewness, kurtosis, nonlinear
        structure).  The resulting surrogate null distribution is therefore
        only *approximately* exchangeable with the observed test statistic —
        it is the null for *linear* structure, not arbitrary dependence.
        This is acknowledged in the RVH-F18 methods note and the migration
        guide for v0.5.0.
    """
    if n_surrogates < 1:
        raise ValueError("n_surrogates must be >= 1")

    arr = validate_time_series(ts, min_length=16)
    rng = np.random.default_rng(random_state)

    spectrum = np.fft.rfft(arr)
    n_freq = spectrum.size

    # Batched phase matrix — one rng.uniform call for all surrogates.
    # DC bin (index 0) and Nyquist bin (index -1, even-length only) keep phase
    # 1+0j to preserve Hermitian symmetry (Invariant H).
    phase = np.ones((n_surrogates, n_freq), dtype=complex)
    if arr.size % 2 == 0:
        # Even-length: interior bins are indices 1 .. n_freq-2
        n_interior = max(n_freq - 2, 0)
        if n_interior > 0:
            phase[:, 1:-1] = np.exp(1j * rng.uniform(0.0, 2.0 * np.pi, (n_surrogates, n_interior)))
    else:
        # Odd-length: all bins after DC are interior
        n_interior = max(n_freq - 1, 0)
        if n_interior > 0:
            phase[:, 1:] = np.exp(1j * rng.uniform(0.0, 2.0 * np.pi, (n_surrogates, n_interior)))

    # Single batched irfft: shape (n_surrogates, arr.size)
    surrogates = np.fft.irfft(spectrum[None, :] * phase, n=arr.size, axis=1)
    return surrogates


def _build_surrogate_matrix(
    ts: np.ndarray,
    *,
    metric_name: str,
    max_lag: int,
    n_surrogates: int,
    n_neighbors: int,
    random_state: int,
    n_jobs: int,
    estimator: str,
) -> np.ndarray:
    """Build the surrogate curve matrix of shape ``(n_surrogates, max_lag)``.

    Internal helper shared by :func:`compute_significance_bands` and
    :func:`compute_significance_bands_corrected`.
    """
    surrogates = phase_surrogates(
        ts,
        n_surrogates=n_surrogates,
        random_state=random_state,
    )

    if metric_name == "ami":
        estimator = resolve_ami_estimator(ts, estimator)  # type: ignore[arg-type]

    args_list = [
        (surrogates[i], metric_name, max_lag, n_neighbors, random_state + i + 1, estimator)
        for i in range(n_surrogates)
    ]

    return np.vstack(map_in_workers(_eval_surrogate, args_list, n_jobs=n_jobs))


def _validate_significance_bands_args(
    metric_name: str,
    max_lag: int,
    n_surrogates: int,
    alpha: float,
    n_jobs: int,
) -> None:
    """Validate shared arguments for significance-band functions."""
    if n_surrogates < 99:
        raise ValueError("n_surrogates must be >= 99")
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must be in (0, 1)")
    if metric_name not in {"ami", "pami_linear_residual"}:
        raise ValueError(
            f"metric_name must be 'ami' or 'pami_linear_residual', got {metric_name!r}"
        )
    if max_lag < 1:
        raise ValueError(f"max_lag must be >= 1, got {max_lag}")
    if n_jobs != -1 and n_jobs < 1:
        raise ValueError("n_jobs must be -1 or >= 1")


def _warn_if_unresolvable(
    correction: SignificanceCorrection, *, alpha: float, matrix_shape: tuple[int, ...]
) -> None:
    """Warn when a false-discovery rule could not flag even one overwhelming lag."""
    if correction not in {"bh", "by"}:
        return
    n_surrogates, n_lags = matrix_shape
    divisor = n_lags * (sum(1.0 / i for i in range(1, n_lags + 1)) if correction == "by" else 1.0)
    needed = math.ceil(divisor / alpha) - 1
    if n_surrogates < needed:
        warnings.warn(
            f"correction={correction!r} over {n_lags} lags needs at least {needed} surrogates to "
            f"flag a single lag at alpha={alpha:g}; got {n_surrogates}, so real signals may be "
            "missed. Raise n_surrogates or use 'romano_wolf'.",
            UserWarning,
            stacklevel=3,
        )


def bands_from_surrogates(
    surrogate_matrix: np.ndarray,
    *,
    alpha: float,
    correction: SignificanceCorrection,
    observed: Callable[[], np.ndarray],
    one_sided: bool = False,
) -> tuple[np.ndarray, np.ndarray]:
    """Turn a surrogate matrix into ``(lower, upper)`` bands.

    Args:
        surrogate_matrix: Surrogate curves of shape ``(n_surrogates, n_lags)``.
        alpha: Level of the band; the per-lag upper tail is ``alpha / 2``.
        correction: Multiplicity correction. Lags it rejects get ``upper = +inf``,
            so a corrected set is always a subset of the uncorrected one.
        observed: Returns the observed curve; called only when correcting.
        one_sided: Give the upper tail the whole of ``alpha``.

    Returns:
        ``(lower, upper)`` arrays of length ``n_lags``.
    """
    lower = np.percentile(surrogate_matrix, 100.0 * alpha / 2.0, axis=0)
    upper_tail = alpha if one_sided else alpha / 2.0
    upper = np.percentile(surrogate_matrix, 100.0 * (1.0 - upper_tail), axis=0)
    if correction != "none":
        _warn_if_unresolvable(correction, alpha=alpha, matrix_shape=surrogate_matrix.shape)
        from forecastability.services.significance_correction_service import (
            SignificanceCorrectionService,
        )

        corrected = SignificanceCorrectionService(correction=correction, alpha=alpha).correct(
            surrogate_matrix, observed()
        )
        upper = np.where(corrected.corrected_mask, upper, np.inf)
    return lower, upper


def compute_significance_bands(
    ts: np.ndarray,
    *,
    metric_name: str,
    max_lag: int,
    n_surrogates: int = 99,
    alpha: float = 0.05,
    n_neighbors: int = 8,
    random_state: int = 42,
    n_jobs: int = 1,
    estimator: str = "ksg2",
    correction: SignificanceCorrection = "none",
) -> tuple[np.ndarray, np.ndarray]:
    """Compute surrogate lower/upper significance bands.

    Args:
        ts: Univariate time series.
        metric_name: ``"ami"`` or ``"pami_linear_residual"``.
        max_lag: Maximum lag to evaluate.
        n_surrogates: Number of phase-randomised surrogates (≥ 99).
        alpha: Two-sided significance level (default 0.05).
        n_neighbors: Number of kNN neighbours for MI estimation.
        random_state: Base random seed.
        n_jobs: Number of parallel workers.  ``1`` = serial (default).
            ``-1`` = all CPUs.  Parallelism uses joblib's loky backend, which is
            safe in a script without an ``if __name__ == "__main__"`` guard.
        estimator: MI estimator to use. ``"ksg2"`` (default) uses the v0.5.0
            KSG-II Chebyshev kernel. ``"ksg1_sklearn"`` reproduces v0.4.3 numerics.
        correction: Significance correction mode.  Default ``"none"`` preserves
            the legacy percentile-band return semantics.  Pass
            ``"romano_wolf"``, ``"bh"``, or ``"by"`` to have the surrogate
            matrix routed through :class:`SignificanceCorrectionService`
            internally (the corrected mask is embedded in the returned bands:
            lags not in the corrected mask have their upper band set to
            ``+inf`` so the observed value cannot exceed it).

    Returns:
        ``(lower_band, upper_band)`` arrays of shape ``(max_lag,)``.
        When ``correction != "none"`` the upper band for non-significant lags
        is set to ``np.inf`` (observed cannot exceed it), preserving the
        contract that a lag is significant iff ``observed > upper_band``.
    """
    _validate_significance_bands_args(metric_name, max_lag, n_surrogates, alpha, n_jobs)

    surrogate_matrix = _build_surrogate_matrix(
        ts,
        metric_name=metric_name,
        max_lag=max_lag,
        n_surrogates=n_surrogates,
        n_neighbors=n_neighbors,
        random_state=random_state,
        n_jobs=n_jobs,
        estimator=estimator,
    )

    def _observed() -> np.ndarray:
        return _eval_surrogate((ts, metric_name, max_lag, n_neighbors, random_state, estimator))

    return bands_from_surrogates(
        surrogate_matrix, alpha=alpha, correction=correction, observed=_observed
    )


def compute_significance_bands_corrected(
    ts: np.ndarray,
    observed: np.ndarray,
    *,
    metric_name: str,
    max_lag: int,
    n_surrogates: int = 99,
    alpha: float = 0.05,
    n_neighbors: int = 8,
    random_state: int = 42,
    n_jobs: int = 1,
    estimator: str = "ksg2",
    correction: SignificanceCorrection = "romano_wolf",
) -> SignificanceCorrectionResult:
    """Compute family-wise corrected significance for a pre-computed observed curve.

    This is the primary entry point for RVH-F03 significance correction.
    It builds the surrogate matrix and routes it through
    :class:`~forecastability.services.significance_correction_service.SignificanceCorrectionService`.

    The surrogate matrix is constructed using phase-randomised surrogates;
    the observed curve is supplied by the caller (already computed, no
    recomputation).

    Args:
        ts: Univariate time series (used to generate phase surrogates).
        observed: Pre-computed observed MI curve of shape ``(max_lag,)``.
        metric_name: ``"ami"`` or ``"pami_linear_residual"``.
        max_lag: Maximum lag, must equal ``observed.size``.
        n_surrogates: Number of phase-randomised surrogates (≥ 99).
        alpha: Nominal error rate (FWER for romano_wolf; FDR for bh/by).
        n_neighbors: Number of kNN neighbours for MI estimation of surrogates.
        random_state: Base random seed.
        n_jobs: Number of parallel workers.  ``1`` = serial (default).
        estimator: MI estimator for surrogate curves.
        correction: Correction method.  Default ``"romano_wolf"``.

    Returns:
        :class:`~forecastability.domain.results.significance_correction.SignificanceCorrectionResult`
        with the corrected significance mask.
    """
    _validate_significance_bands_args(metric_name, max_lag, n_surrogates, alpha, n_jobs)
    observed = np.asarray(observed, dtype=float)
    if observed.size != max_lag:
        raise ValueError(f"observed.size={observed.size} does not match max_lag={max_lag}")

    from forecastability.services.significance_correction_service import (
        SignificanceCorrectionService,
    )

    surrogate_matrix = _build_surrogate_matrix(
        ts,
        metric_name=metric_name,
        max_lag=max_lag,
        n_surrogates=n_surrogates,
        n_neighbors=n_neighbors,
        random_state=random_state,
        n_jobs=n_jobs,
        estimator=estimator,
    )

    svc = SignificanceCorrectionService(correction=correction, alpha=alpha)
    return svc.correct(surrogate_matrix, observed)
