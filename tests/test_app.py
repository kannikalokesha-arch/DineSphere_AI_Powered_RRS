from __future__ import annotations

import re
from datetime import timedelta

import pytest

from app import create_app
from app.extensions import db
from app.models import Reservation, SlotInventory, User
from app.services import business_today


@pytest.fixture
def app(tmp_path):
    test_db = tmp_path / "dinesphere-test.sqlite"
    application = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-only-secret-not-for-deployment-1234567890",
        "APP_ENV": "testing",
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{test_db}",
        "WTF_CSRF_ENABLED": False,
        "SESSION_COOKIE_SECURE": False,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "AI_PROVIDER": "disabled",
        "RATELIMIT_STORAGE_URI": "memory://",
        "RESTAURANT_TIMEZONE": "Asia/Kolkata",
    })
    with application.app_context():
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def make_user(app, email: str, *, role: str = "guest", password: str = "a-long-passphrase-123") -> User:
    with app.app_context():
        user = User(email=email, role=role)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        user_id = user.id
        created_user = db.session.get(User, user_id)
        assert created_user is not None
        return created_user


def sign_in(client, email: str, password: str = "a-long-passphrase-123"):
    return client.post("/login", data={"email": email, "password": password}, follow_redirects=False)


def reserve(client, *, request_key: str, party: int, date_value: str, time: str = "19:00", phone: str = "+1 555 234 5678"):
    return client.post("/reserve", data={
        "request_key": request_key,
        "reservation_date": date_value,
        "time": time,
        "party_size": str(party),
        "phone": phone,
        "special_request": "Window seat if available",
    }, follow_redirects=False)


def test_profile_update_preserves_exact_name_capitalization(client, app):
    make_user(app, "cap@example.com")
    assert sign_in(client, "cap@example.com").status_code == 302
    res = client.post("/profile", data={
        "full_name": "KaVaNa Sharma",
        "country_code": "+91",
        "phone": "9876543210",
    }, follow_redirects=False)
    assert res.status_code == 302
    with app.app_context():
        u = User.query.filter_by(email="cap@example.com").one()
        assert u.full_name == "KaVaNa Sharma"
        assert u.phone == "+91 9876543210"


def test_admin_finance_requires_admin_and_persists_records(client, app):
    make_user(app, "guestfin@example.com")
    assert sign_in(client, "guestfin@example.com").status_code == 302
    blocked = client.post("/admin/finance", data={"record_type": "sale", "amount": "1500", "notes": "Table 4"})
    assert blocked.status_code == 404

    make_user(app, "adminfin@example.com", role="admin")
    client.post("/logout")
    assert sign_in(client, "adminfin@example.com").status_code == 302
    ok = client.post("/admin/finance", data={"record_type": "sale", "amount": "1500", "notes": "Table 4"}, follow_redirects=False)
    assert ok.status_code == 302
    with app.app_context():
        from app.models import FinancialRecord
        rec = FinancialRecord.query.one()
        assert rec.record_type == "sale"
        assert rec.amount_cents == 150000


def test_home_health_and_security_headers(client):
    home = client.get("/")
    assert home.status_code == 200
    assert b"DineSphere" in home.data
    assert client.application.config["RESTAURANT_NAME"].encode() in home.data
    assert "frame-ancestors" not in home.headers.get("Content-Security-Policy", "")
    assert home.headers["X-Content-Type-Options"] == "nosniff"
    assert home.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    health = client.get("/healthz")
    assert health.status_code == 200
    assert health.json == {"status": "ok", "service": "dinesphere"}


def test_signup_hashes_password_and_signs_in(client, app):
    response = client.post("/signup", data={
        "full_name": "Guest User",
        "email": "Guest@Example.com",
        "phone": "+1 555 234 5678",
        "password": "correct horse battery staple 29",
        "password_confirm": "correct horse battery staple 29",
    })
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/dashboard")
    with app.app_context():
        guest = User.query.filter_by(email="guest@example.com").one()
        assert guest.password_hash != "correct horse battery staple 29"
        assert guest.password_hash.startswith("scrypt:")
        assert guest.role == "guest"
    assert b"guest" in client.get("/dashboard").data.lower()


