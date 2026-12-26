# Architecture

## Runtime components

- `nese.models` converts decoded JSON into immutable dataclasses and validates units, bounds, names and required fields.
- `nese.engine` performs deterministic hourly dispatch and produces interval results plus aggregate metrics.
- `nese.reporting` renders text, JSON and CSV without runtime third-party libraries.
- `nese.cli` exposes `validate`, `simulate`, `demo` and `serve` commands and translates input/output failures into concise command-line errors.
- `nese.web` serves the responsive browser dashboard and same-origin JSON API using Python's standard-library HTTP server. It limits request bodies to 1 MB, validates requests through the same scenario model, adds defensive browser headers, and exposes scenario/run CRUD and comparison endpoints.
- `nese.storage` owns SQLite persistence, schema initialization, transactions, indexed scenario/run queries, audit events and online backups. Each operation uses a short-lived connection so request threads do not share SQLite connections.
- `nese.web/index.html`, `app.css` and `app.js` provide the presentation layer. JavaScript renders server-computed results and does not duplicate dispatch calculations.
- `src/nese/data/base_case.json` is the packaged demo scenario; `examples/base_case.json` is the editable repository copy.
- `main.cpp` is a compact C++17 single-period reference implementation. It is intentionally not a second full scenario engine.

## Data flow

1. CLI reads the scenario JSON (or the packaged demo).
2. `Scenario.from_mapping` validates and normalizes the input.
3. `simulate` carries the battery state of charge from one hour to the next and calculates an hourly dispatch.
4. Each interval records its component flows, costs, emissions and balance residual.
5. Aggregate metrics are calculated from those interval records.
6. The reporter writes a human summary or machine-readable JSON/CSV.
7. For browser use, the local HTTP server serves the packaged UI and forwards scenario JSON to the same Python model.
8. Successful runs and saved scenarios are persisted in SQLite; the browser reads the scenario catalogue and run history through the API.
9. Comparison requests load two saved run snapshots and return defined metric deltas.

## Design choices

- Python standard library only at runtime: small installation footprint and reproducible offline model execution.
- Immutable input objects: validation is completed before dispatch starts.
- Deterministic merit order with a stable name tie-breaker.
- Explicit unmet load and curtailment: the model does not hide infeasible demand or excess supply.
- Separate physical units in field names: MW for power, MWh for one-hour energy, and tonnes for emissions.
- No external network calls, credentials or data ingestion. The optional local HTTP server listens on loopback by default.
- SQLite persistence is single-node and file-backed; it is not a multi-writer or horizontally scaled database architecture.
- Docker Compose runs as a non-root user, publishes on host loopback and mounts a persistent named data volume.

## Extension points

Future work can introduce multi-region network constraints, unit commitment, hydro/fuel constraints, demand response, uncertainty and scenario comparison as separate tested model capabilities. Those additions should first define assumptions and data contracts in the model documentation and tests.
