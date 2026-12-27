"""The JSON bridge, called the way the page calls it."""

from __future__ import annotations

import json
from typing import Any

import numpy as np
import pytest

from forecastability.adapters import browser_bridge
from forecastability.adapters.browser_bridge import (
    BridgeReply,
    ExampleTable,
    example_table,
    inspect_table,
    present_screens,
    screen_table,
)
from forecastability.adapters.rendering.input_screen import verdict_label
from forecastability.adapters.rendering.table_screen import TableScreenView, present_table_screen
from forecastability.domain.models.table_screen import TableScreenRequest
from forecastability.domain.results.input_checks import InputCheckReport
from forecastability.domain.results.table_screen import TableScreenResult
from forecastability.services.input_check_service import check_table
from forecastability.use_cases.run_table_screen import run_table_screen

N = 90

# Any: requests and payloads are handled as plain JSON, as in the page.
Json = dict[str, Any]


def _request() -> Json:
    """Only what the page must send; every other setting has a default."""
    rng = np.random.default_rng(1)
    booked = rng.normal(size=N)
    return {
        "columns": [
            {"name": "sales", "values": np.round(40 + 6 * booked).tolist()},
            {"name": "booked", "values": booked.tolist()},
            {"name": "gap", "values": [None, *rng.normal(size=N - 1).tolist()]},
        ],
        "target": "sales",
        "horizon": 2,
        "availability": {"booked": {"role": "known_future"}, "gap": {"role": "past_only"}},
        "max_lag": 8,
    }


def _payload(reply_json: str) -> str:
    reply = BridgeReply.model_validate_json(reply_json)
    assert reply.ok, reply.error
    assert reply.payload_json is not None
    return reply.payload_json


def _error(reply_json: str) -> tuple[str, str]:
    reply = BridgeReply.model_validate_json(reply_json)
    assert not reply.ok
    assert reply.payload_json is None
    assert reply.error is not None
    return reply.error.code, reply.error.message


def _screen_per_driver(request: Json) -> list[Json]:
    """One call per driver, as the page's workers do."""
    parts = []
    for name, availability in request["availability"].items():
        columns = [c for c in request["columns"] if c["name"] in {request["target"], name}]
        part = request | {"columns": columns, "availability": {name: availability}}
        parts.append(json.loads(_payload(screen_table(json.dumps(part)))))
    return parts


def test_round_trip() -> None:
    text = json.dumps(_request())
    request = TableScreenRequest.model_validate_json(text)
    whole = run_table_screen(request)

    checks = InputCheckReport.model_validate_json(_payload(inspect_table(text)))
    assert checks == check_table(request)
    assert TableScreenResult.model_validate_json(_payload(screen_table(text))) == whole
    parts = _screen_per_driver(_request())
    view = TableScreenView.model_validate_json(_payload(present_screens(json.dumps(parts))))
    assert view == present_table_screen(whole)
    assert view.result.target_fingerprint == whole.target_fingerprint
    assert [row.driver for row in view.rows] == ["booked"]
    assert [item.driver for item in view.withheld] == ["gap"]


def test_invalid_request_is_reported() -> None:
    code, message = _error(screen_table(json.dumps(_request() | {"horizon": 0, "colour": "red"})))
    assert code == "invalid_request"
    assert "horizon: " in message
    assert "colour: " in message
    assert _error(inspect_table("not json"))[0] == "invalid_request"

    code, message = _error(inspect_table(json.dumps(_request() | {"target": "revenue"})))
    assert code == "invalid_request"
    assert "'revenue' is not among the columns" in message
    assert "Value error" not in message

    first, second = _screen_per_driver(_request())
    second["settings"]["random_state"] = 1
    code, message = _error(present_screens(json.dumps([first, second])))
    assert code == "invalid_request"
    assert "settings" in message
    assert _error(present_screens("[]"))[0] == "invalid_request"

    first, _ = _screen_per_driver(_request())
    edited = _request()
    values = edited["columns"][0]["values"]
    assert values[0] != values[1]
    values[:2] = values[1::-1]
    _, second = _screen_per_driver(edited)
    code, message = _error(present_screens(json.dumps([first, second])))
    assert code == "invalid_request"
    assert "target values" in message


@pytest.mark.parametrize("failure", [ValueError, RuntimeError, MemoryError])
def test_internal_error_does_not_leak(
    failure: type[Exception],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    # Named here, because the logged frames show the line that raises.
    details = ("secret detail", "secret cause")

    def fail(_: TableScreenRequest) -> TableScreenResult:
        raise failure(details[0]) from KeyError(details[1])

    monkeypatch.setattr(browser_bridge, "run_table_screen", fail)
    reply = screen_table(json.dumps(_request()))
    assert _error(reply)[0] == "internal_error"
    assert "secret" not in reply
    assert "Traceback" not in reply
    assert failure.__name__ in caplog.text
    assert "in _reply" in caplog.text
    assert "secret" not in caplog.text


def test_refused_table_is_ok() -> None:
    request = _request()
    request["columns"][0]["values"][5] = None
    result = TableScreenResult.model_validate_json(_payload(screen_table(json.dumps(request))))
    assert result.status == "refused"
    parts = _screen_per_driver(request)
    view = TableScreenView.model_validate_json(_payload(present_screens(json.dumps(parts))))
    assert (view.status, view.rows, view.python_call) == ("refused", (), None)
    assert "row 6" in view.check_messages[0].text


def test_example_yields_the_expected_verdicts() -> None:
    payload = _payload(example_table(""))
    example = ExampleTable.model_validate_json(payload)
    assert (example.request.horizon, example.request.max_lag) == (7, 21)
    assert example.request.trend_removal == "trailing_mean"
    assert all(
        d.expected_verdict_label == verdict_label(d.expected_verdict) for d in example.drivers
    )

    parts = _screen_per_driver(json.loads(payload)["request"])
    view = TableScreenView.model_validate_json(_payload(present_screens(json.dumps(parts))))
    assert len(view.rows) == 7
    assert [(row.driver, row.verdict, row.reason) for row in view.rows] == [
        (driver.name, driver.expected_verdict, driver.expected_reason) for driver in example.drivers
    ]


@pytest.mark.parametrize("seed", [2**32, 2**32 - 1, 2**32 - 99 - 8])
def test_seed_beyond_the_limit_is_an_invalid_request(seed: int) -> None:
    code, message = _error(screen_table(json.dumps(_request() | {"random_state": seed})))
    assert code == "invalid_request"
    assert "random_state" in message


def test_largest_seed_is_screened() -> None:
    _payload(screen_table(json.dumps(_request() | {"random_state": 2**32 - 100 - 8})))
