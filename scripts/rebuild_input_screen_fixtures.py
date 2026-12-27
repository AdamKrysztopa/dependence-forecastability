"""Rebuild or verify the frozen input screen of the synthetic demand panel.

Rebuild:
    uv run python scripts/rebuild_input_screen_fixtures.py
Verify:
    uv run python scripts/rebuild_input_screen_fixtures.py --verify
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path
from typing import Any

from forecastability import InputScreenResult, generate_demand_driver_panel, run_input_screen

EXPECTED = Path("docs/fixtures/input_screen/expected/demand_panel_screen.json")
_TOLERANCE = 1e-6


def build_screen() -> InputScreenResult:
    """Screen the demand panel at its declared horizon and lags."""
    panel, truth = generate_demand_driver_panel(random_state=42)
    return run_input_screen(
        panel[truth.target_name].to_numpy(),
        {driver.name: panel[driver.name].to_numpy() for driver in truth.drivers},
        horizon=truth.horizon,
        availability=truth.availability(),
        max_lag=truth.max_lag,
        n_jobs=-1,
    )


def _flatten(value: Any, path: str = "$") -> dict[str, Any]:  # Any: arbitrary JSON
    if isinstance(value, dict):
        children = [(f"{path}.{key}", child) for key, child in value.items()]
    elif isinstance(value, list) and value:
        children = [(f"{path}[{index}]", child) for index, child in enumerate(value)]
    else:
        return {path: value}
    return {key: leaf for name, child in children for key, leaf in _flatten(child, name).items()}


def _differences(actual: InputScreenResult, expected: InputScreenResult) -> list[str]:
    new, old = (_flatten(result.model_dump(mode="json")) for result in (actual, expected))
    changed: list[str] = []
    for path in sorted(new.keys() | old.keys()):
        a, b = new.get(path), old.get(path)
        close = (
            isinstance(a, float)
            and isinstance(b, float)
            and math.isclose(a, b, rel_tol=_TOLERANCE, abs_tol=_TOLERANCE)
        )
        if not close and a != b:
            changed.append(f"{path}: {a!r} != {b!r}")
    return changed


def main() -> int:
    """Rebuild the fixture, or compare a fresh run with it."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Compare instead of writing.")
    verify = parser.parse_args().verify

    result = build_screen()
    if not verify:
        EXPECTED.parent.mkdir(parents=True, exist_ok=True)
        EXPECTED.write_text(result.model_dump_json(indent=2) + "\n", encoding="utf-8")
        print(f"wrote {EXPECTED}")
        return 0

    frozen = InputScreenResult.model_validate_json(EXPECTED.read_text(encoding="utf-8"))
    differences = _differences(result, frozen)
    print("\n".join(differences) or "input screen fixture is current")
    return 1 if differences else 0


if __name__ == "__main__":
    raise SystemExit(main())
