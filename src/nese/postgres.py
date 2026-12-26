"""PostgreSQL persistence for identity, RBAC, and investigation casework."""

from __future__ import annotations

import json
import os
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator, Mapping

from .auth import AuthenticationError, hash_password, normalize_username, token_hash, validate_password


class PostgresUnavailable(RuntimeError):
    """PostgreSQL-backed identity and case storage is unavailable."""


class PostgresStore:
    """PostgreSQL repository for named users, sessions, cases and audit events."""

    ROLES = {"admin", "analyst", "viewer"}
    CASE_STATUSES = {"open", "investigating", "review", "closed"}
    CASE_PRIORITIES = {"low", "medium", "high", "critical"}
    CASE_CATEGORIES = {
        "grid_reliability", "renewables", "storage", "demand",
        "emissions", "cost", "security", "other",
    }

    def __init__(self, config: Mapping[str, Any] | None = None) -> None:
        values = dict(config or {})
        self.config = {
            "host": values.get("host") or os.environ.get("NESE_POSTGRES_HOST", "127.0.0.1"),
            "port": int(values.get("port") or os.environ.get("NESE_POSTGRES_PORT", "5432")),
            "dbname": values.get("dbname") or os.environ.get("NESE_POSTGRES_DB", "nese"),
            "user": values.get("user") or os.environ.get("NESE_POSTGRES_USER", "nese"),
            "password": values.get("password") or os.environ.get("NESE_POSTGRES_PASSWORD", ""),
            "connect_timeout": 5,
        }
        if not self.config["password"]:
            raise PostgresUnavailable("NESE_POSTGRES_PASSWORD is required.")
        try:
            import psycopg  # noqa: F401
            from psycopg.rows import dict_row  # noqa: F401
        except ImportError as exc:
            raise PostgresUnavailable(
                "PostgreSQL support requires psycopg. Install the project dependencies."
            ) from exc
        try:
            self.initialize()
        except Exception as exc:
            raise PostgresUnavailable(
                "Could not connect to or initialise the NESE PostgreSQL database. "
                "Check the database service and NESE_POSTGRES_* settings."
            ) from exc

    @contextmanager
    def connection(self) -> Iterator[Any]:
        import psycopg
        from psycopg.rows import dict_row

        connection = psycopg.connect(**self.config, row_factory=dict_row)
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        statements = [
            """
            CREATE TABLE IF NOT EXISTS nese_schema_migrations (
                version INTEGER PRIMARY KEY,
                applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS nese_users (
                id TEXT PRIMARY KEY,
                username TEXT NOT NULL UNIQUE,
                display_name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('admin','analyst','viewer')),
                is_active BOOLEAN NOT NULL DEFAULT TRUE,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS nese_sessions (
                token_hash TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES nese_users(id) ON DELETE CASCADE,
                csrf_hash TEXT NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                expires_at TIMESTAMPTZ NOT NULL,
                last_seen_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_nese_sessions_expiry ON nese_sessions(expires_at)",
            """
            CREATE TABLE IF NOT EXISTS nese_login_limits (
                limit_key TEXT PRIMARY KEY,
                failure_count INTEGER NOT NULL DEFAULT 0,
                window_started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                locked_until TIMESTAMPTZ
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS investigation_cases (
                id TEXT PRIMARY KEY,
                case_number TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                category TEXT NOT NULL CHECK (
                    category IN ('grid_reliability','renewables','storage','demand',
                                 'emissions','cost','security','other')
                ),
                priority TEXT NOT NULL CHECK (priority IN ('low','medium','high','critical')),
                status TEXT NOT NULL CHECK (
                    status IN ('open','investigating','review','closed')
                ),
                created_by TEXT NOT NULL REFERENCES nese_users(id) ON DELETE RESTRICT,
                assigned_to TEXT REFERENCES nese_users(id) ON DELETE SET NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                closed_at TIMESTAMPTZ
            )
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_nese_cases_status_priority
                ON investigation_cases(status, priority, updated_at DESC)
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_nese_cases_assignment
                ON investigation_cases(assigned_to, updated_at DESC)
            """,
            """
            CREATE TABLE IF NOT EXISTS investigation_case_entries (
                id TEXT PRIMARY KEY,
                case_id TEXT NOT NULL REFERENCES investigation_cases(id) ON DELETE CASCADE,
                author_id TEXT NOT NULL REFERENCES nese_users(id) ON DELETE RESTRICT,
                entry_type TEXT NOT NULL CHECK (
                    entry_type IN ('created','note','status_change','assignment','updated')
                ),
                content TEXT NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_nese_case_entries_timeline
                ON investigation_case_entries(case_id, created_at, id)
            """,
            """
            CREATE TABLE IF NOT EXISTS nese_audit_events (
                id BIGSERIAL PRIMARY KEY,
                actor_user_id TEXT REFERENCES nese_users(id) ON DELETE SET NULL,
                action TEXT NOT NULL,
                entity_type TEXT NOT NULL,
                entity_id TEXT NOT NULL,
                detail JSONB NOT NULL DEFAULT '{}'::jsonb,
                occurred_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_nese_audit_timeline ON nese_audit_events(occurred_at DESC)",
        ]
        with self.connection() as connection:
            with connection.cursor() as cursor:
                for statement in statements:
                    cursor.execute(statement)
                cursor.execute(
                    "INSERT INTO nese_schema_migrations(version) VALUES (1) "
                    "ON CONFLICT (version) DO NOTHING"
                )

    @staticmethod
    def _user(row: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "id": row["id"],
            "username": row["username"],
            "display_name": row["display_name"],
            "role": row["role"],
            "is_active": row["is_active"],
            "created_at": row["created_at"].isoformat(),
            "updated_at": row["updated_at"].isoformat(),
        }

    @staticmethod
    def _audit(
        cursor: Any,
        actor_user_id: str | None,
        action: str,
        entity_type: str,
        entity_id: str,
        detail: Mapping[str, Any] | None = None,
    ) -> None:
        cursor.execute(
            """
            INSERT INTO nese_audit_events(
                actor_user_id, action, entity_type, entity_id, detail
            ) VALUES (%s, %s, %s, %s, %s::jsonb)
            """,
            (actor_user_id, action, entity_type, entity_id,
             json.dumps(dict(detail or {}), ensure_ascii=False)),
        )

    def health(self) -> dict[str, Any]:
        with self.connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT version FROM nese_schema_migrations ORDER BY version DESC LIMIT 1"
                )
                row = cursor.fetchone()
                cursor.execute("SELECT 1")
                cursor.fetchone()
        return {
            "status": "ok",
            "engine": "postgresql",
            "schema_version": row["version"] if row else 0,
        }

    def create_user(
        self,
        username: str,
        display_name: str,
        password: str,
        role: str = "viewer",
        actor_user_id: str | None = None,
    ) -> dict[str, Any]:
        normalized = normalize_username(username)
        password_encoded = hash_password(validate_password(password))
        if display_name is not None and not isinstance(display_name, str):
            raise AuthenticationError("Display name must be text.")
        display = (display_name or normalized).strip()
        if not display or len(display) > 120:
            raise AuthenticationError("Display name must contain 1-120 characters.")
        if not isinstance(role, str) or role not in self.ROLES:
            raise AuthenticationError("Role must be admin, analyst or viewer.")
        user_id = str(uuid.uuid4())

        try:
            with self.connection() as connection:
                with connection.cursor() as cursor:
                    cursor.execute(
                        """
                        INSERT INTO nese_users(id,username,display_name,password_hash,role)
                        VALUES (%s,%s,%s,%s,%s)
                        RETURNING *
                        """,
                        (user_id, normalized, display, password_encoded, role),
                    )
                    row = cursor.fetchone()
                    self._audit(
                        cursor, actor_user_id, "user.created", "user", user_id,
                        {"username": normalized, "role": role},
                    )
        except Exception as exc:
            if getattr(exc, "sqlstate", None) == "23505":
                raise AuthenticationError("Username is already registered.") from None
            raise

        return self._user(row)

    def get_user_by_username(self, username: str) -> dict[str, Any] | None:
        normalized = normalize_username(username)
        with self.connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT * FROM nese_users WHERE username=%s", (normalized,))
                row = cursor.fetchone()
        return dict(row) if row else None

    def get_user(self, user_id: str) -> dict[str, Any] | None:
        with self.connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT * FROM nese_users WHERE id=%s", (user_id,))
                row = cursor.fetchone()
        return dict(row) if row else None

    def list_users(self, active_only: bool = False) -> list[dict[str, Any]]:
        query = "SELECT * FROM nese_users"
        if active_only:
            query += " WHERE is_active=TRUE"
        query += " ORDER BY username"
        with self.connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(query)
                rows = cursor.fetchall()
        return [self._user(row) for row in rows]

    def update_user(
        self,
        user_id: str,
        actor_user_id: str,
        role: str | None = None,
        is_active: bool | None = None,
        password: str | None = None,
        display_name: str | None = None,
    ) -> dict[str, Any]:
        if role is not None and (not isinstance(role, str) or role not in self.ROLES):
            raise AuthenticationError("Role must be admin, analyst or viewer.")
        if is_active is not None and not isinstance(is_active, bool):
            raise AuthenticationError("is_active must be a boolean.")
        if display_name is not None and (
            not isinstance(display_name, str) or not display_name.strip()
            or len(display_name.strip()) > 120
        ):
            raise AuthenticationError("Display name must contain 1-120 characters.")
        password_encoded = hash_password(validate_password(password)) if password is not None else None

        with self.connection() as connection:
            with connection.cursor() as cursor:
                # Serialize account-role changes so two concurrent requests cannot
                # demote/disable separate final administrators at the same time.
                cursor.execute("LOCK TABLE nese_users IN SHARE ROW EXCLUSIVE MODE")
                cursor.execute("SELECT * FROM nese_users WHERE id=%s FOR UPDATE", (user_id,))
                current = cursor.fetchone()
                if current is None:
                    raise AuthenticationError("User was not found.")
                new_role = role or current["role"]
                new_active = current["is_active"] if is_active is None else bool(is_active)

                if current["role"] == "admin" and current["is_active"] and (
                    new_role != "admin" or not new_active
                ):
                    cursor.execute(
                        "SELECT count(*) AS total FROM nese_users "
                        "WHERE role='admin' AND is_active=TRUE"
                    )
                    if cursor.fetchone()["total"] <= 1:
                        raise AuthenticationError(
                            "The last active administrator cannot be demoted or disabled."
                        )

                cursor.execute(
                    """
                    UPDATE nese_users
                       SET role=%s, is_active=%s,
                           display_name=COALESCE(%s,display_name),
                           password_hash=COALESCE(%s,password_hash),
                           updated_at=now()
                     WHERE id=%s
                    RETURNING *
                    """,
                    (
                        new_role, new_active,
                        display_name.strip() if display_name is not None else None,
                        password_encoded, user_id,
                    ),
                )
                row = cursor.fetchone()
                if role is not None or is_active is not None or password_encoded is not None:
                    cursor.execute("DELETE FROM nese_sessions WHERE user_id=%s", (user_id,))
                self._audit(
                    cursor, actor_user_id, "user.updated", "user", user_id,
                    {"role": new_role, "is_active": new_active,
                     "password_reset": password_encoded is not None},
                )

        return self._user(row)

    def create_session(
        self, user_id: str, session_token: str, csrf_token: str, lifetime_hours: int = 8
    ) -> None:
        with self.connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO nese_sessions(token_hash,user_id,csrf_hash,expires_at)
                    SELECT %s,%s,%s,now() + (%s * interval '1 hour')
                     WHERE EXISTS (
                        SELECT 1 FROM nese_users WHERE id=%s AND is_active=TRUE
                     )
                    """,
                    (token_hash(session_token), user_id, token_hash(csrf_token),
                     lifetime_hours, user_id),
                )
                if cursor.rowcount != 1:
                    raise AuthenticationError("Active user account was not found.")

    def session_user(self, session_token: str) -> dict[str, Any] | None:
        with self.connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT u.*, s.csrf_hash
                      FROM nese_sessions s
                      JOIN nese_users u ON u.id=s.user_id
                     WHERE s.token_hash=%s AND s.expires_at>now() AND u.is_active=TRUE
                    """,
                    (token_hash(session_token),),
                )
                row = cursor.fetchone()
                if row:
                    cursor.execute(
                        "UPDATE nese_sessions SET last_seen_at=now() WHERE token_hash=%s",
                        (token_hash(session_token),),
                    )
        return dict(row) if row else None

    def rotate_csrf(self, session_token: str, csrf_token: str) -> bool:
        with self.connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE nese_sessions SET csrf_hash=%s,last_seen_at=now()
                     WHERE token_hash=%s AND expires_at>now()
                       AND EXISTS (SELECT 1 FROM nese_users u
                                    WHERE u.id=nese_sessions.user_id AND u.is_active=TRUE)
                    """,
                    (token_hash(csrf_token), token_hash(session_token)),
                )
        return cursor.rowcount == 1

    def delete_session(self, session_token: str) -> None:
        with self.connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "DELETE FROM nese_sessions WHERE token_hash=%s",
                    (token_hash(session_token),),
                )

    def login_is_locked(self, limit_key: str) -> bool:
        with self.connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT locked_until > now() AS locked "
                    "FROM nese_login_limits WHERE limit_key=%s",
                    (limit_key,),
                )
                row = cursor.fetchone()
        return bool(row and row["locked"])

    def record_login_failure(self, limit_key: str) -> None:
        with self.connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO nese_login_limits(limit_key,failure_count,window_started_at)
                    VALUES (%s,1,now())
                    ON CONFLICT(limit_key) DO UPDATE SET
                      failure_count = CASE
                        WHEN nese_login_limits.window_started_at < now()-interval '15 minutes'
                        THEN 1 ELSE nese_login_limits.failure_count+1 END,
                      window_started_at = CASE
                        WHEN nese_login_limits.window_started_at < now()-interval '15 minutes'
                        THEN now() ELSE nese_login_limits.window_started_at END,
                      locked_until = CASE
                        WHEN (CASE
                          WHEN nese_login_limits.window_started_at < now()-interval '15 minutes'
                          THEN 1 ELSE nese_login_limits.failure_count+1 END) >= 8
                        THEN now()+interval '15 minutes' ELSE NULL END
                    """,
                    (limit_key,),
                )

    def clear_login_failures(self, limit_key: str) -> None:
        with self.connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute("DELETE FROM nese_login_limits WHERE limit_key=%s", (limit_key,))

    @staticmethod
    def _case(row: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "id": row["id"], "case_number": row["case_number"],
            "title": row["title"], "description": row["description"],
            "category": row["category"], "priority": row["priority"], "status": row["status"],
            "created_by": row["created_by"], "created_by_name": row.get("created_by_name"),
            "assigned_to": row["assigned_to"], "assigned_to_name": row.get("assigned_to_name"),
            "created_at": row["created_at"].isoformat(),
            "updated_at": row["updated_at"].isoformat(),
            "closed_at": row["closed_at"].isoformat() if row["closed_at"] else None,
        }

    def list_cases(
        self, query: str = "", status: str = "", priority: str = "", limit: int = 100
    ) -> list[dict[str, Any]]:
        if status and status not in self.CASE_STATUSES:
            raise AuthenticationError("Invalid case status.")
        if priority and priority not in self.CASE_PRIORITIES:
            raise AuthenticationError("Invalid case priority.")
        limit = max(1, min(int(limit), 200))
        search = query.strip()
        with self.connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT c.*, creator.display_name AS created_by_name,
                           assignee.display_name AS assigned_to_name
                      FROM investigation_cases c
                      JOIN nese_users creator ON creator.id=c.created_by
                      LEFT JOIN nese_users assignee ON assignee.id=c.assigned_to
                     WHERE (%s='' OR c.case_number ILIKE %s OR c.title ILIKE %s OR c.description ILIKE %s)
                       AND (%s='' OR c.status=%s)
                       AND (%s='' OR c.priority=%s)
                     ORDER BY CASE c.priority WHEN 'critical' THEN 0 WHEN 'high' THEN 1
                              WHEN 'medium' THEN 2 ELSE 3 END, c.updated_at DESC
                     LIMIT %s
                    """,
                    (search, f"%{search}%", f"%{search}%", f"%{search}%",
                     status, status, priority, priority, limit),
                )
                rows = cursor.fetchall()
        return [self._case(row) for row in rows]

    def get_case(self, case_id: str) -> dict[str, Any] | None:
        with self.connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT c.*, creator.display_name AS created_by_name,
                           assignee.display_name AS assigned_to_name
                      FROM investigation_cases c
                      JOIN nese_users creator ON creator.id=c.created_by
                      LEFT JOIN nese_users assignee ON assignee.id=c.assigned_to
                     WHERE c.id=%s OR c.case_number=%s
                    """,
                    (case_id, case_id),
                )
                row = cursor.fetchone()
                if row is None:
                    return None
                result = self._case(row)
                cursor.execute(
                    """
                    SELECT e.id,e.entry_type,e.content,e.created_at,
                           u.id AS author_id,u.display_name AS author_name
                      FROM investigation_case_entries e
                      JOIN nese_users u ON u.id=e.author_id
                     WHERE e.case_id=%s ORDER BY e.created_at,e.id
                    """,
                    (row["id"],),
                )
                result["entries"] = [
                    {
                        "id": entry["id"], "entry_type": entry["entry_type"],
                        "content": entry["content"],
                        "created_at": entry["created_at"].isoformat(),
                        "author_id": entry["author_id"], "author_name": entry["author_name"],
                    }
                    for entry in cursor.fetchall()
                ]
        return result

    @staticmethod
    def _entry(cursor: Any, case_id: str, author_id: str, entry_type: str, content: str) -> None:
        cursor.execute(
            """
            INSERT INTO investigation_case_entries(id,case_id,author_id,entry_type,content)
            VALUES (%s,%s,%s,%s,%s)
            """,
            (str(uuid.uuid4()), case_id, author_id, entry_type, content),
        )

    def create_case(
        self,
        title: str,
        description: str,
        category: str,
        priority: str,
        actor_user_id: str,
        assigned_to: str | None = None,
    ) -> dict[str, Any]:
        if not isinstance(title, str):
            raise AuthenticationError("Case title must be text.")
        if not isinstance(description, str):
            raise AuthenticationError("Case description must be text.")
        if assigned_to is not None and (
            not isinstance(assigned_to, str) or not assigned_to
        ):
            raise AuthenticationError("Case assignee must be a valid user ID.")
        title = title.strip()
        description = description.strip()
        if not title or len(title) > 180:
            raise AuthenticationError("Case title must contain 1-180 characters.")
        if len(description) > 10_000:
            raise AuthenticationError("Case description must be at most 10,000 characters.")
        if not isinstance(category, str) or category not in self.CASE_CATEGORIES:
            raise AuthenticationError("Invalid investigation category.")
        if not isinstance(priority, str) or priority not in self.CASE_PRIORITIES:
            raise AuthenticationError("Invalid case priority.")

        case_id = str(uuid.uuid4())
        case_number = f"NESE-{datetime.now(timezone.utc):%Y%m%d}-{uuid.uuid4().hex[:8].upper()}"
        with self.connection() as connection:
            with connection.cursor() as cursor:
                if assigned_to:
                    cursor.execute(
                        "SELECT 1 FROM nese_users WHERE id=%s AND is_active=TRUE AND role IN ('admin','analyst')",
                        (assigned_to,),
                    )
                    if cursor.fetchone() is None:
                        raise AuthenticationError("Assignee must be an active administrator or analyst.")
                cursor.execute(
                    """
                    INSERT INTO investigation_cases(
                        id,case_number,title,description,category,priority,status,created_by,assigned_to
                    ) VALUES (%s,%s,%s,%s,%s,%s,'open',%s,%s)
                    """,
                    (case_id, case_number, title, description, category, priority,
                     actor_user_id, assigned_to),
                )
                self._entry(cursor, case_id, actor_user_id, "created", f"Case created: {title}")
                self._audit(cursor, actor_user_id, "case.created", "case", case_id,
                            {"case_number": case_number, "priority": priority})
        result = self.get_case(case_id)
        assert result is not None
        return result

    def update_case(
        self, case_id: str, actor_user_id: str, changes: Mapping[str, Any]
    ) -> dict[str, Any]:
        allowed = {"title", "description", "category", "priority", "status", "assigned_to"}
        if not changes or set(changes) - allowed:
            raise AuthenticationError("No valid case fields were supplied.")
        with self.connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT * FROM investigation_cases WHERE id=%s FOR UPDATE", (case_id,)
                )
                current = cursor.fetchone()
                if current is None:
                    raise AuthenticationError("Investigation case was not found.")

                title = changes.get("title", current["title"])
                description = changes.get("description", current["description"])
                category = changes.get("category", current["category"])
                priority = changes.get("priority", current["priority"])
                status = changes.get("status", current["status"])
                assigned_to = changes.get("assigned_to", current["assigned_to"])

                if not isinstance(title, str) or not title.strip() or len(title.strip()) > 180:
                    raise AuthenticationError("Case title must contain 1-180 characters.")
                if not isinstance(description, str) or len(description) > 10_000:
                    raise AuthenticationError("Case description must be at most 10,000 characters.")
                if not isinstance(category, str) or category not in self.CASE_CATEGORIES:
                    raise AuthenticationError("Invalid investigation category.")
                if not isinstance(priority, str) or priority not in self.CASE_PRIORITIES:
                    raise AuthenticationError("Invalid case priority.")
                if not isinstance(status, str) or status not in self.CASE_STATUSES:
                    raise AuthenticationError("Invalid case status.")
                if assigned_to is not None and not isinstance(assigned_to, str):
                    raise AuthenticationError("Case assignee must be a valid user ID.")
                if assigned_to is not None:
                    cursor.execute(
                        "SELECT 1 FROM nese_users WHERE id=%s AND is_active=TRUE AND role IN ('admin','analyst')",
                        (assigned_to,),
                    )
                    if cursor.fetchone() is None:
                        raise AuthenticationError("Assignee must be an active administrator or analyst.")

                cursor.execute(
                    """
                    UPDATE investigation_cases
                       SET title=%s,description=%s,category=%s,priority=%s,status=%s,
                           assigned_to=%s,updated_at=now(),
                           closed_at=CASE WHEN %s='closed' THEN COALESCE(closed_at,now()) ELSE NULL END
                     WHERE id=%s
                    """,
                    (title.strip(), description.strip(), category, priority, status,
                     assigned_to, status, case_id),
                )
                if status != current["status"]:
                    self._entry(cursor, case_id, actor_user_id, "status_change",
                                f"Status changed from {current['status']} to {status}.")
                if assigned_to != current["assigned_to"]:
                    self._entry(cursor, case_id, actor_user_id, "assignment", "Case assignment changed.")
                self._entry(cursor, case_id, actor_user_id, "updated", "Case details updated.")
                self._audit(cursor, actor_user_id, "case.updated", "case", case_id,
                            {"status": status, "priority": priority})

        result = self.get_case(case_id)
        assert result is not None
        return result

    def add_case_entry(self, case_id: str, actor_user_id: str, content: str) -> dict[str, Any]:
        if not isinstance(content, str) or not content.strip() or len(content) > 10_000:
            raise AuthenticationError("Case note must contain 1-10,000 characters.")
        with self.connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT status FROM investigation_cases WHERE id=%s FOR UPDATE",
                    (case_id,),
                )
                current = cursor.fetchone()
                if current is None:
                    raise AuthenticationError("Investigation case was not found.")
                if current["status"] == "closed":
                    raise AuthenticationError("Closed cases cannot accept new notes.")
                self._entry(cursor, case_id, actor_user_id, "note", content.strip())
                cursor.execute(
                    "UPDATE investigation_cases SET updated_at=now() WHERE id=%s",
                    (case_id,),
                )
                self._audit(cursor, actor_user_id, "case.note_added", "case", case_id, {})
        result = self.get_case(case_id)
        assert result is not None
        return result

    def delete_case(self, case_id: str, actor_user_id: str) -> None:
        with self.connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT case_number FROM investigation_cases WHERE id=%s FOR UPDATE",
                    (case_id,),
                )
                row = cursor.fetchone()
                if row is None:
                    raise AuthenticationError("Investigation case was not found.")
                self._audit(
                    cursor, actor_user_id, "case.deleted", "case", case_id,
                    {"case_number": row["case_number"]},
                )
                cursor.execute("DELETE FROM investigation_cases WHERE id=%s", (case_id,))

    def list_audit_events(self, limit: int = 100) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 200))
        with self.connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT e.id,e.actor_user_id,u.username AS actor_username,
                           e.action,e.entity_type,e.entity_id,e.detail,e.occurred_at
                      FROM nese_audit_events e
                      LEFT JOIN nese_users u ON u.id=e.actor_user_id
                     ORDER BY e.id DESC
                     LIMIT %s
                    """,
                    (limit,),
                )
                rows = cursor.fetchall()
        return [
            {
                "id": row["id"],
                "actor_user_id": row["actor_user_id"],
                "actor_username": row["actor_username"],
                "action": row["action"],
                "entity_type": row["entity_type"],
                "entity_id": row["entity_id"],
                "detail": row["detail"],
                "occurred_at": row["occurred_at"].isoformat(),
            }
            for row in rows
        ]
