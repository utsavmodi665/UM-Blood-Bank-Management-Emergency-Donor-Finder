# Roadmap / known gaps

Done in this release: hospital portal (verification, isolation, component requests, timeline, slips, availability, profile),
donation recording, notifications, audit log, user management, CSV exports, migrations, lockout, CSRF/XSS fixes, tests.

Not done (see README "Before you go live"):
- Password reset by e-mail, two-factor authentication, e-mail verification of new accounts
- Strict Content-Security-Policy and self-hosted front-end assets
- Hospital team self-management (adding/removing colleagues is by registration number + admin approval)
- Per-component expiry rules beyond a simple default shelf life; blood-group substitution rules for hospitals
- SMS alerts; PostgreSQL deployment is untested
- Browser-based (responsive/visual) testing was not possible in the build environment
