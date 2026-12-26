"""Command-line interface for validating and running NESE scenarios."""

from __future__ import annotations

import argparse
import json
import os
import sys
from importlib.resources import files
from pathlib import Path
from typing import Sequence

from .engine import simulate
from .errors import ScenarioError
from .jsonutil import loads_strict
from .models import Scenario
from .reporting import format_summary, to_csv, to_json


def _load_scenario(path: Path) -> Scenario:
    try:
        raw = loads_strict(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ScenarioError(
            f"{path}: invalid JSON at line {exc.lineno}, "
            f"column {exc.colno}: {exc.msg}"
        ) from exc
    except OSError as exc:
        raise ScenarioError(f"cannot read {path}: {exc}") from exc

    return Scenario.from_mapping(raw)


def _demo_scenario() -> Scenario:
    content = files("nese").joinpath("data", "base_case.json").read_text(
        encoding="utf-8"
    )
    return Scenario.from_mapping(loads_strict(content))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nese",
        description="Scenario-driven hourly electricity-system dispatch simulator.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate = subparsers.add_parser("validate", help="validate a JSON scenario")
    validate.add_argument("scenario", type=Path)

    simulation = subparsers.add_parser("simulate", help="simulate a JSON scenario")
    simulation.add_argument("scenario", type=Path)
    _add_output_options(simulation)

    demo = subparsers.add_parser("demo", help="run the bundled 24-hour example")
    _add_output_options(demo)

    web = subparsers.add_parser("serve", help="start the browser dashboard")
    web.add_argument(
        "--host", default="127.0.0.1", help="bind address (default: localhost)"
    )
    web.add_argument("--port", type=int, default=8765, help="TCP port (default: 8765)")
    web.add_argument(
        "--database",
        type=Path,
        help="SQLite database path (overrides NESE_DATABASE_PATH)",
    )

    backup = subparsers.add_parser(
        "backup", help="create a consistent SQLite database backup"
    )
    backup.add_argument(
        "--output", type=Path, required=True, help="backup file destination"
    )
    backup.add_argument(
        "--database", type=Path, help="active SQLite database path"
    )

    user_create = subparsers.add_parser(
        "user-create", help="provision a named PostgreSQL user (no public sign-up)"
    )
    user_create.add_argument("--username", required=True, help="unique login name")
    user_create.add_argument("--display-name", help="name shown in NESE")
    user_create.add_argument(
        "--role", choices=("admin", "analyst", "viewer"), default="viewer"
    )
    user_create.add_argument(
        "--password-env",
        default="NESE_BOOTSTRAP_PASSWORD",
        help="environment variable containing the initial password; prompts when unset",
    )

    return parser


def _add_output_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--format",
        choices=("summary", "json", "csv"),
        default="summary",
        help="output format (default: summary)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="write output to this path instead of standard output",
    )


def _emit(content: str, output: Path | None) -> None:
    if output is None:
        sys.stdout.write(content)
        return

    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(content, encoding="utf-8")
    except OSError as exc:
        raise ScenarioError(f"cannot write {output}: {exc}") from exc

    print(f"Wrote {output}")


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)

    try:
        if args.command == "serve":
            from .web import serve

            database = str(args.database) if args.database else None
            serve(args.host, args.port, database)
            return 0

        if args.command == "user-create":
            from getpass import getpass
            from .postgres import PostgresStore

            password = os.environ.get(args.password_env)
            if password is None:
                password = getpass("Initial password (12+ characters): ")
                confirmation = getpass("Confirm password: ")
                if password != confirmation:
                    raise ScenarioError("Passwords do not match.")
            if not password:
                raise ScenarioError(
                    f"Set {args.password_env} or enter a password at the prompt."
                )
            try:
                store = PostgresStore()
            except Exception:
                raise ScenarioError(
                    "Cannot connect to PostgreSQL. Check NESE_POSTGRES_* settings "
                    "and start the database service."
                ) from None
            try:
                user = store.create_user(
                    args.username,
                    args.display_name or args.username,
                    password,
                    args.role,
                )
            except (ScenarioError, ValueError):
                raise
            except Exception:
                raise ScenarioError(
                    "Could not provision the named user. Check PostgreSQL availability "
                    "and whether the username already exists."
                ) from None
            print(
                f"Created {user['role']} account @{user['username']} "
                f"({user['display_name']})."
            )
            return 0

        if args.command == "backup":
            from .storage import SQLiteStore

            configured_path = (
                args.database
                or os.environ.get("NESE_DATABASE_PATH")
                or "data/nese.sqlite3"
            )
            database_path = Path(configured_path).expanduser()
            if not database_path.is_file():
                raise ScenarioError(
                    f"database file not found: {database_path}. "
                    "Start NESE once or provide the correct --database path."
                )

            store = SQLiteStore(database_path)
            destination = store.backup(args.output)
            print(f"Database backup created: {destination}")
            return 0

        if args.command == "validate":
            scenario = _load_scenario(args.scenario)
            print(
                f"Valid scenario: {scenario.name} "
                f"({len(scenario.hours)} intervals, "
                f"{len(scenario.generators)} generators)"
            )
            return 0

        scenario = (
            _demo_scenario()
            if args.command == "demo"
            else _load_scenario(args.scenario)
        )
        result = simulate(scenario)
        renderers = {
            "summary": format_summary,
            "json": to_json,
            "csv": to_csv,
        }
        _emit(renderers[args.format](result), args.output)
        return 0
    except (ScenarioError, OSError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
