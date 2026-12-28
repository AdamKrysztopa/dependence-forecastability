"""Plain-language view of the table screen, for a reader who does not use Python."""

from __future__ import annotations

import re
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from forecastability import __version__
from forecastability.adapters.rendering.input_screen import verdict_label
from forecastability.domain.results.input_checks import (
    InputCheckCode,
    InputCheckFinding,
    InputCheckScope,
    InputCheckSeverity,
)
from forecastability.domain.results.input_screen import (
    InputScreenResult,
    ScreenCaution,
    ScreenReason,
    ScreenVerdict,
)
from forecastability.domain.results.table_screen import TableScreenResult
from forecastability.domain.value_objects.availability import DriverAvailability, DriverRole

_CHECK_TEXTS: dict[tuple[InputCheckCode, InputCheckScope], str] = {
    ("missing_values", "target"): (
        'Empty cells in "{column}": {count}. The first is in row {row}, not counting the header. '
        "Fill them in and screen the table again."
    ),
    ("missing_values", "driver"): (
        'Empty cells in "{column}": {count}. The first is in row {row}, not counting the header. '
        "Fill them in to test this input."
    ),
    ("non_finite_values", "target"): (
        'Check "{column}" for invalid numbers ({count} in total). The first is in row {row} '
        "below the header. Correct them and screen the table again."
    ),
    ("non_finite_values", "driver"): (
        'Check "{column}" for invalid numbers ({count} in total). The first is in row {row} '
        "below the header. Correct them to test this input."
    ),
    ("constant_column", "target"): (
        '"{column}" has the same value in every usable row. There’s no change to forecast. '
        "Choose another column or add more history."
    ),
    ("constant_column", "driver"): (
        '"{column}" repeats one value in every row the forecast could use. It can’t explain '
        "any changes. Leave it out or add more history."
    ),
    ("length_mismatch", "target"): (
        '"{column}" has {count} rows and the longest column has {requested}. Make all columns '
        "the same length and screen the table again."
    ),
    ("length_mismatch", "driver"): (
        '"{column}" has {count} rows and the longest column has {requested}. Match their lengths '
        "to test this input."
    ),
    ("only_a_trend", "target"): (
        'Removing the steady trend from "{column}" leaves no variation to explain. '
        "Choose another column or turn off trend removal."
    ),
    ("only_a_trend", "driver"): (
        'Removing the steady trend from "{column}" leaves no variation to test.'
    ),
    ("inseparable_values", "target"): (
        'The screen can’t separate repeated values in "{column}" because the numbers are too '
        "large or too close to zero. Change the units in this column and screen the table again."
    ),
    ("history_too_short", "target"): (
        "Your table has {count} rows. These settings require at least {requested}. "
        "Add more history or forecast fewer periods ahead."
    ),
    ("max_lag_reduced", "target"): (
        "Your table is too short to look back {requested} periods, so the screen reduced "
        "the largest lag to {used}."
    ),
    ("no_lag_after_reduction", "driver"): (
        "Your table is too short to look back {requested} periods. Looking back {used} periods, "
        'the screen found no value for "{column}" that you’d know in time. '
        "Add more history to test this input."
    ),
    ("retention_not_measurable", "target"): (
        "Your table has {count} rows. When the screen looks furthest back, it needs about "
        "{requested} rows to measure how much signal remains after allowing for the values of "
        '"{column}" in between.'
    ),
    ("repeated_values", "target"): (
        'In "{column}", {count} rows contain a value that also appears in another row. '
        "This is common with counts and rounded numbers."
    ),
    ("zero_heavy_target", "target"): (
        '"{column}" is zero in {share} of rows. With this many zeros, results are less reliable. '
        'The highest verdict an input can get is "Use with caution".'
    ),
}

_REASON_TEXTS: dict[ScreenReason, str] = {
    "no_legal_lag": "All values checked arrive after you make the forecast",
    "no_significant_signal": "No clear signal in the input values you know in time",
    "known_future_signal": "Known in advance, with a clear signal",
    "holds_beyond_target_history": (
        "At least 30% of the signal remains after allowing for sales in between"
    ),
    "no_history_in_between": ("Signal found one row back, so there’s no row in between to check"),
    "weak_beyond_target_history": (
        "10% to under 30% of the signal remains after allowing for sales in between"
    ),
    "redundant_with_target_history": (
        "Less than 10% of the signal remains after allowing for sales in between"
    ),
    "forecast_proxy_holds": "Signal found, but you’ll only have a forecast",
    "target_history_not_conditioned": (
        "Signal found, but too few rows to allow for sales in between"
    ),
    "intermittent_target": (
        "Signal found, but many rows with zero sales make the result less reliable"
    ),
}

