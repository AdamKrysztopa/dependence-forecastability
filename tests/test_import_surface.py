"""``import forecastability`` must not load the heavy scientific packages."""

from __future__ import annotations

import subprocess
import sys

import pytest

_HEAVY = ("sklearn", "matplotlib", "statsmodels")

_DEFAULT_TRIAGE = """
from forecastability import TriageRequest, generate_ar1, run_triage
run_triage(TriageRequest(series=generate_ar1(n_samples=120), max_lag=3, n_jobs=1))
"""

_MARKDOWN = """
from pathlib import Path
from forecastability import InputScreenResult
path = Path("docs/fixtures/input_screen/expected/demand_panel_screen.json")
InputScreenResult.model_validate_json(path.read_text(encoding="utf-8")).to_markdown()
"""

_BRIDGE = """
from forecastability.adapters import browser_bridge
assert '"ok":true' in browser_bridge.example_table("")
"""


@pytest.mark.parametrize(
    ("source", "absent"),
    [
        ("import forecastability", _HEAVY),
        ("import forecastability.triage", _HEAVY),
        (_DEFAULT_TRIAGE, ("matplotlib", "statsmodels")),
        (_MARKDOWN, _HEAVY),
        (_BRIDGE, ("pydantic_settings", "statsmodels", "matplotlib")),
    ],
)
def test_heavy_packages_stay_unloaded(source: str, absent: tuple[str, ...]) -> None:
    probe = f"{source}\nimport sys\nprint('LOADED', [n for n in {absent!r} if n in sys.modules])"
    completed = subprocess.run(
        [sys.executable, "-c", probe], capture_output=True, text=True, timeout=120, check=False
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip().endswith("LOADED []")
