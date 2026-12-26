# NESE progress

## Repository baseline

- Date: 2026-12-24.
- Repository: `ATULPANDEYIITR/NESE_National_Energy_Systems_Simulation_Environment`.
- Default branch: `main`.
- Starting commit: `c2b7ba49b2aabb1e1fbf368d47dad82e9d11ded7`.
- Connected account: `ATULPANDEYIITR`; GitHub reports admin, maintain, and push permissions.
- Backup: `backup-before-agent` points to the exact starting commit.
- Tag limitation: the available GitHub integration has branch creation/ref update operations but no tag or release creation operation. The requested `backup-before-agent` tag and release were not created.
- Original repository contained five files and only Python/C++ initialization messages. There were no tests, workflows, scenario inputs, or technical docs.
- No issues, pull requests, or existing releases were found.
- Repository rulesets list was empty. The classic branch-protection endpoint returned 403 through the integration, so classic protection status remains unverified.
- Local clone limitation: the execution container cannot resolve `github.com` (DNS/network unavailable). Fresh GitHub Actions runner checkouts were used for clean-environment verification.

## Product decisions

- Build the first coherent product slice as a deterministic, single-node, hourly electricity dispatch simulator.
- Keep the dispatch engine dependency-light; the authenticated web application uses psycopg for PostgreSQL connectivity. No paid service or external API is required.
- Keep C++17 as a small single-period reference implementation rather than duplicating the full Python engine.
- Provide a polished, documented CLI with text/JSON/CSV output. The seed had no browser or GUI framework, so no unrelated web stack was added.
- Clearly document model limitations. This is not an operational dispatch, grid-control, or validated national digital-twin system.

## Completed work

- [x] Verified repository read/write permissions and default branch.
- [x] Preserved the starting commit on `backup-before-agent`.
- [x] Inspected original README, source, CMake config, gitignore, commit history, issues, PRs, releases and rulesets.
- [x] Added `PLAN.md` and maintained this progress record.
- [x] Implemented validated Python scenario models and deterministic hourly dispatch.
- [x] Added battery SOC tracking, charge/discharge efficiency, renewable attribution, merit-order dispatch, grid limits, curtailment and unserved load.
- [x] Added energy-balance residuals, operating cost, operational emissions, reliability and renewable-share metrics.
- [x] Added `nese validate`, `nese simulate`, `nese demo`, JSON/CSV export and a packaged 24-hour example.
- [x] Added C++17 reference dispatch, CMake build and CTest self-test.
- [x] Added Python unit/CLI tests, CI matrix, packaging metadata, architecture/model/schema/deployment docs, contribution/security guidance, changelog, `.env.example`, and updated `.gitignore`.
- [x] Expanded tests to cover boolean numeric inputs, generator availability, storage efficiencies, CSV output and energy-balance accounting.
- [x] Corrected CI build isolation after the first run showed that Python 3.12/3.13 runner images did not preinstall setuptools.
- [x] Reviewed the baseline and added source/configuration for secrets; no credentials were found. No dedicated secret-scanning product was configured.

## Commit history created during this work

| Commit | Change |
|---|---|
| `d975d0e` | `docs: define NESE delivery plan` |
| `0b00e8d` | `docs: record repository baseline and progress` |
| `4cbd796` | `feat: add hourly energy dispatch simulation engine` |
| `598c877` | `feat: add C++ dispatch reference model and CMake tests` |
| `9e6a444` | `build: add packaging, CI, and operating documentation` |
| `a3d0fa1` | `fix: allow pip to install the packaging backend` |
| `dde5dd5` | `test: expand dispatch edge-case coverage` |
| `14e3048` | `test: cover CSV report output` |
| `cc39e5d` | `docs: finalize delivery plan and verification record` |

## Final verification