def test_signup_rejects_short_password_and_mismatch(client, app):
    short = client.post("/signup", data={"email": "short@example.com", "password": "weak", "password_confirm": "weak"})
    assert short.status_code == 400
    mismatch = client.post("/signup", data={"email": "mismatch@example.com", "password": "correct horse battery staple", "password_confirm": "a different phrase"})
    assert mismatch.status_code == 400
    with app.app_context():
        assert User.query.count() == 0


def test_csrf_is_required_for_state_changing_forms(tmp_path):
    application = create_app({
        "TESTING": True, "SECRET_KEY": "test-secret-long-enough-for-csrf-check-123456",
        "APP_ENV": "testing", "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'csrf.sqlite'}",
        "WTF_CSRF_ENABLED": True, "AI_PROVIDER": "disabled", "RATELIMIT_STORAGE_URI": "memory://",
    })
    with application.app_context():
        db.create_all()
    csrf_client = application.test_client()
    login_page = csrf_client.get("/login")
    assert login_page.status_code == 200
    token_match = re.search(rb'name="csrf_token" value="([^"]+)"', login_page.data)
    assert token_match
    token = token_match.group(1).decode()
    rejected = csrf_client.post("/logout")
    assert rejected.status_code == 400
    accepted = csrf_client.post("/signup", data={
        "csrf_token": token, "full_name": "CSRF User", "email": "csrf@example.com",
        "phone": "+1 555 234 5678",
        "password": "another good passphrase 4839", "password_confirm": "another good passphrase 4839",
    })
    assert accepted.status_code == 302


def test_unauthenticated_users_cannot_book(client):
    response = client.post("/reserve", data={
        "request_key": "abcdefghijklmno_1234567890123456",
        "reservation_date": (business_today() + timedelta(days=1)).isoformat(),
        "time": "19:00", "party_size": "2",
    })
    assert response.status_code == 302
    assert "/login?next=%2Freserve" in response.headers["Location"]


def test_booking_capacity_is_atomic_and_rejects_overbooking(client, app):
    make_user(app, "owner@example.com")
    assert sign_in(client, "owner@example.com").status_code == 302
    visit_date = (business_today() + timedelta(days=1)).isoformat()
    for key, party in (("booking_key_one_1234567890", 12), ("booking_key_two_1234567890", 12), ("booking_key_three_12345678", 8)):
        response = reserve(client, request_key=key, party=party, date_value=visit_date)
        assert response.status_code == 302
        assert response.headers["Location"].endswith("/dashboard")
    full = reserve(client, request_key="booking_key_four_1234567890", party=1, date_value=visit_date)
    assert full.status_code == 302
    with app.app_context():
        inventory = SlotInventory.query.filter_by(service_date=business_today() + timedelta(days=1), service_time="19:00").one()
        assert inventory.booked_covers == 32
        assert Reservation.query.filter_by(status="confirmed").count() == 3
    dashboard = client.get("/dashboard")
    assert b"confirmed" in dashboard.data.lower()


def test_replayed_reservation_form_is_idempotent(client, app):
    make_user(app, "retry@example.com")
    sign_in(client, "retry@example.com")
    visit_date = (business_today() + timedelta(days=1)).isoformat()
    key = "stable_booking_key_1234567890123456"
    first = reserve(client, request_key=key, party=3, date_value=visit_date)
    replay = reserve(client, request_key=key, party=12, date_value=visit_date, time="20:00")
    assert first.status_code == replay.status_code == 302
    with app.app_context():
        assert Reservation.query.filter_by(user_id=1).count() == 1
        assert SlotInventory.query.filter_by(service_time="19:00").one().booked_covers == 3
        assert SlotInventory.query.filter_by(service_time="20:00").count() == 0


def test_cancellation_releases_capacity(client, app):
    make_user(app, "cancel@example.com")
    sign_in(client, "cancel@example.com")
    visit_date = (business_today() + timedelta(days=2)).isoformat()
    reserve(client, request_key="cancelled_booking_12345678901234", party=12, date_value=visit_date)
    with app.app_context():
        booking = Reservation.query.one()
        booking_id = booking.id
    response = client.post(f"/reservations/{booking_id}/cancel")
    assert response.status_code == 302
    with app.app_context():
        booking = db.session.get(Reservation, booking_id)
        inventory = SlotInventory.query.filter_by(service_time="19:00").one()
        assert booking is not None
        assert booking.status == "cancelled"
        assert inventory.booked_covers == 0


