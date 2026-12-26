"""Deterministic hourly dispatch and energy accounting."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from .models import Scenario


@dataclass(frozen=True, slots=True)
class HourResult:
    label: str
    load_mw: float
    solar_mw: float
    wind_mw: float
    renewable_generation_mw: float
    renewable_to_load_mw: float
    generator_dispatch_mw: dict[str, float]
    thermal_generation_mw: float
    grid_import_mw: float
    storage_charge_mw: float
    storage_discharge_mw: float
    unattributed_storage_discharge_mw: float
    storage_soc_mwh: float
    curtailed_mw: float
    unserved_mw: float
    operating_cost: float
    emissions_t: float
    balance_error_mw: float


@dataclass(frozen=True, slots=True)
class SimulationResult:
    scenario_name: str
    hours: tuple[HourResult, ...]
    summary: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "scenario_name": self.scenario_name,
            "summary": self.summary,
            "hours": [asdict(hour) for hour in self.hours],
        }


def simulate(scenario: Scenario) -> SimulationResult:
    """Run a one-hour-step merit-order dispatch for each input interval.

    Renewable surplus may charge storage. Storage discharges against a
    deficit before dispatchable generators are called. Remaining demand is
    met by generators in ascending marginal-cost order, then grid imports.
    Any residual shortage is reported as unserved load.
    """
    storage = scenario.storage
    soc = storage.capacity_mwh * storage.initial_soc_fraction if storage else 0.0
    renewable_soc = 0.0
    rows: list[HourResult] = []
    generator_totals = {generator.name: 0.0 for generator in scenario.generators}

    for hour in scenario.hours:
        renewable = hour.solar_mw + hour.wind_mw
        direct_renewable = min(hour.load_mw, renewable)
        surplus = max(0.0, renewable - direct_renewable)
        remaining = max(0.0, hour.load_mw - direct_renewable)

        charge = 0.0
        if storage and surplus > 0.0:
            headroom_input = max(0.0, storage.capacity_mwh - soc) / storage.charge_efficiency
            charge = min(surplus, storage.power_mw, headroom_input)
            stored_energy = charge * storage.charge_efficiency
            soc += stored_energy
            renewable_soc += stored_energy

        curtailed = max(0.0, surplus - charge)
        discharge = 0.0
        renewable_discharge = 0.0
        if storage and remaining > 0.0 and soc > 0.0:
            discharge = min(
                remaining,
                storage.power_mw,
                soc * storage.discharge_efficiency,
            )
            soc_before = soc
            withdrawal = discharge / storage.discharge_efficiency
            renewable_fraction = min(1.0, renewable_soc / soc_before) if soc_before else 0.0
            renewable_discharge = discharge * renewable_fraction
            renewable_soc = max(0.0, renewable_soc - withdrawal * renewable_fraction)
            soc = max(0.0, soc - withdrawal)
            remaining = max(0.0, remaining - discharge)

        generator_dispatch: dict[str, float] = {}
        thermal = 0.0
        operating_cost = 0.0
        emissions = 0.0
        for generator in sorted(
            scenario.generators,
            key=lambda item: (item.marginal_cost_per_mwh, item.name.casefold()),
        ):
            available = generator.capacity_mw * generator.availability
            dispatched = min(remaining, available)
            generator_dispatch[generator.name] = dispatched
            generator_totals[generator.name] += dispatched
            thermal += dispatched
            remaining = max(0.0, remaining - dispatched)
            operating_cost += dispatched * generator.marginal_cost_per_mwh
            emissions += dispatched * generator.emissions_t_per_mwh

        grid_import = min(remaining, scenario.grid_import_limit_mw)
        remaining = max(0.0, remaining - grid_import)
        operating_cost += grid_import * hour.grid_price_per_mwh
        emissions += grid_import * hour.grid_emissions_t_per_mwh
        unserved = remaining

        renewable_to_load = direct_renewable + renewable_discharge
        unattributed_storage_discharge = max(0.0, discharge - renewable_discharge)
        balance_error = (
            renewable
            + thermal
            + grid_import
            + discharge
            - (hour.load_mw + charge + curtailed - unserved)
        )
        rows.append(
            HourResult(
                label=hour.label,
                load_mw=hour.load_mw,
                solar_mw=hour.solar_mw,
                wind_mw=hour.wind_mw,
                renewable_generation_mw=renewable,
                renewable_to_load_mw=renewable_to_load,
                generator_dispatch_mw=generator_dispatch,
                thermal_generation_mw=thermal,
                grid_import_mw=grid_import,
                storage_charge_mw=charge,
                storage_discharge_mw=discharge,
                unattributed_storage_discharge_mw=unattributed_storage_discharge,
                storage_soc_mwh=soc,
                curtailed_mw=curtailed,
                unserved_mw=unserved,
                operating_cost=operating_cost,
                emissions_t=emissions,
                balance_error_mw=balance_error,
            )
        )

    total = lambda attribute: sum(getattr(row, attribute) for row in rows)
    demand = total("load_mw")
    unserved = total("unserved_mw")
    served = max(0.0, demand - unserved)
    renewable_to_load = total("renewable_to_load_mw")
    summary: dict[str, Any] = {
        "intervals": len(rows),
        "peak_demand_mw": max(row.load_mw for row in rows),
        "peak_unserved_mw": max(row.unserved_mw for row in rows),
        "hours_with_unserved_load": sum(row.unserved_mw > 0.0 for row in rows),
        "hours_with_curtailment": sum(row.curtailed_mw > 0.0 for row in rows),
        "demand_mwh": demand,
        "served_energy_mwh": served,
        "unserved_energy_mwh": unserved,
        "reliability_pct": (served / demand * 100.0) if demand else 100.0,
        "renewable_generation_mwh": total("renewable_generation_mw"),
        "renewable_energy_to_load_mwh": renewable_to_load,
        "renewable_share_of_served_load_pct": (
            renewable_to_load / served * 100.0 if served else 0.0
        ),
        "grid_share_of_served_load_pct": (
            total("grid_import_mw") / served * 100.0 if served else 0.0
        ),
        "renewable_curtailment_pct": (
            total("curtailed_mw") / total("renewable_generation_mw") * 100.0
            if total("renewable_generation_mw") else 0.0
        ),
        "thermal_generation_mwh": total("thermal_generation_mw"),
        "generator_energy_mwh": generator_totals,
        "grid_import_mwh": total("grid_import_mw"),
        "storage_charge_mwh": total("storage_charge_mw"),
        "storage_discharge_mwh": total("storage_discharge_mw"),
        "unattributed_storage_discharge_mwh": total("unattributed_storage_discharge_mw"),
        "curtailed_energy_mwh": total("curtailed_mw"),
        "operating_cost": total("operating_cost"),
        "emissions_t": total("emissions_t"),
        "final_storage_soc_mwh": soc,
        "maximum_absolute_balance_error_mw": max(
            abs(row.balance_error_mw) for row in rows
        ),
    }
    return SimulationResult(scenario_name=scenario.name, hours=tuple(rows), summary=summary)
