from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
import secrets
import re

from email_validator import EmailNotValidError, validate_email
from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from app.ai_tools import classify_customer_intent, get_booking_availability, get_customer_reservations, get_restaurant_hours
from app.concierge import concierge_reply, extract_booking_draft
from app.extensions import db, limiter
from app.models import AuditLog, FinancialRecord, PageVisit, Reservation, User
from app.services import (
    MAX_ADVANCE_DAYS, MAX_PARTY_SIZE, SLOT_TIMES, ReservationError,
    SlotUnavailable, business_today, cancel_reservation, create_reservation, format_time_12h, normalise_phone, validate_booking,
)

site = Blueprint("site", __name__)


# Used for unknown usernames so login failures also perform a password-hash check.
_DUMMY_PASSWORD_HASH = generate_password_hash("not-a-real-account-password", method="scrypt")


def _normalise_email(value: str) -> str:
    return validate_email(value.strip(), check_deliverability=False).normalized.lower()


def _safe_internal_next(value: str | None) -> str | None:
    if not value or not value.startswith("/") or value.startswith("//"):
        return None
    if "\\" in value or "\r" in value or "\n" in value:
        return None
    return value


def _is_admin() -> bool:
    return bool(current_user.is_authenticated and current_user.is_admin())


@site.get("/")
def home():
    next_booking = None
    if current_user.is_authenticated:
        next_booking = (
            Reservation.query.filter_by(user_id=current_user.id, status="confirmed")
            .filter(Reservation.service_date >= business_today())
            .order_by(Reservation.service_date, Reservation.service_time).first()
        )
    return render_template("index.html", next_booking=next_booking, slots=SLOT_TIMES)


@site.get("/signup")
@limiter.limit("8 per hour")
def signup():
    if current_user.is_authenticated:
        return redirect(url_for("site.dashboard"))
    return render_template("auth.html", mode="signup")


@site.post("/signup")
@limiter.limit("8 per hour")
def create_account():
    if current_user.is_authenticated:
        return redirect(url_for("site.dashboard"))
    full_name = " ".join(request.form.get("full_name", "").split())[:120]
    email_raw = request.form.get("email", "")[:320]
    phone_raw = request.form.get("phone", "")[:24]
    password = request.form.get("password", "")
    password_confirm = request.form.get("password_confirm", "")
    if not full_name:
        flash("Please enter your full name.", "error")
        return render_template("auth.html", mode="signup", full_name=full_name, email=email_raw, phone=phone_raw), 400
    try:
        email = _normalise_email(email_raw)
    except EmailNotValidError:
        flash("Please enter a valid email address and try again.", "error")
        return render_template("auth.html", mode="signup", full_name=full_name, email=email_raw, phone=phone_raw), 400
    try:
        phone = normalise_phone(phone_raw, request.form.get("country_code", "+91"))
    except ReservationError as exc:
        flash(str(exc), "error")
        return render_template("auth.html", mode="signup", full_name=full_name, email=email, phone=phone_raw), 400
    if len(password) < 4 or len(password) > 128:
        flash("Choose a password between 4 and 128 characters.", "error")
        return render_template("auth.html", mode="signup", full_name=full_name, email=email, phone=phone), 400
    if password != password_confirm:
        flash("The passwords do not match.", "error")
        return render_template("auth.html", mode="signup", full_name=full_name, email=email, phone=phone), 400
    if User.query.filter_by(email=email).first():
        # Avoid disclosing whether an email address already has an account.
        flash("We could not create an account with those details. Try signing in or use another email.", "error")
        return render_template("auth.html", mode="signup"), 400
    guest = User(email=email, role="guest", full_name=full_name, phone=phone)
    guest.set_password(password)
    db.session.add(guest)
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        current_app.logger.warning("Account creation failed for a submitted email address.")
        flash("We could not create your account just now. Please try again.", "error")
        return render_template("auth.html", mode="signup"), 503
    login_user(guest, remember=False, fresh=True)
    return redirect(url_for("site.dashboard"))


