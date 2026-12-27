"""Screen the candidate drivers of a weekly-planned demand series.

The panel is synthetic, so the right answer for every driver is known. Run from
the repository root or anywhere else; results go to ``outputs/input_screen/``::

    python examples/input_screen/screen_demand_drivers.py
"""

from pathlib import Path

from forecastability import (
    DriverAvailability,
    InputScreenResult,
    generate_demand_driver_panel,
    run_input_screen,
)
from forecastability.adapters.rendering.input_screen import save_input_screen_figure

HORIZON = 7
OUTPUT_DIR = Path("outputs/input_screen")

# When does each driver become known? Only the planner can answer this.
AVAILABILITY = {
    "service_visits_booked": DriverAvailability(role="known_future"),
    "pollen_index": DriverAvailability(role="forecast_proxy"),
    "units_commissioned": DriverAvailability(role="delayed", publication_delay=3),
    "filters_invoiced": DriverAvailability(role="past_only"),
    "catalogue_views": DriverAvailability(role="past_only"),
    "support_tickets": DriverAvailability(role="past_only"),
    "newsletter_signups": DriverAvailability(role="past_only"),
}


def correlation_table(correlations: dict[str, float], result: InputScreenResult) -> str:
    """Rank drivers by plain correlation and put the screen's verdict beside it."""
    verdicts = {row.driver: row.verdict.replace("_", " ") for row in result.rows}
    ranked = sorted(correlations, key=lambda name: -abs(correlations[name]))
    lines = ["| Driver | Same-day correlation | Screen verdict |", "| --- | ---: | --- |"]
    lines += [f"| {name} | {correlations[name]:+.2f} | {verdicts[name]} |" for name in ranked]
    return "\n".join(lines)


def main() -> None:
    """Run the screen, print both tables, and write them with one figure."""
    panel, truth = generate_demand_driver_panel(random_state=42)
    target = panel[truth.target_name]

    result = run_input_screen(
        target.to_numpy(),
        {name: panel[name].to_numpy() for name in AVAILABILITY},
        horizon=HORIZON,
        availability=AVAILABILITY,
        max_lag=21,
        n_jobs=-1,
    )
    correlations = {name: float(panel[name].corr(target)) for name in AVAILABILITY}

    report = "\n\n".join(
        [
            "# Which drivers should the model see?",
            result.to_markdown(),
            "## The same drivers, ranked by correlation",
            correlation_table(correlations, result),
        ]
    )
    print(report)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    table_path = OUTPUT_DIR / "driver_screen.md"
    table_path.write_text(report + "\n", encoding="utf-8")
    figure_path = save_input_screen_figure(result, OUTPUT_DIR / "driver_screen.png")
    print(f"\nWrote {table_path} and {figure_path}")


if __name__ == "__main__":
    main()
