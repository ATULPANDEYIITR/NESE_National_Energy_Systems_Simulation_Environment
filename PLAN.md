# NESE delivery plan

## Product boundary

NESE will be a reproducible, scenario-driven electricity-system simulation toolkit. The first production-quality release will provide transparent hourly dispatch for variable renewable generation, merit-order thermal generation, grid imports, battery storage, curtailment, unserved demand, operating cost, and operational emissions. Python is the primary scenario and reporting interface; the existing C++ entry point remains a small, buildable single-period reference model.

This release is an engineering and planning simulator, not a grid-control system or an operational forecast. It will not claim AC power-flow, unit commitment, transmission congestion, fuel-network, frequency-stability, or market-settlement fidelity.

## Definition of done

- [ ] A documented JSON scenario schema with strict numeric validation and useful error messages.
- [ ] Deterministic hourly dispatch with renewables, merit-order generators, storage, grid imports, curtailment, and unserved load.
- [ ] Energy-balance accounting and transparent cost, emissions, and reliability metrics.
- [ ] CLI commands for validation, simulation, JSON/CSV export, and a bundled demo.
- [ ] A C++17 reference executable that builds with CMake and includes an executable self-test.
- [ ] Unit and CLI tests covering normal operation, edge cases, and invalid inputs.
- [ ] CI that runs Python tests and the C++ build/test suite.
- [ ] Complete README, architecture/model/schema/deployment documentation, changelog, progress log, environment example, and ignore rules.
- [ ] Reproducible clean-checkout instructions and no committed secrets.
- [ ] All repository changes committed to the default branch and verified through GitHub where the available integration permits.

## Prioritized milestones

1. **Foundation** — define the product boundary, acceptance criteria, and progress record.
2. **Simulation core** — implement validated scenario models, deterministic dispatch, accounting, CLI, example scenario, and automated tests.
3. **Native reference model** — make the existing C++ target a useful, tested one-period dispatch reference.
4. **Engineering quality** — add CI, packaging, security/contribution guidance, and reliable ignore/configuration files.
5. **Documentation and verification** — finish user/developer docs, run all locally available checks, inspect the final Git diff/tree, and record any integration limitations.

## Acceptance rules

- Never hide or silently discard an energy-balance residual.
- Invalid, non-finite, or negative physical inputs must fail with a field-specific message.
- All dispatch decisions must be deterministic for identical scenario inputs.
- Storage state of charge must remain within its configured energy bounds.
- A shortage beyond generation and import capability must appear as unserved energy.
- A surplus that cannot be stored must appear as curtailment.
- Tests must assert real behavior; do not weaken or skip failing tests to obtain a green build.
