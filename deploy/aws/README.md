# AWS EC2 deployment

This starter targets a current Ubuntu LTS EC2 instance and a real DNS name. It assumes the domain's A/AAAA record already points to the host. Keep PostgreSQL and Redis on a private container network; only Caddy publishes 80/443. The included Compose database is adequate for a contained single-host evaluation, not resilient production storage.

## 1. Provision and secure the host

Create a patched Ubuntu EC2 instance, preferably large enough for the Flask app, PostgreSQL, Redis and Caddy (a 4 GiB RAM instance is a safer starting point than a micro instance). Attach an encrypted gp3 EBS volume, configure regular updates, monitoring and an instance role for Systems Manager/logging/backups if needed. Avoid static AWS access keys on the instance. In the EC2 security group, allow inbound TCP 80 and 443 from the intended public audience; allow SSH 22 only from your own fixed address, or use Session Manager and close SSH. Never open ports 5432, 6379, 8000 or 2375. Add DNS records and confirm the host can reach public ports before starting Caddy.

Copy this package onto the instance, then install Docker from the supported distribution packages:

```bash
unzip DineSphere.zip
cd dinesphere
sudo bash deploy/aws/install-docker-ubuntu.sh
```

The helper enables the Docker daemon and installs Compose. Docker daemon access is effectively root; don't add untrusted users to its group.

## 2. Set production configuration

```bash
cp deploy/aws/.env.compose.example .env
chmod 600 .env
nano .env
```

Set `DOMAIN` to the live DNS name and replace `SECRET_KEY` and `POSTGRES_PASSWORD` with unique cryptographically random values. One way to create a random string without placing the value directly into shell history is to generate it in a trusted private secret manager and paste it only into the host's root-owned `.env`. For example, run `openssl rand -hex 48` and paste the output into `SECRET_KEY`; run it again for `POSTGRES_PASSWORD`. Use different random values for the application and database. Configure the venue name/time zone. Leave provider keys blank and AI disabled until you have reviewed provider data handling and set a spending limit. Do not commit or attach `.env` to the ZIP.

## 3. Start the production services

```bash
docker compose config --quiet
docker compose build --pull
docker compose up -d
docker compose ps
```

Caddy obtains and renews a publicly trusted certificate automatically after valid DNS and inbound 80/443 are in place. The Flask container applies the versioned Alembic migrations at startup and runs Gunicorn without Flask debug mode. Confirm `https://your-domain/` and `https://your-domain/healthz` load, then review logs and health status:

```bash
docker compose logs --tail=100 web caddy
docker compose ps
```

Create the first administrator from the private host terminal; the passphrase prompt is interactive:

```bash
docker compose exec web flask --app wsgi:app create-admin --email owner@example.com
```

No administrator is automatically created. Keep the command terminal private and don't put the passphrase on the command line.

## 4. Database choice: local Compose or Amazon RDS

**Single-host Compose:** PostgreSQL writes persist in the Docker named volume `postgres_data` on the EC2 EBS volume. That disk remains in the host's failure domain; configure EBS encryption and off-host encrypted backups. Do not run `docker compose down -v` unless you explicitly intend to remove every named volume and its data.

**Preferred for real production guests:** use a separate private Amazon RDS PostgreSQL instance with encryption, backups and TLS; allow inbound 5432 only from the app security group. Store its URL/credentials in AWS Secrets Manager, scope the EC2 role narrowly, and provide a safely encoded `DATABASE_URL` to the container instead of the Compose-generated private DB URL. Mount the AWS RDS CA bundle and use certificate-verifying TLS (`sslmode=verify-full`) with the correct database hostname. Update `docker-compose.yml` so the `web` service no longer depends on the `db` service, then start the database migration only after the RDS secret and connectivity are verified. Do not run migrations from multiple app replicas. Test this deployment change on a disposable RDS/test database first.

## 5. Back up and update

The included `scripts/backup-postgres.sh` writes a compressed SQL dump with restrictive permissions to a local backup directory. Copy encrypted backups off the EC2 host and test restoring to a **separate** database before relying on them. A backup sitting beside the only live database is not disaster recovery. Restrict access to restore operations and never restore over production without an explicit incident plan.

Update after reviewing release notes and running tests/dependency audits. Preserve `.env` and named volumes. Then:

```bash
docker compose build --pull
docker compose up -d --remove-orphans
docker compose ps
```

The entrypoint migrates before Gunicorn starts. For a multi-instance release, run migrations once as a controlled deployment step and prevent web replicas from racing to apply schema changes. Monitor certificate renewals, CPU/memory/disk, 5xx errors, DB connections, application access logs, backup success, and security updates. Follow `../../SECURITY.md` before real customer data is accepted.
