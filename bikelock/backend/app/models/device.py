import uuid
from datetime import datetime

from sqlalchemy import BigInteger, ForeignKey, Integer, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import UTCDateTime

# BigInteger autoincrement ne marche pas comme PK sous SQLite : variante Integer pour les tests
_BigPK = BigInteger().with_variant(Integer, "sqlite")


class Device(Base):
    __tablename__ = "devices"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    hook_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("hooks.id"), unique=True, nullable=False)
    cert_fingerprint: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    cert_expires_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    firmware_version: Mapped[str | None] = mapped_column(String(255))
    last_sync_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (UniqueConstraint("device_id", "event_uid", name="events_index_4"),)
    id: Mapped[int] = mapped_column(_BigPK, primary_key=True, autoincrement=True)
    device_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("devices.id"), nullable=False)
    event_uid: Mapped[str] = mapped_column(String(255), nullable=False)
    reservation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("reservations.id"))
    type: Mapped[str] = mapped_column(String(255), nullable=False)
    reason_code: Mapped[str | None] = mapped_column(String(255))
    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)  # heure ESP32
    received_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)  # heure serveur
