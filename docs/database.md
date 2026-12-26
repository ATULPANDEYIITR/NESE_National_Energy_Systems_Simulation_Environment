# NESE persistence and backup

NESE uses two separate stores because simulation workspaces and user/case records have different operating requirements.

## SQLite: simulation workspace

SQLite stores saved scenarios and immutable simulation-run input/output snapshots.

- Path is selected by `NESE_DATABASE_PATH`; default is `data/nese.sqlite3`.
- Parent directories are created automatically.
- WAL mode, foreign-key checks and a 10-second busy timeout are enabled.
- POSIX database permissions are best-effort set to `0600`; configure Windows ACLs separately.
- Schema version 1 uses `schema_migrations`, `scenarios`, `simulation_runs` and `audit_events`.

Create a live backup through the CLI:

```bash
nese backup --output backups/nese-backup.sqlite3
```

The SQLite online backup API includes committed WAL data. The backup is written to a temporary file and atomically moved into place only after SQLite finishes.

## PostgreSQL: identity and investigation casework

The PostgreSQL service is configured through:

- `NESE_POSTGRES_HOST`
- `NESE_POSTGRES_PORT`
- `NESE_POSTGRES_DB`
- `NESE_POSTGRES_USER`
- `NESE_POSTGRES_PASSWORD`

The Compose deployment uses a private Docker network and does not publish PostgreSQL's port to the host.

Schema tables:

| Table | Purpose |
|---|---|
| `nese_schema_migrations` | PostgreSQL schema version |
| `nese_users` | Normalized named users, password hashes, role and account status |
| `nese_sessions` | Hashes of opaque session/CSRF tokens and expiry metadata |
| `nese_login_limits` | Per-username/IP login failure window and lockout |
| `investigation_cases` | Case number, details, priority, status, owner and assignee |
| `investigation_case_entries` | Chronological case creation, note, status and assignment entries |
| `nese_audit_events` | User, account and case activity metadata |

Indexes support session expiry, case status/priority, case assignment, case timelines and audit chronology. PostgreSQL stores no plaintext password or raw session token. Session rows reference users and cascade on user deletion; the web API disables accounts rather than physically deleting them.

## Create initial administrator

No default account is seeded. After PostgreSQL is healthy, provision the first administrator from the app container:

```bash
docker compose exec nese nese user-create --username admin --display-name "NESE Administrator" --role admin
```

The CLI prompts for the password. Do not pass it as a command-line argument or commit it in a file. After sign-in, the administrator can provision users and roles.

## Back up PostgreSQL

Create a custom-format PostgreSQL dump:

```bash
docker compose exec -T db pg_dump -U nese -d nese -Fc > nese-postgres.dump
```

Restore a verified dump after stopping the app:

```bash
docker compose stop nese
docker compose exec -T db pg_restore --clean --if-exists -U nese -d nese < nese-postgres.dump
docker compose start nese
```

For production use, take a separate filesystem/volume snapshot before destructive restore operations and test recovery on a non-production copy first.

## Data handling

SQLite backups, PostgreSQL dumps and `.env` contain sensitive scenario/identity/case information. Encrypt backups, tightly restrict access, rotate retention copies and do not add them to Git. NESE does not automatically purge old runs, audit events or closed cases.
