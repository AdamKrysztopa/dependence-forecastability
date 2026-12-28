<!-- type: reference -->
# Estimator Notes

What the numbers are, how significance is decided, and where the estimates stop being reliable.

## Which estimator runs where

| Surface | Quantity | Estimator |
| --- | --- | --- |
| `run_triage`, `compute_ami` | AMI | KSG, second algorithm (`ksg2`): Chebyshev distance, median over 3, 5, and 8 neighbours |
| `run_triage`, `compute_pami_linear_residual` | pAMI | The same, on linear residuals |
| `run_input_screen`, `run_covariant_analysis`, `run_triage` with `exog` | cross-AMI, cross-pAMI | KSG, first algorithm, from scikit-learn (`ksg1_sklearn`): 8 neighbours |
| `compute_ami` on a tie-heavy series | AMI | Gaussian-copula MI (`gcmi`), when fewer than 10% of the values are distinct |

`ksg2` and `ksg1_sklearn` can differ by 15–20% when the dependence is weak or moderate, and by a few percent when it is strong. Do not compare a cross-AMI with an AMI to that precision. `TriageResult.significance.estimator` and `InputScreenResult.significance.estimator` name the estimator of a run.

## Units

All values are in **nats**. Divide by 0.693 to get bits.

- An estimate below zero is reported as 0.
- AMI has no fixed upper limit and is not a share of variance. For jointly Gaussian data with correlation $r$ it equals $-\tfrac{1}{2}\ln(1 - r^2)$: $r = 0.5$ gives 0.14 nats and $r = 0.9$ gives 0.83 nats.

## pAMI is a linear approximation

pAMI and cross-pAMI approximate conditional mutual information. They remove the values in between with a **linear** regression, then estimate the mutual information of what is left.

- They equal conditional mutual information only when the variables are jointly Gaussian.
- A nonlinear dependence on the values in between stays in the residuals and is counted as direct.
- pAMI adjusts both sides of the pair. Cross-pAMI adjusts **only the target**, for its values at lags $1$ to $k-1$. The driver is left as it is.
- At lags 0 and 1 there is nothing in between, so the partial value equals the raw value.
- Removing many lags from a short series also removes genuine signal. The input screen reports no retention below 10 observations per removed lag.
- A ratio of partial to raw above 1 is a warning about the estimate, not stronger evidence.

pAMI and the ratios built on it are extensions of this project. They do not carry the guarantees of the AMI literature, and they do not prove cause.

## The surrogate null

Significance compares the observed curve with the curves of phase-randomised copies of the series. For drivers, the target is randomised and the driver is kept.

Phase randomisation keeps the power spectrum, and with it the linear autocorrelation. It destroys the alignment between target and driver, and any nonlinear structure. The two uses therefore answer different questions:

| Surface | What a significant lag means |
| --- | --- |
| `run_triage` without `exog` | More dependence at this lag than a linear Gaussian process with the same spectrum would show |
| `run_input_screen`, `run_triage` with `exog` | More dependence on this driver than on an unrelated target with the same autocorrelation |

> [!IMPORTANT]
> For a single series, a purely linear process such as AR(1) can have a large AMI and few significant lags: its surrogates have the same linear memory. The bands of `run_triage` detect structure beyond the spectrum. They do not say that the series cannot be forecast.

Limits:

