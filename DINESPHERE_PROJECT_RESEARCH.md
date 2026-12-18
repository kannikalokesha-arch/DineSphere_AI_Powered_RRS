# DineSphere — Complete Technical Inspection & Presentation Research

> **Scope & Accuracy Note:** This report is based strictly on inspecting the existing DineSphere repository (`c:\Kannika\project\DineSphere`). No source code, database records, or `.env` values were modified for this report, and **the application has not been deployed to AWS**.

---

## 1. Project Overview

- **What DineSphere is:** A server-rendered Flask web application for restaurant table reservations (*The Linden Room* sample venue), with guest accounts, capacity-checked bookings, an administrator dashboard, and an optional AI dining concierge (text and browser voice).
- **Problem it solves:** Manual phone/paper reservations are error-prone, lack real-time cover-capacity tracking, and require staff to manually answer repetitive booking questions.
- **Intended users:**
  - **Guests (Customers):** Register, sign in, book tables, view upcoming/past visits, cancel bookings, and ask the AI concierge questions.
  - **Administrators:** Sign in to a protected `/admin` dashboard to monitor total/confirmed/cancelled bookings, guest counts, and recent reservations.

---

## 2. Verified Technology Stack

| Layer | Technology | Role in DineSphere |
| :--- | :--- | :--- |
| **Frontend** | HTML5, CSS3, Vanilla JavaScript (`app/static/js/site.js`, `admin.js`), Jinja2 | Server-rendered templates, responsive layout, client-side form/voice/autofill behavior (zero frontend build step or JS CDN). |
| **Backend** | Python, Flask (`3.1.3`), `wsgi.py` | Application factory (`create_app`), routing (`app/routes.py`), business logic (`app/services.py`). |
| **Database** | SQLite + SQLAlchemy (`2.0.41`) + Flask-SQLAlchemy (`3.1.1`) + Flask-Migrate (`4.1.0`) | Persistent relational storage (`instance/dinesphere.db` locally; `DATABASE_PATH` configurable) and schema migrations. |
| **Auth & Security** | Flask-Login (`0.6.3`), Flask-WTF (`1.2.2`), Flask-Limiter (`3.12`), Werkzeug `scrypt`, `email-validator` (`2.2.0`) | Session management, CSRF protection, rate limiting, `scrypt` password hashing, and email validation. |
| **AI Concierge (Optional)** | `requests` (`2.33.0`) → Groq (`/chat/completions`) & Google Gemini (`:generateContent`) | Server-side REST calls to Groq/Gemini with cross-provider fallback; falls back to local demo replies if no keys are set. |
| **Voice (Browser)** | Web Speech API (`SpeechRecognition` / `webkitSpeechRecognition`, `window.speechSynthesis`) | Free browser-based two-way voice input and spoken output; requires Chrome/supported browser. |
| **Production Server (Configured)** | Gunicorn (`23.0.0`), `deploy/dinesphere.service`, `deploy/nginx-dinesphere.conf` | WSGI server (`127.0.0.1:8000`), `systemd` service, and Nginx reverse proxy config (for future EC2 deployment). |

---

## 3. System Architecture

```mermaid
flowchart LR
    B["Customer / Admin Browser<br/>(HTML/CSS/JS + Web Speech API)"] -->|HTTP/HTTPS| F["Flask App (app/routes.py)<br/>CSRF, Rate Limiter, Flask-Login"]
    F --> S["Booking & Validation Services<br/>(app/services.py)"]
    F --> C["AI Concierge<br/>(app/concierge.py)"]
    S --> DB[("SQLite Database<br/>user, slot_inventory, reservation")]
    C -->|HTTPS REST| G["Groq API / Gemini API<br/>(Optional)"]
```

**Request Flow:**
1. The browser sends an HTTP request (e.g., `POST /reserve` or `POST /api/concierge`) with a CSRF token and session cookie.
2. Flask's `Flask-WTF` validates CSRF, `Flask-Limiter` enforces rate limits, and `Flask-Login` loads `current_user`.
3. `app/routes.py` delegates validation and atomic capacity updates to `app/services.py` (SQLAlchemy + SQLite) or AI replies to `app/concierge.py`.
4. Flask returns rendered Jinja2 HTML (with flash messages) or JSON (`/api/concierge`, `/healthz`).

