"""Verdict rule of the input screen."""

from __future__ import annotations

from forecastability.domain.results.input_screen import ScreenReason, ScreenVerdict
from forecastability.domain.value_objects.availability import DriverRole

RETENTION_HOLD = 0.30
RETENTION_FLOOR = 0.10


def decide_verdict(
    *,
    role: DriverRole,
    has_legal_lag: bool,
    significant: bool,
    retention: float | None,
    intermittent_target: bool = False,
) -> tuple[ScreenVerdict, ScreenReason]:
    """Map the evidence for one driver to its verdict; the first matching rule wins.

    Args:
        role: Availability role of the driver.
        has_legal_lag: Whether any tested lag is known at the forecast origin.
        significant: Whether any legal lag stands above the surrogate null.
        retention: Share of the signal left after the target's own history, or
            ``None`` when no history could be removed. Values above 1 count as 1.
        intermittent_target: Whether the target is intermittent or lumpy. The
            estimators are then unreliable, so no driver is cleared outright.

    Returns:
        The verdict and the reason code of the rule that decided it.
    """
    verdict, reason = _decide(
        role=role, has_legal_lag=has_legal_lag, significant=significant, retention=retention
    )
    if verdict == "use" and intermittent_target:
        return "use_with_caution", "intermittent_target"
    return verdict, reason


def _decide(
    *,
    role: DriverRole,
    has_legal_lag: bool,
    significant: bool,
    retention: float | None,
) -> tuple[ScreenVerdict, ScreenReason]:
    if not has_legal_lag:
        return "exclude", "no_legal_lag"
    if not significant:
        return "exclude", "no_significant_signal"
    if role == "known_future":
        return "use", "known_future_signal"
    if retention is None:
        return "use_with_caution", "target_history_not_conditioned"
    if retention >= RETENTION_HOLD:
        if role == "forecast_proxy":
            return "use_with_caution", "forecast_proxy_holds"
        return "use", "holds_beyond_target_history"
    if retention >= RETENTION_FLOOR:
        return "borderline", "weak_beyond_target_history"
    return "exclude", "redundant_with_target_history"


__all__ = ["RETENTION_FLOOR", "RETENTION_HOLD", "decide_verdict"]
