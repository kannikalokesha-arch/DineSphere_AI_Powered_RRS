# DineSphere — Intelligent Restaurant Reservations

A responsive Flask restaurant-booking application designed for simple, single-machine deployment on **AWS EC2 Ubuntu 24.04 LTS** using **Python, Flask, Gunicorn, Nginx, systemd, and SQLite**—with no Docker, PostgreSQL, Redis, or frontend build step required.

> **Free-only & AWS Cost Note:** All software in this repository is free and open-source. Gemini and Groq AI concierge integrations are **optional** and work with free-tier keys (the app falls back to local demo replies when keys are blank). However, **AWS infrastructure (EC2, EBS storage, data transfer, public IPv4/Elastic IP, or a custom domain) may incur charges**. Review current AWS pricing and Free Tier eligibility before launching any resources.

## Repository Structure

- `app/`: Flask application factory, authentication, reservation services, SQLite models, optional Gemini/Groq concierge, Jinja templates, CSS, and vanilla JS.
- `migrations/`: Alembic database migrations (`flask db upgrade`).
- `tests/`: Automated pytest suite covering auth, CSRF, booking capacity, ownership, and admin analytics.
- `deploy/`: `dinesphere.service` (systemd) and `nginx-dinesphere.conf` (Nginx reverse proxy).
- `scripts/backup-sqlite.sh`: Safe online SQLite backup script with integrity verification.
- `requirements.txt` / `requirements-dev.txt`: Production and test dependencies.
- `.env.example`: Safe configuration template with placeholders only.

---

## Local Development (Windows PowerShell)

```powershell
# [Windows PowerShell]
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Paste the generated key into `.env` as `SECRET_KEY`. Then initialize the database and run the app:

```powershell
# [Windows PowerShell]
flask --app wsgi:app init-db
python -m pytest -q
flask --app wsgi:app run
```

---

## Manual AWS EC2 Ubuntu 24.04 Deployment Guide

### 1. Manual AWS Console Setup
1. Create/sign in to your AWS account and review Free Tier eligibility and pricing.
2. Launch an **Ubuntu Server 24.04 LTS** EC2 instance and download your `.pem` SSH key pair.
3. Configure the **EC2 Security Group**:
   - **SSH (22):** Allow only **My IP**.
   - **HTTP (80):** Allow `0.0.0.0/0`.
   - **HTTPS (443):** Allow `0.0.0.0/0` (if using Let's Encrypt).
   - **Do NOT** expose port `8000` (Gunicorn) publicly.

### 2. Connect from Windows PowerShell
```powershell
# [Windows PowerShell]
icacls .\your-key.pem /inheritance:r
icacls .\your-key.pem /grant:r "$($env:USERNAME):(R)"
ssh -i .\your-key.pem ubuntu@<EC2_PUBLIC_IP>
```

### 3. Install Ubuntu Packages
```bash
# [EC2 Ubuntu]
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3 python3-venv python3-pip git nginx sqlite3
```

### 4. Create Service User & Persistent Database Directory
```bash
# [EC2 Ubuntu]
sudo useradd --system --home /opt/dinesphere --shell /usr/sbin/nologin dinesphere
sudo mkdir -p /opt/dinesphere /var/lib/dinesphere /var/backups/dinesphere
sudo chown -R dinesphere:dinesphere /var/lib/dinesphere /var/backups/dinesphere
sudo chmod 750 /var/lib/dinesphere /var/backups/dinesphere
```

### 5. Clone Repository & Install Dependencies
```bash
# [EC2 Ubuntu]
sudo git clone https://github.com/<your-username>/<your-repo>.git /opt/dinesphere
sudo chown -R dinesphere:dinesphere /opt/dinesphere
sudo -u dinesphere python3 -m venv /opt/dinesphere/.venv
sudo -u dinesphere /opt/dinesphere/.venv/bin/pip install --upgrade pip
sudo -u dinesphere /opt/dinesphere/.venv/bin/pip install -r /opt/dinesphere/requirements.txt
```

### 6. Configure `.env` & Initialize Database
```bash
# [EC2 Ubuntu]
sudo -u dinesphere cp /opt/dinesphere/.env.example /opt/dinesphere/.env
sudo -u dinesphere chmod 600 /opt/dinesphere/.env
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```

Edit `/opt/dinesphere/.env` (`sudo -u dinesphere nano /opt/dinesphere/.env`) and set:
- `APP_ENV=production`
- `SECRET_KEY=<generated-key>`
- `DATABASE_PATH=/var/lib/dinesphere/restaurant.db`
- `TRUST_PROXY=true`
- `SESSION_COOKIE_SECURE=false` (set to `true` once HTTPS is enabled)
- Optional: `GEMINI_API_KEY` or `GROQ_API_KEY` (avoid unescaped special characters, or wrap values in single quotes for `systemd` `EnvironmentFile`).

Initialize the database:
```bash
# [EC2 Ubuntu]
sudo -u dinesphere /opt/dinesphere/.venv/bin/flask --app /opt/dinesphere/wsgi.py init-db
```

### 7. Configure systemd & Nginx
```bash
# [EC2 Ubuntu]
sudo cp /opt/dinesphere/deploy/dinesphere.service /etc/systemd/system/dinesphere.service
sudo systemctl daemon-reload
sudo systemctl enable --now dinesphere
sudo systemctl status dinesphere

sudo cp /opt/dinesphere/deploy/nginx-dinesphere.conf /etc/nginx/sites-available/dinesphere
sudo ln -sf /etc/nginx/sites-available/dinesphere /etc/nginx/sites-enabled/dinesphere
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl restart nginx
```

Test locally on the server: `curl -I http://127.0.0.1/`

### 8. Optional Free HTTPS (Certbot / Let's Encrypt)
If you have a domain pointed to your EC2 IP:
```bash
# [EC2 Ubuntu]
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d yourdomain.com
# Then set SESSION_COOKIE_SECURE=true in /opt/dinesphere/.env and restart:
sudo systemctl restart dinesphere
```

### 9. Logs, Backups, Restore, Updates & Rollback
- **View logs:** `sudo journalctl -u dinesphere -n 100 --no-pager`
- **Backup SQLite:** `sudo -u dinesphere bash /opt/dinesphere/scripts/backup-sqlite.sh`
- **Restore SQLite:**
  ```bash
  # [EC2 Ubuntu]
  sudo systemctl stop dinesphere
  sudo -u dinesphere cp /var/lib/dinesphere/restaurant.db /var/lib/dinesphere/restaurant.db.pre-restore
  sudo -u dinesphere sqlite3 /var/lib/dinesphere/restaurant.db ".restore '/var/backups/dinesphere/restaurant-YYYYMMDD-HHMMSS.db'"
  sudo -u dinesphere sqlite3 /var/lib/dinesphere/restaurant.db "PRAGMA integrity_check;"
  sudo systemctl start dinesphere
  ```
- **Safe Update & Rollback:** Always run `backup-sqlite.sh` first, then `git pull`, `pip install -r requirements.txt`, `flask db upgrade` (if migrations exist), and `sudo systemctl restart dinesphere`. To roll back, `git checkout <previous-commit>` and restore the database backup if needed.

---

## GitHub & Secret Safety

Before pushing from Windows PowerShell, verify `.env` and `.db` files are ignored and not tracked:
```powershell
# [Windows PowerShell]
git status
git check-ignore -v .env
```