---

## 4. Application Workflows

1. **Customer Registration (`GET/POST /signup`):**
   - Collects `full_name` (preserving exact capitalization), `email` (normalized lowercase), `country_code` + `phone` (validated: 10 digits for `+91`, 7–15 for other countries), and `password` (4–128 chars).
   - Checks for duplicate email, hashes password with `scrypt`, commits `User(role="guest")`, and logs the user in.
2. **Customer Login (`GET/POST /login`):**
   - Verifies email + `scrypt` password hash (with a dummy hash check on unknown emails to prevent timing attacks), clears pre-auth session state, and redirects to `/dashboard` (or a safe internal `next` URL).
3. **Reservation & Table Allocation (`GET/POST /reserve`):**
   - Displays 30-minute slots from `09:00 AM` to `10:00 PM` (`SLOT_TIMES` in 24h `HH:MM`).
   - Validates `request_key` (idempotency), `phone`, `reservation_date` (today to +120 days), `time`, `party_size` (1–12), and `special_request`.
   - Atomically increments `SlotInventory.booked_covers` where `booked_covers + party_size <= capacity` (32 covers/slot), preventing overbooking.
   - Generates a unique `confirmation_code` and flashes `"Your table reservation has been confirmed!"` with booking reference, date, time, guests, and table details.
4. **Reservation Management & Cancellation (`/dashboard`, `POST /reservations/<id>/cancel`):**
   - Guests view their own reservations and can cancel confirmed bookings, which atomically decrements `SlotInventory.booked_covers`.
5. **Admin Dashboard (`/admin`):**
   - Restricted to `role == "admin"` (returns `404` to guests). Displays total, confirmed, and cancelled bookings, guest count, and recent reservations.
6. **AI Concierge & Voice (`POST /api/concierge`, `app/static/js/site.js`):**
   - Text or voice input is sent to `/api/concierge`, which returns `reply`, `mode`, and `booking_draft` (extracted date, time, party size, seating preference) to autofill empty `#reservation-form` fields.

---

## 5. Database Structure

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

- **`user`:** Stores registered guests and admins (`role IN ('guest', 'admin')`).
- **`slot_inventory`:** Tracks per-date, per-time cover capacity (`capacity = 32`, `booked_covers >= 0`).
- **`reservation`:** Stores bookings linked to `user.id` with `uq_reservation_request_key` (`user_id`, `request_key`) for idempotency.

---

## 6. Security Architecture

- **Implemented:** `scrypt` password hashing; `Flask-WTF` CSRF tokens on all state-changing forms and JSON `/api/concierge`; `HttpOnly` + `SameSite=Lax` session cookies (`Secure` in production); `Flask-Limiter` rate limiting; SQLAlchemy parameterized queries (no raw SQL interpolation); `404` stealth rejection on `/admin` for non-admins; `.gitignore` excluding `.env` and `instance/*.db`; server-side API keys only.
- **Limitations / Needs Verification:** In-memory rate limiting (`memory://`) is single-process; `SESSION_COOKIE_SECURE` should be `true` once HTTPS is enabled; live browser voice/CSRF/HTTPS behavior in production has not been tested on EC2.

---

## 7. Cloud Computing & Proposed EC2 Architecture *(Proposed Future Hosting — Not Deployed)*

- **Cloud Computing & EC2:** Amazon EC2 provides an on-demand virtual machine (Ubuntu 24.04 LTS) with persistent **Amazon EBS** disk storage (`/var/lib/dinesphere/restaurant.db`).
- **Virtual Environment (`.venv`):** Isolates Python dependencies from the OS.
- **Gunicorn:** Production WSGI server binding to `127.0.0.1:8000` (not public).
- **Nginx:** Reverse proxy listening on ports `80`/`443`, serving `/static/` directly and forwarding dynamic requests to Gunicorn.
- **HTTPS (Optional):** Free Let's Encrypt certificates via Certbot.
- **Conceptual Request Flow:**
  `Customer Browser → Internet → EC2 Instance (Ubuntu 24.04) → Nginx (80/443) → Gunicorn (127.0.0.1:8000) → Flask (wsgi:app) → SQLite (/var/lib/dinesphere/restaurant.db on EBS) → Response`

