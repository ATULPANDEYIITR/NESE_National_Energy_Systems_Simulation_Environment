# Security policy

## Supported release

Security fixes are currently handled against the default branch.

## Reporting a vulnerability

Please do not publish credentials, private scenario data or exploitable details in a public issue. Use GitHub's private vulnerability reporting or security advisory workflow for this repository when it is available. Include the affected revision, impact, reproduction steps and any safe proof of concept.

NESE does not currently require secrets, make network calls or connect to operational technology. Do not deploy this simulator as a grid-control component.


## Local dashboard considerations

The optional `nese serve` dashboard binds to `127.0.0.1` by default, accepts same-origin JSON simulation requests, limits request bodies to 1 MB, and sends restrictive content and framing headers. It does not implement user authentication. Keep the default loopback binding; do not expose the development server to untrusted networks. Treat scenario files and outputs as potentially sensitive operational data and keep them out of public repositories.
