<!-- type: how-to -->
# Screen Candidate Drivers

Decide which inputs a forecasting model should see, before you train one.

`run_input_screen` takes a target, a set of candidate drivers, a forecast horizon, and a statement of when each driver becomes known. It returns one verdict per driver, with the evidence behind it.

You can also use the [browser page](screen_in_your_browser.md) without installing Python.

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

Weather is a `forecast_proxy`, not a `known_future` driver: next week's temperature is a forecast with its own error. The screen tests only actual values from at least `horizon` periods back. It can’t evaluate the forecast of the driver itself. A driver that affects sales on the same day can therefore get `exclude` even if a good forecast of that driver would help. See [Only as a forecast](screen_in_your_browser.md#only-as-a-forecast).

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
| `use` | At any significant lag that is known in time, the signal survives the target's own history: at least 30% of it is left, or the lag is 1 and there is no history in between. A `known_future` driver needs only the significant signal |
| `use_with_caution` | The signal is there, but something limits it: production uses a forecast of the driver, the target is intermittent, or retention cannot be measured |
| `borderline` | At its best significant lag, 10% to 30% of the signal is left. Test it in a back-test |
| `exclude` | No lag is known in time, no signal is significant, or less than 10% is left at every significant lag |

`row.reason` holds the reason as a code, and `row.cautions` lists limits on the reading. `row.evidence` holds cross-AMI and cross-pAMI for every lag.

**Retention** is cross-pAMI divided by cross-AMI: the share of the signal that remains after linearly removing, from the target, its values at lags 1 up to the driver's lag minus 1. The screen reports the highest retention over the significant lags. A lag other than the strongest one counts only if its cross-pAMI is above the surrogate noise. Know its limits:

- It is a linear approximation, and a heuristic. It is not the gain in forecast accuracy.
- The driver itself is not adjusted, and the target value at the driver's own timestamp is not removed.
- For a horizon above 1, some of the removed target values are not known when the forecast is made. The row then carries the caution `conditioning_spans_forecast_gap`.
- A value above 100% is not extra evidence.
- It is noisy when the signal is weak. In a check with 40 noisy copies of an autoregressive target (600 points, horizon 4), one copy got `use` and five got `borderline`.
- It cannot be measured at lag 1, where there is no history in between to remove. The signal then counts as kept, with the reason `no_history_in_between`.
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

## Remove slow trends

*New in 0.7.0.* Two series can look related just because both grow over time. If your target or drivers have a slow trend, you can remove it before testing.

```python
result = run_input_screen(
    target,
    drivers,
    horizon=7,
    availability=availability,
    max_lag=21,
    trend_removal="trailing_mean",
)
print(result.trend_removal)
```

The screen compares each value with the mean of the last `max(2 * max_lag, 28)` values in the same series, including the current value.

- **Ratio or difference.** If any value is zero or negative, the screen subtracts the mean. For a strictly positive series, it compares ratios and differences. It chooses the ratio if the size of the deviations is less strongly correlated with the series level for ratios than for differences.
- **Few distinct values.** The screen leaves drivers with 12 or fewer distinct values, such as yes/no flags, unchanged. It always processes the target.
- **Rows.** The screen drops the first `max(2 * max_lag, 28) - 1` rows from every series. Add that many rows to the usual minimum of `max_lag + 51` target values. `result.n_observations` counts the rows tested.
- **Trend only.** If removing the trend leaves no variation, the call raises a `ValueError` that names the series.

`result.trend_removal` records the window, the number of rows dropped, and the operation used for the target and each driver. It’s `None` when trend removal is off. That’s the default in Python (`trend_removal="none"`). The browser turns it on by default.

Trend removal leaves weekly and yearly patterns in place. A driver that follows the same calendar as the target can still pass. We tested the option at `max_lag` values of 10 and above. Values from 7 to 9 remain untested.

## Repeated target values

*Changed in 0.7.0.* If a target value repeats, as often happens with counts or rounded sales, the screen adds seeded noise to the target before testing. Without this adjustment, too many unrelated drivers passed.

- **When it applies.** A single repeated value is enough. If trend removal is on, the screen checks for repeats after removing the trend. It adds no noise if all target values are distinct.
- **Size.** The maximum adjustment is half the smallest gap between distinct values, with a minimum of 0.001 standard deviations. For whole numbers, the usual limits are plus or minus 0.5.
- **What stays unchanged.** The screen never adds noise to drivers. It classifies the demand pattern using the original target.
- **Repeatability.** The noise depends on `random_state`. Changing `n_jobs` or the other drivers has no effect on it.

You can’t turn this adjustment off. `result.tie_break` records the number and share of repeated values, the size of the noise, and the seed. It’s `None` when no value repeats.

For targets with repeated values, the numbers differ from 0.6.0 and verdicts can change. See the [migration guide](../migration/v0.6.x_to_v0.7.0.md). For very low counts or a yes/no target, the noise can be large relative to the spread of the values. We didn’t measure retention in those cases.

## What the screen does not tell you

- **It is not a back-test.** It measures association and redundancy on the data you pass in. Whether a driver improves a forecast is a question for a rolling-origin back-test.
- **It does not establish cause.**
- **It can miss a weak effect.** When the target has a strong memory of its own, a small or nonlinear effect may not stand out from the surrogates.
- **It looks at one driver at a time.** Two drivers that carry the same information can both get `use`.
- **It does not correct for the number of drivers.** At the default `alpha=0.01`, about one unrelated driver in a hundred passes the significance test.
- **It is only as right as the availability you declare.**
- **It assumes stationary series.** Two unrelated series can look related if both have a trend. Set `trend_removal="trailing_mean"` or prepare the series yourself by differencing or detrending them. Weekly and yearly patterns remain unless you remove them separately.

In a rolling-origin evaluation, pass the training window only. If the screen sees the test period, the selection has already used it. The same rule applies to trend removal. Each mean uses only past and current values, but the screen uses the whole series to choose between the ratio and the difference.

## Settings

| Argument | Default | Note |
| --- | --- | --- |
| `max_lag` | 40 | The target needs at least `max_lag + 51` values, and about `11 * max_lag` to measure retention at every lag |
| `n_surrogates` | 99 | More surrogates give a steadier threshold and take proportionally longer |
| `alpha` | 0.01 | One-sided, over all legal lags of a driver |
| `significance_correction` | `"romano_wolf"` | `"none"` tests each lag alone; an unrelated driver then passes far more often |
| `n_jobs` | 1 | `-1` uses all CPUs; the result does not depend on it |

When the target has many zero periods, `result.demand_pattern` reports it, and no driver gets better than `use_with_caution`. See the [estimator notes](../reference/estimator_notes.md) for the reason.