- The null assumes a stationary series. Trends and random walks can appear related to almost anything. Difference or detrend them first, or set `trend_removal` in the input screen (see [Slow trends](#slow-trends-in-the-input-screen)). In a check of 21 pairs of unrelated random walks with 200 points each, the input screen found a significant signal at `alpha = 0.05` in 6 pairs.
- The surrogates are continuous and close to Gaussian. For skewed, tied, or zero-inflated series the null is approximate. Before testing, the input screen separates repeated target values (see [Repeated values](#repeated-target-values-in-the-input-screen)).
- With $B$ surrogates the smallest attainable p-value is $1/(B+1)$: 0.01 for 99 and 0.001 for 999. `min_attainable_p` reports it.
- When a tie-heavy series is routed to the Gaussian-copula estimator, its surrogates are scored with the same estimator.

## Per-lag bars and family-wise decisions

`TriageRequest.significance_correction` selects how `run_triage` decides.

| Value | Controlled error | False flags when there is nothing to find |
| --- | --- | --- |
| `"none"` (default) | Each lag alone | About `alpha / 2` of the lags, somewhat more with 99 surrogates |
| `"romano_wolf"` | The whole curve | At least one lag, in at most `alpha` of the runs |
| `"bh"`, `"by"` | The false discovery rate | An expected share `alpha` of the flagged lags |

- The default band is two-sided, and only its upper edge flags a lag. At `alpha = 0.05` that is a one-sided 2.5% test per lag. Over 40 lags, about one false flag is expected.
- Use at least 999 surrogates with a correction. `"bh"` and `"by"` compare p-values with a threshold that shrinks with the number of lags, so with too few surrogates they cannot flag a single strong lag. For 40 lags at `alpha = 0.05`, `"bh"` needs 799 and `"by"` 3422. The library warns below that number.
- With a correction, a lag that is not significant gets an upper band of `inf`.
- `run_input_screen` uses the Romano–Wolf decision over the legal lags of each driver, one-sided, at `alpha = 0.01`. It does not correct across drivers.

`TriageResult.significance` records the choice: the correction, the error rate it controls, the level, the number of surrogates, and the estimator. It is `None` when no surrogates were computed.

`ForecastabilityProfile` holds two lists that are easy to confuse:

| Field | Rule |
| --- | --- |
| `significant_horizons` | Horizons whose AMI is above their own band |
| `informative_horizons` | Horizons whose AMI is at least $\varepsilon$, the smallest significant AMI. It can include horizons that are not significant |

## Repeated target values in the input screen

*Since 0.7.0.* Phase surrogates are continuous. When target values repeat, the nearest-neighbour estimate for the target can differ from the estimates for its surrogates even if the driver and target are independent. This lets unrelated drivers pass. To separate repeated values before testing, `run_input_screen` adjusts the target as follows.

$$y'_t = y_t + a\,(2u_t - 1), \qquad a = \max(\Delta / 2,\ 10^{-3} s_y)$$

Here $\Delta$ is the smallest gap between distinct target values and $s_y$ is the standard deviation. The screen draws $u_t$ uniformly on $[0, 1)$ from `random_state`, using a separate stream from the one for surrogates. The noise fills each value’s rounding cell. When $a = \Delta / 2$, values at different levels retain their order.

- The screen checks for repeats after any trend removal. If any target value repeats, the adjustment applies. Otherwise the screen uses the target unchanged.
- The observed curve and the surrogates use the same prepared target. The screen adds no noise to drivers.
- `InputScreenResult.tie_break` records `n_repeated`, `share_repeated`, `half_width`, and `random_state`.

Calibration used an unrelated yes/no driver, 730 rows, lags 0–14, and 99 surrogates. Each cell gives the number of runs with $p \le .01$ / $.05$ / $.10$.

| Target | 0.6.0, 40 seeds | Since 0.7.0, 180 seeds | Expected for 180 seeds |
| --- | --- | --- | --- |
| Whole numbers, 63 levels | 7 / 16 / 24 | 0 / 8 / 17 | 1.8 / 9 / 18 |
| Counts with mean about 2 | 11 / 26 / 32 | 1 / 9 / 17 | 1.8 / 9 / 18 |

The release test counts unrelated drivers that get a verdict other than "Exclude". It uses 40 seeds for each target type (continuous, whole numbers, counts, zero-heavy). The counts were 0, 0, 1, and 1 of 40, in that order. For whole-number targets at `max_lag=40`, the count was 0 of 40.

The adjustment reduces sensitivity for low counts. For counts with a mean of about 2 and a 60% increase on 15% of days, the screen detected the increase in 10 of 40 runs. With much smaller Gaussian noise, it detected the increase in 14 of 40 runs but let too many unrelated drivers pass at the higher significance levels. For whole numbers, the corresponding counts were 19 and 20 of 40. For very low counts or a yes/no target, the noise can be large relative to the spread of the values. We didn’t measure retention in those cases.

## Slow trends in the input screen

*Since 0.7.0.* With `trend_removal="trailing_mean"`, the screen compares each value with its trailing mean

$$m_t = \frac{1}{W} \sum_{i=0}^{W-1} x_{t-i}, \qquad W = \max(2 L, 28)$$

where $L$ is `max_lag`. The Python default is `"none"`. The browser uses `"trailing_mean"` by default.

- The screen uses the **difference** $x_t - m_t$ if any value is zero or negative. For a strictly positive series, it uses the **ratio** $x_t / m_t$ if $|\mathrm{corr}(m, |x/m - 1|)| < |\mathrm{corr}(m, |x - m|)|$. Otherwise it uses the difference.
- The screen leaves drivers with 12 or fewer distinct values unchanged. It always processes the target.
- The screen drops the first $W - 1$ rows from every series.
- For a fixed operation, each processed value depends only on the current and earlier rows. Choosing the operation uses the whole series, so pass only the training window in a rolling-origin evaluation.

We chose the method using 30 pairs of unrelated series with 730 rows, `max_lag=21`, and 99 surrogates. Each cell counts pairs with $p \le .01$ / $.05$ / $.10$. The expected counts are 0.3 / 1.5 / 3. For this comparison, we took logarithms of the growth series first. We finalised the rule for choosing between the ratio and the difference afterwards.

| Trend removal | Linear | Random walk | Growth | Yearly wave |
| --- | --- | --- | --- | --- |
| None | 29 / 30 / 30 | 8 / 14 / 16 | 30 / 30 / 30 | 1 / 1 / 4 |
| Trailing mean | 0 / 1 / 2 | 1 / 2 / 3 | 0 / 1 / 2 | 0 / 0 / 3 |

The release test applies the final rule to 40 seeds per trend. Each cell shows how many of the 40 runs had at least one significant lag. The first count is for drivers known in advance. The second is for drivers with only past values available.

| Trend removal | `max_lag` | Linear | Random walk | Growth |
| --- | ---: | ---: | ---: | ---: |
| On | 40 | 0 / 0 | 0 / 0 | 0 / 0 |
| On | 21 | 0 / 1 | 0 / 0 | 0 / 0 |
| On, 730 rows | 10 | 0 / 2 | 0 / 0 | 0 / 1 |
| On, 88 rows | 10 | 0 / 1 | 1 / 0 | 0 / 0 |
| Off | 21 | 39 / 38 | – | 40 / 40 |

For a step flag with removal on, the counts were 1 / 1 with additive trends and 0 / 0 with multiplicative trends. The `max_lag=40` row was measured once and has no automated test.

Keep these limits in mind.

- Weekly and yearly patterns remain. Two series that follow the same calendar can still look related.
- The smallest `max_lag` we tested was 10. Values from 7 to 9 remain untested.
- We chose the limit of 12 distinct values and the minimum window of 28 by judgement. Neither came from a measurement.

## Intermittent and lumpy demand

`classify_demand_pattern` uses the cut-offs of Syntetos, Boylan, and Croston (2005):

- **ADI**, the number of periods divided by the number of periods with demand; the cut-off is 1.32.
- **CV²**, the squared coefficient of variation of the non-zero demand; the cut-off is 0.49.

| | CV² below 0.49 | CV² at or above 0.49 |
| --- | --- | --- |
| **ADI below 1.32** | `smooth` | `erratic` |
| **ADI at or above 1.32** | `intermittent` | `lumpy` |

The class is `not_applicable` for a series with negative values, without zeros, or with fewer than two non-zero periods.

Nearest-neighbour estimators assume continuous data. A large share of identical zeros breaks that assumption, so for `intermittent` and `lumpy` targets:

- the readiness report carries a warning,
- routing adds the caution `intermittent_demand`,
- the input screen gives no verdict better than `use_with_caution`. The screen classifies the original target before removing trends or separating repeated values. Neither adjustment changes this limit.

## References

- Kraskov, A., Stögbauer, H., Grassberger, P. (2004). Estimating mutual information. *Physical Review E* 69, 066138.
- Theiler, J., et al. (1992). Testing for nonlinearity in time series: the method of surrogate data. *Physica D* 58, 77–94.
- Romano, J. P., Wolf, M. (2005). Exact and approximate stepdown methods for multiple hypothesis testing. *JASA* 100, 94–108.
- Syntetos, A. A., Boylan, J. E., Croston, J. D. (2005). On the categorization of demand patterns. *Journal of the Operational Research Society* 56, 495–503.
- Ince, R. A. A., et al. (2017). A statistical framework for neuroimaging data analysis based on mutual information estimated via a Gaussian copula. *Human Brain Mapping* 38, 1541–1573.

## Related pages

- [Screen candidate drivers](../how-to/screen_candidate_drivers.md)
- [Screen inputs in your browser](../how-to/screen_in_your_browser.md)
- [Foundations](../theory/foundations.md)
- [pAMI residual backends](../theory/pami_residual_backends.md)
