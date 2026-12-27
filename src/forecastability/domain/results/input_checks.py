"""What was checked in a pasted table before it is screened."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

InputCheckCode = Literal[
    "missing_values",
    "non_finite_values",
    "constant_column",
    "length_mismatch",
    "only_a_trend",
    "inseparable_values",
    "history_too_short",
    "max_lag_reduced",
    "no_lag_after_reduction",
    "retention_not_measurable",
    "repeated_values",
    "zero_heavy_target",
]
InputCheckScope = Literal["target", "driver"]
InputCheckSeverity = Literal["blocking", "adjusted", "notice"]
InputCheckAction = Literal["refused_run", "withheld_driver", "reduced_max_lag", "none"]


class InputCheckFinding(BaseModel):
    """One problem or remark about one column."""

    model_config = ConfigDict(frozen=True)

    code: InputCheckCode = Field(description="What was found.")
    scope: InputCheckScope = Field(description="Role of the column.")
    column: str = Field(description="Column name.")
    severity: InputCheckSeverity = Field(
        description=(
            "'blocking': the run is refused or the driver withheld. 'adjusted': a setting was "
            "changed. 'notice': nothing was changed."
        )
    )
    action: InputCheckAction = Field(description="What was done about it.")
    count: int | None = Field(
        default=None,
        ge=0,
        description=(
            "Values concerned; for 'length_mismatch', 'history_too_short' and "
            "'retention_not_measurable', the rows there are."
        ),
    )
    share: float | None = Field(
        default=None, ge=0.0, le=1.0, description="Share of the column's values concerned."
    )
    first_position: int | None = Field(
        default=None, ge=0, description="Zero-based row of the first value concerned."
    )
    requested: int | None = Field(
        default=None,
        ge=0,
        description=(
            "Requested max_lag; for 'length_mismatch', 'history_too_short' and "
            "'retention_not_measurable', the rows needed."
        ),
    )
    used: int | None = Field(default=None, ge=0, description="max_lag used instead.")


class InputCheckReport(BaseModel):
    """All findings on one table, and which drivers can be screened."""

    model_config = ConfigDict(frozen=True)

    findings: tuple[InputCheckFinding, ...] = Field(
        description="Findings on the target, then on each driver in request order."
    )
    runnable: bool = Field(description="Whether at least one driver can be screened.")
    n_observations: int = Field(ge=0, description="Rows in the table, that of the longest column.")
    requested_max_lag: int = Field(ge=1, description="Largest lag asked for.")
    effective_max_lag: int | None = Field(
        ge=1, description="Largest lag the rows allow; None if there are too few rows for any."
    )
    screened_drivers: tuple[str, ...] = Field(description="Usable drivers, in request order.")
    withheld_drivers: tuple[str, ...] = Field(
        description="Drivers with a blocking finding of their own, in request order."
    )

    @model_validator(mode="after")
    def _outcome_follows_findings(self) -> InputCheckReport:
        blocked = {
            scope: {
                item.column
                for item in self.findings
                if item.scope == scope and item.severity == "blocking"
            }
            for scope in ("target", "driver")
        }
        if blocked["target"] and self.screened_drivers:
            raise ValueError("a blocking finding on the target leaves no driver to screen")
        if self.runnable != bool(self.screened_drivers):
            raise ValueError("a table is runnable when it has a driver to screen")
        if self.runnable and self.effective_max_lag is None:
            raise ValueError("a runnable table needs an effective max_lag")
        if set(self.withheld_drivers) != blocked["driver"]:
            raise ValueError("withheld_drivers must be the drivers with a blocking finding")
        if blocked["driver"] & set(self.screened_drivers):
            raise ValueError("a driver with a blocking finding cannot be screened")
        return self


__all__ = [
    "InputCheckAction",
    "InputCheckCode",
    "InputCheckFinding",
    "InputCheckReport",
    "InputCheckScope",
    "InputCheckSeverity",
]
