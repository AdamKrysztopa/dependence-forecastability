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

- The null assumes a stationary series. Trends and random walks look dependent on almost anything; difference or detrend them first. In a check with 21 pairs of unrelated random walks of 200 points, tested at `alpha = 0.05`, the cross-AMI test of the input screen found a significant signal in 6.
- The surrogates are continuous and close to Gaussian. For skewed, tied, or zero-inflated series the null is approximate.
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
- `run_input_screen` uses one Romano–Wolf decision over the legal lags of each driver and over two tests, one-sided, at `alpha = 0.01`. The second test scores the driver against the target's innovations: the residual of a linear regression on `min(max_lag, n // 20)` of the target's values known at the forecast origin, refitted on every surrogate. Each test is standardised by the mean and spread of its maximum over lags. The error rate is approximate and holds per driver; there is no correction across drivers.

`TriageResult.significance` records the choice: the correction, the error rate it controls, the level, the number of surrogates, and the estimator. It is `None` when no surrogates were computed.

`ForecastabilityProfile` holds two lists that are easy to confuse:

| Field | Rule |
| --- | --- |
| `significant_horizons` | Horizons whose AMI is above their own band |
| `informative_horizons` | Horizons whose AMI is at least $\varepsilon$, the smallest significant AMI. It can include horizons that are not significant |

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
- the input screen gives no verdict better than `use_with_caution`.

## References

- Kraskov, A., Stögbauer, H., Grassberger, P. (2004). Estimating mutual information. *Physical Review E* 69, 066138.
- Theiler, J., et al. (1992). Testing for nonlinearity in time series: the method of surrogate data. *Physica D* 58, 77–94.
- Romano, J. P., Wolf, M. (2005). Exact and approximate stepdown methods for multiple hypothesis testing. *JASA* 100, 94–108.
- Syntetos, A. A., Boylan, J. E., Croston, J. D. (2005). On the categorization of demand patterns. *Journal of the Operational Research Society* 56, 495–503.
- Ince, R. A. A., et al. (2017). A statistical framework for neuroimaging data analysis based on mutual information estimated via a Gaussian copula. *Human Brain Mapping* 38, 1541–1573.

## Related pages

- [Screen candidate drivers](../how-to/screen_candidate_drivers.md)
- [Foundations](../theory/foundations.md)
- [pAMI residual backends](../theory/pami_residual_backends.md)
