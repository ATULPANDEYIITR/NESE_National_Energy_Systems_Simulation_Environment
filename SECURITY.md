# Security policy

## Reporting a vulnerability

Please do not publish credentials, private scenario data or exploitable details in a public issue. Use GitHub's private vulnerability reporting or security advisory workflow for this repository when available. Include the affected revision, impact, reproduction steps and a safe proof of concept.

NESE is a planning simulator and must not be connected to operational technology or used as a grid-control component.

## Identity and access

- No public user registration or default credentials are provided.
- Provision the first administrator through the local `nese user-create` command after PostgreSQL is healthy.
- Passwords use salted PBKDF2-HMAC-SHA256 hashes. Plaintext passwords are not stored.
- Opaque session tokens and CSRF tokens are stored as hashes in PostgreSQL.
- Browser sessions use HttpOnly, SameSite=Lax cookies and expire after eight hours.
- All state-changing browser endpoints validate CSRF and same-origin signals.
- Login failures are throttled, and invalid usernames use a dummy password hash verification to reduce username timing differences.
- Role authorization is enforced in the HTTP API, not only through hidden/disabled browser controls.
- Role changes, password resets and account disablement revoke existing sessions.
- The last active administrator cannot be demoted or disabled.

## Data stores

SQLite stores scenario and simulation input/output snapshots. PostgreSQL stores users, session hashes, login limits, cases, case activity and audit events. Restrict filesystem/volume access to both stores and their backups. `.env` contains the PostgreSQL secret and must never be committed.

Protect PostgreSQL dumps, SQLite backups and investigation records as potentially sensitive operational data. Encrypt backup copies at rest and apply an appropriate retention policy.

## Network deployment

The provided Compose deployment publishes the dashboard on host loopback and keeps PostgreSQL on a private network with no host port mapping. The standard-library HTTP server is not a public internet edge server. For remote use, place it behind a separately managed TLS reverse proxy with authentication and firewall/network restrictions; set `NESE_COOKIE_SECURE=true` behind HTTPS.

## Application boundaries

The audit tables provide application activity metadata, not tamper-proof compliance logging. NESE does not currently provide SSO, MFA, account recovery, multi-tenant organizations or centralized secret management. The supplied deployment is a private single-node setup, not a high-availability or horizontally scaled service.
