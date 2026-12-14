# Repository guidance for Antigravity and code assistants

- This is a Python/Flask application. Keep the server-rendered Flask + Jinja + SQLAlchemy structure; no frontend build tool is needed.
- Treat `requirements.md`, `architecture.md`, and `SECURITY.md` as project constraints. Do not weaken CSRF, session, owner/admin checks, booking-capacity updates, HTTP headers, rate limits or production secret checks for convenience.
- Never add secrets, keys, passwords, session dumps, production DB URLs, or real guest records to source, tests, prompts, logs, sample files or commits. `.env` is private; `.env.example` must contain placeholders only.
- Never trust an identifier supplied by a guest as proof of booking ownership. Never render assistant or guest content as raw HTML. The assistant cannot make or cancel reservations.
- Run `python -m pytest -q` and `python -m compileall -q app config.py wsgi.py` after Python changes. Add tests for permission, CSRF, invalid inputs, transaction boundaries, and regression-sensitive behavior.
- Review every database migration. Do not run destructive migrations or tests against a live production database.
- Keep browser JavaScript dependency-free and local; honor keyboard/screen-reader interaction and `prefers-reduced-motion`.
- When adding provider features, keep requests on the server, use bounded timeouts and request size, check provider current docs/model availability, and disclose material customer data transfer.
- For production, use HTTPS, a secret manager, private RDS, narrowly scoped security groups, backup/restore testing and patching. Do not expose debug, DB, Redis or Gunicorn ports.
