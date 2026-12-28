"""JSON bridge between the browser page and the table screen. Internal: not public API.

Every function takes a string and returns a :class:`BridgeReply` as JSON. The browser
ships a small runtime, so importing this module must not load ``pydantic_settings``,
``statsmodels`` or ``matplotlib``.
"""

from __future__ import annotations

import logging
import traceback
from collections.abc import Callable
from typing import Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from forecastability.adapters.rendering.input_screen import verdict_label
from forecastability.adapters.rendering.table_screen import (
    INTERNAL_ERROR_TEXT,
    describe_invalid_request,
    present_table_screen,
)
from forecastability.domain.models.table_screen import TableColumn, TableScreenRequest
from forecastability.domain.results.input_screen import ScreenReason, ScreenVerdict
from forecastability.domain.results.table_screen import TableScreenResult
from forecastability.services.input_check_service import check_table
from forecastability.use_cases.run_table_screen import combine_table_screens, run_table_screen
from forecastability.utils.synthetic import generate_demand_driver_panel

_logger = logging.getLogger(__name__)
_PARTS = TypeAdapter(tuple[TableScreenResult, ...])
_Request = TypeVar("_Request")


class BridgeError(BaseModel):
    """Why there is no payload."""

    model_config = ConfigDict(frozen=True)

    code: Literal["invalid_request", "internal_error"] = Field(
        description="Whether the request or the tool is at fault."
    )
    message: str = Field(min_length=1, description="The problem in words.")


class BridgeReply(BaseModel):
    """Envelope of every reply. A refused table is a payload, not an error."""

    model_config = ConfigDict(frozen=True)

    ok: bool = Field(description="Whether there is a payload.")
    payload_json: str | None = Field(default=None, description="The payload, itself as JSON.")
    error: BridgeError | None = Field(default=None, description="The problem, if not ok.")

    @model_validator(mode="after")
    def _payload_or_error(self) -> BridgeReply:
        if self.ok != (self.payload_json is not None) or self.ok != (self.error is None):
            raise ValueError("a reply has a payload when it is ok, and an error otherwise")
        return self


class ExampleDriver(BaseModel):
    """What is known about one input of the example."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(description="Column name.")
    description: str = Field(description="What the input is, in one sentence.")
    expected_verdict: ScreenVerdict = Field(description="Verdict that fits how it was made.")
    expected_verdict_label: str = Field(description="That verdict in words.")
    expected_reason: ScreenReason = Field(description="Reason that fits how it was made.")


class ExampleTable(BaseModel):
    """A ready-made request, with the known answers."""

    model_config = ConfigDict(frozen=True)

    request: TableScreenRequest = Field(description="Request to send as it is.")
    drivers: tuple[ExampleDriver, ...] = Field(description="Known answer per input.")

    @model_validator(mode="after")
    def _one_answer_per_driver(self) -> ExampleTable:
        if [driver.name for driver in self.drivers] != list(self.request.availability):
            raise ValueError("there must be one answer per input, in request order")
        return self


def inspect_table(request_json: str) -> str:
    """Check a table without screening it: ``TableScreenRequest`` to ``InputCheckReport``."""
    return _reply(request_json, TableScreenRequest.model_validate_json, check_table)


def screen_table(request_json: str) -> str:
    """Screen a table or one driver of it: ``TableScreenRequest`` to ``TableScreenResult``."""
    return _reply(request_json, TableScreenRequest.model_validate_json, run_table_screen)


def present_screens(parts_json: str) -> str:
    """Join screens into one view: list of ``TableScreenResult`` to ``TableScreenView``."""
    return _reply(parts_json, _read_parts, present_table_screen)


def example_table(request_json: str = "") -> str:
    """Return the built-in example as ``ExampleTable``; the argument is ignored."""
    return _reply(request_json, str, _build_example)


def _read_parts(parts_json: str) -> TableScreenResult:
    return combine_table_screens(_PARTS.validate_json(parts_json))


def _build_example(_: str) -> ExampleTable:
    panel, truth = generate_demand_driver_panel(random_state=42)
    names = [truth.target_name, *(driver.name for driver in truth.drivers)]
    return ExampleTable(
        request=TableScreenRequest(
            columns=tuple(
                TableColumn(name=name, values=tuple(panel[name].tolist())) for name in names
            ),
            target=truth.target_name,
            horizon=truth.horizon,
            availability=truth.availability(),
            max_lag=truth.max_lag,
            trend_removal="trailing_mean",
        ),
        drivers=tuple(
            ExampleDriver(
                name=driver.name,
                description=driver.description,
                expected_verdict=driver.expected_verdict,
                expected_verdict_label=verdict_label(driver.expected_verdict),
                expected_reason=driver.expected_reason,
            )
            for driver in truth.drivers
        ),
    )


def _reply(
    text: str, read: Callable[[str], _Request], answer: Callable[[_Request], BaseModel]
) -> str:
    # Only a ValueError while reading is the caller's fault; one from the screen is ours.
    try:
        payload = answer(_read_request(text, read)).model_dump_json()
    except _InvalidRequest as error:
        return _failure("invalid_request", str(error))
    except Exception as error:  # The page has no other way to learn of any failure.
        # The message and any chained exception can quote the table, so neither is logged.
        frames = "".join(traceback.format_tb(error.__traceback__))
        _logger.error("The browser bridge failed: %s\n%s", type(error).__name__, frames)
        return _failure("internal_error", INTERNAL_ERROR_TEXT)
    return BridgeReply(ok=True, payload_json=payload).model_dump_json()


class _InvalidRequest(Exception):
    """The request cannot be read; the message is for the visitor."""


def _read_request(text: str, read: Callable[[str], _Request]) -> _Request:
    try:
        return read(text)
    except ValueError as error:
        raise _InvalidRequest(describe_invalid_request(error)) from error


def _failure(code: Literal["invalid_request", "internal_error"], message: str) -> str:
    return BridgeReply(ok=False, error=BridgeError(code=code, message=message)).model_dump_json()


__all__ = [
    "BridgeError",
    "BridgeReply",
    "ExampleDriver",
    "ExampleTable",
    "example_table",
    "inspect_table",
    "present_screens",
    "screen_table",
]
