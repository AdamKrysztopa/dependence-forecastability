"""Wording of the table screen, and the Python call it prints."""

from __future__ import annotations

import csv
import itertools
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from forecastability import InputScreenResult, __version__
from forecastability.adapters.rendering.input_screen import _VERDICTS
from forecastability.adapters.rendering.table_screen import (
    _CAUTION_TEXTS,
    _CHECK_TEXTS,
    _DELAYED_PROXY_TEXT,
    _FORECAST_GAP_TEXT_AFTER_PASSING,
    _REASON_TEXTS,
    _ROLE_TEXTS,
    TableScreenView,
    check_message,
    present_table_screen,
    render_python_call,
)
from forecastability.domain.models.table_screen import TableColumn, TableScreenRequest
from forecastability.domain.results.input_checks import InputCheckCode, InputCheckFinding
from forecastability.domain.results.input_screen import ScreenCaution, ScreenReason
from forecastability.domain.results.table_screen import TableScreenResult
from forecastability.domain.value_objects.availability import DriverAvailability, DriverRole
from forecastability.use_cases.run_table_screen import run_table_screen

N = 120
JARGON = re.compile(r"surrogate|\bnats?\b|mutual information|p-value", re.IGNORECASE)
PACKAGE_WORDS = re.compile(r"\b(target|driver|lag|production)s?\b", re.IGNORECASE)
PAGE_TEXTS = (
    *_REASON_TEXTS.values(),
    *_CAUTION_TEXTS.values(),
    _FORECAST_GAP_TEXT_AFTER_PASSING,
    *_ROLE_TEXTS.values(),
    _DELAYED_PROXY_TEXT,
)
REASON_WORDING: dict[ScreenReason, str] = {
    "no_legal_lag": "All values checked arrive after you make the forecast",
    "no_significant_signal": "No clear signal in the input values you know in time",
    "known_future_signal": "Known in advance, with a clear signal",
    "holds_beyond_target_history": (
        "At least 30% of the signal remains after allowing for sales in between"
    ),
    "no_history_in_between": "Signal found one row back, so there’s no row in between to check",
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
CAUTION_WORDING: dict[ScreenCaution, str] = {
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
MAYBE_A_COPY = "The check can’t rule out that this input is a delayed or noisy copy of your sales"
MAYBE_TOO_STRICT = (
    "The check took out sales you won’t know when you make the forecast, which can hide "
    "a useful signal and make the verdict too strict"
)
FORECAST_GAP_WORDING: dict[ScreenReason, str] = {
    "holds_beyond_target_history": MAYBE_A_COPY,
    "forecast_proxy_holds": MAYBE_A_COPY,
    "intermittent_target": MAYBE_A_COPY,
    "weak_beyond_target_history": MAYBE_TOO_STRICT,
    "redundant_with_target_history": MAYBE_TOO_STRICT,
    "no_legal_lag": MAYBE_TOO_STRICT,
    "no_significant_signal": MAYBE_TOO_STRICT,
    "known_future_signal": MAYBE_TOO_STRICT,
    "no_history_in_between": MAYBE_TOO_STRICT,
    "target_history_not_conditioned": MAYBE_TOO_STRICT,
}
QUOTED = 'Bob\'s "promo"\\n'
# Codes by the columns they apply to, from the table in section 2.2 of the release plan.
BOTH = {
    "missing_values",
    "non_finite_values",
    "constant_column",
    "length_mismatch",
    "only_a_trend",
}
TARGET_ONLY = {
    "history_too_short",
    "max_lag_reduced",
    "retention_not_measurable",
    "repeated_values",
    "zero_heavy_target",
    "inseparable_values",
}
DRIVER_ONLY = {"no_lag_after_reduction"}


@pytest.fixture(scope="module")
def table() -> pd.DataFrame:
    rng = np.random.default_rng(8)
    booked = rng.normal(size=N)
    level = np.linspace(100, 180, N)
    table = pd.DataFrame(
        {
            "units sold": np.round(level + 6 * booked),
            "booked": np.round(30 + 4 * booked, 2),
            QUOTED: (rng.random(N) < 0.3).astype(float),
            "price": level / 10 + rng.normal(size=N),
            "index": np.round(rng.normal(size=N), 3),
        }
    )
    table.loc[[4, 9], "index"] = np.nan
    return table


@pytest.fixture(scope="module")
def result(table: pd.DataFrame) -> TableScreenResult:
    columns = tuple(
        TableColumn(name=str(name), values=tuple(None if pd.isna(v) else v for v in table[name]))
        for name in table.columns
    )
    return run_table_screen(
        TableScreenRequest(
            columns=columns,
            target="units sold",
            horizon=3,
            availability={
                "booked": DriverAvailability(role="known_future"),
                QUOTED: DriverAvailability(role="delayed", publication_delay=2),
                "price": DriverAvailability(),
                "index": DriverAvailability(),
            },
            trend_removal="trailing_mean",
        )
    )


@pytest.fixture(scope="module")
def refused(result: TableScreenResult) -> TableScreenResult:
    columns = (
        TableColumn(name="units sold", values=(1.0,) * N),
        TableColumn(name="booked", values=tuple(float(row) for row in range(N))),
    )
    return run_table_screen(
        TableScreenRequest(
            columns=columns,
            target="units sold",
            horizon=3,
            availability={"booked": DriverAvailability()},
        )
    )


def test_every_screened_row_has_verdict_and_reason(result: TableScreenResult) -> None:
    view = present_table_screen(result)
    assert [row.driver for row in view.rows] == ["booked", QUOTED, "price"]
    for row in view.rows:
        assert row.verdict_label == _VERDICTS[row.verdict]
        assert row.reason_text == _REASON_TEXTS[row.reason]
    assert view.rows[1].availability_text == "Published 2 rows late"
    (withheld,) = view.withheld
    assert withheld.driver == "index"
    assert withheld.messages == (
        'Empty cells in "index": 2. The first is in row 5, not counting the header. '
        "Fill them in to test this input.",
    )
    assert view.package_version == __version__


def test_every_reason_caution_and_role_has_a_page_text() -> None:
    assert set(_REASON_TEXTS) == set(ScreenReason.__args__)
    assert set(_CAUTION_TEXTS) == set(ScreenCaution.__args__)
    assert set(_ROLE_TEXTS) == set(DriverRole.__args__)


@pytest.mark.parametrize("reason", ScreenReason.__args__)
def test_each_reason_code_shows_its_own_sentence(
    result: TableScreenResult, reason: ScreenReason
) -> None:
    view = _view_with_first_row(result, reason=reason)
    assert view.rows[0].reason_text == REASON_WORDING[reason]
    assert f". {REASON_WORDING[reason]}. (" in view.checklist_markdown


@pytest.mark.parametrize("caution", ScreenCaution.__args__)
def test_each_caution_code_shows_its_own_sentence(
    result: TableScreenResult, caution: ScreenCaution
) -> None:
    view = _view_with_first_row(result, cautions=(caution,))
    assert view.rows[0].caution_texts == (CAUTION_WORDING[caution],)
    assert f"  - {CAUTION_WORDING[caution]}.\n" in view.checklist_markdown


@pytest.mark.parametrize("reason", ScreenReason.__args__)
def test_forecast_gap_caution_depends_on_the_reason(
    result: TableScreenResult, reason: ScreenReason
) -> None:
    view = _view_with_first_row(
        result, reason=reason, cautions=("conditioning_spans_forecast_gap",)
    )
    expected = FORECAST_GAP_WORDING[reason]
    assert view.rows[0].caution_texts == (expected,)
    assert _checklist_cautions(view, driver="booked") == [f"  - {expected}."]


def test_two_cautions_keep_their_order_beside_a_signal_that_holds(
    result: TableScreenResult,
) -> None:
    view = _view_with_first_row(
        result,
        reason="holds_beyond_target_history",
        cautions=("retention_above_one", "conditioning_spans_forecast_gap"),
    )
    expected = (
        "The share of the signal left is an estimate, so a result above 100% adds no evidence",
        MAYBE_A_COPY,
    )
    assert view.rows[0].caution_texts == expected
    assert _checklist_cautions(view, driver="booked") == [f"  - {text}." for text in expected]


@pytest.mark.parametrize("text", PAGE_TEXTS)
def test_page_text_is_a_fragment_in_planner_words(text: str) -> None:
    assert text
    assert not text.endswith(".")
    assert not PACKAGE_WORDS.search(text)


@pytest.mark.parametrize(
    ("availability", "expected"),
    [
        (DriverAvailability(role="known_future"), "Known in advance"),
        (DriverAvailability(), "Only past values"),
        (DriverAvailability(role="delayed", publication_delay=1), "Published 1 row late"),
        (DriverAvailability(role="delayed", publication_delay=3), "Published 3 rows late"),
        (DriverAvailability(role="forecast_proxy"), "Only as a forecast"),
        (
            DriverAvailability(role="forecast_proxy", publication_delay=1),
            "Only as a forecast (actual values published 1 row late)",
        ),
        (
            DriverAvailability(role="forecast_proxy", publication_delay=3),
            "Only as a forecast (actual values published 3 rows late)",
        ),
    ],
)
def test_when_known_reaches_the_rows_and_the_checklist(
    result: TableScreenResult, availability: DriverAvailability, expected: str
) -> None:
    cautions = tuple(ScreenCaution.__args__)
    view = _view_with_first_row(result, availability=availability, cautions=cautions)
    assert view.rows[0].availability_text == expected
    assert f"({expected})" in view.checklist_markdown
    assert view.rows[0].caution_texts == tuple(_CAUTION_TEXTS[code] for code in cautions)
    for text in view.rows[0].caution_texts:
        assert f"  - {text}.\n" in view.checklist_markdown


def test_every_check_code_has_wording() -> None:
    expected = {(code, scope) for code in BOTH for scope in ("target", "driver")}
    expected |= {(code, "target") for code in TARGET_ONLY}
    expected |= {(code, "driver") for code in DRIVER_ONLY}
    assert set(_CHECK_TEXTS) == expected
    assert {code for code, _ in _CHECK_TEXTS} == set(InputCheckCode.__args__)

    for code, scope in _CHECK_TEXTS:
        finding = InputCheckFinding(
            code=code,
            scope=scope,
            column="units",
            severity="blocking",
            action="none",
            count=11,
            share=0.25,
            first_position=12,
            requested=44,
            used=22,
        )
        text = check_message(finding).text
        assert text
        assert not any(mark in text for mark in ("{", "None", code))
        assert not JARGON.search(text)


def test_retention_not_measurable_wording() -> None:
    finding = InputCheckFinding(
        code="retention_not_measurable",
        scope="target",
        column="units",
        severity="notice",
        action="none",
        count=60,
        requested=84,
    )
    assert check_message(finding).text == (
        "Your table has 60 rows. When the screen looks furthest back, it needs about 84 rows to "
        'measure how much signal remains after allowing for the values of "units" in between.'
    )


def test_real_findings_fill_their_templates(
    result: TableScreenResult, refused: TableScreenResult
) -> None:
    for screen in (result, refused):
        messages = present_table_screen(screen).check_messages
        assert len(messages) == len(screen.checks.findings) > 0
        assert not any(mark in message.text for message in messages for mark in ("{", "None"))
    codes = {finding.code for finding in result.checks.findings}
    assert codes == {
        "max_lag_reduced",
        "retention_not_measurable",
        "repeated_values",
        "missing_values",
    }


def test_preparation_notes_give_the_window_and_the_half_width(result: TableScreenResult) -> None:
    assert result.screen is not None
    assert result.screen.trend_removal is not None
    trend, relative = present_table_screen(result).preparation_notes
    assert f"latest {result.screen.trend_removal.window} periods" in trend
    assert "only a few different values were left" in trend

    plain = _only_booked(result, max_lag=8)
    (tie_break,) = present_table_screen(plain).preparation_notes
    assert "up to 0.5 was added" in tie_break
    assert "0.00619 was added to or taken from its value in" in relative
    removal = result.screen.trend_removal.model_copy(update={"target_operation": "ratio"})
    by_ratio = result.model_copy(
        update={"screen": result.screen.model_copy(update={"trend_removal": removal})}
    )
    assert (
        "its value relative to that average" in present_table_screen(by_ratio).preparation_notes[1]
    )
    for note in (trend, relative, tie_break):
        assert not JARGON.search(note)
        assert len(re.findall(r"\.(?!\d)", note)) == 1, "one sentence each"


def test_refused_table_has_no_call_and_no_notes(refused: TableScreenResult) -> None:
    view = present_table_screen(refused)
    assert (view.status, view.rows, view.python_call) == ("refused", (), None)
    assert view.preparation_notes == ()
    assert "No input was tested" in view.checklist_markdown
    assert view.check_messages[0].text in view.checklist_markdown
    with pytest.raises(ValueError, match="refused"):
        render_python_call(refused)


def test_checklist_covers_every_input(result: TableScreenResult) -> None:
    view = present_table_screen(result)
    text = view.checklist_markdown
    for row in view.rows:
        assert (
            f"{row.verdict_label}. {_REASON_TEXTS[row.reason]}. ({row.availability_text})" in text
        )
    assert "## Not tested\n\n- **index** (Only past values)" in text
    assert "not that the input has no effect" in text
    assert not JARGON.search(text)


def test_checklist_neutralises_markup_in_names(refused: TableScreenResult) -> None:
    settings = refused.settings.model_copy(update={"target": "a\n# b <img> *c* | d"})
    text = present_table_screen(
        refused.model_copy(update={"settings": settings})
    ).checklist_markdown
    assert text.splitlines()[0] == r"# Inputs for forecasting a # b \<img> \*c\* \| d"


@pytest.mark.parametrize("max_lag", [40, 8])
def test_python_call_reproduces_screen(
    max_lag: int,
    table: pd.DataFrame,
    result: TableScreenResult,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    screen = result if max_lag == 40 else _only_booked(result, max_lag=max_lag)
    assert screen.screen is not None
    if max_lag == 40:
        assert screen.screen.max_lag == 23, "the call must use the reduced value"
    path = tmp_path / "screened_table.csv"
    _write_like_the_page(table, path)
    assert not pd.read_csv(path)["price"].equals(table["price"]), "needs a value it misreads"
    monkeypatch.chdir(tmp_path)
    call = present_table_screen(screen).python_call
    assert call is not None
    assert "index" not in call
    assert '# screened_table.csv is the file from the "Download the table as read"' in call
    namespace: dict[str, object] = {}
    exec(call, namespace)  # noqa: S102
    repeated = namespace["result"]
    assert isinstance(repeated, InputScreenResult)
    assert repeated.rows == screen.screen.rows
    assert repeated == screen.screen


def _view_with_first_row(result: TableScreenResult, **changes: object) -> TableScreenView:
    assert result.screen is not None
    first, *others = result.screen.rows
    screen = result.screen.model_copy(update={"rows": (first.model_copy(update=changes), *others)})
    return present_table_screen(result.model_copy(update={"screen": screen}))


def _checklist_cautions(view: TableScreenView, *, driver: str) -> list[str]:
    lines = view.checklist_markdown.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(f"- **{driver}**"))
    return list(itertools.takewhile(lambda line: line.startswith("  - "), lines[start + 1 :]))


def _write_like_the_page(table: pd.DataFrame, path: Path) -> None:
    """Shortest text that reads back to the same float; whole numbers have no decimal point."""

    def cell(value: float) -> str:
        return "" if pd.isna(value) else repr(float(value)).removesuffix(".0")

    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(table.columns)
        writer.writerows([cell(value) for value in row] for row in table.to_numpy())


def _only_booked(result: TableScreenResult, *, max_lag: int) -> TableScreenResult:
    """Screen one known-future driver of the same target, without trend removal."""
    rng = np.random.default_rng(8)
    booked = rng.normal(size=N)
    return run_table_screen(
        TableScreenRequest(
            columns=(
                TableColumn(
                    name="units sold",
                    values=tuple(np.round(np.linspace(100, 180, N) + 6 * booked).tolist()),
                ),
                TableColumn(name="booked", values=tuple(np.round(30 + 4 * booked, 2).tolist())),
            ),
            target="units sold",
            horizon=result.settings.horizon,
            availability={"booked": DriverAvailability(role="known_future")},
            max_lag=max_lag,
        )
    )


def test_flat_driver_wording_names_the_usable_rows() -> None:
    finding = InputCheckFinding(
        code="constant_column",
        scope="driver",
        column="promo",
        severity="blocking",
        action="withheld_driver",
    )
    assert "one value in every row the forecast could use" in check_message(finding).text
