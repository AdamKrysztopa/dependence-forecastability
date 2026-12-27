"""Verdict rule of the input screen, without any estimator."""

from __future__ import annotations

import itertools
from typing import get_args

import pytest
from pydantic import ValidationError

from forecastability import DriverAvailability, DriverScreenRow
from forecastability.domain.results.input_screen import ScreenReason, ScreenVerdict
from forecastability.domain.value_objects.availability import DriverRole
from forecastability.services.screen_verdict_service import decide_verdict

ROLES: tuple[DriverRole, ...] = get_args(DriverRole)
RETENTIONS = (None, 0.0, 0.0999, 0.10, 0.2999, 0.30, 1.0, 1.7)


def _expected(
    role: DriverRole, has_legal_lag: bool, significant: bool, retention: float | None
) -> tuple[ScreenVerdict, ScreenReason]:
    """The published table, written as independent conditions; exactly one must hold."""
    signal = has_legal_lag and significant
    history = signal and role != "known_future"
    rho = -1.0 if retention is None else retention
    table: list[tuple[bool, ScreenVerdict, ScreenReason]] = [
        (not has_legal_lag, "exclude", "no_legal_lag"),
        (has_legal_lag and not significant, "exclude", "no_significant_signal"),
        (signal and role == "known_future", "use", "known_future_signal"),
        (history and retention is None, "use_with_caution", "target_history_not_conditioned"),
        (
            history and rho >= 0.30 and role == "forecast_proxy",
            "use_with_caution",
            "forecast_proxy_holds",
        ),
        (
            history and rho >= 0.30 and role != "forecast_proxy",
            "use",
            "holds_beyond_target_history",
        ),
        (history and 0.10 <= rho < 0.30, "borderline", "weak_beyond_target_history"),
        (history and 0.0 <= rho < 0.10, "exclude", "redundant_with_target_history"),
    ]
    matches = [(verdict, reason) for holds, verdict, reason in table if holds]
    assert len(matches) == 1
    return matches[0]


@pytest.mark.parametrize(
    ("role", "has_legal_lag", "significant", "retention"),
    list(itertools.product(ROLES, (True, False), (True, False), RETENTIONS)),
)
def test_every_case_maps_to_one_row_of_the_table(
    role: DriverRole, has_legal_lag: bool, significant: bool, retention: float | None
) -> None:
    decision = decide_verdict(
        role=role, has_legal_lag=has_legal_lag, significant=significant, retention=retention
    )
    assert decision == _expected(role, has_legal_lag, significant, retention)


@pytest.mark.parametrize("role", ROLES)
def test_retention_above_one_counts_as_one(role: DriverRole) -> None:
    above, one = (
        decide_verdict(role=role, has_legal_lag=True, significant=True, retention=retention)
        for retention in (2.5, 1.0)
    )
    assert above == one


@pytest.mark.parametrize(("role", "retention"), list(itertools.product(ROLES, RETENTIONS)))
def test_intermittent_target_never_clears_a_driver(
    role: DriverRole, retention: float | None
) -> None:
    plain = decide_verdict(role=role, has_legal_lag=True, significant=True, retention=retention)
    capped = decide_verdict(
        role=role,
        has_legal_lag=True,
        significant=True,
        retention=retention,
        intermittent_target=True,
    )
    expected = ("use_with_caution", "intermittent_target") if plain[0] == "use" else plain
    assert capped == expected


def _row(**changes: object) -> DriverScreenRow:
    fields: dict[str, object] = {
        "driver": "x",
        "availability": DriverAvailability(role="delayed", publication_delay=2),
        "horizon": 3,
        "legal_lags": (5, 6),
        "blocked_lags": (1, 2, 3, 4),
        "significant_lags": (5,),
        "peak_lag": 5,
        "cross_ami": 0.2,
        "cross_pami": 0.1,
        "retention": 0.5,
        "verdict": "use",
        "reason": "holds_beyond_target_history",
    }
    return DriverScreenRow.model_validate(fields | changes)


def test_row_rejects_lags_from_the_future() -> None:
    assert _row().significant
    with pytest.raises(ValidationError, match="not known at the forecast origin"):
        _row(legal_lags=(4, 5, 6))
    with pytest.raises(ValidationError, match="subset of legal_lags"):
        _row(significant_lags=(4,))
    with pytest.raises(ValidationError, match="peak_lag must be a legal lag"):
        _row(peak_lag=2)
