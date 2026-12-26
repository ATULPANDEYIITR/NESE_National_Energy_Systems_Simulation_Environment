"""Human-readable, JSON, and CSV output helpers."""

from __future__ import annotations

import csv
import io
import json

from .engine import SimulationResult


def format_summary(result: SimulationResult) -> str:
    summary = result.summary
    lines = [
        f"NESE | {result.scenario_name}",
        "=" * (7 + len(result.scenario_name)),
        f"Intervals                 : {summary['intervals']}",
        f"Peak demand               : {summary['peak_demand_mw']:.2f} MW",
        f"Peak unmet demand         : {summary['peak_unserved_mw']:.2f} MW",
        f"Hours with unmet load     : {summary['hours_with_unserved_load']}",
        f"Hours with curtailment    : {summary['hours_with_curtailment']}",
        f"Demand                    : {summary['demand_mwh']:.2f} MWh",
        f"Served energy             : {summary['served_energy_mwh']:.2f} MWh",
        f"Unserved energy           : {summary['unserved_energy_mwh']:.2f} MWh",
        f"Reliability                : {summary['reliability_pct']:.2f}%",
        f"Renewable generation      : {summary['renewable_generation_mwh']:.2f} MWh",
        f"Renewable share of load   : {summary['renewable_share_of_served_load_pct']:.2f}%",
        f"Grid share of served load : {summary['grid_share_of_served_load_pct']:.2f}%",
        f"Renewable curtailment rate: {summary['renewable_curtailment_pct']:.2f}%",
        f"Thermal generation        : {summary['thermal_generation_mwh']:.2f} MWh",
        f"Grid imports              : {summary['grid_import_mwh']:.2f} MWh",
        f"Storage charge / discharge: {summary['storage_charge_mwh']:.2f} / {summary['storage_discharge_mwh']:.2f} MWh",
        f"Curtailed energy          : {summary['curtailed_energy_mwh']:.2f} MWh",
        f"Operating cost            : {summary['operating_cost']:.2f}",
        f"Operational emissions    : {summary['emissions_t']:.3f} t",
        f"Final storage state       : {summary['final_storage_soc_mwh']:.2f} MWh",
        f"Max balance residual      : {summary['maximum_absolute_balance_error_mw']:.3e} MW",
    ]
    if summary["generator_energy_mwh"]:
        lines.append("Generator dispatch:")
        for name, energy in sorted(summary["generator_energy_mwh"].items()):
            lines.append(f"  - {name}: {energy:.2f} MWh")
    return "\n".join(lines)


def to_json(result: SimulationResult) -> str:
    return json.dumps(result.to_dict(), indent=2, sort_keys=True) + "\n"


def to_csv(result: SimulationResult) -> str:
    stream = io.StringIO(newline="")
    fields = [
        "label",
        "load_mw",
        "solar_mw",
        "wind_mw",
        "renewable_generation_mw",
        "renewable_to_load_mw",
        "generator_dispatch_mw",
        "thermal_generation_mw",
        "grid_import_mw",
        "storage_charge_mw",
        "storage_discharge_mw",
        "unattributed_storage_discharge_mw",
        "storage_soc_mwh",
        "curtailed_mw",
        "unserved_mw",
        "operating_cost",
        "emissions_t",
        "balance_error_mw",
    ]
    writer = csv.DictWriter(stream, fieldnames=fields)
    writer.writeheader()
    for hour in result.hours:
        row = hour.__dict__ if hasattr(hour, "__dict__") else {
            field: getattr(hour, field) for field in fields
        }
        row["generator_dispatch_mw"] = json.dumps(row["generator_dispatch_mw"], sort_keys=True)
        writer.writerow(row)
    return stream.getvalue()
