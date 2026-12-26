"""Validated input models for hourly NESE simulations."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Mapping

from .errors import ScenarioError


MAX_INTERVALS = 8_784  # One leap year of hourly data.
MAX_GENERATORS = 100
MAX_SCENARIO_NAME_LENGTH = 120
MAX_GENERATOR_NAME_LENGTH = 80
MAX_INTERVAL_LABEL_LENGTH = 80


def _object(value: Any, field: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ScenarioError(f"{field} must be an object")
    return value


def _number(
    value: Any,
    field: str,
    *,
    default: float | None = None,
    minimum: float = 0.0,
    maximum: float | None = None,
) -> float:
    if value is None and default is not None:
        value = default
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ScenarioError(f"{field} must be a number")
    try:
        result = float(value)
    except (OverflowError, ValueError):
        raise ScenarioError(f"{field} must be finite") from None
    if not math.isfinite(result):
        raise ScenarioError(f"{field} must be finite")
    if result < minimum:
        raise ScenarioError(f"{field} must be at least {minimum}")
    if maximum is not None and result > maximum:
        raise ScenarioError(f"{field} must be at most {maximum}")
    return result


def _name(value: Any, field: str, *, max_length: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ScenarioError(f"{field} must be a non-empty string")
    result = value.strip()
    if len(result) > max_length:
        raise ScenarioError(f"{field} must be at most {max_length} characters")
    return result


@dataclass(frozen=True, slots=True)
class GeneratorSpec:
    name: str
    capacity_mw: float
    marginal_cost_per_mwh: float
    emissions_t_per_mwh: float
    availability: float = 1.0

    @classmethod
    def from_mapping(cls, value: Any, index: int) -> "GeneratorSpec":
        field = f"generators[{index}]"
        data = _object(value, field)
        return cls(
            name=_name(
                data.get("name"),
                f"{field}.name",
                max_length=MAX_GENERATOR_NAME_LENGTH,
            ),
            capacity_mw=_number(data.get("capacity_mw"), f"{field}.capacity_mw"),
            marginal_cost_per_mwh=_number(
                data.get("marginal_cost_per_mwh"),
                f"{field}.marginal_cost_per_mwh",
            ),
            emissions_t_per_mwh=_number(
                data.get("emissions_t_per_mwh", 0.0),
                f"{field}.emissions_t_per_mwh",
            ),
            availability=_number(
                data.get("availability", 1.0),
                f"{field}.availability",
                maximum=1.0,
            ),
        )


@dataclass(frozen=True, slots=True)
class StorageSpec:
    capacity_mwh: float
    power_mw: float
    charge_efficiency: float = 0.95
    discharge_efficiency: float = 0.95
    initial_soc_fraction: float = 0.5

    @classmethod
    def from_mapping(cls, value: Any) -> "StorageSpec":
        data = _object(value, "storage")
        capacity = _number(data.get("capacity_mwh"), "storage.capacity_mwh")
        power = _number(data.get("power_mw"), "storage.power_mw")
        if capacity <= 0:
            raise ScenarioError("storage.capacity_mwh must be greater than zero")
        if power <= 0:
            raise ScenarioError("storage.power_mw must be greater than zero")
        return cls(
            capacity_mwh=capacity,
            power_mw=power,
            charge_efficiency=_number(
                data.get("charge_efficiency", 0.95),
                "storage.charge_efficiency",
                minimum=0.000001,
                maximum=1.0,
            ),
            discharge_efficiency=_number(
                data.get("discharge_efficiency", 0.95),
                "storage.discharge_efficiency",
                minimum=0.000001,
                maximum=1.0,
            ),
            initial_soc_fraction=_number(
                data.get("initial_soc_fraction", 0.5),
                "storage.initial_soc_fraction",
                maximum=1.0,
            ),
        )


@dataclass(frozen=True, slots=True)
class HourInput:
    label: str
    load_mw: float
    solar_mw: float = 0.0
    wind_mw: float = 0.0
    grid_price_per_mwh: float = 0.0
    grid_emissions_t_per_mwh: float = 0.4

    @classmethod
    def from_mapping(
        cls,
        value: Any,
        index: int,
        default_grid_price: float,
        default_grid_emissions: float,
    ) -> "HourInput":
        field = f"hours[{index}]"
        data = _object(value, field)
        label_value = data.get("label", f"hour-{index + 1:02d}")
        return cls(
            label=_name(
                label_value,
                f"{field}.label",
                max_length=MAX_INTERVAL_LABEL_LENGTH,
            ),
            load_mw=_number(data.get("load_mw"), f"{field}.load_mw"),
            solar_mw=_number(data.get("solar_mw", 0.0), f"{field}.solar_mw"),
            wind_mw=_number(data.get("wind_mw", 0.0), f"{field}.wind_mw"),
            grid_price_per_mwh=_number(
                data.get("grid_price_per_mwh", default_grid_price),
                f"{field}.grid_price_per_mwh",
            ),
            grid_emissions_t_per_mwh=_number(
                data.get("grid_emissions_t_per_mwh", default_grid_emissions),
                f"{field}.grid_emissions_t_per_mwh",
            ),
        )


@dataclass(frozen=True, slots=True)
class Scenario:
    name: str
    hours: tuple[HourInput, ...]
    generators: tuple[GeneratorSpec, ...]
    grid_import_limit_mw: float = 0.0
    storage: StorageSpec | None = None

    @classmethod
    def from_mapping(cls, value: Any) -> "Scenario":
        data = _object(value, "scenario")
        name = _name(
            data.get("name", "NESE scenario"),
            "scenario.name",
            max_length=MAX_SCENARIO_NAME_LENGTH,
        )
        grid_limit = _number(
            data.get("grid_import_limit_mw", 0.0),
            "scenario.grid_import_limit_mw",
        )
        grid_price = _number(
            data.get("default_grid_price_per_mwh", 0.0),
            "scenario.default_grid_price_per_mwh",
        )
        grid_emissions = _number(
            data.get("default_grid_emissions_t_per_mwh", 0.4),
            "scenario.default_grid_emissions_t_per_mwh",
        )

        raw_hours = data.get("hours")
        if not isinstance(raw_hours, list) or not raw_hours:
            raise ScenarioError("scenario.hours must be a non-empty array")
        if len(raw_hours) > MAX_INTERVALS:
            raise ScenarioError(f"scenario.hours cannot exceed {MAX_INTERVALS} intervals")
        hours = tuple(
            HourInput.from_mapping(item, index, grid_price, grid_emissions)
            for index, item in enumerate(raw_hours)
        )

        raw_generators = data.get("generators", [])
        if not isinstance(raw_generators, list):
            raise ScenarioError("scenario.generators must be an array")
        if len(raw_generators) > MAX_GENERATORS:
            raise ScenarioError(f"scenario.generators cannot exceed {MAX_GENERATORS} entries")
        generators = tuple(
            GeneratorSpec.from_mapping(item, index)
            for index, item in enumerate(raw_generators)
        )
        names = [generator.name.casefold() for generator in generators]
        if len(names) != len(set(names)):
            raise ScenarioError("generator names must be unique (case-insensitive)")

        storage_data = data.get("storage")
        storage = StorageSpec.from_mapping(storage_data) if storage_data is not None else None

        return cls(
            name=name,
            hours=hours,
            generators=generators,
            grid_import_limit_mw=grid_limit,
            storage=storage,
        )
