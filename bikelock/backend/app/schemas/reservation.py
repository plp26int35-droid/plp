import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class TripOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    train_number: str
    service_date: date
    origin: str
    destination: str
    scheduled_departure: datetime
    scheduled_arrival: datetime
    delay_minutes: int | None
    status: str


class ReservationIn(BaseModel):
    trip_id: uuid.UUID
    preferred_car: int | None = Field(default=None, ge=1)


class ReservationOut(BaseModel):
    id: uuid.UUID
    trip_id: uuid.UUID
    hook_id: uuid.UUID
    car_number: int
    hook_number: int
    status: str
    valid_from: datetime
    valid_to: datetime
    created_at: datetime

    @classmethod
    def from_model(cls, r) -> "ReservationOut":
        return cls(
            id=r.id, trip_id=r.trip_id, hook_id=r.hook_id,
            car_number=r.hook.car_number, hook_number=r.hook.hook_number,
            status=r.status, valid_from=r.valid_from, valid_to=r.valid_to, created_at=r.created_at,
        )


class ReservationCreated(BaseModel):
    reservation: ReservationOut
    token: str = Field(description="Contenu du QR : BL1.<payload>.<signature Ed25519>")
    token_expires_at: datetime


class TokenResponse(BaseModel):
    token: str
    token_expires_at: datetime
