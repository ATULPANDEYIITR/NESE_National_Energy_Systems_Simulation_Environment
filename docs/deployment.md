# Installation, authentication and deployment

## Deployment profile

NESE is a single-node planning application with two persistent data stores:

- SQLite stores saved simulation scenarios and complete simulation-run snapshots.
- PostgreSQL stores named users, hashed sessions, login throttles, investigation cases, case activity and application audit events.

The Compose deployment creates a private PostgreSQL service and a NESE app service. PostgreSQL has no published host port. The dashboard is published on host loopback only. The app runs as a non-root user with a read-only root filesystem, dropped Linux capabilities and a persistent SQLite volume. PostgreSQL uses its own persistent volume.

The built-in HTTP server is intended for a trusted workstation or private host, not unauthenticated public exposure or horizontal scaling. For remote access, use an authenticated TLS reverse proxy, apply host/network controls, and set `NESE_COOKIE_SECURE=true`. The simulator is a planning tool, not an operational grid-control interface.

## Docker Compose installation

Requirements: Docker Engine and Docker Compose v2.

### 1. Configure secrets

PowerShell:

```powershell
Copy-Item .env.example .env
notepad .env
```

macOS/Linux:

```bash
cp .env.example .env
# Edit .env with a strong, unique NESE_POSTGRES_PASSWORD.
```

Set at least:

- `NESE_POSTGRES_PASSWORD`: a long, unique PostgreSQL password.
- `NESE_POSTGRES_DB`: database name (default `nese`).
- `NESE_POSTGRES_USER`: application database user (default `nese`).
- `NESE_PORT`: host dashboard port (default `8765`).
- `NESE_COOKIE_SECURE`: leave `false` for local loopback HTTP; use `true` behind HTTPS.

Do not commit `.env` or print the secret in a terminal transcript.

### 2. Build and start both services

```bash
docker compose up -d --build
docker compose ps
docker compose logs -f nese
```

Wait until the PostgreSQL and NESE health checks are healthy. Open `http://127.0.0.1:8765`.

### 3. Provision the first administrator

There is no public self-registration. Create the first named administrator from the app container:

```bash
docker compose exec nese nese user-create \
  --username admin \
  --display-name "NESE Administrator" \
  --role admin
```

The CLI prompts for a password and confirmation. Passwords must be 12-256 characters and contain at least one letter and one number. Do not pass a password as a command-line argument. The command is repeatable for creating additional named accounts; only an administrator may create users through the browser.

Sign in using the new account. Use **Named users and roles** to create analyst and viewer accounts and manage account status.

### 4. Stop and restart safely

```bash
docker compose down
docker compose up -d
```

This preserves both named volumes. **Do not run `docker compose down -v`** unless you intend to delete the PostgreSQL and SQLite datasets.

## Roles and permissions

| Capability | Administrator | Analyst | Viewer |
|---|---:|---:|---:|
| View cases, scenarios and runs | Yes | Yes | Yes |
| Create/save scenarios and run simulations | Yes | Yes | No |
| Create investigation cases | Yes | Yes | No |
| Add notes and update a case | All cases | Own/assigned cases | No |
| Assign/reassign a case | Yes | No | No |
| Manage named users and roles | Yes | No | No |
| Delete investigation cases | Yes | No | No |
| View application audit events | Yes | No | No |

Administrators can assign cases only to active administrators or analysts. Analysts creating a case are automatically assigned as its owner. Case changes and activity entries are retained in PostgreSQL. Account disablement, role changes and password resets revoke active sessions. The system prevents demotion or disabling of the last active administrator.

## Authentication controls

- Passwords are stored as PBKDF2-HMAC-SHA256 hashes with random salts; plaintext passwords are not persisted.
- Opaque session tokens are stored in PostgreSQL only as SHA-256 hashes.
- Session cookies are HttpOnly and SameSite=Lax with an eight-hour expiry.
- Mutating requests require a synchronizer CSRF token and same-origin validation.
- Login failures are throttled: eight failed attempts for a username/IP key cause a 15-minute lockout.
- Authentication fails closed when PostgreSQL is unavailable or not configured.
- Static sign-in assets and the health endpoint remain available without a session; application data APIs require a named user.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `NESE_POSTGRES_HOST` | `db` in Compose | PostgreSQL host |
| `NESE_POSTGRES_PORT` | `5432` | PostgreSQL port |
| `NESE_POSTGRES_DB` | `nese` | PostgreSQL database |
| `NESE_POSTGRES_USER` | `nese` | PostgreSQL role |
| `NESE_POSTGRES_PASSWORD` | Required | PostgreSQL password |
| `NESE_DATABASE_PATH` | `data/nese.sqlite3` | SQLite simulation database |
| `NESE_COOKIE_SECURE` | `false` | Add Secure to session cookie |
| `NESE_PORT` | `8765` | Host dashboard port |

## Backups

### SQLite simulation store

Create an online, atomic SQLite backup:

```bash
docker compose exec nese nese backup --output /app/data/nese-backup.sqlite3
docker compose cp nese:/app/data/nese-backup.sqlite3 ./nese-backup.sqlite3
```

### PostgreSQL identity and casework store

Create a compressed PostgreSQL dump:

```bash
docker compose exec -T db pg_dump -U nese -d nese -Fc > nese-postgres.dump
```

Store both backups securely, encrypt them at rest and rotate according to the data-retention policy. They contain user identity metadata and potentially sensitive investigation records. Protect `.env` separately.

### Restore

For PostgreSQL, stop the application, preserve the existing volume/dump, and restore into the PostgreSQL service using a verified dump:

```bash
docker compose stop nese
docker compose exec -T db pg_restore --clean --if-exists -U nese -d nese < nese-postgres.dump
docker compose start nese
```

For SQLite, stop NESE before replacing the database file with a verified online backup. Do not copy over an active SQLite database. Validate both stores using `GET /api/health` and verify important user/case/run records.

## Health and operations

- `GET /api/health` reports SQLite and PostgreSQL status.
- The Compose health checks monitor PostgreSQL readiness and NESE's database health.
- Define database backup frequency, retention and restore drills.
- Restrict host access to the `.env` file, Docker volumes and backup files.
- Review model inputs, units, cost assumptions and emissions factors before relying on results.

## C++ reference build

With CMake 3.20+ and a C++17 compiler:

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel
ctest --test-dir build --output-on-failure
```

## Deployment boundaries

NESE currently has no SSO, MFA, self-service password recovery, multi-tenant organization boundary, horizontal scaling or managed-hosting configuration. The built-in server is not a public internet edge server. Use a separately managed TLS reverse proxy and network restrictions for remote access. It is not an operational grid-control system.
