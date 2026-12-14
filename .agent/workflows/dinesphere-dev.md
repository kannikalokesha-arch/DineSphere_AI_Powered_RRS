---
description: Safely change and validate the DineSphere Flask restaurant reservation app
---

# DineSphere development workflow

1. Read `AGENTS.md`, `requirements.md` and the relevant section of `SECURITY.md` before editing.
2. Inspect the route, model, migration, template/JS and tests touched by the request. Preserve customer-data isolation and the webdev atomic slot-inventory rules.
3. Never expose `.env` or paste secrets into the model/session. Provider API keys belong in environment/secret storage; AI replies have no access to write bookings.
4. Make a narrow implementation with an automated regression test. Avoid insecure CSRF bypasses, raw HTML rendering and browser-side authorization.
5. Run `python -m pytest -q` and `python -m compileall -q app config.py wsgi.py`; for schema edits, create and review an Alembic migration and test against a disposable database.
6. Explain unimplemented provider/AWS configuration instead of claiming it was tested when it was not.