_CAUTION_TEXTS: dict[ScreenCaution, str] = {
    "retention_above_one": (
        "The share of the signal left is an estimate, so a result above 100% adds no evidence"
    ),
    "conditioning_spans_forecast_gap": (
        "The check took out sales you won’t know when you make the forecast, which can hide "
        "a useful signal and make the verdict too strict"
    ),
    "possible_copy_of_target": (
        "With the signal one row back, the page can’t tell whether this input copies "
        "the column you forecast"
    ),
    "few_observations_per_lag": (
        "In at least one place where the signal appears, too few rows remain to allow for "
        "sales in between"
    ),
}

# These verdicts need a retention of at least 30%, so "too strict" would be false beside them.
_REASONS_THAT_PASSED_THE_CHECK: frozenset[ScreenReason] = frozenset(
    {"holds_beyond_target_history", "forecast_proxy_holds", "intermittent_target"}
)

_FORECAST_GAP_TEXT_AFTER_PASSING = (
    "The check can’t rule out that this input is a delayed or noisy copy of your sales"
)

_ROLE_TEXTS: dict[DriverRole, str] = {
    "known_future": "Known in advance",
    "past_only": "Only past values",
    "delayed": "Published {delay} {rows} late",
    "forecast_proxy": "Only as a forecast",
}

_DELAYED_PROXY_TEXT = "Only as a forecast (actual values published {delay} {rows} late)"

_EXCLUDE_NOTE = (
    '"Exclude" means the screen found no usable signal, not that the input has no effect. '
    "The screen can’t establish cause and effect or tell you how well a forecast will perform."
)

INTERNAL_ERROR_TEXT = (
    "An error in the tool prevented it from returning a result. Your table may still be fine."
)

_MAX_PROBLEMS_SHOWN = 3


class CheckMessage(BaseModel):
    """One finding in words."""

    model_config = ConfigDict(frozen=True)

    code: InputCheckCode = Field(description="What was found.")
    scope: InputCheckScope = Field(description="Role of the column.")
    column: str = Field(description="Column name.")
    severity: InputCheckSeverity = Field(description="What it means for the run.")
    text: str = Field(min_length=1, description="The finding in plain words.")


class TableScreenRowView(BaseModel):
    """One verdict in words."""

    model_config = ConfigDict(frozen=True)

    driver: str = Field(description="Column name.")
    verdict: ScreenVerdict = Field(description="Verdict code.")
    verdict_label: str = Field(description="Verdict in words.")
    reason: ScreenReason = Field(description="Reason code.")
    reason_text: str = Field(description="Reason in words.")
    availability_text: str = Field(description="When the input is known.")
    caution_texts: tuple[str, ...] = Field(description="Limits of this verdict.")
    same_period: float = Field(description="Correlation of the columns as given.")


class WithheldDriverView(BaseModel):
    """An input that was not tested, and why."""

    model_config = ConfigDict(frozen=True)

    driver: str = Field(description="Column name.")
    availability_text: str = Field(description="When the input is known.")
    messages: tuple[str, ...] = Field(min_length=1, description="Its blocking findings in words.")


class TableScreenView(BaseModel):
    """Everything a page shows for one table."""

    model_config = ConfigDict(frozen=True)

    status: Literal["screened", "refused"] = Field(description="Whether any input was tested.")
    rows: tuple[TableScreenRowView, ...] = Field(description="Verdicts, in request order.")
    withheld: tuple[WithheldDriverView, ...] = Field(description="Inputs that were not tested.")
    check_messages: tuple[CheckMessage, ...] = Field(description="Every finding in words.")
    preparation_notes: tuple[str, ...] = Field(description="What was changed before the tests.")
    package_version: str = Field(description="Version of the package that made the result.")
    checklist_markdown: str = Field(description="The outcome as a Markdown document.")
    python_call: str | None = Field(description="Code for the same screen; None if refused.")
    result: TableScreenResult = Field(description="The result behind this view.")


