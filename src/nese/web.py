"""Authenticated dashboard and JSON API for NESE."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import sqlite3
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

from . import __version__
from .auth import (
    AuthenticationError,
    new_token,
    normalize_username,
    token_hash,
    verify_password,
    verify_unknown_user,
)
from .engine import simulate
from .errors import ScenarioError
from .jsonutil import loads_strict
from .models import Scenario
from .postgres import PostgresStore
from .storage import RecordNotFound, SQLiteStore

MAX_REQUEST_BYTES = 1_000_000
SESSION_COOKIE = "nese_session"
SESSION_HOURS = 8
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/assets/app.css": ("app.css", "text/css; charset=utf-8"),
    "/assets/app.js": ("app.js", "text/javascript; charset=utf-8"),
}
COMPARISON_METRICS = (
    ("demand_mwh", "Demand", "MWh"),
    ("served_energy_mwh", "Served energy", "MWh"),
    ("unserved_energy_mwh", "Unserved energy", "MWh"),
    ("reliability_pct", "Reliability", "%"),
    ("renewable_share_of_served_load_pct", "Renewable share", "%"),
    ("grid_share_of_served_load_pct", "Grid share", "%"),
    ("operating_cost", "Operating cost", "scenario currency"),
    ("emissions_t", "Operational emissions", "t"),
    ("peak_unserved_mw", "Peak unmet demand", "MW"),
    ("renewable_curtailment_pct", "Renewable curtailment", "%"),
)


class RequestError(Exception):
    """An HTTP error that is safe to return to an API client."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


def _asset(name: str) -> bytes:
    return files("nese").joinpath("web", name).read_bytes()


def _json_bytes(payload: Any) -> bytes:
    return (json.dumps(payload, indent=2, allow_nan=False) + "\n").encode("utf-8")


def _scenario_envelope(payload: Any) -> tuple[dict[str, Any], str, str]:
    if not isinstance(payload, dict) or "scenario" not in payload:
        raise RequestError(400, "Expected an object containing a scenario field.")
    document = payload["scenario"]
    scenario = Scenario.from_mapping(document)
    name = payload.get("name", scenario.name)
    description = payload.get("description", "")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 120:
        raise RequestError(400, "Scenario name must contain 1 to 120 characters.")
    if not isinstance(description, str) or len(description) > 500:
        raise RequestError(400, "Scenario description must be at most 500 characters.")
    return dict(document), name.strip(), description.strip()


def _public_user(user: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": user["id"],
        "username": user["username"],
        "display_name": user["display_name"],
        "role": user["role"],
        "is_active": user["is_active"],
    }


