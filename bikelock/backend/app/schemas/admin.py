import uuid
from datetime import date

from pydantic import AwareDatetime, BaseModel, Field


class UnitIn(BaseModel):
    label: str
    cars: int = Field(ge=1, le=10)
    hooks_per_car: int = Field(ge=1, le=20)


class TripIn(BaseModel):
    train_number: str
    service_date: date
    unit_id: uuid.UUID
    origin: str
    destination: str
    scheduled_departure: AwareDatetime
    scheduled_arrival: AwareDatetime


class DelayIn(BaseModel):
    delay_minutes: int = Field(ge=0, le=1440)


class DeviceIn(BaseModel):
    hook_id: uuid.UUID
    cert_fingerprint: str
    cert_expires_at: AwareDatetime
    firmware_version: str | None = None
