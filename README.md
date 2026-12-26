# NESE | National Energy Systems Simulation Environment

**A reproducible, scenario-driven electricity-system dispatch simulator.**

NESE turns a transparent JSON scenario into an hourly operating simulation. It balances renewable generation, dispatchable generators, battery storage and grid imports, then reports curtailment, unserved demand, operating cost, emissions and reliability. Python provides the primary scenario and reporting workflow; the existing C++ target is retained as a small single-period reference model.

> **Model boundary:** this release is a deterministic, single-node planning and learning simulator. It is not a grid-control system, dispatch instruction, market forecast or validated national-system digital twin. See [model assumptions and limitations](docs/model.md).

## What is included

- Validated strict JSON inputs with field-specific errors, finite-number checks, and bounded scenario dimensions (up to 8,784 intervals and 100 generators).
- Hourly solar and wind generation, merit-order thermal dispatch and constrained grid imports.
- Battery charge/discharge with configurable energy capacity, power limits, efficiencies and initial state of charge.
- Explicit renewable curtailment and unserved-load accounting.
- Energy-balance residuals, operating-cost and operational-emissions estimates.
- CLI workflows for scenario validation, simulation, JSON/CSV export and a bundled 24-hour demo.
- A C++17 single-period reference executable, CMake build and self-test.
- Responsive local browser dashboard with a scenario editor, KPI cards, dispatch chart, energy-mix view, diagnostics, interval table, and JSON/CSV downloads.
- Same-origin JSON API powered by the Python simulation engine, with request-size limits, defensive response headers, SQLite persistence and an audit trail.
- Saved scenario library with search, reload, update and delete workflows.
- Persistent simulation history with input/output snapshots and side-by-side run comparison.
- SQLite online backup command and a non-root Docker Compose deployment with persistent storage, read-only container root and localhost-only port publishing.
- Automated Python and C++ CI.

## Quick start

Requirements: Python 3.10 or newer. The Python simulator uses only the standard library at runtime.

### Install from a checkout

```bash
git clone https://github.com/ATULPANDEYIITR/NESE_National_Energy_Systems_Simulation_Environment.git
cd NESE_National_Energy_Systems_Simulation_Environment
python -m venv .venv
```

Activate the environment:

**Windows PowerShell**
```powershell
.venv\Scripts\Activate.ps1
```

**macOS / Linux**
```bash
source .venv/bin/activate
```

Install the package in editable mode:

```bash
python -m pip install --editable .
```

### Run the bundled simulation

```bash
nese demo
```

Run from a source checkout without installing the console command:

```bash
python main.py demo
```

## CLI usage

Validate a scenario without running dispatch:

```bash
nese validate examples/base_case.json
```

Run a simulation and print a concise summary:

```bash
nese simulate examples/base_case.json
```

Export the complete interval results:

```bash
nese simulate examples/base_case.json --format json --output outputs/dispatch.json
nese simulate examples/base_case.json --format csv --output outputs/dispatch.csv
```

The `demo` command accepts the same `--format` and `--output` options:

```bash
nese demo --format json
nese demo --format csv --output outputs/demo.csv
```

Formats are `summary`, `json` and `csv`. JSON contains both aggregate metrics and the per-interval dispatch. CSV contains one row per interval; generator dispatch is a JSON-encoded column.

## Browser dashboard

Start the local dashboard:

```bash
nese serve
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765) in a browser. The dashboard loads the packaged 24-hour demo and runs it on startup. Edit the scenario JSON and choose **Validate & run** or **Run simulation** to execute a new scenario. Use **Load demo** to restore the sample. Export interval results as JSON or CSV.

The dashboard is served by the Python standard library and calls the same `nese.engine` model used by the CLI. It does not implement a second simulation in JavaScript and does not send scenario data to an external service. It stores saved scenarios and completed runs in a local SQLite database. The server binds to `127.0.0.1` by default and accepts JSON requests up to 1 MB. Input validation also caps scenarios at 8,784 hourly intervals and 100 generators to bound compute work.

For a different local port:

```bash
nese serve --host 127.0.0.1 --port 9000
```

The local server has no user authentication. The supplied Compose file publishes only to host loopback. Do not expose the service to an untrusted network. For remote or multi-user use, place it behind an independently authenticated TLS reverse proxy and apply network access controls.

## Scenario library and run history

The browser workspace saves scenarios in SQLite. Use Save scenario to create a library entry or update a scenario loaded from the library. Every successful simulation is recorded with its original input document, complete interval result, timestamp and optional saved-scenario reference. The run-history panel can reload an old run or compare two runs across reliability, demand, cost, emissions, grid share and curtailment metrics.

The default database path is data/nese.sqlite3. Set NESE_DATABASE_PATH or pass --database to nese serve to select another file. The directory is created automatically. Create a consistent live backup with:

```bash
nese backup --output backups/nese-backup.sqlite3
```

## Scenario configuration

Scenarios are JSON documents. The complete field reference and a runnable example are in [docs/scenario-schema.md](docs/scenario-schema.md) and [examples/base_case.json](examples/base_case.json).

A minimal scenario:

```json
{
  "name": "Small test system",
  "grid_import_limit_mw": 25,
  "default_grid_price_per_mwh": 100,
  "default_grid_emissions_t_per_mwh": 0.4,
  "generators": [
    {
      "name": "Gas",
      "capacity_mw": 60,
      "marginal_cost_per_mwh": 85,
      "emissions_t_per_mwh": 0.4,
      "availability": 0.95
    }
  ],
  "storage": {
    "capacity_mwh": 20,
    "power_mw": 10,
    "charge_efficiency": 0.92,
    "discharge_efficiency": 0.92,
    "initial_soc_fraction": 0.5
  },
  "hours": [
    {"label": "08:00", "load_mw": 70, "solar_mw": 25, "wind_mw": 10},
    {"label": "09:00", "load_mw": 75, "solar_mw": 35, "wind_mw": 12}
  ]
}
```

All power and energy values are expressed in MW and MWh. Each input row represents one hour, so a dispatched value of 10 MW contributes 10 MWh over that interval. Costs are reported in the same currency unit used by the scenario; NESE does not assume a currency. Emissions are in metric tonnes (t).

## Model and accounting

For each hour, NESE applies the following deterministic priority:

1. Solar and wind generation serve demand first.
2. Renewable surplus charges storage within its power and remaining-energy limits; any excess is curtailed.
3. Storage discharges against a remaining deficit, subject to state of charge, power and efficiency.
4. Dispatchable generators are loaded in ascending marginal-cost order.
5. Grid imports meet any remaining demand up to the configured import limit.
6. Any residual shortage is recorded as unserved energy.

The simulator checks the external hourly balance:

`renewables + thermal + grid imports + storage discharge = load + storage charge + curtailment - unserved load`

The maximum absolute residual is included in the summary. Reports also include peak demand and shortfall, intervals with shortage or curtailment, grid share of served load, and renewable curtailment rate. Further assumptions and known limitations are documented in [docs/model.md](docs/model.md).

## C++ reference executable

Requirements: CMake 3.20+ and a C++17 compiler.

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel
ctest --test-dir build --output-on-failure
./build/nese-cpp
./build/nese-cpp --self-test
```

On Windows, the executable is typically `build\Release\nese-cpp.exe` when using a multi-configuration generator.

The C++ program intentionally remains a single-period reference model. It is not a second implementation of the full Python scenario engine.

## Tests and CI

Run the full Python test suite:

```bash
python -m unittest discover -s tests -v
```

The GitHub Actions workflow runs Python tests and example validation on Python 3.10, 3.11, 3.12 and 3.13, checks dashboard JavaScript syntax, configures/builds/tests the C++17 target, then builds and smoke-tests the Docker image including data persistence across a container restart.

## Architecture and operations

- [Architecture](docs/architecture.md)
- [Dispatch model, equations and limitations](docs/model.md)
- [Scenario schema](docs/scenario-schema.md)
- [HTTP API reference](docs/api.md)
- [SQLite database and backup reference](docs/database.md)
- [Local installation and deployment guidance](docs/deployment.md)
- [Contributing](CONTRIBUTING.md)
- [Security reporting](SECURITY.md)
- [Delivery plan](PLAN.md)
- [Work progress](PROGRESS.md)
- [Changelog](CHANGELOG.md)

## Configuration and secrets

No API keys or remote services are required. The optional NESE_DATABASE_PATH environment variable selects persistent storage; otherwise NESE uses data/nese.sqlite3. Model assumptions belong in scenario JSON files. Do not commit private operational scenarios, SQLite databases or backup files.

## Current limitations

NESE currently models one electrically connected node with hourly intervals and deterministic merit-order dispatch. It does not model AC power flow, transmission congestion, unit commitment, fuel supply, frequency stability, market settlement, stochastic forecasts or investment planning. Results are only as reliable as the scenario assumptions and input data.

## License

No license has been added or changed. Use of this repository remains subject to its existing repository-level terms.
