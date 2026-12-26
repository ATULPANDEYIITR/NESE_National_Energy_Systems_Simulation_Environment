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
- Same-origin JSON API powered by the Python simulation engine, with request-size limits, defensive response headers and persistent simulation history.
- SQLite-backed saved scenarios, simulation runs, comparison analytics and online backup.
- PostgreSQL-backed named users, eight-hour sessions, login throttling and administrator-managed accounts.
- Server-side role-based permissions for administrators, analysts and read-only viewers.
- PostgreSQL-backed investigation cases with priorities, status, assignments, notes, timelines and audit events.
- Docker Compose deployment with private PostgreSQL networking, separate persistent volumes, non-root app container and localhost-only dashboard publishing.
- Automated Python, C++, Docker and PostgreSQL authentication/casework CI.

## Quick start

Requirements: Python 3.10 or newer. The dispatch engine uses the standard library; the authenticated web application installs psycopg for PostgreSQL access.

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

The dashboard is served by the Python standard library and calls the same `nese.engine` model used by the CLI. It does not implement a second simulation in JavaScript and does not send scenario data to an external service. Saved scenarios and simulation runs remain in SQLite. Named-user accounts, sessions, role assignments, investigation cases and case timelines are stored in PostgreSQL. The server accepts JSON requests up to 1 MB. Input validation caps scenarios at 8,784 hourly intervals and 100 generators to bound compute work.

For a different local port:

```bash
nese serve --host 127.0.0.1 --port 9000
```

The dashboard requires a named-user account. Public self-registration is disabled. The initial administrator is provisioned from the CLI, then administrators create users and assign roles. The supplied Compose file publishes only to host loopback and does not publish PostgreSQL to the host. For remote use, place the dashboard behind a TLS reverse proxy, set `NESE_COOKIE_SECURE=true`, and apply network access controls.

## Scenario library and run history

The browser workspace saves scenarios in SQLite. Use Save scenario to create a library entry or update a scenario loaded from the library. Every successful simulation is recorded with its original input document, complete interval result, timestamp and optional saved-scenario reference. The run-history panel can reload an old run or compare two runs across reliability, demand, cost, emissions, grid share and curtailment metrics.

The default database path is data/nese.sqlite3. Set NESE_DATABASE_PATH or pass --database to nese serve to select another file. The directory is created automatically. Create a consistent live backup with:

```bash
nese backup --output backups/nese-backup.sqlite3
```

## Named users, roles and investigation cases

The authenticated workspace has three roles:

| Role | Capabilities |
|---|---|
| Administrator | Manage named accounts and roles, create/assign/update/close/delete cases, run simulations, manage scenarios and inspect audit events |
| Analyst | Create and run scenarios, create cases, update cases they created or are assigned, and add notes to those cases |
| Viewer | Read scenarios, simulation history and investigation cases without changing records |

There is no public sign-up. The first administrator is created from the command line with `nese user-create`. Administrators can then create named accounts, disable accounts, reset passwords and change roles. Disabling an account or changing its role/password revokes its active sessions. The last active administrator cannot be demoted or disabled.

Passwords are stored as salted PBKDF2-HMAC-SHA256 hashes. Sessions are random, opaque tokens stored in PostgreSQL as hashes; browser cookies are HttpOnly and SameSite=Lax, with an eight-hour lifetime. Mutating browser requests require a CSRF token and same-origin checks. Login failures are rate-limited.

Investigation cases have a unique case number, title, description, category, priority, status, creator, assignee and chronological activity entries. Case statuses are open, investigating, review and closed. Priorities are low, medium, high and critical. Administrators may assign cases to active administrators or analysts; analysts are automatically assigned cases they create.

## Docker Compose: PostgreSQL-backed application

The authenticated dashboard requires PostgreSQL. The Compose deployment starts both services and stores their data in separate persistent volumes.

1. Copy the example environment file to `.env` and replace `NESE_POSTGRES_PASSWORD` with a long, unique secret. Do not commit `.env`.
2. Start the application:

```bash
docker compose up -d --build
docker compose ps
docker compose logs -f nese
```

3. Provision the first administrator. The command prompts for the initial password twice; it is not passed as a command-line argument:

```bash
docker compose exec nese nese user-create --username admin --display-name "NESE Administrator" --role admin
```

4. Open [http://127.0.0.1:8765](http://127.0.0.1:8765), sign in with that named account, and create analyst/viewer accounts in **Named users and roles**.

The database service is reachable only on the private Compose network. Do not use `docker compose down -v` unless you intend to erase both PostgreSQL and SQLite data volumes. See [deployment and backup instructions](docs/deployment.md).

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

No external API keys are required. PostgreSQL credentials are supplied through the local `.env` file; `NESE_DATABASE_PATH` selects the SQLite simulation store. Keep `.env`, PostgreSQL dumps, SQLite databases and operational scenario inputs out of source control. Rotate secrets through your deployment's secret-management process.

## Current limitations

NESE currently models one electrically connected node with hourly intervals and deterministic merit-order dispatch. It does not model AC power flow, transmission congestion, unit commitment, fuel supply, frequency stability, market settlement, stochastic forecasts or investment planning. Results are only as reliable as the scenario assumptions and input data.

## License

No license has been added or changed. Use of this repository remains subject to its existing repository-level terms.