def check_message(finding: InputCheckFinding) -> CheckMessage:
    """Put one finding into plain words."""
    text = _CHECK_TEXTS[finding.code, finding.scope].format(
        column=finding.column,
        count=finding.count,
        share="" if finding.share is None else f"{finding.share:.0%}",
        row="" if finding.first_position is None else finding.first_position + 1,
        requested=finding.requested,
        used=finding.used,
    )
    return CheckMessage(
        code=finding.code,
        scope=finding.scope,
        column=finding.column,
        severity=finding.severity,
        text=text,
    )


def present_table_screen(result: TableScreenResult) -> TableScreenView:
    """Put a table screen, refused or not, into plain words."""
    return TableScreenView(
        status=result.status,
        rows=_row_views(result),
        withheld=_withheld_views(result),
        check_messages=tuple(check_message(finding) for finding in result.checks.findings),
        preparation_notes=_preparation_notes(result),
        package_version=__version__,
        checklist_markdown=render_checklist_markdown(result),
        python_call=render_python_call(result) if result.screen else None,
        result=result,
    )


def render_checklist_markdown(result: TableScreenResult) -> str:
    """Render the outcome as a Markdown document that can be kept or shared."""
    settings = result.settings
    periods = "1 period" if settings.horizon == 1 else f"{settings.horizon} periods"
    lines = [
        f"# Inputs for forecasting {_inline(settings.target)}",
        "",
        f"Forecast made {periods} ahead.",
    ]
    if result.status == "refused":
        lines += ["", "No input was tested."]
    rows = _row_views(result)
    if rows:
        lines += ["", "## Verdicts", ""]
    for row in rows:
        lines.append(
            f"- **{_inline(row.driver)}**: {row.verdict_label}. {row.reason_text}. "
            f"({row.availability_text})"
        )
        lines += [f"  - {text}." for text in row.caution_texts]
    withheld = _withheld_views(result)
    if withheld:
        lines += ["", "## Not tested", ""]
    for item in withheld:
        lines.append(f"- **{_inline(item.driver)}** ({item.availability_text})")
        lines += [f"  - {_inline(text)}" for text in item.messages]
    remarks = [
        check_message(finding).text
        for finding in result.checks.findings
        if finding.scope == "target"
    ]
    remarks += _preparation_notes(result)
    if remarks:
        lines += ["", "## What was checked and changed", ""]
        lines += [f"- {_inline(text)}" for text in remarks]
    if rows:
        lines += ["", "## How to read this", "", _EXCLUDE_NOTE]
    lines += ["", f"Made with dependence-forecastability {__version__}.", ""]
    return "\n".join(lines)


def render_python_call(result: TableScreenResult) -> str:
    """Render Python code that repeats the screen from the table the page offers as a file.

    Args:
        result: A table screen that was not refused.

    Returns:
        Code that screens the same drivers with the same settings.

    Raises:
        ValueError: If the table was refused.
    """
    if result.screen is None:
        raise ValueError("a refused table has no call to repeat")
    settings = result.settings
    drivers = [row.driver for row in result.screen.rows]
    lines = [
        "import pandas as pd",
        "",
        "from forecastability import DriverAvailability, run_input_screen",
        "",
        '# screened_table.csv is the file from the "Download the table as read" button.',
        'table = pd.read_csv("screened_table.csv", float_precision="round_trip")',
        "availability = {",
        *(f"    {name!r}: {_availability_code(result, name)}," for name in drivers),
        "}",
        "result = run_input_screen(",
        f"    table[{settings.target!r}].to_numpy(dtype=float),",
        "    {name: table[name].to_numpy(dtype=float) for name in availability},",
        f"    horizon={settings.horizon},",
        "    availability=availability,",
        f"    max_lag={result.screen.max_lag},",
        f"    n_surrogates={settings.n_surrogates},",
        f"    alpha={settings.alpha!r},",
        f"    significance_correction={settings.significance_correction!r},",
        f"    trend_removal={settings.trend_removal!r},",
        f"    random_state={settings.random_state},",
        ")",
        "print(result.to_markdown())",
        "",
    ]
    return "\n".join(lines)


