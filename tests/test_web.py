import json
import threading
import unittest
import urllib.error
import urllib.request

from nese.web import create_server


class DashboardApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = create_server("127.0.0.1", 0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        host, port = cls.server.server_address[:2]
        cls.base_url = f"http://{host}:{port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)

    def get(self, path):
        with urllib.request.urlopen(self.base_url + path, timeout=3) as response:
            return response, response.read()

    def post(self, path, payload, content_type="application/json"):
        request = urllib.request.Request(
            self.base_url + path,
            data=payload,
            headers={"Content-Type": content_type},
            method="POST",
        )
        return urllib.request.urlopen(request, timeout=3)

    def test_dashboard_html_and_security_headers(self):
        response, body = self.get("/")
        html = body.decode("utf-8")
        self.assertEqual(response.status, 200)
        self.assertIn("Energy system", html)
        self.assertIn('id="scenario-json"', html)
        self.assertIn("default-src 'self'", response.headers["Content-Security-Policy"])
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")

    def test_static_assets_are_served(self):
        css_response, css = self.get("/assets/app.css")
        js_response, js = self.get("/assets/app.js")
        self.assertEqual(css_response.headers["Content-Type"], "text/css; charset=utf-8")
        self.assertIn(b"prefers-reduced-motion", css)
        self.assertEqual(js_response.headers["Content-Type"], "text/javascript; charset=utf-8")
        self.assertIn(b"runSimulation", js)

    def test_health_endpoint(self):
        _, body = self.get("/api/health")
        health = json.loads(body)
        self.assertEqual(health["status"], "ok")
        self.assertTrue(health["version"])

    def test_demo_endpoint_returns_24_intervals(self):
        _, body = self.get("/api/demo")
        demo = json.loads(body)
        self.assertEqual(len(demo["hours"]), 24)

    def test_simulation_endpoint_uses_python_engine(self):
        payload = {
            "name": "dashboard smoke",
            "grid_import_limit_mw": 10,
            "generators": [],
            "hours": [{"label": "test", "load_mw": 50, "solar_mw": 20}],
        }
        with self.post("/api/simulate", json.dumps(payload).encode("utf-8")) as response:
            result = json.loads(response.read())
        self.assertEqual(result["scenario_name"], "dashboard smoke")
        self.assertEqual(result["summary"]["demand_mwh"], 50)
        self.assertEqual(result["summary"]["served_energy_mwh"], 30)
        self.assertEqual(result["hours"][0]["unserved_mw"], 30)

    def test_invalid_scenario_returns_field_specific_400(self):
        payload = {"hours": [{"load_mw": -5}]}
        with self.assertRaises(urllib.error.HTTPError) as context:
            self.post("/api/simulate", json.dumps(payload).encode("utf-8"))
        self.assertEqual(context.exception.code, 400)
        body = json.loads(context.exception.read())
        self.assertIn("hours[0].load_mw", body["error"])

    def test_rejects_invalid_json(self):
        with self.assertRaises(urllib.error.HTTPError) as context:
            self.post("/api/simulate", b"{bad json")
        self.assertEqual(context.exception.code, 400)
        self.assertIn("Invalid JSON", json.loads(context.exception.read())["error"])

    def test_rejects_non_json_content_type(self):
        with self.assertRaises(urllib.error.HTTPError) as context:
            self.post("/api/simulate", b"load=10", "text/plain")
        self.assertEqual(context.exception.code, 415)

    def test_rejects_oversized_scenario(self):
        request = urllib.request.Request(
            self.base_url + "/api/simulate",
            data=b" " * 1_000_001,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with self.assertRaises(urllib.error.HTTPError) as context:
            urllib.request.urlopen(request, timeout=3)
        self.assertEqual(context.exception.code, 413)

    def test_unknown_route_returns_404(self):
        with self.assertRaises(urllib.error.HTTPError) as context:
            self.get("/missing")
        self.assertEqual(context.exception.code, 404)


if __name__ == "__main__":
    unittest.main()
