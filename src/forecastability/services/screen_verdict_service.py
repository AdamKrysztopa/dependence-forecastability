"""Verdict rule of the input screen."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from forecastability.domain.results.input_screen import (
    DriverLagEvidence,
    ScreenReason,
    ScreenVerdict,
)
from forecastability.domain.value_objects.availability import DriverRole

RETENTION_HOLD = 0.30
RETENTION_FLOOR = 0.10

_HELD_REASONS: dict[str, ScreenReason] = {
    "retention": "holds_beyond_target_history",
    "innovations": "signal_beyond_target_history",
    "adjacent_lag": "no_history_in_between",
}


@dataclass(frozen=True)
class HistoryCheck:
    """What is left of a driver's signal once the target's own history is removed."""

    retention: float | None = None
    """Highest measured retention over the significant lags."""
    retention_lag: int | None = None
    beyond_history: bool = False
    """A lag shows signal in the innovations that its retention does not already cover."""
    adjacent_signal: bool = False
    """A significant lag of 0 or 1, with no target history in between to remove."""
    unmeasured_lag: bool = False
    """A significant lag has too few observations to measure its retention."""

    @property
    def decided_by(self) -> Literal["retention", "innovations", "adjacent_lag", "nothing"]:
        """Return the evidence that settles whether the driver adds to the history."""
        if self.retention is not None and self.retention >= RETENTION_HOLD:
            return "retention"
        if self.beyond_history:
            return "innovations"
        if self.adjacent_signal:
            return "adjacent_lag"
        if self.retention is None or self.unmeasured_lag:
            return "nothing"
        return "retention"


def check_history(evidence: Sequence[DriverLagEvidence]) -> HistoryCheck:
    """Summarise the significant lags of one driver.

    A lag significant only in the innovations keeps its signal by construction: it
    appears once the history is gone. So does lag 0 or 1. At any other lag the
    measured retention decides.
    """
    measured = [item for item in evidence if item.retention is not None]
    best = max(measured, key=lambda item: (item.retention or 0.0, -item.lag), default=None)
    return HistoryCheck(
        retention=best.retention if best else None,
        retention_lag=best.lag if best else None,
        beyond_history=any(
            item.significant_innovation and (item.lag <= 1 or not item.significant_cross_ami)
            for item in evidence
        ),
        adjacent_signal=any(item.significant_cross_ami and item.lag <= 1 for item in evidence),
        unmeasured_lag=any(item.too_few_observations for item in evidence),
    )


def decide_verdict(
    *,
    role: DriverRole,
    has_legal_lag: bool,
    significant: bool,
    history: HistoryCheck,
    intermittent_target: bool = False,
) -> tuple[ScreenVerdict, ScreenReason]:
    """Map the evidence for one driver to its verdict; the first matching rule wins.

    Args:
        role: Availability role of the driver.
        has_legal_lag: Whether any tested lag is known at the forecast origin.
        significant: Whether any legal lag stands above the surrogate null.
        history: What is left after the target's own history.
        intermittent_target: Whether the target is intermittent or lumpy. The
            estimators are then unreliable, so no driver is cleared outright.

    Returns:
        The verdict and the reason code of the rule that decided it.
    """
    verdict, reason = _decide(
        role=role, has_legal_lag=has_legal_lag, significant=significant, history=history
    )
    if verdict == "use" and intermittent_target:
        return "use_with_caution", "intermittent_target"
    return verdict, reason


def _decide(
    *,
    role: DriverRole,
    has_legal_lag: bool,
    significant: bool,
    history: HistoryCheck,
) -> tuple[ScreenVerdict, ScreenReason]:
    if not has_legal_lag:
        return "exclude", "no_legal_lag"
    if not significant:
        return "exclude", "no_significant_signal"
    if role == "known_future":
        return "use", "known_future_signal"
    decided_by = history.decided_by
    if decided_by == "nothing":
        return "use_with_caution", "target_history_not_conditioned"
    if decided_by == "retention" and (retention := history.retention or 0.0) < RETENTION_HOLD:
        if retention >= RETENTION_FLOOR:
            return "borderline", "weak_beyond_target_history"
        return "exclude", "redundant_with_target_history"
    if role == "forecast_proxy":
        return "use_with_caution", "forecast_proxy_holds"
    return "use", _HELD_REASONS[decided_by]


__all__ = ["RETENTION_FLOOR", "RETENTION_HOLD", "HistoryCheck", "check_history", "decide_verdict"]
