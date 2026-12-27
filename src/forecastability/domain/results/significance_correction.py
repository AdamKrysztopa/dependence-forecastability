"""Significance contracts: correction result and run-level provenance."""

from __future__ import annotations

from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

SignificanceCorrection = Literal["none", "romano_wolf", "bh", "by"]
SurrogateEstimator = Literal["ksg2", "ksg1_sklearn", "gcmi"]


class SurrogateBandConfig(BaseModel):
    """How a use case decides significance from its surrogate curves."""

    model_config = ConfigDict(frozen=True)

    alpha: float = Field(default=0.05, gt=0.0, lt=1.0, description="Level of the test.")
    correction: SignificanceCorrection = Field(
        default="none", description="Multiplicity correction across the tested lags."
    )
    one_sided: bool = Field(
        default=False,
        description=(
            "Place the whole of alpha in the upper tail. The default splits it, so only "
            "alpha / 2 can flag a lag."
        ),
    )
    min_lag: int | None = Field(
        default=None,
        ge=0,
        description="First tested lag; smaller lags get no decision. None tests every lag.",
    )


class SignificanceProvenance(BaseModel):
    """How the significant lags of a run were decided."""

    model_config = ConfigDict(frozen=True)

    correction: SignificanceCorrection = Field(
        description="Multiplicity correction applied across lags; 'none' tests each lag alone."
    )
    error_rate: Literal["per_lag", "family_wise", "false_discovery"] = Field(
        description="Error rate the decision controls."
    )
    alpha: float = Field(
        gt=0.0,
        lt=1.0,
        description=(
            "Nominal level: of the two-sided band for per-lag decisions, one-sided for the "
            "corrected error rates."
        ),
    )
    upper_tail_rate: float = Field(
        gt=0.0,
        lt=1.0,
        description=(
            "Nominal rate of false flags: per lag, or per run for a corrected decision. A "
            "two-sided per-lag band flags at alpha / 2, because only its upper edge decides. "
            "Percentiles of about 99 surrogates are coarse, so the realised per-lag rate is "
            "somewhat higher; a corrected rate is an upper bound."
        ),
    )
    n_surrogates: int = Field(ge=99, description="Surrogates behind each band.")
    min_attainable_p: float = Field(
        gt=0.0, description="Smallest Monte-Carlo p-value these surrogates can give, 1 / (B + 1)."
    )
    null_model: Literal["phase_randomised"] = Field(
        default="phase_randomised",
        description=(
            "Surrogate null: keeps the power spectrum, removes nonlinear structure. "
            "Approximate for non-Gaussian, tied, or zero-inflated series."
        ),
    )
    estimator: SurrogateEstimator = Field(
        description="Estimator of the raw curve, shared by the observed series and all surrogates."
    )

    @classmethod
    def for_run(
        cls,
        *,
        correction: SignificanceCorrection,
        alpha: float,
        n_surrogates: int,
        estimator: SurrogateEstimator,
        one_sided: bool = False,
    ) -> SignificanceProvenance:
        """Build provenance, deriving the controlled error rate from the correction."""
        error_rates: dict[
            SignificanceCorrection, Literal["per_lag", "family_wise", "false_discovery"]
        ] = {
            "none": "per_lag",
            "romano_wolf": "family_wise",
            "bh": "false_discovery",
            "by": "false_discovery",
        }
        return cls(
            correction=correction,
            error_rate=error_rates[correction],
            alpha=alpha,
            upper_tail_rate=alpha / 2.0 if correction == "none" and not one_sided else alpha,
            n_surrogates=n_surrogates,
            min_attainable_p=1.0 / (n_surrogates + 1),
            estimator=estimator,
        )


class SignificanceCorrectionResult(BaseModel):
    """Output of SignificanceCorrectionService.correct(surrogate_matrix, observed).

    Holds the family-wise corrected significance mask for H lags.
    """

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    correction: SignificanceCorrection = Field(
        description=(
            "Correction method applied. "
            "'romano_wolf': step-down FWER control (max-statistic null). "
            "'bh': Benjamini-Hochberg FDR, assumes positive regression dependence. "
            "'by': Benjamini-Yekutieli FDR, valid under arbitrary dependence "
            "(recommended for autocorrelated lags). "
            "'none': per-lag raw p-values, no correction."
        )
    )
    family_wise_alpha: float = Field(
        description=(
            "Nominal error rate target. For romano_wolf: FWER. "
            "For bh/by: FDR. For none: per-lag alpha."
        )
    )
    corrected_mask: np.ndarray = Field(
        description="Boolean array shape (H,). True = lag is significant after correction."
    )
    raw_p_values: np.ndarray = Field(
        description="Per-lag p-values before correction, shape (H,), from surrogate rank."
    )
    n_surrogates: int = Field(description="Number of surrogates used.")
    low_surrogate_warning: bool = Field(
        default=False,
        description=(
            "True if n_surrogates < 999 and correction='romano_wolf' (statistical honesty warning)."
        ),
    )
