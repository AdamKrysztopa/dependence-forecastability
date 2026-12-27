"""Availability in the lagged-exogenous bundle, the lag-aware selector, and the contract."""

from __future__ import annotations

import numpy as np
import pytest
from pydantic import ValidationError

from forecastability import (
    DriverAvailability,
    ForecastPrepContract,
    TriageRequest,
    TriageResult,
    build_forecast_prep_contract,
    generate_ar1,
    run_lag_aware_mod_mrmr,
    run_lagged_exogenous_triage,
    run_triage,
)
from forecastability.services.lag_aware_mod_mrmr_domain import build_forecast_safe_lag_domain
from forecastability.triage import LagAwareModMRMRConfig, PairwiseScorerSpec
from forecastability.utils.types import LaggedExogBundle

AVAILABILITY = {
    "booked": DriverAvailability(role="known_future"),
    "late": DriverAvailability(role="delayed", publication_delay=2),
    "observed": DriverAvailability(role="past_only"),
}
HORIZON = 3
FIRST_LEGAL = {"booked": 0, "late": 5, "observed": 3}


def _series() -> tuple[np.ndarray, dict[str, np.ndarray]]:
    rng = np.random.default_rng(4)
    drivers = {name: rng.normal(size=260) for name in AVAILABILITY}
    target = 0.5 * rng.normal(size=260)
    for name, lag in (("booked", 0), ("late", 1), ("late", 6), ("observed", 2), ("observed", 4)):
        target[lag:] += drivers[name][: 260 - lag]
    return target, drivers


def _bundle(**kwargs: object) -> LaggedExogBundle:
    target, drivers = _series()
    return run_lagged_exogenous_triage(
        target,
        drivers,
        target_name="y",
        max_lag=8,
        significance_mode="none",
        **kwargs,  # ty: ignore[invalid-argument-type]
    )


@pytest.fixture(scope="module")
def triage() -> TriageResult:
    return run_triage(TriageRequest(series=generate_ar1(n_samples=150), max_lag=5, n_jobs=1))


def test_bundle_selects_only_legal_lags() -> None:
    unaware = _bundle()
    aware = _bundle(horizon=HORIZON, availability=AVAILABILITY)
    assert min(row.lag for row in unaware.selected_lags if row.driver == "late") == 1
    for row in aware.selected_lags:
        assert row.lag >= FIRST_LEGAL[row.driver]
    assert aware.known_future_drivers == ["booked"]
    for row in aware.profile_rows:
        legal = row.lag >= FIRST_LEGAL[row.driver]
        assert (row.tensor_role in {"predictive", "known_future"}) is legal


def test_bundle_without_availability_keeps_its_serialised_form() -> None:
    dumped = _bundle().model_dump()
    assert "availability" not in dumped and "horizon" not in dumped


def test_bundle_rejects_a_selected_lag_from_the_future() -> None:
    bundle = _bundle(horizon=HORIZON, availability=AVAILABILITY)
    payload = bundle.model_dump()
    next(row for row in payload["selected_lags"] if row["driver"] == "late")["lag"] = 4
    with pytest.raises(ValidationError, match="not known at the forecast origin"):
        LaggedExogBundle.model_validate(payload)


def test_bundle_arguments_must_agree() -> None:
    with pytest.raises(ValueError, match="given together"):
        _bundle(horizon=HORIZON)
    with pytest.raises(ValueError, match="disagrees with availability"):
        _bundle(horizon=HORIZON, availability=AVAILABILITY, known_future_drivers={"late": True})


def test_contract_drops_lags_that_are_not_known(triage: TriageResult) -> None:
    bundle = _bundle(known_future_drivers={"booked": True})
    contract = build_forecast_prep_contract(
        triage,
        horizon=HORIZON,
        lagged_exog_bundle=bundle,
        availability=AVAILABILITY,
        add_calendar_features=False,
    )
    rows = {row.name: row for row in contract.covariate_rows}
    for name in ("late", "observed"):
        selected = {
            row.lag
            for row in bundle.selected_lags
            if row.driver == name and row.selected_for_tensor
        }
        legal = {lag for lag in selected if lag >= FIRST_LEGAL[name]}
        assert legal and legal < selected
        assert set(rows[name].selected_lags) == legal
    assert any("not known 3 steps ahead" in note for note in contract.covariate_notes)

    far = build_forecast_prep_contract(
        triage,
        horizon=20,
        lagged_exog_bundle=bundle,
        availability=AVAILABILITY,
        add_calendar_features=False,
    )
    assert far.past_covariates == []
    assert far.rejected_covariates == ["late", "observed"]


