"""Plain-language view of the table screen, for a reader who does not use Python."""

from __future__ import annotations

import re
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from forecastability import __version__
from forecastability.adapters.rendering.input_screen import (
    availability_text,
    caution_text,
    reason_text,
    verdict_label,
)
from forecastability.domain.results.input_checks import (
    InputCheckCode,
    InputCheckFinding,
    InputCheckScope,
    InputCheckSeverity,
)
from forecastability.domain.results.input_screen import (
    InputScreenResult,
    ScreenReason,
    ScreenVerdict,
)
from forecastability.domain.results.table_screen import TableScreenResult

_CHECK_TEXTS: dict[tuple[InputCheckCode, InputCheckScope], str] = {
    ("missing_values", "target"): (
        'Empty cells in "{column}": {count}. The first is in row {row}, not counting the header. '
        "Fill them in and run the table again."
    ),
    ("missing_values", "driver"): (
        'Empty cells in "{column}": {count}. The first is in row {row}, not counting the header. '
        "Fill them in to test this input."
    ),
    ("non_finite_values", "target"): (
        'Cells in "{column}" that hold no usable number: {count}. The first is in row {row}, not '
        "counting the header. Correct them and run the table again."
    ),
    ("non_finite_values", "driver"): (
        'Cells in "{column}" that hold no usable number: {count}. The first is in row {row}, not '
        "counting the header. Correct them to test this input."
    ),
    ("constant_column", "target"): (
        '"{column}" has the same value in every row that can be tested, so there is nothing to '
        "forecast. Choose another column or add more history."
    ),
    ("constant_column", "driver"): (
        '"{column}" has the same value in every row that can be tested, so it cannot explain any '
        "change. Leave it out or add more history."
    ),
    ("length_mismatch", "target"): (
        '"{column}" has {count} rows, but the longest column has {requested}. Give every column '
        "the same number of rows and run the table again."
    ),
    ("length_mismatch", "driver"): (
        '"{column}" has {count} rows, but the longest column has {requested}. Give it the same '
        "number of rows to test this input."
    ),
    ("only_a_trend", "target"): (
        '"{column}" is only a steady trend: nothing is left to explain once the trend is removed. '
        "Choose another column or turn off trend removal."
    ),
    ("only_a_trend", "driver"): (
        '"{column}" is only a steady trend: nothing is left to test once the trend is removed.'
    ),
    ("history_too_short", "target"): (
        "The table has {count} rows, but these settings need at least {requested}. Add more "
        "history or forecast fewer periods ahead."
    ),
    ("max_lag_reduced", "target"): (
        "The table is too short to look back {requested} periods, so the largest lag was reduced "
        "to {used}."
    ),
    ("no_lag_after_reduction", "driver"): (
        "The table is too short to look back {requested} periods. Within {used} periods, "
        '"{column}" has no value that is known when the forecast is made. Add more history to test '
        "this input."
    ),
    ("retention_not_measurable", "target"): (
        "The table has {count} rows. For the longest lags, about {requested} are needed to tell "
        'whether an input adds anything to the history of "{column}".'
    ),
    ("repeated_values", "target"): (
        'Values of "{column}" that occur more than once: {count}. This is normal for counts and '
        "rounded numbers."
    ),
    ("zero_heavy_target", "target"): (
        '"{column}" is zero in {share} of its rows. With so many zeros the results are less '
        'reliable, so no input is rated better than "Use with caution".'
    ),
}

_EXCLUDE_NOTE = (
    '"Exclude" means that no usable signal was found, not that the input has no effect. The '
    "screen does not show cause, and it does not measure forecast accuracy."
)

INTERNAL_ERROR_TEXT = (
    "Something went wrong inside the tool, and there is no result. Your table may still be fine."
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
    """Render Python code that repeats the screen from a CSV file of the same table.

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
        'table = pd.read_csv("your_table.csv")',
        "availability = {",
        *(f"    {name!r}: {_availability_code(result, name)}," for name in drivers),
        "}",
        "result = run_input_screen(",
        f"    table[{settings.target!r}].to_numpy(),",
        "    {name: table[name].to_numpy() for name in availability},",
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
            reason_text=reason_text(row.reason),
            availability_text=availability_text(row.availability),
            caution_texts=tuple(caution_text(caution) for caution in row.cautions),
            same_period=correlation.same_period,
        )
        for row, correlation in zip(rows, result.correlations, strict=True)
    )


def _withheld_views(result: TableScreenResult) -> tuple[WithheldDriverView, ...]:
    return tuple(
        WithheldDriverView(
            driver=name,
            availability_text=availability_text(result.settings.availability[name]),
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
        ", while inputs with only a few different values were left as they are"
        if left_as_given
        else ""
    )
    return (
        "Each value was compared with the average of its own column over the latest "
        f"{trend.window} periods, its own included, so that two columns that both grow do not look "
        f"related just because of that; the first {trend.rows_dropped} rows were used only for "
        f"these averages{exception}."
    )


def _tie_break_note(screen: InputScreenResult, target: str) -> str | None:
    if screen.tie_break is None:
        return None
    half_width = np.format_float_positional(
        screen.tie_break.half_width, precision=3, fractional=False, trim="-"
    )
    basis = "its value relative to that average" if _is_ratio(screen) else "its value"
    return (
        f'Some values of "{target}" repeat, so for the test a small random amount of up to '
        f"{half_width} was added to or taken from {basis} in every row; the inputs did not get "
        "this change."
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
