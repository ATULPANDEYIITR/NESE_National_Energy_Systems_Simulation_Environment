"""Same-origin dashboard and JSON API for NESE."""

from __future__ import annotations

import json
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from typing import Any
from urllib.parse import parse_qs, urlsplit

from . import __version__
from .engine import simulate
from .errors import ScenarioError
from .jsonutil import loads_strict
from .models import Scenario
from .storage import RecordNotFound, SQLiteStore

MAX_REQUEST_BYTES = 1_000_000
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
POST_ROUTES = {"/api/scenarios", "/api/simulate", "/api/compare"}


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


class NeseRequestHandler(BaseHTTPRequestHandler):
    """Bounded request handler; persistence is supplied by the server instance."""

    server_version = f"NESE/{__version__}"
    sys_version = ""

    @property
    def store(self) -> SQLiteStore:
        return self.server.store  # type: ignore[attr-defined,no-any-return]

    def log_message(self, format: str, *args: Any) -> None:
        # Access metadata is logged; request bodies are never included.
        super().log_message(format, *args)

    def _send(
        self,
        status: int,
        body: bytes,
        content_type: str,
        *,
        no_store: bool = False,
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
        self.end_headers()

        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            # The client may close its connection while a response is being sent.
            return

    def _send_json(self, status: int, payload: Any) -> None:
        self._send(
            status,
            _json_bytes(payload),
            "application/json; charset=utf-8",
            no_store=True,
        )

    def _send_error_json(self, status: int, message: str) -> None:
        self._send_json(status, {"error": message})

    def _read_json_body(self) -> Any:
        media_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        if media_type != "application/json":
            raise RequestError(415, "Content-Type must be application/json.")

        if self.headers.get("Transfer-Encoding"):
            raise RequestError(400, "Transfer-Encoding is not supported; send Content-Length.")

        raw_length = self.headers.get("Content-Length")
        try:
            length = int(raw_length) if raw_length is not None else -1
        except ValueError:
            length = -1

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
        return max(1, min(value, 100))

    def do_GET(self) -> None:
        parsed = urlsplit(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        try:
            if path == "/api/health":
                self._send_json(
                    200,
                    {
                        "status": "ok",
                        "version": __version__,
                        "storage": self.store.health(),
                    },
                )
                return

            if path == "/api/demo":
                body = files("nese").joinpath("data", "base_case.json").read_bytes()
                self._send(
                    200,
                    body,
                    "application/json; charset=utf-8",
                    no_store=True,
                )
                return

            if path == "/api/scenarios":
                items = self.store.list_scenarios(
                    query.get("q", [""])[0],
                    self._limit(query),
                )
                self._send_json(200, {"items": items})
                return

            if path == "/api/runs":
                items = self.store.list_runs(
                    query.get("q", [""])[0],
                    self._limit(query),
                )
                self._send_json(200, {"items": items})
                return

            if path == "/api/audit":
                self._send_json(
                    200,
                    {"items": self.store.list_audit_events(self._limit(query, 100))},
                )
                return

            parts = path.strip("/").split("/")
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

            if path in ASSETS:
                name, content_type = ASSETS[path]
                self._send(200, _asset(name), content_type)
                return

            self._send_error_json(404, "Resource not found.")
        except RequestError as exc:
            self._send_error_json(exc.status, exc.message)
        except (OSError, sqlite3.Error):
            self._send_error_json(500, "The requested resource could not be loaded.")

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        if path not in POST_ROUTES:
            self._send_error_json(404, "Resource not found.")
            return

        try:
            payload = self._read_json_body()

            if path == "/api/scenarios":
                document, name, description = _scenario_envelope(payload)
                record = self.store.save_scenario(name, description, document)
                self._send_json(201, record)
                return

            if path == "/api/simulate":
                scenario = Scenario.from_mapping(payload)
                result = simulate(scenario)
                run = self.store.create_run(
                    scenario.name,
                    dict(payload),
                    result.to_dict(),
                    scenario_id=self.headers.get("X-NESE-Scenario-Id") or None,
                )
                response = result.to_dict()
                response["run_id"] = run["id"]
                response["run_created_at"] = run["created_at"]
                self._send_json(200, response)
                return

            run_ids = payload.get("run_ids") if isinstance(payload, dict) else None
            if (
                not isinstance(run_ids, list)
                or len(run_ids) != 2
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
                first_value = float(first["result"]["summary"].get(key, 0.0))
                second_value = float(second["result"]["summary"].get(key, 0.0))
                metrics.append(
                    {
                        "key": key,
                        "label": label,
                        "unit": unit,
                        "first": first_value,
                        "second": second_value,
                        "delta": second_value - first_value,
                    }
                )

            self._send_json(
                200,
                {
                    "runs": [
                        {
                            "id": record["id"],
                            "scenario_name": record["scenario_name"],
                            "created_at": record["created_at"],
                        }
                        for record in records
                    ],
                    "metrics": metrics,
                },
            )
        except RequestError as exc:
            self._send_error_json(exc.status, exc.message)
        except ScenarioError as exc:
            self._send_error_json(400, str(exc))
        except RecordNotFound as exc:
            self._send_error_json(404, str(exc))
        except ValueError as exc:
            self._send_error_json(400, str(exc))
        except (sqlite3.Error, OSError):
            self._send_error_json(500, "The request could not be stored.")
        except (TypeError, KeyError):
            self._send_error_json(400, "Request payload is invalid.")

    def do_PUT(self) -> None:
        parts = urlsplit(self.path).path.strip("/").split("/")
        if len(parts) != 3 or parts[:2] != ["api", "scenarios"]:
            self._send_error_json(404, "Resource not found.")
            return

        try:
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
        except (sqlite3.Error, OSError):
            self._send_error_json(500, "The saved scenario could not be updated.")

    def do_DELETE(self) -> None:
        parts = urlsplit(self.path).path.strip("/").split("/")
        if len(parts) != 3 or parts[:2] != ["api", "scenarios"]:
            self._send_error_json(404, "Resource not found.")
            return

        try:
            self.store.delete_scenario(parts[2])
            self._send_json(200, {"deleted": True, "id": parts[2]})
        except RecordNotFound as exc:
            self._send_error_json(404, str(exc))
        except sqlite3.Error:
            self._send_error_json(500, "The saved scenario could not be deleted.")


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def create_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    database_path: str | None = None,
) -> ReusableThreadingHTTPServer:
    """Create a dashboard server with persistent SQLite storage."""
    if not isinstance(host, str) or not host.strip():
        raise ValueError("host must be a non-empty string")
    if isinstance(port, bool) or not isinstance(port, int) or not 0 <= port <= 65535:
        raise ValueError("port must be an integer between 0 and 65535")

    server = ReusableThreadingHTTPServer((host, port), NeseRequestHandler)
    try:
        server.store = SQLiteStore(database_path)  # type: ignore[attr-defined]
    except Exception:
        server.server_close()
        raise
    return server


def serve(
    host: str = "127.0.0.1",
    port: int = 8765,
    database_path: str | None = None,
) -> None:
    """Run the dashboard until interrupted."""
    server = create_server(host, port, database_path)
    bind_host, actual_port = server.server_address[:2]
    print(f"NESE dashboard is available at http://{bind_host}:{actual_port}")
    print("Press Ctrl+C to stop. Set NESE_DATABASE_PATH to select persistent storage.")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping NESE dashboard.")
    finally:
        server.server_close()