---

## 8. Testing & Verification Results

- **Python Compile Check:** `.venv\Scripts\python.exe -m compileall -q app config.py wsgi.py` → **Exited 0**.
- **Automated Test Suite:** `.venv\Scripts\python.exe -m pytest -q` → **`13 passed in 15.42s`** (covers home/health/security headers, signup + password hashing, CSRF enforcement, atomic booking capacity & overbooking rejection, idempotent replay, cancellation capacity release, cross-user cancellation block, login failure & safe redirect, admin access control, and concierge fallback).
- **Untested / Manual:** Live browser `SpeechRecognition` / `speechSynthesis` in Chrome, and live AWS EC2 / Nginx / `systemd` / Certbot deployment.

---

## 9. Advantages, Limitations & Future Scope

- **Advantages:** Zero frontend build step, single-machine SQLite simplicity, atomic cover-capacity locking, optional free-tier AI concierge, strong baseline security.
- **Limitations:** SQLite is single-node (not for multi-instance horizontal scaling); browser voice depends on Chrome/Web Speech API support; AI concierge depends on external free-tier quotas.
- **Future Scope:** Automated email/SMS reminders, table-map visual selection, multi-admin audit logs, and scheduled off-site encrypted backups.

---

## 10. Suggested PowerPoint Presentation Structure (16 Slides)

| Slide | Title | Main Points | Visual / Diagram |
| :--- | :--- | :--- | :--- |
| 1 | Title & Introduction | DineSphere — Intelligent Restaurant Reservations; project goal & team/date | Title slide + DineSphere logo |
| 2 | Problem Statement | Manual booking errors, double-booking, no real-time capacity tracking | Comparison: Manual vs. Digital |
| 3 | Project Objectives | Seamless guest booking, atomic capacity, admin analytics, optional AI/voice | Objective icons |
| 4 | Proposed Solution | Server-rendered Flask app + SQLite + optional Gemini/Groq + Web Speech | High-level solution overview |
| 5 | Technology Stack | Python, Flask, SQLAlchemy, SQLite, Jinja2, Vanilla JS, Gunicorn, Nginx | Tech stack grid |
| 6 | System Architecture | Browser → Flask → Services/Concierge → SQLite & External AI | Mermaid Architecture Diagram |
| 7 | Application Workflow | Signup → Login → Reserve → Confirm → Dashboard / Cancel | Step-by-step flow |
| 8 | Customer Features | 12h time slots (9 AM–10 PM), `+91` 10-digit phone, autofill, My Visits | UI screenshots |
| 9 | Table Allocation Logic | Atomic `booked_covers + party_size <= 32` update, idempotency `request_key` | Capacity logic diagram |
| 10 | Database Design | `user`, `slot_inventory`, `reservation` tables & relationships | Mermaid ER Diagram |
| 11 | Security Architecture | `scrypt` hashing, CSRF, rate limiting, parameterized SQL, `.env` | Security layers |
| 12 | Cloud Computing Concepts | EC2, Ubuntu 24.04, EBS, `.venv`, Gunicorn, Nginx, HTTPS | Concept diagram |
| 13 | Proposed EC2 Deployment | Browser → Internet → EC2 → Nginx → Gunicorn → Flask → SQLite | EC2 request flow |
| 14 | Testing & Verification | `13/13` pytest passed, `compileall` passed, manual browser voice notes | Test output summary |
| 15 | Advantages & Limitations | Simplicity & security vs. single-node SQLite & browser voice support | Two-column table |
| 16 | Future Scope & Conclusion | Email/SMS alerts, table map, conclusion & Q&A | Roadmap / Thank You |

---

## 11. Verification Summary

- **Confirmed in Source Code:** Flask 3.1.3, SQLAlchemy 2.0, SQLite, Flask-Login, Flask-WTF, Flask-Limiter, `scrypt` hashing, Groq & Gemini REST integrations, Web Speech API voice & autofill, `13/13` passing pytest tests.
- **Proposed Only (Not Deployed):** AWS EC2 Ubuntu 24.04, Gunicorn + `systemd`, Nginx, and Certbot HTTPS.
- **Manual Browser Verification Needed:** Live Chrome microphone (`SpeechRecognition`) and speaker (`speechSynthesis`) testing.