def test_contract_checks_the_horizon_and_role(triage: TriageResult) -> None:
    aware = _bundle(horizon=HORIZON, availability=AVAILABILITY)
    inherited = build_forecast_prep_contract(
        triage, lagged_exog_bundle=aware, add_calendar_features=False
    )
    assert inherited.horizon == HORIZON
    with pytest.raises(ValueError, match="disagrees with the covariate source"):
        build_forecast_prep_contract(triage, horizon=HORIZON + 1, lagged_exog_bundle=aware)
    with pytest.raises(ValueError, match="needs a horizon"):
        build_forecast_prep_contract(
            triage, lagged_exog_bundle=_bundle(), availability=AVAILABILITY
        )
    booked_unknown = AVAILABILITY | {"booked": DriverAvailability()}
    with pytest.raises(ValueError, match="booked: availability disagrees"):
        build_forecast_prep_contract(triage, lagged_exog_bundle=aware, availability=booked_unknown)
    with pytest.raises(ValueError, match="its availability is 'past_only'"):
        build_forecast_prep_contract(
            triage,
            horizon=HORIZON,
            lagged_exog_bundle=_bundle(known_future_drivers={"booked": True}),
            availability=booked_unknown,
            known_future_drivers={"booked": True},
        )
    with pytest.raises(ValueError, match="declares 'past_only'"):
        build_forecast_prep_contract(
            triage,
            horizon=HORIZON,
            lagged_exog_bundle=_bundle(known_future_drivers={"booked": True}),
            availability=booked_unknown,
        )


def test_contract_known_future_flag_cannot_override_the_bundle(triage: TriageResult) -> None:
    aware = _bundle(horizon=HORIZON, availability=AVAILABILITY)
    with pytest.raises(ValueError, match="late is passed as known-future"):
        build_forecast_prep_contract(
            triage, lagged_exog_bundle=aware, known_future_drivers={"late": True}
        )


def test_contract_checks_the_selector_horizon(triage: TriageResult) -> None:
    target, drivers = _series()

    def contract(horizon: int, **config: object) -> ForecastPrepContract:
        return build_forecast_prep_contract(
            triage,
            horizon=horizon,
            lag_aware_result=run_lag_aware_mod_mrmr(
                target=target, covariates=drivers, config=_config(**config)
            ),
            add_calendar_features=False,
        )

    caution = "horizon_exceeds_lag_selection_horizon"
    assert caution not in contract(HORIZON).caution_flags
    assert caution in contract(HORIZON + 1).caution_flags
    with pytest.raises(ValueError, match="built for horizon=3"):
        contract(
            HORIZON + 1,
            availability=AVAILABILITY,
            known_future_covariates={"booked": "schedule"},
        )


def _config(**kwargs: object) -> LagAwareModMRMRConfig:
    scorer = PairwiseScorerSpec(
        name="pearson_abs", backend="scipy", normalization="none", significance_method="none"
    )
    return LagAwareModMRMRConfig.model_validate(
        {
            "forecast_horizon": HORIZON,
            "max_lag": 8,
            "relevance_scorer": scorer,
            "redundancy_scorer": scorer,
            **kwargs,
        }
    )


def test_selector_adds_the_delay_to_the_cutoff() -> None:
    target, drivers = _series()
    config = _config(availability=AVAILABILITY, known_future_covariates={"booked": "schedule"})
    legal, blocked = build_forecast_safe_lag_domain(
        target=target, covariates=drivers, config=config
    )
    first = {name: min(c.lag for c in legal if c.covariate_name == name) for name in drivers}
    assert first == {"booked": 1, "late": 5, "observed": 3}
    assert any("publication_delay=2" in item.block_reason for item in blocked)
    assert "availability" not in _config().model_dump()


def test_selector_needs_matching_known_future_declarations() -> None:
    with pytest.raises(ValidationError, match="disagrees with known_future_covariates"):
        _config(availability=AVAILABILITY)
    with pytest.raises(ValidationError, match="disagrees with known_future_covariates"):
        _config(
            availability={"late": AVAILABILITY["late"]},
            known_future_covariates={"late": "schedule"},
        )
