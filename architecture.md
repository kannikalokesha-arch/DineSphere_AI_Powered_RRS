# DineSphere — Architecture & Design

## Product structure

- **Browser:** Jinja-rendered semantic HTML; self-hosted CSS and small progressive-enhancement JavaScript; no Node build, framework CDN, analytics beacon or third-party front-end script. Static photographs are served locally. Optional speech recognition and speech synthesis use browser APIs only after a guest action.
- **Application:** Flask application factory (`app.create_app`) and WSGI entry (`wsgi:app`). Blueprinted routes handle registration, login, sessions, bookings, administration, health checks, and the public concierge endpoint.
- **Persistence:** SQLAlchemy models with local SQLite support for setup and PostgreSQL/psycopg support in Compose/AWS. Flask-Migrate/Alembic owns deploy-time schema versions. The `slot_inventory` table holds one capacity record per service date/time; dialect-specific atomic upsert plus a conditional SQL `UPDATE` reserves covers without a read-then-write race.
- **Assistant:** Server-only `requests` calls to an explicitly configured Groq-compatible API or Gemini REST API, with capped message length, bounded response length, timeouts and generic fallback. The assistant has no database tools or booking write permission.
- **Deployment:** Non-root Gunicorn container, internal PostgreSQL and Redis services, Caddy reverse proxy with automatic HTTPS, no public application/database ports. A separate RDS/Secrets Manager topology is preferred for customer production workloads; see `deploy/aws/README.md`.

## Route and trust boundaries

`/signup`, `/login`, `/dashboard`, `/reserve`, and `/reservations/<id>/cancel` form the guest account boundary. Flask-Login reads only the signed server-configured application session, and route handlers query the booking together with its owner before display or mutation. Admin handlers require the `admin` role on every route; the public URL being difficult to guess is never considered authorization. `/admin/analytics.json` returns aggregate counters to authorized staff only. `/api/concierge` accepts a bounded, JSON-only, CSRF-protected user question, then returns bounded text. The AI response is rendered with `textContent` in the browser and has no execution or data mutation path.

User-supplied names, requests and messages are not logged. Jinja autoescaping remains enabled. There are no `|safe` renderings of visitor data. SQL is built through SQLAlchemy. All state changes use POST and Flask-WTF CSRF tokens. Cookie name is application-specific (`dinesphere_session`, not a Manus/platform cookie).

## Persistence details and lifecycle

SQLite is strictly a developer convenience. `DINESPHERE_DATABASE_URL` intentionally overrides `DATABASE_URL` for a disposable/local preview, protecting the platform's shared MySQL resource. Otherwise, `DATABASE_URL` selects the application database. Production startup fails if no independent `SECRET_KEY` is set; the Compose database is private to the Docker network. Schema migrations are part of release workflow, not assumed to happen because a table happens to exist. Do not point development/tests at a live database. Back up and review before schema changes. The business-timezone date is set in environment configuration for selection; choose the correct IANA zone for the actual venue.

The code's demo capacity is **32 covers per listed service time**, not a table-by-table seating map. This is an intentionally simple sample capacity rule. For production, replace it with restaurant-verified slot inventory, dining durations, table combination logic, holidays, timezone-aware service calendars, and reservation policy.

## Design direction

Before resolving the styling, three plausible approaches were considered: **Biophilic editorial hospitality** (0.034), **Modern copper-and-ink supper club** (0.028), and **Playful kinetic dining orbit** (0.019). **Biophilic editorial hospitality** was selected to combine the requested vibrance, elegance, professional polish, and memorable motion without an overbusy grid. Probabilities are intentionally rare-sample alternatives; only the selected direction is expanded.

- **Design Movement:** Contemporary biophilic hospitality editorial with restrained modernist geometry and Mediterranean evening light.
- **Core Principles:** (1) Warm clarity over visual noise; (2) an unhurried editorial hierarchy; (3) accessible, low-friction booking on every viewport; (4) confidence through legibility and visibly bounded automation.
- **Color Philosophy:** Deep evergreen suggests trust and intimacy, pale sage signals calm hospitality, and quiet brass marks special actions. Warm parchment prevents the system from feeling clinical.
- **Layout Paradigm:** Magazine-like offset layers, split-page storytelling and arched photography, followed by compact purposeful forms. The narrative layout deliberately breaks away from a repeated centered card grid.
- **Signature Elements:** Orbit-style hand-drawn brand stamp; golden contour rings that move slowly around editorial photos; amber-glow caption and seat motif.
- **Interaction Philosophy:** Motion is low amplitude and supports focus—hover lifts, short page reveals, soft chart entrance. Motion is removed when `prefers-reduced-motion` is active; core booking works without JavaScript.
- **Animation:** One-time downward reveal, subtle six-second float, slow orbital line rotation and quick chart rise, all below ambient/non-blocking motion. No flashing, scroll-jacking, sound-on, or animation-dependent booking state.
- **Typography System:** Local system sans for interface labels and inputs; Georgia/Times serif for expressive dining headlines. No external font service or font-download requirement.
- **Brand Essence:** A considered digital host that gets guests to their place with less back-and-forth. Personality: **warm, assured, quietly curious**.
- **Brand Voice:** Short, sensory and personal, never making unsupported operational promises. Example lines: “A table for what comes next.” “Save a place for good things.”
- **Wordmark & Logo:** A spaced editorial wordmark beside a custom elliptical orbit around a central seat dot; a unique SVG emblem is supplied locally.
- **Signature Brand Color:** Linden evergreen `#29483A`.

## Operational caveats

Image-source and license caveats are recorded in `ASSETS.md`. AI provider/model identifiers and browser speech support can change; verify your own current API entitlement and model list. Provider requests are external data transfers and have no direct link to a booking write. There is no email, password-reset or MFA service. The app provides a practical secure baseline but needs threat-model review, secret-manager configuration, verified email/identity policy, dependency scanning, monitoring, data-retention rules, backups, and restore exercises before handling sensitive customer data.
