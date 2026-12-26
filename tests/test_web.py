import json
import os
import socket
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

from nese.web import create_server


class DashboardApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tempdir = tempfile.TemporaryDirectory()
        database = Path(cls.tempdir.name) / "nese.sqlite3"
        cls.server = create_server("127.0.0.1", 0, str(database), require_auth=False)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        host, port = cls.server.server_address[:2]
        cls.base_url = f"http://{host}:{port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)
        cls.tempdir.cleanup()

    def get(self, path):
        with urllib.request.urlopen(self.base_url + path, timeout=3) as response:
            return response, response.read()

    def request(self, method, path, payload=None, content_type="application/json"):
        data = None if payload is None else (
            payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
        )
        request = urllib.request.Request(
            self.base_url + path,
            data=data,
            headers={"Content-Type": content_type} if data is not None else {},
            method=method,
        )
        return urllib.request.urlopen(request, timeout=3)

    def post(self, path, payload, content_type="application/json"):
        return self.request("POST", path, payload, content_type)

    def put(self, path, payload):
        return self.request("PUT", path, payload)

    def delete(self, path):
        return self.request("DELETE", path)

    @staticmethod
    def scenario(name="dashboard smoke", load=50, solar=20):
        return {
            "name": name,
            "grid_import_limit_mw": 10,
            "generators": [],
            "hours": [{"label": "test", "load_mw": load, "solar_mw": solar}],
        }

    def test_dashboard_html_and_security_headers(self):
        response, body = self.get("/")
        html = body.decode("utf-8")
        self.assertEqual(response.status, 200)
        self.assertIn("Energy system", html)
        self.assertIn('id="scenario-json"', html)
        self.assertIn('id="scenario-library-list"', html)
        self.assertIn("default-src 'self'", response.headers["Content-Security-Policy"])
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")

    def test_static_assets_are_served(self):
        css_response, css = self.get("/assets/app.css")
        js_response, js = self.get("/assets/app.js")
        self.assertEqual(css_response.headers["Content-Type"], "text/css; charset=utf-8")
        self.assertIn(b"prefers-reduced-motion", css)
        self.assertEqual(js_response.headers["Content-Type"], "text/javascript; charset=utf-8")
        self.assertIn(b"loadScenarioLibrary", js)

    def test_health_endpoint_reports_sqlite(self):
        _, body = self.get("/api/health")
        health = json.loads(body)
        self.assertEqual(health["status"], "degraded")
        self.assertEqual(health["storage"]["engine"], "sqlite")
        self.assertEqual(health["storage"]["schema_version"], 1)
        self.assertEqual(health["identity"]["status"], "not_configured")

    def test_demo_endpoint_returns_24_intervals(self):
        _, body = self.get("/api/demo")
        demo = json.loads(body)
        self.assertEqual(len(demo["hours"]), 24)

    def test_simulation_endpoint_uses_engine_and_persists_run(self):
        with self.post("/api/simulate", self.scenario()) as response:
            result = json.loads(response.read())
        self.assertEqual(result["scenario_name"], "dashboard smoke")
        self.assertEqual(result["summary"]["demand_mwh"], 50)
        self.assertEqual(result["summary"]["served_energy_mwh"], 30)
        self.assertEqual(result["hours"][0]["unserved_mw"], 20)
        self.assertTrue(result["run_id"])
        _, stored = self.get("/api/runs/" + result["run_id"])
        record = json.loads(stored)
        self.assertEqual(record["result"]["summary"]["demand_mwh"], 50)
        _, listed = self.get("/api/runs")
        self.assertIn(result["run_id"], [item["id"] for item in json.loads(listed)["items"]])

    def test_saved_scenario_create_search_update_and_delete(self):
        document = self.scenario("Saved peak", load=70, solar=15)
        with self.post("/api/scenarios", {
            "name": "Saved peak", "description": "Evening peak test", "scenario": document
        }) as response:
            self.assertEqual(response.status, 201)
            saved = json.loads(response.read())
        record_id = saved["id"]
        _, search = self.get("/api/scenarios?q=peak")
        self.assertEqual(json.loads(search)["items"][0]["id"], record_id)
        updated_document = self.scenario("Saved peak updated", load=75, solar=10)
        with self.put("/api/scenarios/" + record_id, {
            "name": "Updated peak", "description": "Updated metadata", "scenario": updated_document
        }) as response:
            changed = json.loads(response.read())
        self.assertEqual(changed["name"], "Updated peak")
        self.assertEqual(changed["scenario"]["hours"][0]["load_mw"], 75)
        with self.delete("/api/scenarios/" + record_id) as response:
            deleted = json.loads(response.read())
        self.assertTrue(deleted["deleted"])
        with self.assertRaises(urllib.error.HTTPError) as context:
            self.get("/api/scenarios/" + record_id)
        self.assertEqual(context.exception.code, 404)

    def test_saved_scenario_association_and_run_comparison(self):
        document = self.scenario("Scenario A", load=50, solar=20)
        with self.post("/api/scenarios", {"scenario": document}) as response:
            saved = json.loads(response.read())
        headers_payload = json.dumps(document).encode("utf-8")
        request = urllib.request.Request(
            self.base_url + "/api/simulate",
            data=headers_payload,
            headers={"Content-Type": "application/json", "X-NESE-Scenario-Id": saved["id"]},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=3) as response:
            first = json.loads(response.read())
        with self.post("/api/simulate", self.scenario("Scenario B", load=80, solar=5)) as response:
            second = json.loads(response.read())
        with self.post("/api/compare", {"run_ids": [first["run_id"], second["run_id"]]}) as response:
            comparison = json.loads(response.read())
        self.assertEqual(len(comparison["metrics"]), 10)
        reliability = next(item for item in comparison["metrics"] if item["key"] == "reliability_pct")
        self.assertGreater(reliability["first"], reliability["second"])
        _, run_body = self.get("/api/runs/" + first["run_id"])
        self.assertEqual(json.loads(run_body)["scenario_id"], saved["id"])

    def test_rejects_invalid_scenario(self):
        with self.assertRaises(urllib.error.HTTPError) as context:
            self.post("/api/simulate", {"hours": [{"load_mw": -5}]})
        self.assertEqual(context.exception.code, 400)
        self.assertIn("hours[0].load_mw", json.loads(context.exception.read())["error"])

    def test_rejects_invalid_json(self):
        with self.assertRaises(urllib.error.HTTPError) as context:
            self.post("/api/simulate", b"{bad json")
        self.assertEqual(context.exception.code, 400)
        self.assertIn("Invalid JSON", json.loads(context.exception.read())["error"])

    def test_rejects_non_standard_json_constants(self):
        with self.assertRaises(urllib.error.HTTPError) as context:
            self.post("/api/simulate", b'{"hours":[{"load_mw":NaN}]}')
        self.assertEqual(context.exception.code, 400)
        self.assertIn("Non-standard JSON constant", json.loads(context.exception.read())["error"])

    def test_rejects_non_json_content_type(self):
        with self.assertRaises(urllib.error.HTTPError) as context:
            self.post("/api/simulate", b"load=10", "text/plain")
        self.assertEqual(context.exception.code, 415)

    def test_rejects_oversized_scenario_from_headers(self):
        host, port = self.server.server_address[:2]
        request = (
            "POST /api/simulate HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            "Content-Type: application/json\r\n"
            "Content-Length: 1000001\r\n"
            "Connection: close\r\n\r\n"
        ).encode("ascii")
        with socket.create_connection((host, port), timeout=3) as client:
            client.sendall(request)
            status_line = client.makefile("rb").readline()
        self.assertIn(b" 413 ", status_line)

    def test_compare_requires_two_different_run_ids(self):
        with self.assertRaises(urllib.error.HTTPError) as context:
            self.post("/api/compare", {"run_ids": ["same", "same"]})
        self.assertEqual(context.exception.code, 400)

    def test_unknown_route_returns_404(self):
        with self.assertRaises(urllib.error.HTTPError) as context:
            self.get("/missing")
        self.assertEqual(context.exception.code, 404)

    def test_unknown_post_route_returns_404_before_body_validation(self):
        with self.assertRaises(urllib.error.HTTPError) as context:
            self.post("/api/not-a-route", b"")
        self.assertEqual(context.exception.code, 404)



class AuthenticationFailClosedTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        with patch.dict(os.environ, {"NESE_POSTGRES_PASSWORD": ""}):
            self.server = create_server(
                "127.0.0.1",
                0,
                str(Path(self.tempdir.name) / "nese.sqlite3"),
                require_auth=True,
            )
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        host, port = self.server.server_address[:2]
        self.base_url = f"http://{host}:{port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)
        self.tempdir.cleanup()

    def test_protected_data_api_fails_closed_without_postgres(self):
        request = urllib.request.Request(self.base_url + "/api/cases")
        with self.assertRaises(urllib.error.HTTPError) as context:
            urllib.request.urlopen(request, timeout=3)
        self.assertEqual(context.exception.code, 503)
        body = json.loads(context.exception.read())
        self.assertIn("PostgreSQL", body["error"])

    def test_login_fails_closed_without_postgres(self):
        body = json.dumps({"username": "admin", "password": "Not-the-password-123"}).encode()
        request = urllib.request.Request(
            self.base_url + "/api/auth/login",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with self.assertRaises(urllib.error.HTTPError) as context:
            urllib.request.urlopen(request, timeout=3)
        self.assertEqual(context.exception.code, 503)


if __name__ == "__main__":
    unittest.main()
