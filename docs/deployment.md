# Installation, backup and deployment

## Supported deployment profile

NESE 0.2 is a self-hosted, single-node planning application. The browser dashboard, HTTP API, simulation engine and SQLite database run in one process/container. The supplied Docker Compose profile is intended for a trusted workstation or private host. It binds the published port to host loopback, runs as a non-root user, uses a read-only container root, drops Linux capabilities and persists the SQLite database in a named volume.

The application does not include user authentication. Do not expose it directly to the public internet. For remote team use, place it behind a separately managed TLS reverse proxy with authentication and network restrictions. The simulator remains a planning/learning tool, not an operational grid-control component.

## Local Python installation

Requirements: Python 3.10 or newer.

```bash
python -m venv .venv
python -m pip install --editable .
nese demo
nese serve
```

Open http://127.0.0.1:8765. By default the server creates data/nese.sqlite3 relative to the working directory.

### Configuration

| Setting | Default | Purpose |
|---|---|---|
| NESE_DATABASE_PATH | data/nese.sqlite3 | SQLite file path |
| --host | 127.0.0.1 | Dashboard bind address |
| --port | 8765 | Dashboard TCP port |
| --database | environment/default path | Optional override for nese serve and nese backup |

Example:

```bash
NESE_DATABASE_PATH=/var/lib/nese/nese.sqlite3 nese serve --host 127.0.0.1 --port 8765
```

PowerShell:

```powershell
$env:NESE_DATABASE_PATH = "C:\NESE\data\nese.sqlite3"
nese serve
```

## Docker Compose deployment

Requirements: Docker Engine and Docker Compose v2.

```bash
docker compose build
docker compose up -d
docker compose ps
docker compose logs -f nese
```

Open http://127.0.0.1:8765. The container publishes only on host loopback. Change the local port without editing the Compose file:

```bash
NESE_PORT=9000 docker compose up -d
```

Stop the app without deleting persistent data:

```bash
docker compose down
```

The named volume nese-data contains the database and survives container recreation. Do not use docker compose down -v unless you intentionally want to delete the database volume. For unattended hosts, configure host-level backups and monitor available disk space.

## Database backup and restore

Create a consistent online backup:

```bash
nese backup --output backups/nese-backup.sqlite3
```

For a containerized service, run the backup inside the running app container and copy it out:

```bash
mkdir -p backups
docker compose exec nese nese backup --output /app/data/nese-backup.sqlite3
docker compose cp nese:/app/data/nese-backup.sqlite3 ./backups/nese-backup.sqlite3
```

To restore, stop the service, preserve a copy of the current database, replace the database file in the persistent volume with a verified backup, then start the service. Do not overwrite a live SQLite database using a raw file copy. See database.md.

## Health and operations

- GET /api/health checks the application and SQLite schema version.
- The container health check uses this endpoint.
- Successful simulations are persisted with input and output snapshots.
- Keep database backups encrypted and access-controlled if scenarios contain sensitive operational assumptions.
- Retain backups according to your organisation's data policy.
- Review model inputs, units, cost assumptions and emissions factors before relying on results.

## C++ reference build

With CMake 3.20+ and a C++17 compiler:

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel
ctest --test-dir build --output-on-failure
```

## Deployment boundaries

The included HTTP server is a small standard-library server for private single-node use, not a hardened multi-tenant application server. It has no application login, user roles, TLS termination, horizontal scaling, distributed task queue or remote object storage. Use a trusted reverse proxy and a host firewall for remote access; do not bind the service to a public interface directly. No public hosted deployment is configured by this repository.
