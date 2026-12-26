# HTTP API reference

The API is served by the same-origin NESE dashboard at http://127.0.0.1:8765. Mutating endpoints require Content-Type: application/json. Request bodies are limited to 1,000,000 bytes. Scenario validation is shared with the CLI and simulation engine.

## Health and demo

- GET /api/health returns application version and SQLite schema health.
- GET /api/demo returns the packaged 24-interval example scenario.

## Saved scenarios

- GET /api/scenarios?q=peak&limit=50 searches scenario names and notes. Maximum page size: 100.
- GET /api/scenarios/{id} returns a saved scenario with metadata and source JSON.
- POST /api/scenarios creates a saved scenario.
- PUT /api/scenarios/{id} updates a saved scenario.
- DELETE /api/scenarios/{id} deletes a scenario. Historical runs are retained and their scenario reference becomes null.

Create/update body:

```json
{
  "name": "Evening peak",
  "description": "Sensitivity case for evening load",
  "scenario": {
    "name": "Evening peak",
    "hours": [
      {"label": "18:00", "load_mw": 75, "solar_mw": 0, "wind_mw": 12}
    ]
  }
}
```

## Simulation runs

- POST /api/simulate validates and simulates a scenario, then persists the input and complete result. The response keeps the existing result structure and adds run_id and run_created_at.
- Optionally pass X-NESE-Scenario-Id: {id} to associate the run with a saved scenario.
- GET /api/runs?q=peak&limit=50 lists recent runs and summary metrics.
- GET /api/runs/{id} returns the stored input and full result snapshot.

## Comparison

POST /api/compare compares exactly two distinct run IDs:

```json
{
  "run_ids": ["first-run-uuid", "second-run-uuid"]
}
```

The response contains both run labels and arithmetic deltas for demand, served/unserved energy, reliability, renewable share, grid share, operating cost, operational emissions, peak unserved demand and renewable curtailment rate. A positive delta is not inherently better; interpret each metric according to its meaning.

## Audit events

GET /api/audit?limit=100 returns recent scenario create/update/delete and simulation-completed events. The audit trail is application metadata, not a tamper-proof compliance log.

## Error responses

Errors use a JSON object:

```json
{"error": "A human-readable error message."}
```

Common status codes: 400 for malformed or invalid inputs, 404 for missing records/routes, 413 for oversized bodies, 415 for unsupported media types and 500 for persistence or asset failures.
