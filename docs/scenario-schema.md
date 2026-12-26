# Scenario JSON schema (v0.1)

A scenario is a UTF-8 JSON object. Unknown extra keys are currently ignored for forward compatibility. Required physical values must be finite, non-negative numbers; booleans and numeric strings are not accepted. The decoder rejects non-standard JSON constants such as NaN and Infinity.

## Input limits

- Maximum of 8,784 hourly intervals (one leap year).
- Maximum of 100 dispatchable generator definitions.
- Scenario names are limited to 120 characters; generator names and interval labels are limited to 80 characters each.
- The dashboard API rejects request bodies larger than 1,000,000 bytes before decoding the scenario.

These limits bound worst-case work for the local service while supporting a full year of hourly scenario data.

## Top-level fields

| Field | Required | Default | Meaning |
|---|---:|---:|---|
| `name` | No | `NESE scenario` | Human-readable scenario name |
| `hours` | Yes | None | Non-empty array of one-hour inputs |
| `generators` | No | `[]` | Dispatchable generator definitions |
| `storage` | No | No storage | Battery definition |
| `grid_import_limit_mw` | No | `0` | Maximum grid import in every interval |
| `default_grid_price_per_mwh` | No | `0` | Default grid import price |
| `default_grid_emissions_t_per_mwh` | No | `0.4` | Default grid emissions factor |

## Hour fields

| Field | Required | Default | Meaning |
|---|---:|---:|---|
| `label` | No | `hour-01`, etc. | Interval label |
| `load_mw` | Yes | None | Demand during the interval |
| `solar_mw` | No | `0` | Solar generation available |
| `wind_mw` | No | `0` | Wind generation available |
| `grid_price_per_mwh` | No | Top-level default | Grid import cost factor |
| `grid_emissions_t_per_mwh` | No | Top-level default | Grid emissions factor |

## Generator fields

| Field | Required | Default | Meaning |
|---|---:|---:|---|
| `name` | Yes | None | Unique generator name (case-insensitive) |
| `capacity_mw` | Yes | None | Nameplate capacity |
| `marginal_cost_per_mwh` | Yes | None | Variable dispatch cost |
| `emissions_t_per_mwh` | No | `0` | Direct operational emissions factor |
| `availability` | No | `1` | Available fraction from 0 to 1 |

Generators are dispatched in ascending marginal-cost order. Names break equal-cost ties deterministically.

## Storage fields

| Field | Required | Default | Meaning |
|---|---:|---:|---|
| `capacity_mwh` | Yes | None | Usable energy capacity; must be greater than zero |
| `power_mw` | Yes | None | Charge and discharge power limit; must be greater than zero |
| `charge_efficiency` | No | `0.95` | Fraction of charging input retained |
| `discharge_efficiency` | No | `0.95` | Fraction of stored energy delivered |
| `initial_soc_fraction` | No | `0.5` | Initial stored fraction from 0 to 1 |

Efficiencies must be greater than zero and at most one.

## Minimal example

```json
{
  "name": "Evening peak",
  "grid_import_limit_mw": 15,
  "generators": [
    {
      "name": "Gas",
      "capacity_mw": 40,
      "marginal_cost_per_mwh": 90,
      "emissions_t_per_mwh": 0.4
    }
  ],
  "hours": [
    {"label": "18:00", "load_mw": 75, "solar_mw": 0, "wind_mw": 12}
  ]
}
```

Validate the file with `nese validate path/to/scenario.json` before simulation.
