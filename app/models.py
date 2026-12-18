from __future__ import annotations

from datetime import date, datetime, timezone

from flask_login import UserMixin
from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(UserMixin, db.Model):
    __tablename__ = "user"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    email: Mapped[str] = mapped_column(String(254), unique=True, nullable=False, index=True)
    phone: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="guest", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    reservations: Mapped[list[Reservation]] = relationship(
        back_populates="guest",
        lazy="select",
        cascade="all, delete-orphan",
    )
    __table_args__ = (CheckConstraint("role IN ('guest', 'admin')", name="ck_user_role"),)

    def __init__(
        self,
        *,
        email: str,
        role: str = "guest",
        password_hash: str = "",
        full_name: str = "",
        phone: str = "",
    ) -> None:
        self.full_name = full_name
        self.email = email
        self.phone = phone
        self.role = role
        self.password_hash = password_hash

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password, method="scrypt")

    def verify_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    def is_admin(self) -> bool:
        return self.role == "admin"


class SlotInventory(db.Model):
    __tablename__ = "slot_inventory"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    service_date: Mapped[date] = mapped_column(Date, nullable=False)
    service_time: Mapped[str] = mapped_column(String(5), nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=32)
    booked_covers: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    __table_args__ = (
        UniqueConstraint("service_date", "service_time", name="uq_inventory_date_time"),
        CheckConstraint("capacity > 0 AND booked_covers >= 0", name="ck_inventory_capacity"),
    )


class Reservation(db.Model):
    __tablename__ = "reservation"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    confirmation_code: Mapped[str] = mapped_column(String(22), unique=True, nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), nullable=False, index=True
    )
    request_key: Mapped[str] = mapped_column(String(64), nullable=False)
    service_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    service_time: Mapped[str] = mapped_column(String(5), nullable=False)
    party_size: Mapped[int] = mapped_column(Integer, nullable=False)
    phone: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    special_request: Mapped[str] = mapped_column(String(400), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="confirmed", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    guest: Mapped[User] = relationship(back_populates="reservations")
    __table_args__ = (
        UniqueConstraint("user_id", "request_key", name="uq_reservation_request_key"),
        CheckConstraint("party_size BETWEEN 1 AND 12", name="ck_reservation_party_size"),
        CheckConstraint("status IN ('confirmed', 'cancelled')", name="ck_reservation_status"),
    )

    def __init__(
        self,
        *,
        confirmation_code: str,
        user_id: int,
        request_key: str,
        service_date: date,
        service_time: str,
        party_size: int,
        phone: str = "",
        special_request: str = "",
        status: str = "confirmed",
    ) -> None:
        self.confirmation_code = confirmation_code
        self.user_id = user_id
        self.request_key = request_key
        self.service_date = service_date
        self.service_time = service_time
        self.party_size = party_size
        self.phone = phone
        self.special_request = special_request
        self.status = status


class AuditLog(db.Model):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    details: Mapped[str] = mapped_column(String(400), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class FinancialRecord(db.Model):
    __tablename__ = "financial_record"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reservation_id: Mapped[int | None] = mapped_column(ForeignKey("reservation.id", ondelete="SET NULL"), nullable=True, index=True)
    record_type: Mapped[str] = mapped_column(String(16), nullable=False, default="sale", index=True)
    amount_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="INR")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="paid")
    notes: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class PageVisit(db.Model):
    __tablename__ = "page_visit"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    path: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    visitor_token: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
