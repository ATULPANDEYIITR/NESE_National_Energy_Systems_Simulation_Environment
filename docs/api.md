# HTTP API reference

The same-origin API is served by the NESE dashboard at `http://127.0.0.1:8765`. JSON mutations require `Content-Type: application/json`; request bodies are limited to 1,000,000 bytes. Authenticated state-changing requests require the `X-CSRF-Token` header returned by `GET /api/auth/me` or `POST /api/auth/login`. The session cookie is HttpOnly and must be retained by the browser.

## Authentication and health

- `GET /api/health`: application version and SQLite/PostgreSQL availability.
- `POST /api/auth/login`: sign in with `{"username":"...","password":"..."}`. Returns a safe public-user object and CSRF token; sets the HttpOnly session cookie.
- `GET /api/auth/me`: returns the current safe user object and rotates the CSRF token.
- `POST /api/auth/logout`: invalidates the current database session and clears the cookie. Requires CSRF validation.
- Public registration is disabled. Provision the first administrator using `nese user-create`.

## Roles

| Operation | Admin | Analyst | Viewer |
|---|---:|---:|---:|
| Read scenarios, runs and cases | Yes | Yes | Yes |
| Create/update/delete saved scenarios | Yes | Yes | No |
| Run simulations | Yes | Yes | No |
| Create investigation case | Yes | Yes | No |
| Update/annotate case | All cases | Own/assigned | No |
| Assign/reassign case | Yes | No | No |
| Manage users and roles | Yes | No | No |
| Delete case | Yes | No | No |
| Read audit events | Yes | No | No |

Role restrictions are enforced by the server on every endpoint; the browser's disabled/hidden controls are only a convenience.

## Named-user administration

- `GET /api/admin/users`: list named users (administrator).
- `POST /api/admin/users`: create a user. Body: `{"username":"analyst01","display_name":"Analyst One","password":"<12+ characters>","role":"analyst"}`.
- `PATCH /api/admin/users/{id}`: update `role`, `is_active`, `password` or `display_name`.
- `GET /api/admin/assignable-users`: list active administrator/analyst accounts for assignment (administrator).
- `GET /api/admin/audit?limit=100`: PostgreSQL identity/case audit history (administrator).

Disabling an account, changing its role or resetting its password revokes that account's active sessions. The last active administrator cannot be demoted or disabled.

## Saved scenarios and simulation runs

- `GET /api/scenarios?q=peak&limit=50`: search saved scenario names and descriptions.
- `GET /api/scenarios/{id}`: retrieve scenario metadata and JSON.
- `POST /api/scenarios`: create a saved scenario.
- `PUT /api/scenarios/{id}`: update a saved scenario.
- `DELETE /api/scenarios/{id}`: delete a saved scenario; historical runs are retained.
- `POST /api/simulate`: run a validated scenario and persist the input and full result.
- `GET /api/runs?q=peak&limit=50`: list run summaries.
- `GET /api/runs/{id}`: retrieve the full input/output snapshot.
- `POST /api/compare`: compare exactly two different saved run IDs.

Scenario and simulation mutations require administrator or analyst role.

## Investigation cases

A case has a generated case number, title, description, category, priority, status, creator, assignee, timestamps and an ordered activity timeline.

Allowed categories: `grid_reliability`, `renewables`, `storage`, `demand`, `emissions`, `cost`, `security`, `other`.

Allowed priorities: `low`, `medium`, `high`, `critical`.

Allowed statuses: `open`, `investigating`, `review`, `closed`.

Endpoints:

- `GET /api/cases?q=...&status=open&priority=critical&limit=100`: search/filter cases. Any signed-in role may read.
- `GET /api/cases/{id}`: retrieve case and chronological entries.
- `POST /api/cases`: create a case (administrator/analyst). Example:

```json
{
  "title": "Evening peak reliability review",
  "description": "Investigate the observed hourly energy shortfall.",
  "category": "grid_reliability",
  "priority": "high"
}
```

- `PATCH /api/cases/{id}`: update case fields (administrator; analyst only if creator or assignee). Administrators may change `assigned_to`; analysts cannot reassign.
- `POST /api/cases/{id}/entries`: add a chronological note (administrator; analyst only if creator or assignee). Closed cases cannot accept notes.
- `DELETE /api/cases/{id}`: delete case (administrator only).

Deleting a case removes its case entries; the separate application audit event records the deletion action and case number. This is not a tamper-proof compliance record.

## SQLite audit events

`GET /api/audit?limit=100` returns recent SQLite scenario create/update/delete and simulation-completed events (administrator only).

## Error responses

Errors use `{"error":"A human-readable error message."}`.

Common status codes: 400 invalid payload, 401 missing/expired session or invalid login, 403 role/CSRF/origin denial, 404 missing record/route, 413 request too large, 415 unsupported content type, 429 login throttled, 500 persistence failure, 503 required data service unavailable.