@site.get("/login")
@limiter.limit("8 per minute; 40 per hour")
def login():
    if current_user.is_authenticated:
        return redirect(url_for("site.dashboard"))
    return render_template("auth.html", mode="login", next_url=_safe_internal_next(request.args.get("next")))


@site.post("/login")
@limiter.limit("8 per minute; 40 per hour")
def sign_in():
    if current_user.is_authenticated:
        return redirect(url_for("site.dashboard"))
    email_raw = request.form.get("email", "")[:320]
    password = request.form.get("password", "")[:129]
    try:
        email = _normalise_email(email_raw)
    except EmailNotValidError:
        email = ""
    user = User.query.filter_by(email=email).first() if email else None
    hash_ok = user.verify_password(password) if user else check_password_hash(_DUMMY_PASSWORD_HASH, password)
    if user is None or not hash_ok:
        flash("Email or password not recognised.", "error")
        return render_template("auth.html", mode="login", email=email_raw,
                               next_url=_safe_internal_next(request.form.get("next"))), 401
    # Drop any attacker-controlled pre-auth session state before creating a fresh login.
    from flask import session
    session.clear()
    login_user(user, remember=False, fresh=True)
    session.permanent = True
    destination = _safe_internal_next(request.form.get("next"))
    return redirect(destination or url_for("site.dashboard"))


@site.post("/logout")
@login_required
def logout():
    logout_user()
    from flask import session
    session.clear()
    flash("You have securely signed out.", "success")
    return redirect(url_for("site.home"))


@site.get("/dashboard")
@login_required
def dashboard():
    bookings = (
        Reservation.query.filter_by(user_id=current_user.id)
        .order_by(Reservation.service_date.desc(), Reservation.service_time.desc()).limit(50).all()
    )
    activities = (
        AuditLog.query.filter_by(user_id=current_user.id)
        .order_by(AuditLog.created_at.desc()).limit(10).all()
    )
    return render_template("dashboard.html", bookings=bookings, activities=activities, today=business_today())


@site.post("/profile")
@login_required
def update_profile():
    full_name = " ".join(request.form.get("full_name", "").split())[:120]
    phone_raw = request.form.get("phone", "")[:24]
    if not full_name:
        flash("Please enter your full name.", "error")
        return redirect(url_for("site.dashboard"))
    try:
        phone = normalise_phone(phone_raw, request.form.get("country_code", "+91"))
    except ReservationError as exc:
        flash(str(exc), "error")
        return redirect(url_for("site.dashboard"))
    current_user.full_name = full_name
    current_user.phone = phone
    db.session.commit()
    flash("Your profile has been updated.", "success")
    return redirect(url_for("site.dashboard"))


@site.post("/admin/finance")
@login_required
def add_financial_record():
    if not _is_admin():
        return "<h1>Not found</h1>", 404
    try:
        amount_cents = int(float(request.form.get("amount", "0")) * 100)
    except ValueError:
        amount_cents = 0
    if amount_cents <= 0:
        flash("Enter a positive amount.", "error")
        return redirect(url_for("site.admin_dashboard"))


@site.post("/admin/reservations/<int:reservation_id>/edit")
@login_required
def admin_edit_reservation(reservation_id: int):
    if not _is_admin():
        return "<h1>Not found</h1>", 404
    booking = Reservation.query.get_or_404(reservation_id)
    try:
        new_party = int(request.form.get("party_size", booking.party_size))
    except ValueError:
        new_party = booking.party_size
    if not (1 <= new_party <= MAX_PARTY_SIZE):
        flash(f"Party size must be between 1 and {MAX_PARTY_SIZE}.", "error")
        return redirect(url_for("site.admin_dashboard"))
    new_time = request.form.get("service_time", booking.service_time).strip()
    if new_time not in SLOT_TIMES:
        flash("Please choose a valid dining time.", "error")
        return redirect(url_for("site.admin_dashboard"))
    phone_raw = request.form.get("phone", "").strip()
    if phone_raw:
        try:
            booking.phone = normalise_phone(phone_raw, request.form.get("country_code", "+91"))
        except ReservationError as exc:
            flash(str(exc), "error")
            return redirect(url_for("site.admin_dashboard"))
    booking.party_size = new_party
    booking.service_time = new_time
    db.session.commit()
    flash(f"Updated reservation {booking.confirmation_code}.", "success")
    return redirect(url_for("site.admin_dashboard"))


