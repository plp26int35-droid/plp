import uuid
from datetime import date, datetime

from sqlalchemy import Date, ForeignKey, Integer, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import UTCDateTime


class TrainUnit(Base):
    __tablename__ = "train_units"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    label: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)


class Hook(Base):
    __tablename__ = "hooks"
    __table_args__ = (UniqueConstraint("unit_id", "car_number", "hook_number", name="hooks_index_0"),)
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    unit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("train_units.id"), nullable=False)
    car_number: Mapped[int] = mapped_column(Integer, nullable=False)
    hook_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(255), nullable=False)


class Trip(Base):
    __tablename__ = "trips"
    __table_args__ = (UniqueConstraint("train_number", "service_date", name="trips_index_1"),)
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    train_number: Mapped[str] = mapped_column(String(255), nullable=False)
    service_date: Mapped[date] = mapped_column(Date, nullable=False)
    unit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("train_units.id"), nullable=False)
    origin: Mapped[str] = mapped_column(String(255), nullable=False)
    destination: Mapped[str] = mapped_column(String(255), nullable=False)
    scheduled_departure: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    scheduled_arrival: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    delay_minutes: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(255), nullable=False)
