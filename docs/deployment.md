# Installation and deployment

## Deployment model

NESE is a local Python CLI/library, a browser dashboard served by a same-origin local HTTP API, and a small C++ reference executable. It has no external database, cloud worker or hosted production endpoint. The dashboard runs on the user's machine; no paid service or external runtime dependency is introduced.

## Local installation

From a source checkout:

```bash
python -m venv .venv
python -m pip install --editable .
nese demo
```

Python 3.10 or newer is required. Runtime dependencies are limited to the Python standard library.

## Browser dashboard

Start the local server:

```bash
nese serve
```

Open `http://127.0.0.1:8765`. The default listener is loopback-only. Select another local port with `--port`. Scenario requests are limited to 1 MB.

The local server has no authentication. Do not use `--host 0.0.0.0` on a public or untrusted network. The dashboard is intended for trusted local use, not multi-user hosting or public internet deployment.

## Reproducible C++ build

With CMake 3.20+ and a C++17 compiler:

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel
ctest --test-dir build --output-on-failure
```

## Running as a batch job

Store scenario JSON files with the project or in a controlled data location. Use the CLI to validate input and export a result:

```bash
nese validate scenario.json
nese simulate scenario.json --format json --output outputs/result.json
```

Keep generated outputs, confidential inputs and customer data outside source control. Configure the host scheduler separately if recurring batch execution is required.

## Operational safeguards

- Validate every scenario before dispatch.
- Review source, units, currency assumptions and emissions factors.
- Keep original inputs with a run record so results are reproducible.
- Treat the output as decision support, not as a control signal.
- Do not connect the current version to operational technology or live grid-control interfaces.