@site.post("/admin/reservations/<int:reservation_id>/delete")
@login_required
def admin_delete_reservation(reservation_id: int):
    if not _is_admin():
        return "<h1>Not found</h1>", 404
    booking = Reservation.query.get_or_404(reservation_id)
    if booking.status == "confirmed":
        cancel_reservation(booking, owner_id=None)
    code = booking.confirmation_code
    db.session.delete(booking)
    db.session.commit()
    flash(f"Deleted reservation {code}.", "success")
    return redirect(url_for("site.admin_dashboard"))
    record_type = request.form.get("record_type", "sale").strip().lower()
    if record_type not in {"sale", "refund", "expense"}:
        record_type = "sale"
    notes = " ".join(request.form.get("notes", "").split())[:200]
    record = FinancialRecord(record_type=record_type, amount_cents=amount_cents, currency="INR", status="paid", notes=notes)
    db.session.add(record)
    db.session.commit()
    flash("Financial record saved.", "success")
    return redirect(url_for("site.admin_dashboard"))


@site.post("/admin/reservations/<int:reservation_id>/edit")
@login_required
def admin_edit_reservation(reservation_id: int):
    if not _is_admin():
        return "<h1>Not found</h1>", 404
    booking = Reservation.query.get_or_404(reservation_id)
    try:
        new_party = int(request.form.get("party_size", booking.party_size))
    except ValueError:
        new_party = booking.party_size
    if not (1 <= new_party <= MAX_PARTY_SIZE):
        flash(f"Party size must be between 1 and {MAX_PARTY_SIZE}.", "error")
        return redirect(url_for("site.admin_dashboard"))
    new_time = request.form.get("service_time", booking.service_time).strip()
    if new_time not in SLOT_TIMES:
        flash("Please choose a valid dining time.", "error")
        return redirect(url_for("site.admin_dashboard"))
    phone_raw = request.form.get("phone", "").strip()
    if phone_raw:
        try:
            booking.phone = normalise_phone(phone_raw, request.form.get("country_code", "+91"))
        except ReservationError as exc:
            flash(str(exc), "error")
            return redirect(url_for("site.admin_dashboard"))
    booking.party_size = new_party
    booking.service_time = new_time
    db.session.commit()
    flash(f"Updated reservation {booking.confirmation_code}.", "success")
    return redirect(url_for("site.admin_dashboard"))


@site.post("/admin/reservations/<int:reservation_id>/delete")
@login_required
def admin_delete_reservation(reservation_id: int):
    if not _is_admin():
        return "<h1>Not found</h1>", 404
    booking = Reservation.query.get_or_404(reservation_id)
    if booking.status == "confirmed":
        cancel_reservation(booking, owner_id=None)
    code = booking.confirmation_code
    db.session.delete(booking)
    db.session.commit()
    flash(f"Deleted reservation {code}.", "success")
    return redirect(url_for("site.admin_dashboard"))