- Final CI run: [run 51500393156](https://github.com/ATULPANDEYIITR/NESE_National_Energy_Systems_Simulation_Environment/actions/runs/51500393156), on commit `cc39e5dd0b1d7e98b44d9dd221fb369e1cf315e2`.
- Result: **all five jobs passed**.
- Python matrix: 18 tests passed on each of Python 3.10, 3.11, 3.12 and 3.13. Each version also installed the package, validated `examples/base_case.json`, and completed the packaged 24-hour JSON demo smoke test with a balance residual below `1e-9` MW.
- C++: CMake configure/build succeeded and CTest passed 1/1 reference self-test.
- The current run used a fresh GitHub Actions checkout. A local clone was not possible because the execution container has no outbound DNS.
- Initial CI run `51500046688` had a packaging failure on Python 3.12/3.13 because build isolation was disabled. The workflow was corrected; run `51500108533` passed its matrix, and the expanded final run `51500393156` passed all five jobs.
- The GitHub repository comparison from the baseline to the verified head showed nine commits ahead and zero commits behind.
- No live URL exists: this release is a local CLI/library and there was no hosting configuration to deploy.

## Remaining limitations

- The `backup-before-agent` snapshot is a branch, not a tag. Tag and release creation are unavailable through the connected GitHub operations.
- Classic branch protection could not be inspected (403). The repository rulesets API returned an empty list.
- No hosted service was deployed because the current application is a local simulator and no existing deployment environment was present.
- Model limitations are explicit in the README and `docs/model.md`: no network topology/AC power flow, unit commitment, transmission congestion, fuel network, or operational control.


## Browser dashboard work (2026-12-24)

- [x] Added a responsive dark-theme browser workspace with overview KPIs, dispatch chart, supply mix, diagnostics, scenario JSON editor, hourly dispatch schedule, and downloadable result JSON/CSV.
- [x] Added a standard-library HTTP server and same-origin API which calls the existing Python engine; no duplicate JavaScript simulation implementation or runtime dependency.
- [x] Added localhost-first binding, 1 MB request-body limit, JSON content-type validation, CSP/framing/content-type/referrer headers, and a user-facing operational warning.
- [x] Exposed the dashboard through `nese serve --host 127.0.0.1 --port 8765` and packaged its HTML/CSS/JS assets.
- [x] Run the expanded web/API test suite and JavaScript syntax check in GitHub Actions; see the verification record below.
- [ ] Re-verify the merged default-branch head and CI after PR #1 is merged; the pull request remains open and unmerged.


## Scenario hardening and analytics upgrade (2026-12-26)

- [x] Added strict RFC-compliant JSON decoding for CLI, packaged demo and dashboard API inputs; non-standard numeric constants are rejected.
- [x] Convert numeric overflow into field-specific validation errors and enforce the maximum scenario dimensions: 8,784 hourly intervals and 100 generators.
- [x] Bound scenario names, generator names and interval labels.
- [x] Added peak demand, peak unserved demand, shortage/curtailment interval counts, grid share of served load and renewable curtailment rate to engine summaries.
- [x] Added the new diagnostics to the browser workspace and documented the definitions and input limits.
- [x] Corrected two dashboard regression tests that caused the latest pre-change main-branch CI run to fail.
- [x] Pull-request CI run [51908520781](https://github.com/ATULPANDEYIITR/NESE_National_Energy_Systems_Simulation_Environment/actions/runs/51908520781) passed all five jobs: 35 Python tests on each of Python 3.10, 3.11, 3.12 and 3.13; JavaScript syntax check; scenario validation; 24-hour demo JSON and balance smoke test; C++17 build and CTest (1/1).
- [x] Opened PR [#1](https://github.com/ATULPANDEYIITR/NESE_National_Energy_Systems_Simulation_Environment/pull/1) from `agent/nese-hardening-analytics-20261226`; it is ready for review and has not been merged.
- Remaining boundary: the dashboard is still a local trusted-user tool without authentication; this upgrade does not make it suitable for public hosting or operational grid control.


## Persistent application workspace and deployment upgrade (2026-12-26)

- [x] Added SQLite schema version 1 for saved scenarios, immutable simulation-run snapshots and application audit events.
- [x] Added scenario create/list/read/update/delete API, searchable scenario catalogue and run-history API.
- [x] Persist every successful dashboard simulation with its input document and full result; optionally associate runs with a saved scenario.
- [x] Added comparison API and dashboard comparison view for ten selected reliability, energy, cost, emissions and curtailment metrics.
- [x] Added CLI online database backup command using SQLite's backup API.
- [x] Added Dockerfile and Compose deployment with non-root UID, read-only root filesystem, dropped capabilities, persistent volume, health check and host-loopback-only port publishing.
- [x] Documented API, schema, backup/restore, configuration and deployment boundaries.
- [ ] Verify the full Python matrix, C++ build and Docker image end-to-end in GitHub Actions for the final head.
- Deployment boundary: the application remains a private single-node planning workspace without built-in authentication or TLS. Remote access requires an authenticated TLS reverse proxy and network controls.


## Named-user authentication and investigation casework (2026-12-26)

- [x] Added salted PBKDF2-HMAC-SHA256 password hashing, normalized named-user identities and explicit password bounds.
- [x] Added PostgreSQL session records containing only hashed opaque tokens and CSRF token hashes; sessions expire after eight hours.
- [x] Added HttpOnly/SameSite cookies, CSRF synchronizer tokens, same-origin checks and login failure throttling.
- [x] Added server-side administrator, analyst and viewer authorization; disabled accounts and material account changes revoke existing sessions.
- [x] Added CLI provisioning for the first administrator via `nese user-create`; public account registration is disabled.
- [x] Added admin account management: create named accounts, change roles, disable accounts and reset passwords. The last active administrator cannot be demoted or disabled.
- [x] Added PostgreSQL investigation case schema, generated case numbers, priorities, statuses, assignment, case entries/timeline and audit events.
- [x] Added role-aware dashboard sign-in, case register/detail/timeline and administrator user-management workspace.
- [x] Added PostgreSQL 17 to Docker Compose on an internal network with a dedicated persistent volume; PostgreSQL is not published to the host.
- [x] Added authentication primitive tests and an HTTP integration smoke script covering anonymous denial, CSRF, all three roles, account revocation, case activity and persistence across app restart.
- [x] Updated API, database, deployment, architecture and security documentation.
- [ ] Verify the final-head Python/C++/PostgreSQL CI jobs on the latest PR commit.
- Deployment boundary: local private Compose deployment is supported. Remote access requires HTTPS reverse proxy, `NESE_COOKIE_SECURE=true`, network controls and protected environment secrets. SSO, MFA, self-service account recovery, multi-tenant tenancy and high availability are not included.


### Final integration hardening update (2026-12-26)

- [x] Corrected the investigation case-create route to match `POST /api/cases`.
- [x] Added regression tests proving the authenticated server returns 503 for protected data and login when PostgreSQL is not configured.
- [x] Added password verifier bounds for oversized login attempts.
- [x] Added a live integration check that password resets revoke existing sessions, the new password can sign in, and a later account disablement also revokes the session.
- [x] Added administrator UI for masked password resets and PostgreSQL audit timeline.
- [ ] Final-head CI for commit `b54ea0c840d89fa8a5ee0afdbf1e5661dc2f76bd` is queued in [run 51930259403](https://github.com/ATULPANDEYIITR/NESE_National_Energy_Systems_Simulation_Environment/actions/runs/51930259403).
