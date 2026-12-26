# Security policy

## Supported release

Security fixes are currently handled against the default branch.

## Reporting a vulnerability

Please do not publish credentials, private scenario data or exploitable details in a public issue. Use GitHub's private vulnerability reporting or security advisory workflow for this repository when it is available. Include the affected revision, impact, reproduction steps and any safe proof of concept.

NESE does not currently require secrets, make network calls or connect to operational technology. Do not deploy this simulator as a grid-control component.


## Local dashboard considerations

The nese serve dashboard binds to 127.0.0.1 by default, accepts same-origin JSON requests, limits request bodies to 1 MB, validates scenario dimensions, and sends restrictive content and framing headers. It does not implement user authentication, role-based access, TLS termination or multi-tenant isolation. Keep the default loopback binding. The supplied Docker Compose configuration publishes to host loopback only. For remote use, place the app behind a separately managed TLS reverse proxy with authentication and firewall restrictions.

Saved scenarios, run snapshots and audit metadata are persisted in SQLite. Restrict filesystem access to the database and backups. On POSIX systems, NESE attempts to set the database file to mode 0600; apply appropriate Windows ACLs on Windows hosts. Use nese backup for consistent online backups and protect those files as sensitive data. The audit trail is application metadata, not a tamper-proof compliance log.
