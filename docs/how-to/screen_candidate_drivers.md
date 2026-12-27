<!-- type: how-to -->
# Screen Candidate Drivers

Decide which inputs a forecasting model should see, before you train one.

`run_input_screen` takes a target, a set of candidate drivers, a forecast horizon, and a statement of when each driver becomes known. It returns one verdict per driver, with the evidence behind it.

This page follows [`examples/input_screen/screen_demand_drivers.py`](../../examples/input_screen/screen_demand_drivers.py). It needs no optional extras:

```bash
python examples/input_screen/screen_demand_drivers.py
```

## 1. The data

A service company forecasts daily demand for ventilation filters one week ahead. Seven candidate drivers are on the table. The panel is synthetic, so the right answer for each one is known.

```python
from forecastability import generate_demand_driver_panel

panel, truth = generate_demand_driver_panel(random_state=42)
target = panel["filter_demand"].to_numpy()
drivers = {name: panel[name].to_numpy() for name in panel.columns if name != "filter_demand"}
```

Align each driver with the target by the period its values describe, not by the date they were published. The publication delay is declared in the next step.

## 2. State when each driver becomes known

This is the one input the library cannot work out from the data.

```python
from forecastability import DriverAvailability

availability = {
    "service_visits_booked": DriverAvailability(role="known_future"),
    "pollen_index": DriverAvailability(role="forecast_proxy"),
    "units_commissioned": DriverAvailability(role="delayed", publication_delay=3),
    "filters_invoiced": DriverAvailability(role="past_only"),
    "catalogue_views": DriverAvailability(role="past_only"),
    "support_tickets": DriverAvailability(role="past_only"),
    "newsletter_signups": DriverAvailability(role="past_only"),
}
```

| Role | Meaning | Lags a forecast `horizon` steps ahead may use |
| --- | --- | --- |
| `known_future` | The value for the target period is fixed in advance: a calendar, a booking, a price list | Every tested lag, including 0 |
| `past_only` | Known at the end of its own period | `horizon` and above |
| `delayed` | Known `publication_delay` periods later | `horizon + publication_delay` and above |
| `forecast_proxy` | Production will use a forecast of the driver | `horizon` and above; the verdict is never better than `use_with_caution` |

Weather is a `forecast_proxy`, not a `known_future` driver: next week's temperature is a forecast with its own error.

## 3. Run the screen

```python
from forecastability import run_input_screen

result = run_input_screen(
    target,
    drivers,
    horizon=7,
    availability=availability,
    max_lag=21,
)
print(result.to_markdown())
```

The example prints this table, followed by the settings and any cautions:

| Driver | Available | Legal lags | Peak lag | Cross-AMI | Retention | Verdict | Reason |
| --- | --- | --- | ---: | ---: | ---: | --- | --- |
| service_visits_booked | Known in advance | 0–21 | 0 | 0.070 | – | Use | Known in advance, with a significant signal |
| pollen_index | Forecast of the driver | 7–21 | 8 | 0.104 | 111% at lag 8 | Use with caution | Adds to the target's history, but production uses a forecast of the driver |
| units_commissioned | Published late (3) | 10–21 | 12 | 0.063 | 91% at lag 12 | Use | Adds to the target's own history |
| filters_invoiced | Past values | 7–21 | 7 | 0.102 | 0% at lag 7 | Exclude | Repeats the target's own history |
| catalogue_views | Past values | 7–21 | 7 | 0.288 | 17% at lag 7 | Borderline | Adds little to the target's own history |
| support_tickets | Past values | 7–21 | 13 | 0.033 | – | Exclude | No significant signal at a lag that is known in time |
| newsletter_signups | Past values | 7–21 | 18 | 0.032 | – | Exclude | No significant signal at a lag that is known in time |

![Cross-AMI by lag for the seven drivers, with the lags that are not known in time shaded](../img/input_screen_drivers.png)

## 4. Compare with plain correlation

| Driver | Same-day correlation | Screen verdict |
| --- | ---: | --- |
| filters_invoiced | +0.98 | exclude |
| catalogue_views | +0.61 | borderline |
| service_visits_booked | +0.38 | use |
| units_commissioned | +0.02 | use |
| pollen_index | +0.02 | use with caution |
| newsletter_signups | -0.02 | exclude |
| support_tickets | -0.01 | exclude |

A correlation ranking gets this panel wrong in three ways:

- **`filters_invoiced` ranks first and should be dropped.** It is a copy of demand. The model already has last week's demand, so last week's invoices add nothing.
- **`units_commissioned` and `pollen_index` rank near zero and should be kept.** They act after 12 and 8 days, which a same-day correlation cannot see.
- **`support_tickets` does affect demand, two days later.** A forecast made seven days ahead cannot use it.

