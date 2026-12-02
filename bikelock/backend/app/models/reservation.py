import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import UTCDateTime
from app.models.train import Hook, Trip


class Reservation(Base):
    __tablename__ = "reservations"
    __table_args__ = (
        Index("reservations_index_2", "user_id"),
        Index("reservations_index_3", "trip_id", "status"),
        # AJOUT par rapport au script SQL : garde-fou DUR contre la double reservation
        # d'un meme crochet sur un meme trajet (en plus du verrou de ligne applicatif).
        Index(
            "uq_active_hook_per_trip", "trip_id", "hook_id", unique=True,
            postgresql_where=text("status IN ('PENDING','CONFIRMED')"),
            sqlite_where=text("status IN ('PENDING','CONFIRMED')"),
        ),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    trip_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("trips.id"), nullable=False)
    hook_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("hooks.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(255), nullable=False)
    valid_from: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    valid_to: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)

    hook: Mapped[Hook] = relationship(lazy="joined")
    trip: Mapped[Trip] = relationship(lazy="joined")


class Token(Base):
    __tablename__ = "tokens"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    reservation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("reservations.id"), nullable=False)
    nonce: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)  # plafond securite
    used_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
