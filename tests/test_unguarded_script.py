"""A top-level script without a ``__main__`` guard must run under every start method."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from forecastability import TriageRequest, generate_ar1, run_triage

_TRIAGE_SCRIPT = """
import multiprocessing
multiprocessing.set_start_method({start_method!r}, force=True)
from forecastability import TriageRequest, generate_ar1, run_triage
result = run_triage(
    TriageRequest(series=generate_ar1(n_samples=220, random_state=0), max_lag=4, n_surrogates=99)
)
print("SIGNIFICANT", len(result.analyze_result.sig_raw_lags))
"""

_SCREEN_SCRIPT = """
import multiprocessing
multiprocessing.set_start_method({start_method!r}, force=True)
from forecastability import DriverAvailability, generate_ar1, run_input_screen
result = run_input_screen(
    generate_ar1(n_samples=120, random_state=0),
    {{"driver": generate_ar1(n_samples=120, random_state=1)}},
    horizon=2,
    availability={{"driver": DriverAvailability(role="past_only")}},
    max_lag=4,
    n_jobs=2,
)
print("VERDICT", result.rows[0].verdict)
"""


def _run_script(tmp_path: Path, source: str) -> subprocess.CompletedProcess[str]:
    script = tmp_path / "plain_script.py"
    script.write_text(source, encoding="utf-8")
    return subprocess.run(
        [sys.executable, str(script)], capture_output=True, text=True, timeout=180, check=False
    )


@pytest.mark.parametrize("start_method", ["spawn", "forkserver"])
@pytest.mark.parametrize(
    ("script", "marker"), [(_TRIAGE_SCRIPT, "SIGNIFICANT"), (_SCREEN_SCRIPT, "VERDICT")]
)
def test_unguarded_script(tmp_path: Path, script: str, marker: str, start_method: str) -> None:
    completed = _run_script(tmp_path, script.format(start_method=start_method))
    assert completed.returncode == 0, completed.stderr
    # Workers that re-imported the script would print the marker again.
    assert completed.stdout.count(marker) == 1


def test_run_triage_is_bit_identical_across_n_jobs() -> None:
    series = generate_ar1(n_samples=220, random_state=0)
    serial, parallel = (
        run_triage(TriageRequest(series=series, max_lag=6, n_surrogates=99, n_jobs=n_jobs))
        for n_jobs in (1, 2)
    )
    assert serial.analyze_result is not None and parallel.analyze_result is not None
    for field in ("raw", "partial", "sig_raw_lags", "sig_partial_lags"):
        assert np.array_equal(
            getattr(serial.analyze_result, field), getattr(parallel.analyze_result, field)
        )


def test_triage_request_rejects_zero_jobs() -> None:
    with pytest.raises(ValueError, match="n_jobs"):
        TriageRequest(series=np.zeros(10), n_jobs=0)
