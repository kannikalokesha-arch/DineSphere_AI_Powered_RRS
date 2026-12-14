from __future__ import annotations

import secrets
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from flask import current_app
from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.extensions import db
from app.models import Reservation, SlotInventory

SLOT_TIMES = ("17:00", "17:30", "18:00", "18:30", "19:00", "19:30", "20:00", "20:30", "21:00", "21:30")
MAX_ADVANCE_DAYS = 120
MAX_PARTY_SIZE = 12
SLOT_CAPACITY = 32


class ReservationError(ValueError):
    pass


class SlotUnavailable(ReservationError):
    pass


def business_today() -> date:
    timezone_name = current_app.config.get("RESTAURANT_TIMEZONE", "UTC")
    try:
        zone = ZoneInfo(timezone_name)
    except (ValueError, KeyError):
        zone = ZoneInfo("UTC")
    return datetime.now(zone).date()


def validate_booking(raw_date: str, raw_time: str, raw_party_size: str, request_text: str) -> tuple[date, int]:
    try:
        service_date = date.fromisoformat(raw_date)
        party_size = int(raw_party_size)
    except (TypeError, ValueError):
        raise ReservationError("Choose a valid date, time, and party size.") from None
    today = business_today()
    if service_date < today or service_date > today + timedelta(days=MAX_ADVANCE_DAYS):
        raise ReservationError("Reservations are available from today up to 120 days ahead.")
    if raw_time not in SLOT_TIMES:
        raise ReservationError("Please choose one of the listed dining times.")
    if not 1 <= party_size <= MAX_PARTY_SIZE:
        raise ReservationError("For parties larger than 12, please contact the restaurant directly.")
    if len(request_text.strip()) > 400:
        raise ReservationError("Special requests must be 400 characters or fewer.")
    return service_date, party_size


def _ensure_inventory_row(service_date: date, service_time: str) -> None:
    dialect = db.engine.dialect.name
    if dialect == "sqlite":
        statement = sqlite_insert(SlotInventory).values(
            service_date=service_date, service_time=service_time,
            capacity=SLOT_CAPACITY, booked_covers=0,
        ).on_conflict_do_nothing(index_elements=["service_date", "service_time"])
    elif dialect == "postgresql":
        statement = pg_insert(SlotInventory).values(
            service_date=service_date, service_time=service_time,
            capacity=SLOT_CAPACITY, booked_covers=0,
        ).on_conflict_do_nothing(index_elements=["service_date", "service_time"])
    else:
        raise RuntimeError("DineSphere supports SQLite for development and PostgreSQL for deployments.")
    db.session.execute(statement)


def create_reservation(*, user_id: int, service_date: date, service_time: str,
                       party_size: int, request_key: str, special_request: str = "") -> Reservation:
    existing = Reservation.query.filter_by(user_id=user_id, request_key=request_key).first()
    if existing:
        return existing
    _ensure_inventory_row(service_date, service_time)
    changed = db.session.execute(
        update(SlotInventory)
        .where(
            SlotInventory.service_date == service_date,
            SlotInventory.service_time == service_time,
            SlotInventory.booked_covers + party_size <= SlotInventory.capacity,
        )
        .values(booked_covers=SlotInventory.booked_covers + party_size)
    )
    if changed.rowcount != 1:
        db.session.rollback()
        raise SlotUnavailable("That time has filled up. Please choose another available slot.")
    reservation = Reservation(
        confirmation_code=secrets.token_urlsafe(8), user_id=user_id,
        service_date=service_date, service_time=service_time,
        party_size=party_size, special_request=special_request.strip(), status="confirmed",
        request_key=request_key,
    )
    db.session.add(reservation)
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return reservation


def cancel_reservation(reservation: Reservation, *, owner_id: int | None = None) -> bool:
    query = update(Reservation).where(
        Reservation.id == reservation.id,
        Reservation.status == "confirmed",
    )
    if owner_id is not None:
        query = query.where(Reservation.user_id == owner_id)
    changed = db.session.execute(query.values(status="cancelled"))
    if changed.rowcount != 1:
        db.session.rollback()
        return False
    released = db.session.execute(
        update(SlotInventory)
        .where(
            SlotInventory.service_date == reservation.service_date,
            SlotInventory.service_time == reservation.service_time,
            SlotInventory.booked_covers >= reservation.party_size,
        )
        .values(booked_covers=SlotInventory.booked_covers - reservation.party_size)
    )
    if released.rowcount != 1:
        db.session.rollback()
        raise RuntimeError("Reservation inventory is inconsistent; cancellation was rolled back.")
    db.session.commit()
    return True