@site.route("/reserve", methods=["GET", "POST"])
@login_required
@limiter.limit("10 per minute; 40 per day", methods=["POST"])
def reserve():
    if request.method == "GET":
        slot_options = [(t, format_time_12h(t)) for t in SLOT_TIMES]
        return render_template("reserve.html", slots=slot_options,
                               today=business_today().isoformat(),
                               last_day=(business_today() + timedelta(days=MAX_ADVANCE_DAYS)).isoformat(),
                               request_key=secrets.token_urlsafe(24))
    request_key = request.form.get("request_key", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,64}", request_key):
        flash("Please refresh the reservation form and try again.", "error")
        return redirect(url_for("site.reserve"))
    existing = Reservation.query.filter_by(user_id=current_user.id, request_key=request_key).first()
    if existing:
        flash(f"Your table is confirmed. Confirmation {existing.confirmation_code}.", "success")
        return redirect(url_for("site.dashboard"))
    try:
        phone_raw = request.form.get("phone", "")
        country_code = request.form.get("country_code", "+91")
        phone = normalise_phone(phone_raw, country_code) if phone_raw.strip() else (current_user.phone or "")
        if not phone:
            raise ReservationError("Please enter a valid phone number.")
        booking_date, party_size = validate_booking(
            request.form.get("reservation_date", ""),
            request.form.get("time", ""),
            request.form.get("party_size", ""),
            request.form.get("special_request", ""),
        )
        booking = create_reservation(
            user_id=current_user.id, service_date=booking_date,
            service_time=request.form.get("time", ""), party_size=party_size,
            special_request=request.form.get("special_request", ""), request_key=request_key,
            phone=phone,
        )
    except SlotUnavailable as exc:
        flash(str(exc), "error")
        return redirect(url_for("site.reserve"))
    except ReservationError as exc:
        flash(str(exc), "error")
        return redirect(url_for("site.reserve"))
    except IntegrityError:
        db.session.rollback()
        # A second simultaneous submission may arrive before the first commit.
        replay = Reservation.query.filter_by(user_id=current_user.id, request_key=request_key).first()
        if replay:
            flash(f"Your table is confirmed. Confirmation {replay.confirmation_code}.", "success")
            return redirect(url_for("site.dashboard"))
        current_app.logger.warning("Reservation insert failed a database integrity check.")
        flash("We couldn't save that reservation. Please choose a time and try again.", "error")
        return redirect(url_for("site.reserve"))
    flash(
        f"Your table reservation has been confirmed! "
        f"Booking reference: {booking.confirmation_code} · "
        f"Date: {booking.service_date.strftime('%b %d, %Y')} · "
        f"Time: {booking.service_time} · "
        f"Guests: {booking.party_size} · "
        f"Table: Assigned at dining room ({booking.party_size}-guest seating).",
        "success",
    )
    return redirect(url_for("site.dashboard"))


@site.post("/reservations/<int:reservation_id>/cancel")
@login_required
def cancel_booking(reservation_id: int):
    query = Reservation.query.filter_by(id=reservation_id)
    if not _is_admin():
        query = query.filter_by(user_id=current_user.id)
    booking = query.first_or_404()
    if cancel_reservation(booking, owner_id=None if _is_admin() else current_user.id):
        flash("The reservation has been cancelled.", "success")
    else:
        flash("This reservation is already cancelled or can no longer be changed.", "info")
    return redirect(url_for("site.admin_dashboard") if _is_admin() else url_for("site.dashboard"))


