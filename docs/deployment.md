# Installation and deployment

## Deployment model

NESE is currently a local Python CLI/library plus a small C++ reference executable. It has no HTTP server, browser UI, external database, cloud worker or production endpoint. No hosted deployment is necessary for the current product boundary, and no paid service is introduced.

## Local installation

From a source checkout:

```bash
python -m venv .venv
python -m pip install --editable .
nese demo
```

Python 3.10 or newer is required. Runtime dependencies are limited to the Python standard library.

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
