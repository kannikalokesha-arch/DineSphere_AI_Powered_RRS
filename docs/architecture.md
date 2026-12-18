# DineSphere — System Architecture

## 1. Overview & Design Principles
DineSphere is a server-rendered Python/Flask restaurant reservation application (*The Linden Room* sample venue) built for single-machine reliability with zero frontend build steps, no required JavaScript CDNs, and SQLite persistence.

- **Server-Rendered UI:** Jinja2 templates (`app/templates/`) paired with dependency-free CSS (`site.css`) and vanilla JavaScript (`site.js`, `admin.js`).
- **Atomic Concurrency:** Cover-capacity checks and updates happen atomically inside SQLite transactions.
- **Optional AI Concierge:** Server-side REST integration with **Groq** and **Google Gemini** (with cross-provider fallback and local demo fallback when unconfigured).
- **Two-Way Browser Voice:** Free Web Speech API (`SpeechRecognition` + `speechSynthesis`) with strict state-machine feedback prevention.

---

## 2. High-Level Component Architecture

```mermaid
flowchart LR
    Browser["Browser Client<br/>(HTML5, CSS3, Vanilla JS, Web Speech API)"] -->|HTTP / HTTPS| Proxy["Nginx Reverse Proxy<br/>(Port 80/443, Static Files)"]
    Proxy -->|HTTP 127.0.0.1:8000| Gunicorn["Gunicorn WSGI Server<br/>(wsgi:app via systemd)"]
    Gunicorn --> Flask["Flask App (app/__init__.py)<br/>CSRF, Rate Limiter, Flask-Login"]
    Flask --> Routes["Routes Blueprint (app/routes.py)"]
    Routes --> Services["Booking & Validation (app/services.py)"]
    Routes --> Concierge["AI Concierge (app/concierge.py)"]
    Services --> DB[("SQLite Database<br/>user, slot_inventory, reservation")]
    Concierge -->|HTTPS REST| AI["Groq API / Gemini API<br/>(Optional)"]
```

### Layer Responsibilities
- **Frontend (`app/templates/`, `app/static/`):**
  - `base.html`: Shared layout, CSRF meta tag, and floating concierge dialog.
  - `auth.html`, `reserve.html`, `dashboard.html`, `admin.html`, `index.html`: Guest and admin views.
  - `site.js`: Continuous voice-session state machine (`IDLE` → `GREETING` → `LISTENING` → `PROCESSING` → `SPEAKING`), `sessionStorage` reservation autofill, and double-submit prevention.
- **Application Layer (`app/__init__.py`, `app/routes.py`, `config.py`):**
  - `create_app()` initializes SQLAlchemy, Flask-Migrate, Flask-Login, Flask-WTF (`CSRFProtect`), Flask-Limiter, and security headers (`X-Content-Type-Options`, `Referrer-Policy`, `CSP`).
  - `app/routes.py` handles authentication (`/signup`, `/login`, `/logout`), guest bookings (`/reserve`, `/dashboard`, `/reservations/<id>/cancel`), admin views (`/admin`), and `/api/concierge`.
- **Business Logic (`app/services.py`):**
  - Dynamic 30-minute slot generation (`09:00`–`22:00`, formatted as `hh:mm AM/PM` in UI).
  - International phone validation (`+91` requires exactly 10 national digits; other supported country codes require 7–15 digits).
  - Atomic `SlotInventory` cover-capacity updates (`booked_covers + party_size <= capacity`).
- **AI Concierge (`app/concierge.py`):**
  - `concierge_reply()` calls Groq or Gemini using server-side `.env` keys, falls back to the secondary configured provider on error, and returns `"unavailable"` if both fail.
  - `extract_booking_draft()` parses natural-language date, time, party size, 10-digit phone, and seating preferences into a `booking_draft` payload.

---

## 3. Database Schema & Relationships

```mermaid
erDiagram
    USER ||--o{ RESERVATION : "places"
    USER {
        int id PK
        string full_name
        string email UK
        string phone
        string password_hash
        string role
        datetime created_at
    }
    SLOT_INVENTORY {
        int id PK
        date service_date
        string service_time
        int capacity
        int booked_covers
    }
    RESERVATION {
        int id PK
        string confirmation_code UK
        int user_id FK
        string request_key
        date service_date
        string service_time
        int party_size
        string phone
        string special_request
        string status
        datetime created_at
    }
```

- **Persistence:** Configured via `DATABASE_PATH` in `.env` (default `instance/dinesphere.db` locally; `/var/lib/dinesphere/restaurant.db` on EC2) with `timeout: 30` for SQLite concurrency.
- **Idempotency:** `uq_reservation_request_key` (`user_id`, `request_key`) prevents duplicate bookings on form replay.

---

## 4. Security Architecture

- **Password Hashing:** Werkzeug `scrypt` (`User.set_password`); dummy hash check on unknown login emails to mitigate timing side-channels.
- **CSRF & Sessions:** `Flask-WTF` enforces CSRF tokens on all state-changing forms and `/api/concierge` JSON requests. Session cookies use `HttpOnly`, `SameSite=Lax`, and `Secure` in production.
- **Authorization:** Guest routes require `@login_required` and scope queries by `current_user.id`. Admin routes (`/admin`) return `404` to non-admin users.
- **Secrets & Git Safety:** API keys and `SECRET_KEY` live exclusively in `.env` (ignored by `.gitignore`) and are never exposed to frontend code or logs.

---

## 5. Production Deployment Architecture (AWS EC2 Ubuntu 24.04)

- **Compute:** Single AWS EC2 Ubuntu 24.04 LTS instance with persistent EBS storage.
- **Process Management:** `deploy/dinesphere.service` runs Gunicorn (`127.0.0.1:8000`) as a non-root `dinesphere` system user.
- **Reverse Proxy:** `deploy/nginx-dinesphere.conf` terminates HTTP/HTTPS (optional Certbot/Let's Encrypt), serves `/static/`, and proxies dynamic traffic to `127.0.0.1:8000`.
- **Backups:** `scripts/backup-sqlite.sh` performs online SQLite backups (`sqlite3 ... ".backup"`) with `PRAGMA integrity_check;`.
