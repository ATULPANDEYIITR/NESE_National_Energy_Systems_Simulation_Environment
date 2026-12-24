# Contributing

## Development setup

- Python 3.10+
- CMake 3.20+
- A C++17 compiler

Create an environment and install the package:

```bash
python -m venv .venv
python -m pip install --editable .
```

## Checks before submitting

```bash
python -m unittest discover -s tests -v
nese validate examples/base_case.json
nese demo --format json
cmake -S . -B build
cmake --build build --parallel
ctest --test-dir build --output-on-failure
```

## Change guidelines

- Keep dispatch rules deterministic and document any priority change.
- Preserve explicit energy accounting for curtailment and unserved load.
- Add tests for new model behavior and invalid inputs.
- Use physical units in field names and document assumptions.
- Avoid adding runtime dependencies without a clear benefit.
- Never add credentials, private operational scenarios or generated outputs.
- Update the schema/model documentation and changelog when behavior changes.

## Commit style

Use Conventional Commits, for example `feat: add flexible demand`, `fix: validate storage state`, or `docs: clarify scenario units`.
