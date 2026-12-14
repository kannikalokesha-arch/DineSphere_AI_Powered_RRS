# Security notes and EC2 launch checklist

DineSphere ships security controls in application code, but security is an ongoing deployment responsibility. Treat this checklist as a baseline, not as a claim that the app is invulnerable, audited, or compliant with a particular privacy regime.

## Included protections

- **Credentials:** Werkzeug scrypt password hashes; user creation has a 12-character minimum; unknown-user login attempts run a dummy hash check; failures use a generic response. Admin role is granted by a local, interactive CLI only.
- **Sessions:** Flask-signed session cookie has an app-specific name, `HttpOnly`, configurable `Secure`, `SameSite`, path scope and 12-hour lifetime. Production mode refuses to start without an explicit high-entropy `SECRET_KEY`. Use HTTPS and `SESSION_COOKIE_SECURE=true` in production. Never choose cookie security based only on the internal HTTP connection behind a proxy.
- **Request integrity:** Flask-WTF CSRF on POST forms and the chat API; strict route methods; server-side input/date/party/request validation; 1 MiB request limit; SQLAlchemy ORM parameterization; autoescaped Jinja templates.
- **Access control:** guest booking retrieval is constrained by the authenticated user ID, cancellation uses a conditional state transition, and all admin data APIs enforce the role on each request.
- **Booking capacity:** slot occupancy uses a conditional atomic database update inside the same transaction as the reservation row. This prevents the common concurrent read-then-write overbooking race at the defined capacity.
- **AI boundary:** secrets stay server-side; provider requests have connect/read timeouts and capped outputs; no tool calls or booking mutations; browser output uses `textContent`; a fallback is used on provider errors; IP rate limits use private Redis in the included production Compose configuration.
- **Web and container:** self-hosted assets, restrictive Content Security Policy without inline scripts, no debug mode in production, HTTPS reverse proxy, private app/database ports, non-root app user, health checks and `no-new-privileges` in Compose.

## Before EC2 accepts real guests

1. Use a current supported Ubuntu LTS image, patch the OS, install Docker from a trusted source, and use a domain with valid DNS.
2. Restrict EC2 security-group ingress to 80/443 and narrowly restricted SSH (or use Session Manager). Never expose 5432, Redis 6379, Gunicorn 8000, Docker daemon, or admin tools publicly.
3. Generate a new random `SECRET_KEY`; use unique strong PostgreSQL credentials; set `APP_ENV=production`, `SESSION_COOKIE_SECURE=true`, and `DOMAIN=your-real-domain`. Store the `.env` file with owner-only read permissions or, preferably, supply the values from AWS Secrets Manager without writing credentials into shell history or AMIs.
4. Prefer Amazon RDS PostgreSQL for production guest data: private subnet, encrypted storage, automated backups and tested point-in-time restore; allow TLS and accept DB traffic only from the app's security group. Keep EC2 and RDS security groups separate. The included one-host PostgreSQL Compose profile is a convenient single-host demonstration and concentrates app and data failure risk on one instance.
5. Keep provider keys in a secret manager. If enabling AI, configure key access, current model availability, provider retention/training settings, maximum spend/quotas and the privacy disclosure appropriate to your jurisdiction. Do not let guests send confidential details through an AI provider.
6. Verify certificate issuance and renewal, DNS, HSTS policy, backups, restore, OS/app patch procedures, CloudWatch/log retention/alerts and incident contact. Do not store credentials or personal guest notes in public logs.
7. Run `pip-audit -r requirements.txt`, update dependencies when security releases appear, run automated tests and migration tests against a disposable PostgreSQL database, and have a qualified reviewer assess authentication, privacy, backups, deployment networking and any local policy requirements.
8. Replace unlicensed imagery and illustrative venue/availability copy with accurate, authorized business information.

## Limits operators must address

This sample does **not** ship MFA, verified email, reset-password links, outbound mail/SMS, payment capture, service-specific allergy safety, a table-layout seating algorithm, fine-tuned AI weights, AI booking tool use, or a formal pen-test. An admin account is as sensitive as the production database. Protect the machine and secret store, review admin access, make backups and test recovery. Do not run Flask's interactive debug server on an internet-facing host.
