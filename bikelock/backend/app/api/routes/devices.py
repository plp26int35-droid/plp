from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_device
from app.core.crypto import Signer, get_signer
from app.db.session import get_db
from app.models import Device
from app.schemas.device import DeviceEventsAck, DeviceEventsIn, ManifestOut
from app.services import devices as svc

router = APIRouter(prefix="/devices/me", tags=["devices (ESP32)"])


@router.get("/manifest", response_model=ManifestOut)
async def manifest(device: Device = Depends(get_device), db: AsyncSession = Depends(get_db), signer: Signer = Depends(get_signer)):
    """Paquet signe : reservations du crochet, nonces revoques, heure serveur (pour le RTC)."""
    return ManifestOut(manifest=await svc.build_manifest(db, signer, device))


@router.post("/events", response_model=DeviceEventsAck)
async def events(body: DeviceEventsIn, device: Device = Depends(get_device), db: AsyncSession = Depends(get_db)):
    """Envoi du journal (file FRAM). Idempotent sur (device, event_uid) ; l'ESP32 purge ce qui est acquitte."""
    acked, dup = await svc.ingest_events(db, device, body.events)
    return DeviceEventsAck(acked=acked, duplicates=dup)