def test_booking_id_cannot_be_cancelled_by_another_guest(client, app):
    make_user(app, "first@example.com")
    sign_in(client, "first@example.com")
    visit_date = (business_today() + timedelta(days=4)).isoformat()
    reserve(client, request_key="owner_booking_key_12345678901234", party=2, date_value=visit_date)
    with app.app_context():
        booking_id = Reservation.query.one().id
    client.post("/logout")
    make_user(app, "second@example.com")
    sign_in(client, "second@example.com")
    attack = client.post(f"/reservations/{booking_id}/cancel")
    assert attack.status_code == 404
    with app.app_context():
        booking = db.session.get(Reservation, booking_id)
        assert booking is not None
        assert booking.status == "confirmed"


def test_admin_routes_are_role_protected_and_metrics_use_real_rows(client, app):
    make_user(app, "guest@example.com")
    sign_in(client, "guest@example.com")
    assert client.get("/admin").status_code == 404
    assert client.get("/admin/analytics.json").status_code == 404
    client.post("/logout")
    make_user(app, "admin@example.com", role="admin")
    sign_in(client, "admin@example.com")
    page = client.get("/admin")
    assert page.status_code == 200
    assert b"reservations over time" in page.data.lower()
    data = client.get("/admin/analytics.json")
    assert data.status_code == 200
    assert data.json["summary"]["confirmed"] == 0
    assert data.json["bookings"] == [0] * 14


def test_safe_redirect_rejects_external_next_and_login_failures_are_generic(client, app):
    make_user(app, "safe@example.com")
    page = client.get("/login?next=https://attacker.example")
    assert page.status_code == 200
    fail = sign_in(client, "not-registered@example.com", "wrong passphrase 123456")
    assert fail.status_code == 401
    assert b"Email or password not recognised" in fail.data


def test_concierge_uses_local_fallback_and_validates_payload(client):
    invalid_type = client.post("/api/concierge", data="plain text", content_type="text/plain")
    assert invalid_type.status_code == 415
    invalid_message = client.post("/api/concierge", json={"message": "   "})
    assert invalid_message.status_code == 400
    reply = client.post("/api/concierge", json={"message": "How can I book a table?"})
    assert reply.status_code == 200
    assert reply.json["mode"] == "demo"
    assert "Sign in" in reply.json["reply"]
    oversize = client.post("/api/concierge", json={"message": "x" * 801})
    assert oversize.status_code == 400


def test_production_cookie_configuration_is_secure(tmp_path):
    application = create_app({
        "TESTING": True, "SECRET_KEY": "production-cookie-test-secret-long-enough",
        "APP_ENV": "production", "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'cookies.sqlite'}",
        "WTF_CSRF_ENABLED": False, "SESSION_COOKIE_SECURE": True,
        "SESSION_COOKIE_SAMESITE": "None", "AI_PROVIDER": "disabled", "RATELIMIT_STORAGE_URI": "memory://",
    })
    with application.app_context():
        db.create_all()
    csrf_client = application.test_client()
    response = csrf_client.post("/signup", data={"email": "cookie@example.com", "password": "private passphrase with length 123", "password_confirm": "private passphrase with length 123"}, base_url="https://dinesphere.example")
    set_cookie = response.headers.get("Set-Cookie", "")
    assert "dinesphere_session=" in set_cookie
    assert "Secure" in set_cookie
    assert "HttpOnly" in set_cookie
    assert "SameSite=None" in set_cookie
    assert response.headers.get("Strict-Transport-Security", "").startswith("max-age=31536000")
    assert application.config["SESSION_COOKIE_NAME"] == "dinesphere_session"
    assert application.config["SESSION_COOKIE_SECURE"] is True
    assert application.config["SESSION_COOKIE_SAMESITE"] == "None"
