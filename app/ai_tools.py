from __future__ import annotations

from datetime import date
from typing import Any

from app.extensions import db
from app.models import AuditLog, Reservation, SlotInventory, User
from app.services import SLOT_CAPACITY, SLOT_TIMES, cancel_reservation, format_time_12h, normalise_phone


def get_customer_profile(user_id: int) -> dict[str, Any] | None:
    user = User.query.get(user_id)
    if user is None:
        return None
    return {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "phone": user.phone,
        "role": user.role,
    }


def get_customer_reservations(user_id: int, status: str | None = None) -> list[dict[str, Any]]:
    query = Reservation.query.filter_by(user_id=user_id)
    if status in {"confirmed", "cancelled"}:
        query = query.filter_by(status=status)
    rows = query.order_by(Reservation.service_date.desc(), Reservation.service_time.desc()).limit(20).all()
    return [
        {
            "id": r.id,
            "confirmation_code": r.confirmation_code,
            "date": r.service_date.isoformat(),
            "time": format_time_12h(r.service_time),
            "party_size": r.party_size,
            "status": r.status,
        }
        for r in rows
    ]


def get_booking_availability(service_date: date, party_size: int = 2) -> list[dict[str, Any]]:
    inventories = {
        inv.service_time: inv
        for inv in SlotInventory.query.filter_by(service_date=service_date).all()
    }
    available = []
    for slot in SLOT_TIMES:
        inv = inventories.get(slot)
        booked = inv.booked_covers if inv else 0
        cap = inv.capacity if inv else SLOT_CAPACITY
        remaining = max(0, cap - booked)
        if remaining >= party_size:
            available.append({"time_24": slot, "time_12": format_time_12h(slot), "remaining_covers": remaining})
    return available


def get_restaurant_hours() -> dict[str, str]:
    return {
        "open": "09:00 AM",
        "close": "10:00 PM",
        "interval": "30 minutes",
        "days": "Daily",
    }


def get_restaurant_contact() -> dict[str, str]:
    return {
        "venue": "The Linden Room",
        "booking_page": "/reserve",
        "dashboard_page": "/dashboard",
    }


def classify_customer_intent(message: str) -> str:
    lower = message.casefold()
    if any(w in lower for w in ("my booking", "my reservation", "upcoming", "status", "history")):
        return "list_reservations"
    if any(w in lower for w in ("available", "availability", "open slot", "free table")):
        return "check_availability"
    if any(w in lower for w in ("hour", "open", "close", "timing")):
        return "restaurant_hours"
    if any(w in lower for w in ("book", "reserve", "table")):
        return "booking_assistance"
    return "general"


def update_customer_name(user_id: int, full_name: str) -> dict[str, Any]:
    cleaned = " ".join(full_name.split())[:120]
    if not cleaned:
        return {"ok": False, "error": "Full name cannot be empty."}
    user = User.query.get(user_id)
    if user is None:
        return {"ok": False, "error": "User not found."}
    user.full_name = cleaned
    db.session.commit()
    record_ai_action(user_id, "update_customer_name", f"Updated name to {cleaned}")
    return {"ok": True, "full_name": user.full_name}


def update_customer_phone(user_id: int, phone: str, country_code: str = "+91") -> dict[str, Any]:
    try:
        normalized = normalise_phone(phone, country_code)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    user = User.query.get(user_id)
    if user is None:
        return {"ok": False, "error": "User not found."}
    user.phone = normalized
    db.session.commit()
    record_ai_action(user_id, "update_customer_phone", "Updated phone number")
    return {"ok": True, "phone": user.phone}


def get_reservation_details(user_id: int, reservation_id: int) -> dict[str, Any] | None:
    r = Reservation.query.filter_by(id=reservation_id, user_id=user_id).first()
    if r is None:
        return None
    return {
        "id": r.id,
        "confirmation_code": r.confirmation_code,
        "date": r.service_date.isoformat(),
        "time": format_time_12h(r.service_time),
        "party_size": r.party_size,
        "phone": r.phone,
        "status": r.status,
    }


def cancel_reservation_for_user(user_id: int, reservation_id: int) -> dict[str, Any]:
    r = Reservation.query.filter_by(id=reservation_id, user_id=user_id).first()
    if r is None:
        return {"ok": False, "error": "Reservation not found."}
    if cancel_reservation(r, owner_id=user_id):
        record_ai_action(user_id, "cancel_reservation", f"Cancelled {r.confirmation_code}")
        return {"ok": True, "confirmation_code": r.confirmation_code}
    return {"ok": False, "error": "Reservation is already cancelled."}


def record_ai_action(user_id: int | None, action: str, result: str) -> None:
    entry = AuditLog(user_id=user_id, action=action[:80], details=result[:400])
    db.session.add(entry)
    db.session.commit()
