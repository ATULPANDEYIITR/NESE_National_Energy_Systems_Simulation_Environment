# SQLite database and backup

NESE uses a local SQLite database. No database server or additional Python dependency is required.

## Location and permissions

The path is selected by NESE_DATABASE_PATH. The default is data/nese.sqlite3 relative to the process working directory. The parent directory is created automatically. On POSIX systems, NESE attempts to set the database file mode to 0600; on Windows, use host filesystem ACLs to restrict access.

SQLite write-ahead logging (WAL), foreign-key checks and a 10-second busy timeout are enabled. Each request operation opens and closes its own connection to avoid cross-thread connection sharing.

## Schema version 1

| Table | Purpose |
|---|---|
| schema_migrations | Applied schema version |
| scenarios | Name, description, JSON input and timestamps |
| simulation_runs | Immutable input/result snapshots with optional scenario reference |
| audit_events | Scenario and simulation event metadata |

Indexes support recent scenario/run listing and scenario-to-run lookup. Deleting a saved scenario does not delete historical runs; its foreign-key reference is set to null.

## Backup

Use the online backup API through the CLI:

```bash
nese backup --output backups/nese-backup.sqlite3
```

The backup process uses SQLite's Connection.backup interface, which is safe while the database is live and includes committed WAL content. Backups contain scenario inputs and simulation outputs; protect them as sensitive data.

For Docker Compose:

```bash
docker compose exec nese nese backup --output /app/data/nese-backup.sqlite3
docker compose cp nese:/app/data/nese-backup.sqlite3 ./backups/nese-backup.sqlite3
```

## Restore

Stop the application before replacing the active database. Make a separate copy of the current database, copy the verified backup into the persistent data directory using the active database filename, then start NESE. Never replace the SQLite file while the app is running. Validate the restored store through GET /api/health and confirm important scenario/run records.

## Retention and privacy

NESE does not automatically purge old runs or audit events. Define a retention period and backup rotation appropriate to the sensitivity and volume of your data. The run table stores full input and output documents; do not submit confidential operational details to a host without the required access controls.
