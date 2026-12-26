# Changelog

All notable changes to NESE are documented here.

## [Unreleased]

### Added
- Peak demand and shortfall diagnostics, shortage/curtailment interval counts, grid share, and renewable curtailment metrics in simulation summaries and the dashboard.
- Strict JSON decoding and bounded scenario dimensions to protect the local simulation service from malformed or computationally excessive inputs.
- SQLite-backed scenario library, persistent simulation run history, side-by-side run comparison, audit events and online database backup.
- Dockerfile and loopback-only Docker Compose deployment with a non-root runtime, read-only container root, dropped capabilities and persistent data volume.

### Fixed
- Corrected dashboard integration-test expectations for a scenario served by renewable generation plus grid imports.
- Made the oversized-request test verify early rejection without requiring the client to upload a body the server must reject.

## [0.1.0] - 2026-12-24

### Added
- Validated JSON scenarios and a deterministic hourly Python dispatch engine.
- Renewable-first dispatch, battery storage, merit-order generators and constrained grid imports.
- Explicit curtailment, unserved load, operating cost, emissions and energy-balance reporting.
- CLI commands for validation, simulation, JSON/CSV export and a packaged 24-hour demo.
- C++17 single-period dispatch reference with self-tests and CMake/CTest integration.
- Python unit/CLI tests, GitHub Actions CI, packaging metadata and technical documentation.

### Added
- Responsive browser dashboard with a scenario editor, KPI cards, hourly dispatch visualization, energy mix, diagnostics and result exports.
- Local same-origin simulation API with request validation, request-size limiting and defensive response headers.

### Improved
- CI now installs build dependencies through pip build isolation and tests Python 3.10 through 3.13.
- Test coverage expanded to include HTTP dashboard assets, health/demo endpoints, API simulation, invalid requests and request limits.
