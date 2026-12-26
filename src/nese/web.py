"""Dependency-free local web dashboard and JSON API for NESE."""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from typing import Any
from urllib.parse import urlsplit

from . import __version__
from .engine import simulate
from .errors import ScenarioError
from .models import Scenario
from .jsonutil import loads_strict

MAX_REQUEST_BYTES = 1_000_000
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/assets/app.css": ("app.css", "text/css; charset=utf-8"),
    "/assets/app.js": ("app.js", "text/javascript; charset=utf-8"),
}


def _asset(name: str) -> bytes:
    return files("nese").joinpath("web", name).read_bytes()


def _json_bytes(payload: Any) -> bytes:
    return (json.dumps(payload, indent=2, allow_nan=False) + "\n").encode("utf-8")


class NeseRequestHandler(BaseHTTPRequestHandler):
    """Serve a same-origin UI and a bounded local simulation API."""

    server_version = f"NESE/{__version__}"
    sys_version = ""

    def log_message(self, format: str, *args: Any) -> None:
        # Keep the default access log, but do not echo request bodies.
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
        self.wfile.write(body)

    def _send_error_json(self, status: int, message: str) -> None:
        self._send(
            status,
            _json_bytes({"error": message}),
            "application/json; charset=utf-8",
            no_store=True,
        )

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if path == "/api/health":
            self._send(
                200,
                _json_bytes({"status": "ok", "version": __version__}),
                "application/json; charset=utf-8",
                no_store=True,
            )
            return

        if path == "/api/demo":
            try:
                body = files("nese").joinpath("data", "base_case.json").read_bytes()
            except OSError:
                self._send_error_json(500, "The bundled demo scenario is unavailable.")
                return
            self._send(200, body, "application/json; charset=utf-8", no_store=True)
            return

        asset = ASSETS.get(path)
        if asset is None:
            self._send_error_json(404, "Resource not found.")
            return
        name, content_type = asset
        try:
            body = _asset(name)
        except OSError:
            self._send_error_json(500, "A dashboard asset is unavailable.")
            return
        self._send(200, body, content_type)

    def do_POST(self) -> None:
        if urlsplit(self.path).path != "/api/simulate":
            self._send_error_json(404, "Resource not found.")
            return

        content_type = self.headers.get("Content-Type", "")
        media_type = content_type.split(";", 1)[0].strip().lower()
        if media_type != "application/json":
            self._send_error_json(415, "Content-Type must be application/json.")
            return

        raw_length = self.headers.get("Content-Length")
        try:
            length = int(raw_length) if raw_length is not None else -1
        except ValueError:
            length = -1
        if length < 0:
            self._send_error_json(400, "A valid Content-Length header is required.")
            return
        if length > MAX_REQUEST_BYTES:
            self._send_error_json(413, "Scenario exceeds the 1 MB request limit.")
            return

        try:
            raw_body = self.rfile.read(length)
            payload = loads_strict(raw_body.decode("utf-8"))
            scenario = Scenario.from_mapping(payload)
            result = simulate(scenario)
            self._send(
                200,
                _json_bytes(result.to_dict()),
                "application/json; charset=utf-8",
                no_store=True,
            )
        except UnicodeDecodeError:
            self._send_error_json(400, "Scenario must be valid UTF-8 JSON.")
        except json.JSONDecodeError as exc:
            self._send_error_json(
                400,
                f"Invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}",
            )
        except ScenarioError as exc:
            self._send_error_json(400, str(exc))
        except (ValueError, TypeError):
            self._send_error_json(400, "Scenario payload is invalid.")
        except (BrokenPipeError, ConnectionResetError):
            # Client disconnected while the result was being transmitted.
            return


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def create_server(host: str = "127.0.0.1", port: int = 8765) -> ReusableThreadingHTTPServer:
    """Create, but do not start, the local NESE dashboard server."""
    if not isinstance(host, str) or not host.strip():
        raise ValueError("host must be a non-empty string")
    if isinstance(port, bool) or not isinstance(port, int) or not 0 <= port <= 65535:
        raise ValueError("port must be an integer between 0 and 65535")
    return ReusableThreadingHTTPServer((host, port), NeseRequestHandler)


def serve(host: str = "127.0.0.1", port: int = 8765) -> None:
    """Run the local dashboard until interrupted."""
    server = create_server(host, port)
    actual_host, actual_port = server.server_address[:2]
    print(f"NESE dashboard is available at http://{actual_host}:{actual_port}")
    print("Press Ctrl+C to stop. Use --host 0.0.0.0 only on a trusted network.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping NESE dashboard.")
    finally:
        server.server_close()