@site.get("/admin/export.csv")
@login_required
def admin_export_csv():
    if not _is_admin():
        return "<h1>Not found</h1>", 404
    import csv
    import io
    from flask import Response
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Confirmation Code", "Date", "Time", "Guests", "Phone", "Status"])
    for r in Reservation.query.order_by(Reservation.service_date.desc()).all():
        writer.writerow([r.confirmation_code, r.service_date.isoformat(), r.service_time, r.party_size, r.phone, r.status])
    return Response(buf.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=reservations.csv"})


@site.get("/admin")
@login_required
def admin_dashboard():
    if not _is_admin():
        return "<h1>Not found</h1>", 404
    from sqlalchemy import func
    recent = Reservation.query.order_by(Reservation.created_at.desc()).limit(12).all()
    q = request.args.get("q", "").strip()[:120]
    cust_query = User.query.filter_by(role="guest")
    if q:
        cust_query = cust_query.filter((User.full_name.ilike(f"%{q}%")) | (User.email.ilike(f"%{q}%")))
    customers = cust_query.order_by(User.created_at.desc()).limit(25).all()
    totals = {
        "all": Reservation.query.count(),
        "confirmed": Reservation.query.filter_by(status="confirmed").count(),
        "cancelled": Reservation.query.filter_by(status="cancelled").count(),
        "guests": User.query.count(),
    }
    visitor_stats = {
        "page_visits": PageVisit.query.count(),
        "unique_visitors": db.session.query(func.count(func.distinct(PageVisit.visitor_token))).scalar() or 0,
        "registered_customers": User.query.filter_by(role="guest").count(),
    }
    fin_rows = FinancialRecord.query.order_by(FinancialRecord.created_at.desc()).limit(20).all()
    sales = sum(r.amount_cents for r in fin_rows if r.record_type == "sale") / 100
    refunds = sum(r.amount_cents for r in fin_rows if r.record_type == "refund") / 100
    expenses = sum(r.amount_cents for r in fin_rows if r.record_type == "expense") / 100
    finance_summary = {"sales": sales, "refunds": refunds, "expenses": expenses, "profit": sales - refunds - expenses}
    audit_logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(15).all()
    return render_template(
        "admin.html",
        recent=recent,
        totals=totals,
        visitor_stats=visitor_stats,
        finance_summary=finance_summary,
        fin_rows=fin_rows,
        customers=customers,
        q=q,
        audit_logs=audit_logs,
    )


@site.get("/admin/analytics.json")
@login_required
@limiter.limit("60 per minute")
def admin_analytics():
    if not _is_admin():
        return jsonify(error="Not found"), 404
    last_day = business_today()
    first_day = last_day - timedelta(days=13)
    rows = Reservation.query.filter(
        Reservation.service_date >= first_day, Reservation.service_date <= last_day
    ).all()
    by_date: Counter[str] = Counter()
    by_time: Counter[str] = Counter()
    covers = 0
    for row in rows:
        if row.status == "confirmed":
            by_date[row.service_date.isoformat()] += 1
            by_time[row.service_time] += 1
            covers += row.party_size
    labels = [(first_day + timedelta(days=i)).isoformat() for i in range(14)]
    return jsonify(
        labels=labels,
        bookings=[by_date.get(day, 0) for day in labels],
        slots=[{"time": key, "count": by_time.get(key, 0)} for key, _ in by_time.most_common(5)],
        summary={"confirmed": sum(1 for r in rows if r.status == "confirmed"), "covers": covers,
                 "cancelled": sum(1 for r in rows if r.status == "cancelled")},
    )


@site.post("/api/concierge")
@limiter.limit("20 per minute; 150 per day")
def concierge_api():
    if not request.is_json:
        return jsonify(error="Send a JSON message."), 415
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="A message is required."), 400
    message = payload.get("message")
    if not isinstance(message, str) or not message.strip() or len(message.strip()) > 800:
        return jsonify(error="Ask a question of 1–800 characters."), 400
    guest_name = current_user.full_name if current_user.is_authenticated and current_user.full_name else ""
    intent = classify_customer_intent(message.strip())
    context_note = ""
    if intent == "list_reservations" and current_user.is_authenticated:
        res_list = get_customer_reservations(current_user.id)
        context_note = f"Customer reservations: {res_list[:5]}" if res_list else "Customer has no reservations."
    elif intent == "restaurant_hours":
        context_note = f"Restaurant hours: {get_restaurant_hours()}"
    elif intent == "check_availability":
        draft_check = extract_booking_draft(message.strip())
        if "reservation_date" in draft_check:
            avail = get_booking_availability(date.fromisoformat(str(draft_check["reservation_date"])), int(draft_check.get("party_size", 2)))
            context_note = f"Available slots on {draft_check['reservation_date']}: {[s['time_12'] for s in avail[:6]]}"
    answer, mode = concierge_reply(message.strip(), guest_name=guest_name, context_note=context_note)
    draft = extract_booking_draft(message.strip())
    return jsonify(reply=answer, mode=mode, booking_draft=draft)
