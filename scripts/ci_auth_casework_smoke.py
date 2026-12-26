"""End-to-end smoke test for PostgreSQL auth, RBAC and investigation cases."""

from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from http.cookiejar import CookieJar


BASE_URL = os.environ.get("NESE_SMOKE_BASE_URL", "http://127.0.0.1:8765")
ADMIN_PASSWORD = os.environ.get("NESE_SMOKE_ADMIN_PASSWORD", "Initial-admin-pass-987")
ANALYST_PASSWORD = "Analyst-ci-password-987"
VIEWER_PASSWORD = "Viewer-ci-password-987"


def client():
    jar = CookieJar()
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def request(opener, method, path, payload=None, csrf=None, expected=200):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if csrf:
        headers["X-CSRF-Token"] = csrf
    req = urllib.request.Request(
        BASE_URL + path,
        data=data,
        headers=headers,
        method=method,
    )
    try:
        with opener.open(req, timeout=8) as response:
            body = response.read()
            status = response.status
    except urllib.error.HTTPError as exc:
        body = exc.read()
        status = exc.code
    decoded = json.loads(body) if body else {}
    if status != expected:
        raise AssertionError(
            f"{method} {path}: expected HTTP {expected}, got {status}: {decoded}"
        )
    return decoded


def wait_for_health():
    for attempt in range(40):
        try:
            result = request(client(), "GET", "/api/health")
            if result.get("identity", {}).get("status") == "ok":
                return
        except Exception:
            if attempt == 39:
                raise
            time.sleep(1)
    raise AssertionError("NESE PostgreSQL health check did not become ready")


def login(username, password):
    opener = client()
    data = request(opener, "POST", "/api/auth/login", {
        "username": username,
        "password": password,
    })
    return opener, data["user"], data["csrf_token"]


def run():
    wait_for_health()

    anonymous = client()
    request(anonymous, "GET", "/api/cases", expected=401)

    admin, admin_user, admin_csrf = login("ci-admin", ADMIN_PASSWORD)
    assert admin_user["role"] == "admin"

    request(admin, "POST", "/api/cases", {
        "title": "Missing CSRF should fail",
        "description": "This operation must not be accepted without the synchronizer token.",
        "category": "security",
        "priority": "low",
    }, expected=403)

    analyst_user = request(admin, "POST", "/api/admin/users", {
        "username": "ci-analyst",
        "display_name": "CI Analyst",
        "password": ANALYST_PASSWORD,
        "role": "analyst",
    }, csrf=admin_csrf, expected=201)

    viewer_user = request(admin, "POST", "/api/admin/users", {
        "username": "ci-viewer",
        "display_name": "CI Viewer",
        "password": VIEWER_PASSWORD,
        "role": "viewer",
    }, csrf=admin_csrf, expected=201)

    analyst, analyst_identity, analyst_csrf = login("ci-analyst", ANALYST_PASSWORD)
    viewer, viewer_identity, viewer_csrf = login("ci-viewer", VIEWER_PASSWORD)

    case = request(analyst, "POST", "/api/cases", {
        "title": "CI grid reliability investigation",
        "description": "Review the sample dispatch shortfall and document findings.",
        "category": "grid_reliability",
        "priority": "high",
    }, csrf=analyst_csrf, expected=201)
    case_id = case["id"]
    assert case["case_number"].startswith("NESE-")
    assert case["assigned_to"] == analyst_identity["id"]

    noted = request(analyst, "POST", f"/api/cases/{case_id}/entries", {
        "content": "Initial review: reproduce the hourly supply-demand balance."
    }, csrf=analyst_csrf, expected=201)
    assert any(entry["entry_type"] == "note" for entry in noted["entries"])

    updated = request(analyst, "PATCH", f"/api/cases/{case_id}", {
        "status": "investigating",
        "priority": "critical",
    }, csrf=analyst_csrf)
    assert updated["status"] == "investigating"
    assert updated["priority"] == "critical"

    viewer_case = request(viewer, "GET", f"/api/cases/{case_id}")
    assert viewer_case["case_number"] == case["case_number"]
    request(viewer, "GET", "/api/cases")
    request(viewer, "POST", "/api/cases", {
        "title": "Viewer cannot create",
        "description": "",
        "category": "other",
        "priority": "low",
    }, csrf=viewer_csrf, expected=403)
    request(viewer, "PATCH", f"/api/cases/{case_id}", {
        "status": "closed"
    }, csrf=viewer_csrf, expected=403)
    request(viewer, "POST", "/api/simulate", {
        "name": "Viewer cannot simulate",
        "hours": [{"load_mw": 1}],
    }, csrf=viewer_csrf, expected=403)

    admin_case = request(admin, "POST", "/api/cases", {
        "title": "Administrator-owned case",
        "description": "Analyst should not edit this case.",
        "category": "security",
        "priority": "medium",
        "assigned_to": None,
    }, csrf=admin_csrf, expected=201)
    request(analyst, "PATCH", f"/api/cases/{admin_case['id']}", {
        "status": "review"
    }, csrf=analyst_csrf, expected=403)

    users = request(admin, "GET", "/api/admin/users")["items"]
    assert {item["username"] for item in users} >= {"ci-admin", "ci-analyst", "ci-viewer"}

    request(admin, "PATCH", f"/api/admin/users/{admin_user['id']}", {
        "role": "viewer"
    }, csrf=admin_csrf, expected=400)

    request(admin, "PATCH", f"/api/admin/users/{viewer_user['id']}", {
        "password": "Viewer-reset-password-987"
    }, csrf=admin_csrf)
    request(viewer, "GET", "/api/cases", expected=401)
    viewer, viewer_identity, viewer_csrf = login(
        "ci-viewer", "Viewer-reset-password-987"
    )
    request(viewer, "GET", "/api/cases")

    request(admin, "PATCH", f"/api/admin/users/{viewer_user['id']}", {
        "is_active": False
    }, csrf=admin_csrf)
    request(viewer, "GET", "/api/cases", expected=401)

    # Session and case data must remain available after the app process restarts.
    subprocess.run(["docker", "compose", "restart", "nese"], check=True, capture_output=True)
    wait_for_health()
    preserved = request(analyst, "GET", f"/api/cases/{case_id}")
    assert preserved["status"] == "investigating"
    assert len(preserved["entries"]) >= 3
    request(admin, "GET", "/api/admin/users")

    print(
        "PostgreSQL authentication, CSRF, three-role RBAC, case activity, "
        "account revocation and restart persistence checks passed."
    )


if __name__ == "__main__":
    run()
