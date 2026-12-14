# DineSphere — Intelligent Restaurant Reservations

A complete, responsive Flask restaurant-booking project designed to run locally, inside Google Antigravity, and on an AWS EC2 host. It includes guest accounts, reservations with capacity checks, cancellation, an administrator dashboard with data-backed charts, and an optional AI concierge that can use Groq or Gemini. The interface and images are served from the project itself; there is no front-end build step or required JavaScript CDN.

**Brand:** DineSphere. Alternative names considered: **TableAura**, **SaffronSeat**, and **VelvetTable**. The included sample venue, “The Linden Room,” is fictional placeholder branding—replace it with the restaurant's details before public use.

> This is a strong starter baseline, not a security certification or a substitute for a production review. No passwords, provider keys, default administrator account, or customer sample records are packaged. Browser speech features and live provider calls depend on browser/provider support and credentials.

## What's in the archive

- `app/`: Flask factory, authentication, reservation services, database models, optional provider-backed concierge, templates, styles, and JavaScript.
- `migrations/`: versioned schema changes for development and release deployments.
- `tests/`: HTTP-level checks for authentication, CSRF, booking capacity, ownership and administrator access.
- `deploy/`: Docker image, Compose services, TLS reverse proxy, and EC2 notes/scripts.
- `requirements.txt` contains production dependencies; `requirements-dev.txt` adds the test runner.
- `.env.example`: documented configuration names with blank provider secrets; **copy it to `.env` and fill in your own values**.
- `.agent/workflows/` and `AGENTS.md`: project guidance for Antigravity agent sessions and other code assistants.
- `architecture.md`, `requirements.md`, `SECURITY.md`, `ASSETS.md`: implementation and launch notes.

## Run it locally

Prerequisites: Python 3.11 or newer, `pip`, and a modern browser. PostgreSQL is optional for local evaluation; a local SQLite database is used by default.

### macOS / Linux / Antigravity terminal

```bash
unzip DineSphere.zip
cd dinesphere
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
cp .env.example .env
python -c 'import secrets; print(secrets.token_urlsafe(48))'
```

Put the generated random value in `.env` as `SECRET_KEY`. Keep `.env` private: do not paste it into chat, commit it, or include it in a shared archive. In local development, `APP_ENV=development` is already set in the example. Create the database, then launch Flask:

```bash
flask --app wsgi:app init-db
flask --app wsgi:app run --debug
```

Open `http://127.0.0.1:5000`. Debug mode is only for the developer's own computer; never enable it on EC2.

