"""Markdown table and figure for the input screen."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from forecastability.domain.results.input_screen import (
    DriverScreenRow,
    InputScreenResult,
    ScreenCaution,
    ScreenReason,
    ScreenVerdict,
)
from forecastability.domain.value_objects.availability import DriverAvailability, DriverRole

if TYPE_CHECKING:
    from matplotlib.figure import Figure

_VERDICTS: dict[ScreenVerdict, str] = {
    "use": "Use",
    "use_with_caution": "Use with caution",
    "borderline": "Borderline",
    "exclude": "Exclude",
}

_REASONS: dict[ScreenReason, str] = {
    "no_legal_lag": "No tested lag is known at the forecast origin",
    "no_significant_signal": "No significant signal at a lag that is known in time",
    "known_future_signal": "Known in advance, with a significant signal",
    "forecast_proxy_holds": (
        "Adds to the target's history, but production uses a forecast of the driver"
    ),
    "target_history_not_conditioned": (
        "Significant, but there are too few observations to remove the target's history"
    ),
    "holds_beyond_target_history": "Adds to the target's own history",
    "no_history_in_between": "Significant at a lag with no target history in between",
    "weak_beyond_target_history": "Adds little to the target's own history",
    "redundant_with_target_history": "Repeats the target's own history",
    "intermittent_target": "Signal found, but the estimates are unreliable for this target",
}

_CAUTIONS: dict[ScreenCaution, str] = {
    "retention_above_one": "Retention above 100% is not extra evidence",
    "conditioning_spans_forecast_gap": (
        "Part of the removed history is not known when the forecast is made"
    ),
    "possible_copy_of_target": (
        "Could be a copy of the target: the signal rests on lag 1, where no history can be removed"
    ),
    "few_observations_per_lag": "Too few observations to remove the history at a significant lag",
}

_ROLES: dict[DriverRole, str] = {
    "known_future": "Known in advance",
    "past_only": "Past values",
    "delayed": "Published late",
    "forecast_proxy": "Forecast of the driver",
}

_VERDICT_COLOURS: dict[ScreenVerdict, str] = {
    "use": "#1b7f5c",
    "use_with_caution": "#b7791f",
    "borderline": "#6b7280",
    "exclude": "#a23b3b",
}


def verdict_label(verdict: ScreenVerdict) -> str:
    """Return the label of a verdict code."""
    return _VERDICTS[verdict]


def reason_text(reason: ScreenReason) -> str:
    """Return the wording of a reason code."""
    return _REASONS[reason]


def caution_text(caution: ScreenCaution) -> str:
    """Return the wording of a caution code."""
    return _CAUTIONS[caution]


def availability_text(availability: DriverAvailability) -> str:
    """Return when a driver is known, with its delay in periods if there is one."""
    text = _ROLES[availability.role]
    delay = availability.publication_delay
    return f"{text} ({delay})" if delay else text


def render_input_screen_markdown(result: InputScreenResult) -> str:
    """Render the screen as a Markdown table, one row per driver, plus its limits."""
    lines = [
        "| Driver | Available | Legal lags | Peak lag | Cross-AMI | Retention | Verdict | Reason |",
        "| --- | --- | --- | ---: | ---: | ---: | --- | --- |",
    ]
    lines.extend(_markdown_row(row) for row in result.rows)

    significance = result.significance
    tested = (
        "over all legal lags of a driver, with no correction across drivers"
        if significance.error_rate == "family_wise"
        else "at each lag alone, with no correction across lags or drivers"
    )
    lines += [
        "",
        f"Horizon: {result.horizon}. Lags tested: up to {result.max_lag}. "
        f"Significance: {significance.alpha:g} {tested}, from "
        f"{significance.n_surrogates} surrogates.",
        "",
        "Retention is the largest share of the signal, over the significant lags, left after "
        "linearly removing the target's own history. It is a heuristic, not a gain in forecast "
        "accuracy.",
    ]
    if result.demand_pattern.is_intermittent:
        lines += [
            "",
            f"The target is {result.demand_pattern.pattern} demand: "
            f"{result.demand_pattern.zero_share:.0%} of its periods are zero.",
        ]
    affected = {
        caution: [row.driver for row in result.rows if caution in row.cautions]
        for caution in _CAUTIONS
    }
    cautions = [
        f"- {_CAUTIONS[caution]}: {', '.join(names)}."
        for caution, names in affected.items()
        if names
    ]
    if cautions:
        lines += ["", *cautions]
    return "\n".join(lines)


def _markdown_row(row: DriverScreenRow) -> str:
    cells = (
        row.driver.replace("|", "\\|"),
        availability_text(row.availability),
        _lag_range(row.legal_lags),
        "–" if row.peak_lag is None else str(row.peak_lag),
        "–" if row.cross_ami is None else f"{row.cross_ami:.3f}",
        "–" if row.retention is None else f"{row.retention:.0%} at lag {row.retention_lag}",
        _VERDICTS[row.verdict],
        _REASONS[row.reason],
    )
    return f"| {' | '.join(cells)} |"


def _lag_range(lags: tuple[int, ...]) -> str:
    if not lags:
        return "none"
    return str(lags[0]) if len(lags) == 1 else f"{lags[0]}–{lags[-1]}"


def build_input_screen_figure(result: InputScreenResult) -> Figure:
    """Plot cross-AMI and cross-pAMI by lag, one panel per driver.

    Lags that are not known at the forecast origin are shaded.
    """
    from matplotlib.figure import Figure
    from matplotlib.ticker import MaxNLocator

    n_columns = min(3, len(result.rows))
    n_rows = -(-len(result.rows) // n_columns)
    figure = Figure(figsize=(4.2 * n_columns, 2.7 * n_rows), layout="constrained")
    axes = np.atleast_1d(figure.subplots(n_rows, n_columns, sharex=True, sharey=True)).ravel()

    for axis, row in zip(axes, result.rows, strict=False):
        lags = [item.lag for item in row.evidence]
        axis.plot(lags, [item.cross_ami for item in row.evidence], color="#1f3a5f", linewidth=1.6)
        axis.plot(
            lags,
            [item.cross_pami for item in row.evidence],
            color="#1f3a5f",
            linewidth=1.2,
            linestyle=":",
        )
        significant = [item for item in row.evidence if item.significant]
        axis.plot(
            [item.lag for item in significant],
            [item.cross_ami for item in significant],
            linestyle="none",
            marker="o",
            markersize=5,
            color=_VERDICT_COLOURS[row.verdict],
        )
        if row.blocked_lags:
            axis.axvspan(
                row.blocked_lags[0] - 0.5, row.blocked_lags[-1] + 0.5, color="#e5e7eb", zorder=0
            )
        axis.set_title(
            f"{row.driver}\n{_VERDICTS[row.verdict]}",
            fontsize=9,
            color=_VERDICT_COLOURS[row.verdict],
        )
        axis.spines[["top", "right"]].set_visible(False)
        axis.tick_params(labelsize=8)
    for axis in axes[len(result.rows) :]:
        axis.set_visible(False)
    axes[0].xaxis.set_major_locator(MaxNLocator(integer=True))
    # A panel above a hidden one is the lowest of its column.
    for axis in axes[max(len(result.rows) - n_columns, 0) : len(result.rows)]:
        axis.tick_params(labelbottom=True)

    figure.supxlabel("Lag", fontsize=9)
    figure.supylabel("Information (nats)", fontsize=9)
    figure.suptitle(
        "Solid: cross-AMI. Dotted: after the target's own history. "
        "Dots: significant lags. Shaded: not known in time.",
        fontsize=9,
    )
    return figure


def save_input_screen_figure(result: InputScreenResult, path: Path) -> Path:
    """Write the figure to *path*, creating its folder, and return the path."""
    path.parent.mkdir(parents=True, exist_ok=True)
    build_input_screen_figure(result).savefig(path, dpi=150)
    return path


__all__ = [
    "availability_text",
    "build_input_screen_figure",
    "caution_text",
    "reason_text",
    "render_input_screen_markdown",
    "save_input_screen_figure",
    "verdict_label",
]
