# Dispatch model

## Scope and interval convention

The Python engine models a single electrically connected node over consecutive one-hour intervals. Inputs and outputs are deterministic. A power value in MW is numerically equal to the energy in MWh over that one-hour interval. There is no sub-hourly chronology.

## Dispatch priority

For each interval:

1. Solar and wind generation serve load up to the load value.
2. Renewable surplus charges the battery, limited by charge power and energy headroom after applying charge efficiency. The remainder is curtailed.
3. A deficit is reduced by battery discharge, limited by discharge power and energy available after applying discharge efficiency.
4. Dispatchable generators are sorted by marginal cost, then case-insensitive name, and dispatched up to capacity multiplied by availability.
5. Grid imports are dispatched up to the scenario-wide import limit.
6. Remaining deficit is unserved load.

Storage is charged only from renewable surplus. This first release does not charge storage from thermal generation or grid imports.

## Storage state

State of charge is stored energy in MWh. Initial state of charge is capacity multiplied by `initial_soc_fraction`. Charging adds input energy multiplied by charge efficiency. Discharging removes stored energy equal to delivered energy divided by discharge efficiency. The model tracks the renewable-attributed portion of stored energy separately so the renewable share of served load does not automatically classify an unknown initial battery inventory as renewable.

## Energy-balance check

Each interval reports a residual based on:

`renewable generation + thermal generation + grid imports + battery discharge - (load + battery charge + curtailment - unserved load)`

The maximum absolute residual is reported in the scenario summary. It should be near floating-point zero. Unserved load is subtracted because it is demand that the model could not supply; it is not an energy flow.

## Cost and emissions

Operating cost is the sum of generator dispatch multiplied by each generator's marginal cost and grid imports multiplied by the interval's grid price. Currency is deliberately unspecified and must be consistent within a scenario.

Operational emissions are the sum of generator dispatch multiplied by the generator emissions factor and grid imports multiplied by the interval grid emissions factor. Renewable generation and battery operation have no direct emissions in this release. Battery charging/discharging losses are reflected in energy flows, not assigned an additional cost or emissions factor.

## Metric definitions

- **Demand:** sum of hourly load, in MWh.
- **Served energy:** demand minus unserved energy.
- **Reliability:** served energy divided by demand, as a percentage; 100% when total demand is zero.
- **Renewable share of served load:** direct renewable energy delivered to load plus renewable-attributed battery discharge, divided by served energy.
- **Unattributed storage discharge:** battery energy delivered from initial state of charge or other inventory whose generation source is not known. This is reported separately and is not automatically counted as renewable.
- **Peak demand / peak unserved demand:** maximum hourly demand and maximum hourly unmet demand, respectively.
- **Hours with unserved load / curtailment:** count of hourly intervals where the corresponding energy flow is greater than zero.
- **Grid share of served load:** grid-import energy divided by total served energy; zero when no energy is served.
- **Renewable curtailment rate:** curtailed renewable energy divided by total renewable generation; zero when no renewable generation is available.
- **Curtailment:** renewable generation not directly used or stored.
- **Unserved energy:** residual demand after storage, dispatchable generation and grid imports.
- **Operating cost:** modeled variable dispatch and import cost only.
- **Operational emissions:** modeled generator and grid-import emissions only.

## Assumptions and limitations

This model is suitable for transparent scenario exploration and software demonstrations, not operational dispatch or grid-control decisions. It does not represent:

- AC/DC power flow, voltage, frequency, inertia or stability constraints.
- Transmission topology, losses, congestion, reserve requirements or interconnector schedules.
- Unit commitment, ramp limits, minimum stable generation, start-up/no-load costs or outages beyond a static availability factor.
- Fuel supply, reservoir hydrology, water value, demand response or behind-the-meter behavior.
- Storage degradation, calendar aging, cycling cost, ancillary services or grid/thermal charging.
- Stochastic weather/load, forecast error, probabilistic adequacy, investment planning or market settlement.
- Multiple nodes, sectors or coupled electricity/heat/hydrogen/gas networks.

Do not interpret the illustrative scenario's results as actual national-system statistics. Use measured, sourced inputs and independent validation before using outputs in research or policy decisions.
