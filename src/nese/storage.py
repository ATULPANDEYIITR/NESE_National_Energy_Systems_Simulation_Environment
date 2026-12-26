"""Transactional SQLite persistence for NESE scenarios and simulation runs."""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Mapping


class StorageError(RuntimeError):
    """A persistence operation failed."""


class RecordNotFound(StorageError):
    """A requested stored record does not exist."""


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


class SQLiteStore:
    """Single-node repository using one short-lived SQLite connection per operation.

    The short-lived connection model prevents request threads from sharing a
    connection. WAL mode and a bounded busy timeout support concurrent reads
    while serializing the database's single-writer workload.
    """

    def __init__(self, database_path: str | Path | None = None) -> None:
        configured = database_path or os.environ.get("NESE_DATABASE_PATH")
        self.path = Path(configured) if configured else Path("data/nese.sqlite3")
        if str(self.path) == ":memory:":
            raise ValueError("A file-backed SQLite database is required.")

        self.path = self.path.expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(str(self.path), timeout=10.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 10000")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        """Create the versioned application schema if it does not exist."""
        with self._connection() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    applied_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS scenarios (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    scenario_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS simulation_runs (
                    id TEXT PRIMARY KEY,
                    scenario_id TEXT REFERENCES scenarios(id) ON DELETE SET NULL,
                    scenario_name TEXT NOT NULL,
                    scenario_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS audit_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_type TEXT NOT NULL,
                    entity_type TEXT NOT NULL,
                    entity_id TEXT NOT NULL,
                    occurred_at TEXT NOT NULL,
                    detail_json TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_scenarios_updated
                    ON scenarios(updated_at DESC);
                CREATE INDEX IF NOT EXISTS idx_runs_created
                    ON simulation_runs(created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_runs_scenario
                    ON simulation_runs(scenario_id, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_audit_occurred
                    ON audit_events(occurred_at DESC);

                INSERT OR IGNORE INTO schema_migrations(version, applied_at)
                    VALUES (1, CURRENT_TIMESTAMP);
                """
            )

        # POSIX permissions are best-effort; Windows deployments must use ACLs.
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass

    @staticmethod
    def _audit(
        connection: sqlite3.Connection,
        event_type: str,
        entity_type: str,
        entity_id: str,
        detail: Mapping[str, Any],
    ) -> None:
        connection.execute(
            """
            INSERT INTO audit_events(
                event_type, entity_type, entity_id, occurred_at, detail_json
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (event_type, entity_type, entity_id, _timestamp(), _json(dict(detail))),
        )

    @staticmethod
    def _validate_metadata(name: str, description: str) -> tuple[str, str]:
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 120:
            raise ValueError("Scenario name must contain 1 to 120 characters.")
        if not isinstance(description, str) or len(description) > 500:
            raise ValueError("Scenario description must be at most 500 characters.")
        return name.strip(), description.strip()

    def health(self) -> dict[str, Any]:
        with self._connection() as connection:
            connection.execute("SELECT 1").fetchone()
            row = connection.execute(
                "SELECT MAX(version) AS version FROM schema_migrations"
            ).fetchone()

        return {
            "status": "ok",
            "engine": "sqlite",
            "schema_version": row["version"] or 0,
        }

    def save_scenario(
        self,
        name: str,
        description: str,
        scenario: Mapping[str, Any],
    ) -> dict[str, Any]:
        name, description = self._validate_metadata(name, description)
        record_id = str(uuid.uuid4())
        now = _timestamp()

        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO scenarios(
                    id, name, description, scenario_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (record_id, name, description, _json(dict(scenario)), now, now),
            )
            self._audit(
                connection, "scenario.created", "scenario", record_id, {"name": name}
            )

        record = self.get_scenario(record_id)
        assert record is not None
        return record

    def update_scenario(
        self,
        record_id: str,
        name: str,
        description: str,
        scenario: Mapping[str, Any],
    ) -> dict[str, Any]:
        name, description = self._validate_metadata(name, description)

        with self._connection() as connection:
            cursor = connection.execute(
                """
                UPDATE scenarios
                   SET name = ?, description = ?, scenario_json = ?, updated_at = ?
                 WHERE id = ?
                """,
                (name, description, _json(dict(scenario)), _timestamp(), record_id),
            )
            if cursor.rowcount != 1:
                raise RecordNotFound("Saved scenario was not found.")

            self._audit(
                connection, "scenario.updated", "scenario", record_id, {"name": name}
            )

        record = self.get_scenario(record_id)
        assert record is not None
        return record

    def get_scenario(self, record_id: str) -> dict[str, Any] | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT * FROM scenarios WHERE id = ?", (record_id,)
            ).fetchone()

        if row is None:
            return None

        return {
            "id": row["id"],
            "name": row["name"],
            "description": row["description"],
            "scenario": json.loads(row["scenario_json"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def list_scenarios(self, query: str = "", limit: int = 50) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 100))
        search = query.strip()

        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT id, name, description, created_at, updated_at
                  FROM scenarios
                 WHERE (
                    ? = ''
                    OR instr(lower(name || ' ' || description), lower(?)) > 0
                 )
                 ORDER BY updated_at DESC, id
                 LIMIT ?
                """,
                (search, search, limit),
            ).fetchall()

        return [dict(row) for row in rows]

    def delete_scenario(self, record_id: str) -> None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT name FROM scenarios WHERE id = ?", (record_id,)
            ).fetchone()
            if row is None:
                raise RecordNotFound("Saved scenario was not found.")

            connection.execute("DELETE FROM scenarios WHERE id = ?", (record_id,))
            self._audit(
                connection,
                "scenario.deleted",
                "scenario",
                record_id,
                {"name": row["name"]},
            )

    def create_run(
        self,
        scenario_name: str,
        scenario: Mapping[str, Any],
        result: Mapping[str, Any],
        scenario_id: str | None = None,
    ) -> dict[str, Any]:
        record_id = str(uuid.uuid4())
        now = _timestamp()

        with self._connection() as connection:
            if scenario_id is not None:
                exists = connection.execute(
                    "SELECT 1 FROM scenarios WHERE id = ?", (scenario_id,)
                ).fetchone()
                if exists is None:
                    raise RecordNotFound("The selected saved scenario was not found.")

            connection.execute(
                """
                INSERT INTO simulation_runs(
                    id, scenario_id, scenario_name, scenario_json, result_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    record_id,
                    scenario_id,
                    scenario_name,
                    _json(dict(scenario)),
                    _json(dict(result)),
                    now,
                ),
            )
            self._audit(
                connection,
                "simulation.completed",
                "simulation_run",
                record_id,
                {"scenario_name": scenario_name, "scenario_id": scenario_id},
            )

        record = self.get_run(record_id)
        assert record is not None
        return record

    def get_run(self, record_id: str) -> dict[str, Any] | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT * FROM simulation_runs WHERE id = ?", (record_id,)
            ).fetchone()

        if row is None:
            return None

        return {
            "id": row["id"],
            "scenario_id": row["scenario_id"],
            "scenario_name": row["scenario_name"],
            "scenario": json.loads(row["scenario_json"]),
            "result": json.loads(row["result_json"]),
            "created_at": row["created_at"],
        }

    def list_runs(self, query: str = "", limit: int = 50) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 100))
        search = query.strip()

        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT id, scenario_id, scenario_name, created_at, result_json
                  FROM simulation_runs
                 WHERE (? = '' OR instr(lower(scenario_name), lower(?)) > 0)
                 ORDER BY created_at DESC, id
                 LIMIT ?
                """,
                (search, search, limit),
            ).fetchall()

        return [
            {
                "id": row["id"],
                "scenario_id": row["scenario_id"],
                "scenario_name": row["scenario_name"],
                "created_at": row["created_at"],
                "summary": json.loads(row["result_json"])["summary"],
            }
            for row in rows
        ]

    def list_audit_events(self, limit: int = 100) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 200))
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT id, event_type, entity_type, entity_id, occurred_at, detail_json
                  FROM audit_events
                 ORDER BY id DESC
                 LIMIT ?
                """,
                (limit,),
            ).fetchall()

        return [
            {
                "id": row["id"],
                "event_type": row["event_type"],
                "entity_type": row["entity_type"],
                "entity_id": row["entity_id"],
                "occurred_at": row["occurred_at"],
                "detail": json.loads(row["detail_json"]),
            }
            for row in rows
        ]

    def backup(self, destination: str | Path) -> Path:
        """Create a consistent online backup and publish it atomically."""
        target = Path(destination).expanduser().resolve()
        if target == self.path:
            raise ValueError("Backup destination must differ from the active database.")

        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(f".{target.name}.{uuid.uuid4().hex}.tmp")
        source = sqlite3.connect(str(self.path), timeout=10.0)

        try:
            backup = sqlite3.connect(str(temporary), timeout=10.0)
            try:
                source.backup(backup)
            finally:
                backup.close()

            try:
                os.chmod(temporary, 0o600)
            except OSError:
                pass

            # The temporary file is on the same filesystem as the destination.
            os.replace(temporary, target)
        finally:
            source.close()
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass

        return target
