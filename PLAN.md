# NESE delivery plan

## Product boundary

NESE is a reproducible, scenario-driven electricity-system simulation toolkit. This release provides transparent hourly dispatch for variable renewable generation, merit-order thermal generation, grid imports, battery storage, curtailment, unserved demand, operating cost, and operational emissions. Python is the primary scenario and reporting interface; the existing C++ entry point is a small, buildable single-period reference model.

This release is an engineering and planning simulator, not a grid-control system or operational forecast. It does not claim AC power-flow, unit commitment, transmission congestion, fuel-network, frequency-stability, or market-settlement fidelity.

## Definition of done

- [x] Documented JSON scenario schema with numeric validation and useful field-specific errors.
- [x] Deterministic hourly dispatch with renewables, merit-order generators, storage, grid imports, curtailment, and unserved load.
- [x] Energy-balance accounting and transparent cost, emissions, and reliability metrics.
- [x] CLI commands for validation, simulation, JSON/CSV export, and a bundled demo.
- [x] Responsive browser dashboard with scenario editing, server-backed simulation, charts, diagnostics, and export.
- [x] C++17 reference executable that builds with CMake and includes an executable self-test.
- [x] Unit and CLI tests for normal operation, edge cases, storage efficiency, invalid inputs, and reporting.
- [x] CI for the supported Python range and the C++ build/test suite.
- [x] README, architecture/model/schema/deployment documentation, changelog, progress log, environment example, and ignore rules.
- [x] Reproducible clean-checkout instructions; no secrets are required or included in the implementation.
- [x] All product and documentation changes committed directly to the default branch and verified through GitHub Actions.

## Completed milestones

1. **Foundation** — product boundary, acceptance criteria, backup branch, plan and baseline record.
2. **Simulation core** — validated scenario models, deterministic dispatch, accounting, CLI, example scenarios and tests.
3. **Native reference model** — tested C++17 single-period dispatch reference and CMake integration.
4. **Engineering quality** — package metadata, CI, security/contribution guidance, environment example and ignore rules.
5. **Documentation and verification** — user/developer documentation, CI verification and final progress record.

## Acceptance rules

- No energy-balance residual is hidden; the maximum absolute residual is reported.
- Invalid, non-finite, boolean-as-number, or negative physical inputs fail validation.
- Dispatch is deterministic for identical scenario inputs.
- Storage state of charge is bounded by configured capacity and power.
- Shortage beyond generation and import capability is reported as unserved energy.
- Renewable surplus that cannot be stored is reported as curtailment.
- Tests assert actual behavior; no failing tests are skipped or weakened.

## Known delivery boundaries

The connected GitHub integration can create a backup branch but does not expose Git tag or release creation. The exact pre-change commit is preserved on `backup-before-agent`; the requested tag and GitHub Release remain unavailable through this integration. The local execution container cannot resolve external hosts, so clean-checkout verification is performed by GitHub Actions on fresh runner checkouts.