def describe_invalid_request(error: ValueError) -> str:
    """Say in one line what is wrong with a request, and where."""
    if not isinstance(error, ValidationError):
        return f"The request cannot be used: {error}."
    problems = [
        ": ".join(filter(None, (".".join(map(str, item["loc"])), item["msg"])))
        for item in error.errors(include_url=False, include_input=False)
    ]
    shown = [text.replace("Value error, ", "") for text in problems[:_MAX_PROBLEMS_SHOWN]]
    if len(problems) > len(shown):
        shown.append(f"and {len(problems) - len(shown)} more")
    return f"The request cannot be used: {'; '.join(shown)}."


def _row_views(result: TableScreenResult) -> tuple[TableScreenRowView, ...]:
    rows = result.screen.rows if result.screen else ()
    return tuple(
        TableScreenRowView(
            driver=row.driver,
            verdict=row.verdict,
            verdict_label=verdict_label(row.verdict),
            reason=row.reason,
            reason_text=_REASON_TEXTS[row.reason],
            availability_text=_when_known(row.availability),
            caution_texts=tuple(_caution_text(caution, row.reason) for caution in row.cautions),
            same_period=correlation.same_period,
        )
        for row, correlation in zip(rows, result.correlations, strict=True)
    )


def _caution_text(caution: ScreenCaution, reason: ScreenReason) -> str:
    if caution == "conditioning_spans_forecast_gap" and reason in _REASONS_THAT_PASSED_THE_CHECK:
        return _FORECAST_GAP_TEXT_AFTER_PASSING
    return _CAUTION_TEXTS[caution]


def _withheld_views(result: TableScreenResult) -> tuple[WithheldDriverView, ...]:
    return tuple(
        WithheldDriverView(
            driver=name,
            availability_text=_when_known(result.settings.availability[name]),
            messages=tuple(
                check_message(finding).text
                for finding in result.checks.findings
                if finding.scope == "driver"
                and finding.column == name
                and finding.severity == "blocking"
            ),
        )
        for name in result.checks.withheld_drivers
    )


def _when_known(availability: DriverAvailability) -> str:
    delay = availability.publication_delay
    text = _ROLE_TEXTS[availability.role]
    if availability.role == "forecast_proxy" and delay:
        text = _DELAYED_PROXY_TEXT
    return text.format(delay=delay, rows="row" if delay == 1 else "rows")


def _preparation_notes(result: TableScreenResult) -> tuple[str, ...]:
    if result.screen is None:
        return ()
    notes = (_trend_note(result.screen), _tie_break_note(result.screen, result.settings.target))
    return tuple(note for note in notes if note)


def _trend_note(screen: InputScreenResult) -> str | None:
    trend = screen.trend_removal
    if trend is None:
        return None
    left_as_given = any(item.operation == "unchanged" for item in trend.driver_operations)
    exception = (
        ", while inputs with only a few different values were left unchanged"
        if left_as_given
        else ""
    )
    return (
        "To avoid mistaking shared growth for a signal, the screen compared each value with its "
        f"column’s average over the latest {trend.window} periods (including this one), using the "
        f"first {trend.rows_dropped} rows only for these averages{exception}."
    )


def _tie_break_note(screen: InputScreenResult, target: str) -> str | None:
    if screen.tie_break is None:
        return None
    half_width = np.format_float_positional(
        screen.tie_break.half_width, precision=3, fractional=False, trim="-"
    )
    basis = "its value relative to that average" if _is_ratio(screen) else "its value"
    return (
        f'To separate repeated values in "{target}" for the test, a random amount of up to '
        f"{half_width} was added to or taken from {basis} in each row, with no such change "
        "to the inputs."
    )


def _is_ratio(screen: InputScreenResult) -> bool:
    return screen.trend_removal is not None and screen.trend_removal.target_operation == "ratio"


def _availability_code(result: TableScreenResult, name: str) -> str:
    availability = result.settings.availability[name]
    delay = availability.publication_delay
    suffix = f", publication_delay={delay}" if delay else ""
    return f"DriverAvailability(role={availability.role!r}{suffix})"


def _inline(text: str) -> str:
    """Return *text* on one line, without Markdown or HTML of its own."""
    return re.sub(r"([\\`*<\[\]|])", r"\\\1", " ".join(text.split()))


__all__ = [
    "INTERNAL_ERROR_TEXT",
    "CheckMessage",
    "TableScreenRowView",
    "TableScreenView",
    "WithheldDriverView",
    "check_message",
    "describe_invalid_request",
    "present_table_screen",
    "render_checklist_markdown",
    "render_python_call",
]
