# DineSphere — Product Requirements

## Goals

Deliver a complete professional restaurant reservation website named **DineSphere**, implemented in Python/Flask with a responsive JavaScript/CSS interface and a downloadable project ZIP. It must be easy for a first-time builder to open in Google Antigravity and suitable to self-host on AWS EC2. Website security is a primary design goal.

## Guest experience

- Public, responsive restaurant landing page with elegant, memorable visuals, subtle motion, clear reservation paths, and an accessible navigation system.
- Guest registration and sign-in; credentials are password-hashed. There are no embedded keys or default administrator credentials.
- Authenticated guests can choose a date, fixed restaurant time, and party size, submit a constrained note, see their own reservations, and cancel their own confirmed reservations.
- The server validates every submitted date/time/party/request, enforces date-window and party limits, uses CSRF defenses, and prevents over-booking each slot through atomic database capacity updates.
- Personalized account pages must not permit access to another guest's booking by changing an identifier.

## Restaurant administration

- An `admin` role that is granted only through a trusted CLI command.
- Admin-only dashboard with live counts, a 14-day reservation activity chart, popular confirmed service times, and a recent reservation table.
- Metrics use real application records; never seed misleading synthetic customer/booking analytics.

## Assistant and voice

- The concierge chat works without API credentials in a transparent demonstration/fallback mode.
- Optional server-side integrations support Groq OpenAI-compatible chat completions and Google Gemini API requests, configured only via private environment variables.
- Assistant is informational, cannot mutate reservation data, must not imply a booking is complete, and must not invent availability, menu, pricing, location, or allergy claims.
- Voice input is a progressive enhancement via supported browser speech recognition; optional spoken replies use browser speech synthesis. Typed chat remains available. Speech and chat API failures must not block booking.
- No provider key is sent to the browser. User messages can be sent to the selected provider; the interface/docs advise against entering sensitive information.

## Security and operations

- Secure password hashing; secure, HTTP-only session cookies; CSRF protection on state-changing forms/API; safe SQLAlchemy ORM queries; server-side authorization; generic sign-in failures; provider timeouts and request-size limits; basic per-IP route limits.
- Strict security headers, local static assets, dependency pins, no debug/profiler or default secrets in production, container process runs unprivileged, and secrets/configuration remain out of source and archive.
- SQLite for local development, PostgreSQL for deployment, schema migrations and automated test coverage.
- EC2 deployment starter with Docker Compose, Gunicorn, TLS reverse proxy, health checks, persistent data, secure network/SSH guidance, and an AWS/RDS production recommendation.
- Installation, operation, Antigravity, AI, administrator setup and launch instructions included inside the ZIP.

## Boundaries, assumptions, and non-goals

- “The Linden Room” and menu-like marketing are illustrative placeholders, not real venue claims. Replace them with the operator's approved venue information.
- Demo slots are listed in the interface; current occupancy is enforced at submission, not guaranteed as live availability in the picker.
- This release does not include payments, email delivery/verification, password reset, MFA, SMS, waitlist, calendar sync, image generation, fine-tuned model weights, server-side voice synthesis, or live provider/model availability validation. Add and security-review any such integration before claiming it is available.
- The included example interior photographs have searchable sources but no verified commercial-use license; replace them with licensed or owner-provided photography before a commercial launch.
- Security-first does not mean “errorless,” “unhackable,” a security audit, legal/privacy compliance, or production approval. Operators must patch dependencies, configure secrets/TLS, back up data, test recovery and arrange an independent review appropriate to real customer data.