### Windows PowerShell

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"
flask --app wsgi:app init-db
flask --app wsgi:app run --debug
```

Set your generated `SECRET_KEY` in `.env` before testing account creation. If PowerShell blocks activation, use `.venv\Scripts\python.exe -m pip install -r requirements-dev.txt` and `.venv\Scripts\flask.exe --app wsgi:app run --debug` without changing your machine's execution policy.

## Create the restaurant administrator

In the activated virtual environment, run this in a trusted terminal:

```bash
flask --app wsgi:app create-admin --email owner@example.com
```

The command securely prompts for a passphrase and asks for confirmation when promoting an existing account. Use at least 12 characters. It never creates a known/default admin. On the website, sign in and open **Analytics**. If the command does not accept an email option, run `flask --app wsgi:app create-admin` and follow the prompts.

## Booking behavior

Guests create an account, sign in, select one of ten sample service times, choose a party of 1–12, and confirm a date from today through 120 days ahead. A server-side atomic update protects each date/time's 32-cover capacity; booking success is shown only after the database commits. Guests can only see and cancel their own reservations. The admin can review all bookings and release a booking's capacity. Availability is validated on submission, not guaranteed just because a time appears in the picker. The product deliberately avoids emailing confirmations until an owner selects and configures a verified delivery service.

## Optional Groq / Gemini concierge

The chat works in demonstration/fallback mode without AI keys. Optional provider calls are made **from the server only**. The chat text is transmitted to whichever provider you configure. Never enter payment-card data, passwords, sensitive personal information, or urgent allergy information into the chatbot.

In `.env`, select one provider and add its key privately:

```dotenv
AI_PROVIDER=groq
GROQ_API_KEY=replace-with-your-own-key
GROQ_MODEL=llama-3.3-70b-versatile
```

Or:

```dotenv
AI_PROVIDER=gemini
GEMINI_API_KEY=replace-with-your-own-key
GEMINI_MODEL=gemini-2.5-flash
```

`AI_PROVIDER=auto` prefers Groq and then Gemini when a key is present; `disabled` always serves local demo replies. Model identifiers are configurable because provider model catalogs can change—check the selected provider's current dashboard/docs and account entitlements if a model is no longer available. Provider failures/timeouts produce a generic fallback, never a claimed reservation. This package does **not** include a fine-tuned model or customer-trained weights; it uses the selected provider's general model with a short, server-side concierge instruction. No key is required to run core reservations.

Voice input uses the browser's Web Speech recognition implementation when present; voice output uses browser speech synthesis for the last reply when supported. Speech is an optional, user-initiated browser capability: providers, browser support, accents and privacy/data handling vary. The transcribed chat text may go to the configured AI provider; typed chat always remains available and the assistant never books on a guest's behalf.

## Open in Google Antigravity

1. Extract the ZIP into a project folder.
2. Open that folder (the folder containing `README.md` and `requirements.txt`) in Antigravity.
3. Open its integrated terminal and follow **Run it locally** above. The checked-in `.agent/workflows/dinesphere-dev.md` and `AGENTS.md` guide code assistants to preserve the security controls and not expose `.env`.
4. Start the local Flask server. Use Antigravity's run/debug configuration only for local work; EC2 runs the production container instead.

This is a normal Python repository and does not require a proprietary Antigravity runtime or Claude API. Assistants can edit it, but secrets must remain in a private `.env` or secret manager—not in prompts, source files, or committed configuration.

## Deploy to AWS EC2

The simplest packaged EC2 launch is the Docker Compose profile under `deploy/`. Follow [`deploy/aws/README.md`](deploy/aws/README.md) for the step-by-step process. It provides TLS via Caddy, a Flask/Gunicorn app, private PostgreSQL and Redis containers, health checks, unprivileged app execution, and named persistent database/TLS volumes. Only ports 80 and 443 should normally be public; restrict SSH (22) to your own IP or use AWS Systems Manager Session Manager.

The Compose option keeps the database on the same EC2 host. For a production restaurant with guest data, **prefer a separately network-isolated Amazon RDS PostgreSQL instance**: allow its DB port only from the app's security group, require TLS, use encrypted storage/backups, and put the full DSN/password in AWS Secrets Manager or another protected secret store. Give the EC2 instance an IAM role instead of long-lived AWS access keys. Set up domain DNS, TLS renewal monitoring, OS/container updates, backups, recovery tests, CloudWatch logs/alarms, and an incident plan before accepting real guest data. Do not attach a public IP to PostgreSQL/Redis or enable SSH to `0.0.0.0/0`.

The archive is a project source package, not a running cloud account: you supply AWS infrastructure, the domain, secrets, and provider API keys. See [`SECURITY.md`](SECURITY.md) for the launch checklist.

## Database and schema updates

- Development on SQLite: `flask --app wsgi:app init-db` creates local tables. The optional `DINESPHERE_DATABASE_URL` setting overrides `DATABASE_URL` and is useful for an isolated preview; in a managed preview set it to SQLite so tests and demo logins never touch a shared provisioned database.
- Deployment on PostgreSQL: set `DATABASE_URL`/Compose PostgreSQL credentials and apply the included Alembic migrations with `flask --app wsgi:app db upgrade` before the new application is served. The Docker entrypoint does this on a single-host Compose deployment.
- To create a migration after changing a model: `flask --app wsgi:app db migrate -m "describe the change"`; review the generated migration, test it against a disposable database, and commit both model and migration.
- Back up before applying migrations to data that matters. For a scaled multi-instance release, run the migration exactly once as a release step, not once per web replica.

## Checks

```bash
python -m pytest -q
python -m compileall -q app config.py wsgi.py
```

Run these after installing `requirements-dev.txt`. The Docker image uses only `requirements.txt`, so test tooling is kept out of production. For an advisory check, install `pip-audit` separately and run it against both requirement files before release. Pin and review dependency updates; do not treat this example archive as automatically current.

## More project details

- [`architecture.md`](architecture.md) — architecture, design system, and run-time flows.
- [`requirements.md`](requirements.md) — product behavior and boundaries.
- [`SECURITY.md`](SECURITY.md) — protection layers and EC2 launch checklist.
- [`ASSETS.md`](ASSETS.md) — included photo sources and image-license caveat.
