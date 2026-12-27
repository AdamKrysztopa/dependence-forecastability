"""Availability-aware covariate rows for the ForecastPrepContract."""

from __future__ import annotations

from collections.abc import Mapping

from forecastability.domain.results.input_screen import InputScreenResult
from forecastability.domain.value_objects.availability import DriverAvailability
from forecastability.domain.value_objects.types import (
    CovariateRecommendation,
    ForecastPrepConfidence,
    ForecastPrepContractConfidence,
)
from forecastability.services.availability_service import require_availability


def map_input_screen_recommendations(
    *,
    input_screen: InputScreenResult,
    contract_confidence: ForecastPrepContractConfidence,
) -> tuple[list[CovariateRecommendation], list[str]]:
    """Export cleared drivers at their significant legal lags; reject the others."""
    row_confidence: ForecastPrepConfidence = (
        "low" if contract_confidence == "abstain" else contract_confidence
    )
    rows: list[CovariateRecommendation] = []
    notes: list[str] = []
    for row in input_screen.rows:
        rationale = f"input screen: {row.verdict} ({row.reason})"
        if row.verdict not in {"use", "use_with_caution"}:
            rows.append(
                CovariateRecommendation(
                    name=row.driver,
                    role="rejected",
                    confidence=row_confidence,
                    informative=row.verdict == "borderline",
                    future_known_required=False,
                    rationale=rationale,
                )
            )
            notes.append(f"rejected covariate {row.driver}: {row.reason}")
            continue
        role = "future" if row.availability.role == "known_future" else "past"
        lags = list(row.significant_lags)
        rows.append(
            CovariateRecommendation(
                name=row.driver,
                role=role,
                confidence=row_confidence if row.verdict == "use" else "low",
                informative=True,
                future_known_required=role == "future",
                selected_lags=lags,
                rationale=rationale,
            )
        )
        notes.append(f"{role} covariate {row.driver}: lags {lags} ({row.reason})")
    if input_screen.trend_removal is not None:
        notes.append(
            "The screen selected driver lags using series with the slow trend removed "
            f"(trailing mean over {input_screen.trend_removal.window} periods). Give the model "
            "inputs prepared the same way, or test the inputs again in the form the model will use."
        )
    return rows, notes


def restrict_to_legal_lags(
    rows: list[CovariateRecommendation],
    *,
    availability: Mapping[str, DriverAvailability],
    horizon: int,
) -> tuple[list[CovariateRecommendation], list[str]]:
    """Drop past-covariate lags that are not known at the forecast origin.

    A driver left without a lag becomes a rejected row.

    Raises:
        ValueError: If *availability* does not name exactly the drivers in *rows*,
            or if a row marked as known-future is declared otherwise.
    """
    require_availability({row.name for row in rows}, availability)
    kept: list[CovariateRecommendation] = []
    notes: list[str] = []
    for row in rows:
        entry = availability[row.name]
        if row.role == "future" and entry.role != "known_future":
            raise ValueError(
                f"{row.name} is a known-future covariate, but availability declares {entry.role!r}"
            )
        if row.role != "past":
            kept.append(row)
            continue
        minimum = entry.minimum_legal_lag(horizon)
        legal = [index for index, lag in enumerate(row.selected_lags) if lag >= minimum]
        if len(legal) == len(row.selected_lags):
            kept.append(row)
            continue
        dropped = [lag for lag in row.selected_lags if lag < minimum]
        reason = f"lags {dropped} are not known {horizon} steps ahead"
        notes.append(f"past covariate {row.name}: {reason}")
        # Rebuilt instead of model_copy, which would skip the row's validators.
        kept.append(
            CovariateRecommendation(
                name=row.name,
                role="past" if legal else "rejected",
                confidence=row.confidence,
                informative=row.informative,
                future_known_required=False,
                selected_lags=[row.selected_lags[index] for index in legal],
                lagged_feature_names=(
                    [row.lagged_feature_names[index] for index in legal]
                    if row.lagged_feature_names
                    else []
                ),
                rationale=f"{row.rationale}; {reason}",
            )
        )
    return kept, notes


__all__ = ["map_input_screen_recommendations", "restrict_to_legal_lags"]
