# Changelog

All notable changes to NESE are documented here.

## [0.3.0] - 2026-12-26

### Added
- Named-user sign-in with salted PBKDF2-HMAC-SHA256 password hashes, opaque database-backed sessions, HttpOnly/SameSite cookies, eight-hour expiry, CSRF tokens and login lockouts.
- Administrator, analyst and viewer roles enforced server-side.
- CLI first-administrator/user provisioning and administrator account management, including disablement, role changes and password reset.
- PostgreSQL-backed investigation case register, assignment, priority/status workflow, chronological case entries and audit events.
- Private PostgreSQL 17 Compose service, separate persistent volume, health checks and non-root NESE app container.
- Authentication primitives and HTTP end-to-end tests for role permissions, account revocation and persistence across app restart.
- Administrator audit endpoint and updated deployment/security/API/database documentation.

### Improved
- SQLite remains the separate simulation workspace store; PostgreSQL owns identity and casework.
- Login and account validation has bounded usernames/passwords and strict field types.
- Final administrator safeguards serialize account role/status changes.

## [0.2.0] - 2026-12-26

### Added
- SQLite-backed saved scenario library, persistent simulation run history, side-by-side run comparison, audit events and online database backup.
- Dockerfile and loopback-only Docker Compose deployment with non-root runtime, read-only container root, dropped capabilities and persistent data volume.
- Peak demand and shortfall diagnostics, shortage/curtailment interval counts, grid share and renewable curtailment metrics.
- Strict JSON decoding and bounded scenario dimensions.

## [0.1.0] - 2026-12-24

### Added
- Validated JSON scenarios and a deterministic hourly Python dispatch engine.
- Renewable-first dispatch, battery storage, merit-order generators and constrained grid imports.
- Explicit curtailment, unserved load, operating cost, emissions and energy-balance reporting.
- CLI commands for validation, simulation, JSON/CSV export and a packaged 24-hour demo.
- C++17 single-period dispatch reference with self-tests and CMake/CTest integration.
- Python unit/CLI tests, GitHub Actions CI, packaging metadata, responsive browser dashboard and technical documentation.