class NeseRequestHandler(BaseHTTPRequestHandler):
    """Same-origin HTTP handler with fail-closed authentication and RBAC."""

    server_version = f"NESE/{__version__}"
    sys_version = ""

    @property
    def store(self) -> SQLiteStore:
        return self.server.store  # type: ignore[attr-defined,no-any-return]

    @property
    def identity_store(self) -> PostgresStore | None:
        return self.server.identity_store  # type: ignore[attr-defined,no-any-return]

    def log_message(self, format: str, *args: Any) -> None:
        # Never log credentials, cookies, case notes or scenario request bodies.
        super().log_message(format, *args)

    def _send(
        self,
        status: int,
        body: bytes,
        content_type: str,
        *,
        no_store: bool = False,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; connect-src 'self'; object-src 'none'; "
            "base-uri 'none'; frame-ancestors 'none'",
        )
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header("Cache-Control", "no-store" if no_store else "no-cache")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            return

    def _send_json(
        self, status: int, payload: Any, headers: dict[str, str] | None = None
    ) -> None:
        self._send(
            status,
            _json_bytes(payload),
            "application/json; charset=utf-8",
            no_store=True,
            headers=headers,
        )

    def _send_error_json(self, status: int, message: str) -> None:
        self._send_json(status, {"error": message})

    def _read_json_body(self, allow_empty: bool = False) -> Any:
        raw_length = self.headers.get("Content-Length")
        if raw_length is None and allow_empty:
            return {}
        media_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        if media_type != "application/json":
            raise RequestError(415, "Content-Type must be application/json.")
        if self.headers.get("Transfer-Encoding"):
            raise RequestError(400, "Transfer-Encoding is not supported; send Content-Length.")
        try:
            length = int(raw_length) if raw_length is not None else -1
        except ValueError:
            length = -1
        if length == 0 and allow_empty:
            return {}
        if length <= 0:
            raise RequestError(400, "A valid positive Content-Length header is required.")
        if length > MAX_REQUEST_BYTES:
            raise RequestError(413, "Request exceeds the 1 MB limit.")
        try:
            raw_body = self.rfile.read(length)
            if len(raw_body) != length:
                raise RequestError(400, "Request body ended before Content-Length bytes arrived.")
            return loads_strict(raw_body.decode("utf-8"))
        except UnicodeDecodeError:
            raise RequestError(400, "Request must be valid UTF-8 JSON.") from None
        except json.JSONDecodeError as exc:
            raise RequestError(
                400,
                f"Invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}",
            ) from None

    @staticmethod
    def _limit(query: dict[str, list[str]], default: int = 50) -> int:
        try:
            value = int(query.get("limit", [str(default)])[0])
        except (TypeError, ValueError):
            raise RequestError(400, "limit must be an integer.") from None
        return max(1, min(value, 200))

    def _session_token(self) -> str | None:
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
        except Exception:
            return None
        morsel = cookie.get(SESSION_COOKIE)
        return morsel.value if morsel else None

    def _identity_user(self) -> dict[str, Any]:
        if not self.server.require_auth:  # type: ignore[attr-defined]
            return {
                "id": "test-user",
                "username": "test-user",
                "display_name": "Test User",
                "role": "admin",
                "is_active": True,
                "csrf_hash": token_hash("test-csrf"),
            }
        if self.identity_store is None:
            raise RequestError(503, "Named-user authentication is not configured. Configure PostgreSQL.")
        session_token = self._session_token()
        if not session_token:
            raise RequestError(401, "Authentication is required.")
        user = self.identity_store.session_user(session_token)
        if user is None:
            raise RequestError(401, "Session is invalid or expired. Sign in again.")
        return user

    def _require_user(
        self,
        roles: set[str] | None = None,
        *,
        csrf: bool = False,
    ) -> dict[str, Any]:
        user = self._identity_user()
        if roles and user["role"] not in roles:
            raise RequestError(403, "Your account role does not permit this action.")
        if csrf and self.server.require_auth:  # type: ignore[attr-defined]
            supplied = self.headers.get("X-CSRF-Token", "")
            if not supplied or not hmac.compare_digest(token_hash(supplied), user["csrf_hash"]):
                raise RequestError(403, "CSRF validation failed. Refresh the page and try again.")
            self._validate_same_origin()
        return user

    def _session_cookie(self, token: str, *, clear: bool = False) -> str:
        secure = os.environ.get("NESE_COOKIE_SECURE", "false").strip().lower() in {
            "1", "true", "yes", "on"
        }
        parts = [
            f"{SESSION_COOKIE}={'' if clear else token}",
            "Path=/",
            "HttpOnly",
            "SameSite=Lax",
        ]
        if secure:
            parts.append("Secure")
        parts.append("Max-Age=0" if clear else f"Max-Age={SESSION_HOURS * 3600}")
        return "; ".join(parts)

    def _validate_same_origin(self) -> None:
        origin = self.headers.get("Origin")
        host = self.headers.get("Host")
        if origin and host and urlsplit(origin).netloc.lower() != host.lower():
            raise RequestError(403, "Cross-origin requests are not allowed.")
        fetch_site = self.headers.get("Sec-Fetch-Site", "").lower()
        if fetch_site == "cross-site":
            raise RequestError(403, "Cross-origin requests are not allowed.")

    def _login(self) -> None:
        self._validate_same_origin()
        if self.identity_store is None:
            raise RequestError(503, "PostgreSQL authentication storage is not configured.")
        payload = self._read_json_body()
        if not isinstance(payload, dict):
            raise RequestError(400, "Login payload must be an object.")
        username_raw = payload.get("username", "")
        password = payload.get("password", "")
        if not isinstance(password, str) or len(password) > 256:
            raise RequestError(401, "Username or password is incorrect.")
        normalized = username_raw.strip().lower() if isinstance(username_raw, str) else ""
        client_ip = self.client_address[0] if self.client_address else "unknown"
        limit_key = hashlib.sha256(f"{normalized[:100]}|{client_ip}".encode("utf-8")).hexdigest()

        if self.identity_store.login_is_locked(limit_key):
            raise RequestError(429, "Too many failed attempts. Try again in 15 minutes.")

        try:
            username = normalize_username(username_raw)
            record = self.identity_store.get_user_by_username(username)
        except AuthenticationError:
            record = None

        password_ok = verify_password(password, record.get("password_hash")) if record else False
        if record is None:
            verify_unknown_user(password)

        if not record or not record["is_active"] or not password_ok:
            self.identity_store.record_login_failure(limit_key)
            raise RequestError(401, "Username or password is incorrect.")

        self.identity_store.clear_login_failures(limit_key)
        session_token = new_token()
        csrf_token = new_token()
        self.identity_store.create_session(
            record["id"], session_token, csrf_token, SESSION_HOURS
        )
        self._send_json(
            200,
            {"user": _public_user(record), "csrf_token": csrf_token, "expires_in": SESSION_HOURS * 3600},
            {"Set-Cookie": self._session_cookie(session_token)},
        )

    def do_GET(self) -> None:
        parsed = urlsplit(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        if path in ASSETS:
            name, content_type = ASSETS[path]
            self._send(200, _asset(name), content_type)
            return

        if path == "/api/health":
            try:
                auth_health = self.identity_store.health() if self.identity_store else {
                    "status": "not_configured", "engine": "postgresql"
                }
                self._send_json(200, {
                    "status": "ok" if auth_health["status"] == "ok" else "degraded",
                    "version": __version__,
                    "storage": self.store.health(),
                    "identity": auth_health,
                })
            except Exception:
                self._send_json(503, {
                    "status": "unhealthy",
                    "version": __version__,
                    "storage": self.store.health(),
                    "identity": {"status": "unavailable"},
                })
            return

        try:
            if path == "/api/auth/me":
                user = self._require_user()
                if self.server.require_auth:  # type: ignore[attr-defined]
                    session_token = self._session_token()
                    csrf_token = new_token()
                    if not session_token or not self.identity_store.rotate_csrf(session_token, csrf_token):
                        raise RequestError(401, "Session expired. Sign in again.")
                else:
                    csrf_token = "test-csrf"
                self._send_json(200, {"user": _public_user(user), "csrf_token": csrf_token})
                return

            user = self._require_user()
            if path == "/api/demo":
                body = files("nese").joinpath("data", "base_case.json").read_bytes()
                self._send(200, body, "application/json; charset=utf-8", no_store=True)
                return
            if path == "/api/scenarios":
                items = self.store.list_scenarios(query.get("q", [""])[0], self._limit(query))
                self._send_json(200, {"items": items})
                return
            if path == "/api/runs":
                items = self.store.list_runs(query.get("q", [""])[0], self._limit(query))
                self._send_json(200, {"items": items})
                return
            if path == "/api/audit":
                if user["role"] != "admin":
                    raise RequestError(403, "Administrator role is required.")
                self._send_json(200, {"items": self.store.list_audit_events(self._limit(query, 100))})
                return
            if path == "/api/admin/users":
                self._require_user({"admin"})
                self._send_json(200, {"items": self.identity_store.list_users()})
                return
            if path == "/api/admin/assignable-users":
                self._require_user({"admin"})
                users = self.identity_store.list_users(active_only=True)
                assignable = [item for item in users if item["role"] in {"admin", "analyst"}]
                self._send_json(200, {"items": assignable})
                return
            if path == "/api/admin/audit":
                self._require_user({"admin"})
                self._send_json(
                    200,
                    {"items": self.identity_store.list_audit_events(self._limit(query, 100))},
                )
                return
            if path == "/api/cases":
                self._send_json(200, {"items": self.identity_store.list_cases(
                    query.get("q", [""])[0],
                    query.get("status", [""])[0],
                    query.get("priority", [""])[0],
                    self._limit(query, 100),
                )})
                return

            parts = [unquote(part) for part in path.strip("/").split("/")]
            if len(parts) == 3 and parts[:2] == ["api", "scenarios"]:
                record = self.store.get_scenario(parts[2])
                if record is None:
                    raise RequestError(404, "Saved scenario was not found.")
                self._send_json(200, record)
                return
            if len(parts) == 3 and parts[:2] == ["api", "runs"]:
                record = self.store.get_run(parts[2])
                if record is None:
                    raise RequestError(404, "Simulation run was not found.")
                self._send_json(200, record)
                return
            if len(parts) == 3 and parts[:2] == ["api", "cases"]:
                record = self.identity_store.get_case(parts[2])
                if record is None:
                    raise RequestError(404, "Investigation case was not found.")
                self._send_json(200, record)
                return
            self._send_error_json(404, "Resource not found.")
        except RequestError as exc:
            self._send_error_json(exc.status, exc.message)
        except (AuthenticationError, RecordNotFound) as exc:
            self._send_error_json(400, str(exc))
        except (OSError, sqlite3.Error):
            self._send_error_json(500, "The requested resource could not be loaded.")
        except Exception:
            self.log_error("Unhandled error while serving GET %s", path)
            self._send_error_json(503, "A required data service is unavailable.")

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        if path == "/api/auth/login":
            try:
                self._login()
            except RequestError as exc:
                self._send_error_json(exc.status, exc.message)
            except Exception:
                self.log_error("Login service failure")
                self._send_error_json(503, "Authentication service is unavailable.")
            return

        if path not in {
            "/api/auth/logout", "/api/scenarios", "/api/simulate",
            "/api/compare", "/api/cases",
        } and not path.startswith("/api/cases/") and path != "/api/admin/users":
            self._send_error_json(404, "Resource not found.")
            return

        try:
            user = self._require_user(csrf=True)
            payload = self._read_json_body(allow_empty=path == "/api/auth/logout")

            if path == "/api/auth/logout":
                session_token = self._session_token()
                if session_token and self.identity_store:
                    self.identity_store.delete_session(session_token)
                self._send_json(200, {"logged_out": True}, {"Set-Cookie": self._session_cookie("", clear=True)})
                return

            if path == "/api/admin/users":
                self._require_user({"admin"})
                if not isinstance(payload, dict):
                    raise RequestError(400, "User payload must be an object.")
                record = self.identity_store.create_user(
                    payload.get("username", ""),
                    payload.get("display_name", ""),
                    payload.get("password", ""),
                    payload.get("role", "viewer"),
                    actor_user_id=user["id"],
                )
                self._send_json(201, record)
                return

            if path == "/api/scenarios":
                self._require_user({"admin", "analyst"})
                document, name, description = _scenario_envelope(payload)
                record = self.store.save_scenario(name, description, document)
                self._send_json(201, record)
                return
            if path == "/api/simulate":
                self._require_user({"admin", "analyst"})
                scenario = Scenario.from_mapping(payload)
                result = simulate(scenario)
                run = self.store.create_run(
                    scenario.name, dict(payload), result.to_dict(),
                    scenario_id=self.headers.get("X-NESE-Scenario-Id") or None,
                )
                response = result.to_dict()
                response["run_id"] = run["id"]
                response["run_created_at"] = run["created_at"]
                self._send_json(200, response)
                return
            if path == "/api/compare":
                run_ids = payload.get("run_ids") if isinstance(payload, dict) else None
                if (
                    not isinstance(run_ids, list) or len(run_ids) != 2
                    or not all(isinstance(value, str) and value for value in run_ids)
                    or run_ids[0] == run_ids[1]
                ):
                    raise RequestError(400, "Provide exactly two different run_ids.")
                records = [self.store.get_run(record_id) for record_id in run_ids]
                if any(record is None for record in records):
                    raise RequestError(404, "One or both simulation runs were not found.")
                first, second = records
                metrics = []
                for key, label, unit in COMPARISON_METRICS:
                    left = float(first["result"]["summary"].get(key, 0.0))
                    right = float(second["result"]["summary"].get(key, 0.0))
                    metrics.append({
                        "key": key, "label": label, "unit": unit,
                        "first": left, "second": right, "delta": right - left,
                    })
                self._send_json(200, {
                    "runs": [
                        {"id": item["id"], "scenario_name": item["scenario_name"],
                         "created_at": item["created_at"]}
                        for item in records
                    ],
                    "metrics": metrics,
                })
                return

            parts = [unquote(part) for part in path.strip("/").split("/")]
            if len(parts) == 3 and parts[:2] == ["api", "cases"]:
                self._require_user({"admin", "analyst"})
                if not isinstance(payload, dict):
                    raise RequestError(400, "Case payload must be an object.")
                if user["role"] == "admin":
                    assigned = payload.get("assigned_to")
                else:
                    if payload.get("assigned_to") not in (None, user["id"]):
                        raise RequestError(403, "Analysts may assign new cases only to themselves.")
                    assigned = user["id"]
                record = self.identity_store.create_case(
                    payload.get("title", ""),
                    payload.get("description", ""),
                    payload.get("category", "other"),
                    payload.get("priority", "medium"),
                    user["id"],
                    assigned,
                )
                self._send_json(201, record)
                return

            if len(parts) == 4 and parts[:2] == ["api", "cases"] and parts[3] == "entries":
                self._require_user({"admin", "analyst"})
                record = self.identity_store.get_case(parts[2])
                if record is None:
                    raise RequestError(404, "Investigation case was not found.")
                if user["role"] == "analyst" and user["id"] not in {
                    record["created_by"], record["assigned_to"]
                }:
                    raise RequestError(403, "Analysts can add notes only to cases they own or are assigned.")
                if not isinstance(payload, dict):
                    raise RequestError(400, "Case note payload must be an object.")
                updated = self.identity_store.add_case_entry(parts[2], user["id"], payload.get("content", ""))
                self._send_json(201, updated)
                return

            self._send_error_json(404, "Resource not found.")
        except RequestError as exc:
            self._send_error_json(exc.status, exc.message)
        except ScenarioError as exc:
            self._send_error_json(400, str(exc))
        except AuthenticationError as exc:
            status = 404 if "not found" in str(exc).lower() else 400
            self._send_error_json(status, str(exc))
        except RecordNotFound as exc:
            self._send_error_json(404, str(exc))
        except ValueError as exc:
            self._send_error_json(400, str(exc))
        except (sqlite3.Error, OSError):
            self._send_error_json(500, "The request could not be stored.")
        except Exception:
            self.log_error("Unhandled error while serving POST %s", path)
            self._send_error_json(503, "A required data service is unavailable.")

    def do_PUT(self) -> None:
        self._update_scenario()

    def _update_scenario(self) -> None:
        parts = [unquote(part) for part in urlsplit(self.path).path.strip("/").split("/")]
        try:
            self._require_user({"admin", "analyst"}, csrf=True)
            if len(parts) != 3 or parts[:2] != ["api", "scenarios"]:
                self._send_error_json(404, "Resource not found.")
                return
            document, name, description = _scenario_envelope(self._read_json_body())
            record = self.store.update_scenario(parts[2], name, description, document)
            self._send_json(200, record)
        except RequestError as exc:
            self._send_error_json(exc.status, exc.message)
        except ScenarioError as exc:
            self._send_error_json(400, str(exc))
        except RecordNotFound as exc:
            self._send_error_json(404, str(exc))
        except ValueError as exc:
            self._send_error_json(400, str(exc))
        except Exception:
            self.log_error("Unhandled error while serving PUT")
            self._send_error_json(503, "A required data service is unavailable.")

    def do_PATCH(self) -> None:
        path = urlsplit(self.path).path
        parts = [unquote(part) for part in path.strip("/").split("/")]
        try:
            user = self._require_user(csrf=True)
            payload = self._read_json_body()
            if not isinstance(payload, dict):
                raise RequestError(400, "Update payload must be an object.")
            if len(parts) == 3 and parts[:2] == ["api", "admin"] and parts[2] == "users":
                raise RequestError(404, "Resource not found.")
            if len(parts) == 4 and parts[:2] == ["api", "admin"] and parts[2] == "users":
                self._require_user({"admin"})
                if not isinstance(payload, dict):
                    raise RequestError(400, "User update payload must be an object.")
                allowed = {"role", "is_active", "password", "display_name"}
                if set(payload) - allowed:
                    raise RequestError(400, "Unsupported user update fields.")
                record = self.identity_store.update_user(
                    parts[3], user["id"],
                    role=payload.get("role"),
                    is_active=payload.get("is_active"),
                    password=payload.get("password"),
                    display_name=payload.get("display_name"),
                )
                self._send_json(200, record)
                return
            if len(parts) == 3 and parts[:2] == ["api", "cases"]:
                record = self.identity_store.get_case(parts[2])
                if record is None:
                    raise RequestError(404, "Investigation case was not found.")
                if user["role"] == "viewer":
                    raise RequestError(403, "Viewer accounts have read-only case access.")
                if user["role"] == "analyst":
                    if user["id"] not in {record["created_by"], record["assigned_to"]}:
                        raise RequestError(403, "Analysts may update only cases they own or are assigned.")
                    if "assigned_to" in payload:
                        raise RequestError(403, "Only administrators may reassign cases.")
                if not isinstance(payload, dict):
                    raise RequestError(400, "Case update payload must be an object.")
                updated = self.identity_store.update_case(parts[2], user["id"], payload)
                self._send_json(200, updated)
                return
            self._send_error_json(404, "Resource not found.")
        except RequestError as exc:
            self._send_error_json(exc.status, exc.message)
        except AuthenticationError as exc:
            status = 404 if "not found" in str(exc).lower() else 400
            self._send_error_json(status, str(exc))
        except Exception:
            self.log_error("Unhandled error while serving PATCH %s", path)
            self._send_error_json(503, "A required data service is unavailable.")

    def do_DELETE(self) -> None:
        path = urlsplit(self.path).path
        parts = [unquote(part) for part in path.strip("/").split("/")]
        try:
            user = self._require_user(csrf=True)
            if len(parts) == 3 and parts[:2] == ["api", "scenarios"]:
                self._require_user({"admin", "analyst"})
                self.store.delete_scenario(parts[2])
                self._send_json(200, {"deleted": True, "id": parts[2]})
                return
            if len(parts) != 3 or parts[:2] != ["api", "cases"]:
                self._send_error_json(404, "Resource not found.")
                return
            self._require_user({"admin"})
            self.identity_store.delete_case(parts[2], user["id"])
            self._send_json(200, {"deleted": True, "id": parts[2]})
        except RequestError as exc:
            self._send_error_json(exc.status, exc.message)
        except AuthenticationError as exc:
            self._send_error_json(404 if "not found" in str(exc).lower() else 400, str(exc))
        except Exception:
            self.log_error("Unhandled error while serving DELETE %s", path)
            self._send_error_json(503, "A required data service is unavailable.")


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def create_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    database_path: str | None = None,
    *,
    identity_store: PostgresStore | None = None,
    require_auth: bool = True,
) -> ReusableThreadingHTTPServer:
    """Create the dashboard; auth is fail-closed unless explicitly disabled by tests."""
    if not isinstance(host, str) or not host.strip():
        raise ValueError("host must be a non-empty string")
    if isinstance(port, bool) or not isinstance(port, int) or not 0 <= port <= 65535:
        raise ValueError("port must be an integer between 0 and 65535")

    server = ReusableThreadingHTTPServer((host, port), NeseRequestHandler)
    try:
        server.store = SQLiteStore(database_path)  # type: ignore[attr-defined]
        if identity_store is not None:
            server.identity_store = identity_store  # type: ignore[attr-defined]
        elif os.environ.get("NESE_POSTGRES_PASSWORD"):
            server.identity_store = PostgresStore()  # type: ignore[attr-defined]
        else:
            server.identity_store = None  # type: ignore[attr-defined]
        server.require_auth = require_auth  # type: ignore[attr-defined]
    except Exception:
        server.server_close()
        raise
    return server


def serve(
    host: str = "127.0.0.1",
    port: int = 8765,
    database_path: str | None = None,
) -> None:
    """Run the authenticated dashboard until interrupted."""
    server = create_server(host, port, database_path)
    bind_host, actual_port = server.server_address[:2]
    print(f"NESE dashboard is available at http://{bind_host}:{actual_port}")
    if server.identity_store is None:  # type: ignore[attr-defined]
        print("Authentication is fail-closed until NESE PostgreSQL settings are configured.")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping NESE dashboard.")
    finally:
        server.server_close()
