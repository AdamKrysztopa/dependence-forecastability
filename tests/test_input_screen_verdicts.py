"""Verdict rule of the input screen, without any estimator."""

from __future__ import annotations

import itertools
from typing import get_args

import pytest
from pydantic import ValidationError

from forecastability import DriverAvailability, DriverScreenRow
from forecastability.domain.results.input_screen import (
    DriverLagEvidence,
    ScreenReason,
    ScreenVerdict,
)
from forecastability.domain.value_objects.availability import DriverRole
from forecastability.services.screen_verdict_service import (
    HistoryCheck,
    check_history,
    decide_verdict,
)

ROLES: tuple[DriverRole, ...] = get_args(DriverRole)
RETENTIONS = (None, 0.0, 0.0999, 0.10, 0.2999, 0.30, 1.0, 1.7)


def _held(history: HistoryCheck) -> ScreenReason | None:
    if (history.retention or 0.0) >= 0.30:
        return "holds_beyond_target_history"
    if history.beyond_history:
        return "signal_beyond_target_history"
    return "no_history_in_between" if history.adjacent_signal else None


def _expected(
    role: DriverRole, has_legal_lag: bool, significant: bool, history: HistoryCheck
) -> tuple[ScreenVerdict, ScreenReason]:
    """The published table, written as independent conditions; exactly one must hold."""
    signal = has_legal_lag and significant
    judged = signal and role != "known_future"
    held = _held(history)
    lost = judged and held is None
    unknown = history.retention is None or history.unmeasured_lag
    rho = history.retention or 0.0
    table: list[tuple[bool, ScreenVerdict, ScreenReason | None]] = [
        (not has_legal_lag, "exclude", "no_legal_lag"),
        (has_legal_lag and not significant, "exclude", "no_significant_signal"),
        (signal and role == "known_future", "use", "known_future_signal"),
        (
            judged and held is not None and role == "forecast_proxy",
            "use_with_caution",
            "forecast_proxy_holds",
        ),
        (judged and held is not None and role != "forecast_proxy", "use", held),
        (lost and unknown, "use_with_caution", "target_history_not_conditioned"),
        (lost and not unknown and rho >= 0.10, "borderline", "weak_beyond_target_history"),
        (lost and not unknown and rho < 0.10, "exclude", "redundant_with_target_history"),
    ]
    matches = [(verdict, reason) for holds, verdict, reason in table if holds]
    assert len(matches) == 1
    verdict, reason = matches[0]
    assert reason is not None
    return verdict, reason


HISTORIES = [
    HistoryCheck(
        retention=retention,
        beyond_history=beyond,
        adjacent_signal=adjacent,
        unmeasured_lag=unmeasured,
    )
    for retention in RETENTIONS
    for beyond, adjacent, unmeasured in itertools.product((True, False), repeat=3)
]


@pytest.mark.parametrize(
    ("role", "has_legal_lag", "significant"),
    list(itertools.product(ROLES, (True, False), (True, False))),
)
def test_every_case_maps_to_one_row_of_the_table(
    role: DriverRole, has_legal_lag: bool, significant: bool
) -> None:
    for history in HISTORIES:
        decision = decide_verdict(
            role=role, has_legal_lag=has_legal_lag, significant=significant, history=history
        )
        assert decision == _expected(role, has_legal_lag, significant, history), history


@pytest.mark.parametrize("role", ROLES)
def test_intermittent_target_never_clears_a_driver(role: DriverRole) -> None:
    for history in HISTORIES:
        plain = decide_verdict(role=role, has_legal_lag=True, significant=True, history=history)
        capped = decide_verdict(
            role=role,
            has_legal_lag=True,
            significant=True,
            history=history,
            intermittent_target=True,
        )
        expected = ("use_with_caution", "intermittent_target") if plain[0] == "use" else plain
        assert capped == expected


def _lag(lag: int, **changes: object) -> DriverLagEvidence:
    fields: dict[str, object] = {
        "lag": lag,
        "legal": True,
        "cross_ami": 0.2,
        "cross_pami": 0.1,
        "significant_cross_ami": True,
        "significant_innovation": False,
    }
    return DriverLagEvidence.model_validate(fields | changes)


def test_the_lag_that_keeps_most_signal_decides() -> None:
    history = check_history([_lag(2, retention=0.85), _lag(4, retention=0.01)])
    assert (history.retention, history.retention_lag, history.decided_by) == (0.85, 2, "retention")


def test_innovation_signal_counts_only_where_no_retention_contradicts_it() -> None:
    contradicted = check_history([_lag(5, retention=0.15, significant_innovation=True)])
    assert not contradicted.beyond_history
    alone = _lag(5, significant_cross_ami=False, significant_innovation=True)
    assert check_history([alone]).decided_by == "innovations"
    assert check_history([_lag(1)]).decided_by == "adjacent_lag"
    assert check_history([_lag(1, significant_innovation=True)]).decided_by == "innovations"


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
        "retention_lag": 5,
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
    with pytest.raises(ValidationError, match="retention_lag must be a significant lag"):
        _row(retention_lag=6)
