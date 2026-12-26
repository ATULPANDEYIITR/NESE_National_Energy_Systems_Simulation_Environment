# Architecture

## Runtime components

- `nese.models` converts decoded JSON into immutable dataclasses and validates units, bounds, names and required fields.
- `nese.engine` performs deterministic hourly dispatch and produces interval results plus aggregate metrics.
- `nese.reporting` renders text, JSON and CSV reports.
- `nese.cli` exposes `validate`, `simulate`, `demo`, `serve`, `backup` and `user-create`.
- `nese.web` serves the dashboard and same-origin API. It enforces named-user sessions, CSRF protection and server-side role checks before accessing application data.
- `nese.storage` persists saved scenarios and simulation-run snapshots in SQLite, including online backup.
- `nese.auth` provides username/password policy, salted PBKDF2 password hashing, token generation and constant-time password verification.
- `nese.postgres` owns PostgreSQL schema initialization, named users, hashed sessions, login throttling, casework, timeline entries and audit events.
- `nese.web/index.html`, `app.css` and `app.js` provide the sign-in screen, role-aware dashboard, scenario/run workspace, case register and administrator account management.
- `main.cpp` is a compact C++17 single-period reference implementation, not a second full scenario engine.

## Data flow

1. CLI or browser submits scenario JSON.
2. `Scenario.from_mapping` validates and normalizes the input.
3. `simulate` runs the deterministic dispatch model.
4. The SQLite store records the complete scenario and result snapshot.
5. Authenticated users retrieve scenarios, runs and comparison metrics through the same-origin API.
6. PostgreSQL validates the named-user session and stores account roles and casework records.
7. Investigation case operations add structured events to the PostgreSQL case timeline and application audit table.

## Identity and authorization

- No public registration or default credentials.
- Initial administrator provisioning is a local CLI operation.
- Administrator, analyst and viewer roles are checked on the server for each protected operation.
- Administrators manage users, account status, roles, passwords, assignment and case deletion.
- Analysts can create scenarios/simulations and work only on investigation cases they created or are assigned.
- Viewers have read-only access to cases, scenarios and simulation history.
- Sessions use opaque random tokens; only token hashes are stored in PostgreSQL. CSRF token hashes are stored with sessions.
- Accounts disabled or materially changed have their existing sessions revoked.

## Storage boundaries

- SQLite is the single-node simulation workspace store.
- PostgreSQL is the identity, session, investigation and audit store.
- PostgreSQL is not published to the host in the provided Compose setup.
- These stores are backed up independently. A valid recovery plan must cover both.

## Deployment boundary

Docker Compose runs the app as a non-root user, with read-only root filesystem, dropped capabilities, no-new-privileges and a private network to PostgreSQL. The dashboard is published on host loopback. The standard-library HTTP server is designed for private single-node use; remote access requires an external authenticated TLS reverse proxy and network controls.

## Model boundary

NESE remains a deterministic, single-node, hourly planning simulator. It is not a grid-control system or validated national-system digital twin.
