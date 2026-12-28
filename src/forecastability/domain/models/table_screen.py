"""Request of the table screen. Internal: not part of the public API."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from forecastability.domain.results.table_screen import TableScreenSettings


class TableColumn(BaseModel):
    """One named column of numbers."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = Field(description="Column name.")
    values: tuple[float | None, ...] = Field(
        description="One value per period, oldest first; None if the cell is empty."
    )

    @field_validator("name")
    @classmethod
    def _name_is_not_blank(cls, name: str) -> str:
        if not name.strip():
            raise ValueError("a column needs a name")
        return name


class TableScreenRequest(TableScreenSettings):
    """A table and what to ask of it. A column that is not to be tested is left out."""

    columns: tuple[TableColumn, ...] = Field(
        description="The target and every driver; results follow the order of the drivers here."
    )

    @model_validator(mode="after")
    def _columns_match_settings(self) -> TableScreenRequest:
        names = [column.name for column in self.columns]
        repeated = sorted({name for name in names if names.count(name) > 1})
        if repeated:
            raise ValueError(f"column names must be unique, repeated: {repeated}")
        if self.target not in names:
            raise ValueError(f"the target {self.target!r} is not among the columns")
        drivers = set(names) - {self.target}
        if drivers != set(self.availability):
            raise ValueError(
                "availability must name every column except the target; "
                f"missing: {sorted(drivers - set(self.availability))}, "
                f"unknown: {sorted(set(self.availability) - drivers)}"
            )
        return self

    @property
    def target_column(self) -> TableColumn:
        """Return the column to forecast."""
        return next(column for column in self.columns if column.name == self.target)

    @property
    def driver_columns(self) -> tuple[TableColumn, ...]:
        """Return the candidate drivers, in column order."""
        return tuple(column for column in self.columns if column.name != self.target)


__all__ = ["TableColumn", "TableScreenRequest"]