## 5. Read a verdict

| Verdict | When |
| --- | --- |
| `use` | At any significant lag that is known in time, the signal survives the target's own history: at least 30% of it is left, it shows in the part of the target that its history does not explain, or the lag is 1 and there is no history in between. A `known_future` driver needs only the significant signal |
| `use_with_caution` | The signal is there, but something limits it: production uses a forecast of the driver, the target is intermittent, or retention cannot be measured |
| `borderline` | At its best significant lag, 10% to 30% of the signal is left. Test it in a back-test |
| `exclude` | No lag is known in time, no signal is significant, or less than 10% is left at every significant lag |

`row.reason` holds the reason as a code, and `row.cautions` lists limits on the reading. `row.evidence` holds cross-AMI and cross-pAMI for every lag.

The screen runs two tests on the same surrogates and holds `alpha` over both:

- **Cross-AMI** between the driver and the target.
- **Innovation cross-AMI** between the driver and the target's innovations. These are what is left of the target after a linear regression on its own values known at the forecast origin. A driver with a small effect on a target with a strong memory shows up only here.

**Retention** is cross-pAMI divided by cross-AMI: the share of the signal that remains after linearly removing, from the target, its values at lags 1 up to the driver's lag minus 1. The screen reports the highest retention over the significant lags. A lag other than the strongest one counts only if its cross-pAMI is above the surrogate noise. Know its limits:

- It is a linear approximation, and a heuristic. It is not the gain in forecast accuracy.
- The driver itself is not adjusted, and the target value at the driver's own timestamp is not removed.
- For a horizon above 1, some of the removed target values are not known when the forecast is made. The row then carries the caution `conditioning_spans_forecast_gap`.
- A value above 100% is not extra evidence.
- It is noisy when the signal is weak. In a check with 40 noisy copies of an autoregressive target (600 points, horizon 4), one copy got `use` and five got `borderline`.
- It cannot be measured at lag 1, where there is no history in between to remove. The signal then counts as kept, with the reason `no_history_in_between`.
- It is not reported when the innovation test settles the verdict (`signal_beyond_target_history`). That verdict says nothing about the size of the forecast gain, and a driver that only follows the target's variance can also get it.
- "History" means a linear effect of the past values removed. A nonlinear or longer memory stays in, and a driver that repeats it can look new.
- It is not reported when there are fewer than 10 observations per removed lag. Such a fit also removes the driver's own signal, and a genuine driver would look redundant. The row then carries the caution `few_observations_per_lag`.

> [!WARNING]
> Check `possible_copy_of_target` before you keep a driver. At a horizon of 1, a plain copy of the target is significant at lag 1 and gets `use`. The caution appears when nothing but lag 1 supports the verdict.

## 6. Hand the result to the model

`build_forecast_prep_contract` exports only drivers with the verdict `use` or `use_with_caution`, at their significant lags. The rest are listed as rejected, with the reason.

```python
from forecastability import TriageRequest, build_forecast_prep_contract, run_triage

contract = build_forecast_prep_contract(
    run_triage(TriageRequest(series=target, max_lag=21, n_surrogates=99)),
    input_screen=result,
    add_calendar_features=False,
)
print(contract.past_covariates, contract.future_covariates, contract.rejected_covariates)
```

## What the screen does not tell you

- **It is not a back-test.** It measures association and redundancy on the data you pass in. Whether a driver improves a forecast is a question for a rolling-origin back-test.
- **It does not establish cause.**
- **It looks at one driver at a time.** Two drivers that carry the same information can both get `use`.
- **It does not correct for the number of drivers.** At the default `alpha=0.01`, about one unrelated driver in a hundred passes the significance test.
- **It is only as right as the availability you declare.**
- **It assumes stationary series.** Two unrelated series that both trend look related. Difference or detrend them first.

In a rolling-origin evaluation, pass the training window only. If the screen sees the test period, the selection has already used it.

## Settings

| Argument | Default | Note |
| --- | --- | --- |
| `max_lag` | 40 | The target needs at least `max_lag + 51` values, and about `11 * max_lag` to measure retention at every lag |
| `n_surrogates` | 99 | More surrogates give a steadier threshold and take proportionally longer |
| `alpha` | 0.01 | One-sided, over all legal lags of a driver and both tests |
| `significance_correction` | `"romano_wolf"` | `"none"` tests each lag alone; an unrelated driver then passes far more often |
| `n_jobs` | 1 | `-1` uses all CPUs; the result does not depend on it |

When the target has many zero periods, `result.demand_pattern` reports it, and no driver gets better than `use_with_caution`. See the [estimator notes](../reference/estimator_notes.md) for the reason.
