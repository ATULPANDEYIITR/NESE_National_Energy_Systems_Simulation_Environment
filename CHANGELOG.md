# Changelog

All notable changes to NESE are documented here.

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
