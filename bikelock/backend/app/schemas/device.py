import uuid
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field


class DeviceEventIn(BaseModel):
    event_uid: str = Field(min_length=1, max_length=255)
    type: Literal["LOCK", "UNLOCK", "REFUSED", "FAULT", "EMERGENCY_UNLOCK"]
    reason_code: str | None = Field(default=None, max_length=255)
    reservation_id: uuid.UUID | None = None
    occurred_at: AwareDatetime


class DeviceEventsIn(BaseModel):
    events: list[DeviceEventIn] = Field(max_length=500)


class DeviceEventsAck(BaseModel):
    acked: list[str]
    duplicates: int


class ManifestOut(BaseModel):
    manifest: str = Field(description="BM1.<payload>.<signature Ed25519>")
