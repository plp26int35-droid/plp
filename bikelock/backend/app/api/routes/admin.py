import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.db.session import get_db
from app.models import Device, Hook, Trip
from app.models.enums import TRIP_SCHEDULED
from app.schemas.admin import DelayIn, DeviceIn, TripIn, UnitIn
from app.services import fleet
from app.services import reservations as res_svc
from app.services.errors import DomainError, NotFound
from app.services.tokens import utcnow

router = APIRouter(prefix="/admin", tags=["admin (prototype)"], dependencies=[Depends(require_admin)])


class Conflict(DomainError):
    status_code, detail = 409, "Conflit (doublon)"


@router.post("/units", status_code=201)
async def create_unit(body: UnitIn, db: AsyncSession = Depends(get_db)):
    try:
        unit = await fleet.create_unit_with_hooks(db, body.label, body.cars, body.hooks_per_car)
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise Conflict("Rame deja existante")
    return {"id": unit.id, "label": unit.label, "hooks": body.cars * body.hooks_per_car}


@router.post("/trips", status_code=201)
async def create_trip(body: TripIn, db: AsyncSession = Depends(get_db)):
    trip = Trip(**body.model_dump(), delay_minutes=0, status=TRIP_SCHEDULED)
    db.add(trip)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise Conflict("Trajet deja existant ou rame inconnue")
    return {"id": trip.id}


@router.post("/trips/{trip_id}/delay")
async def set_delay(trip_id: uuid.UUID, body: DelayIn, db: AsyncSession = Depends(get_db)):
    """Point d'entree du flux temps reel SNCF (a brancher plus tard) : prolonge les fenetres."""
    trip = await db.get(Trip, trip_id)
    if trip is None:
        raise NotFound("Trajet introuvable")
    n = await res_svc.apply_trip_delay(db, trip, body.delay_minutes)
    return {"trip_id": trip.id, "delay_minutes": body.delay_minutes, "reservations_extended": n}


@router.get("/units/{unit_id}/hooks")
async def list_hooks(unit_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    from sqlalchemy import select

    rows = await db.scalars(
        select(Hook).where(Hook.unit_id == unit_id).order_by(Hook.car_number, Hook.hook_number)
    )
    return [{"id": h.id, "car": h.car_number, "hook": h.hook_number, "status": h.status} for h in rows]


@router.post("/devices", status_code=201)
async def register_device(body: DeviceIn, db: AsyncSession = Depends(get_db)):
    dev = Device(**body.model_dump())
    db.add(dev)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise Conflict("Crochet inconnu, deja equipe, ou empreinte deja utilisee")
    return {"id": dev.id}


@router.post("/devices/{device_id}/revoke")
async def revoke_device(device_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    dev = await db.get(Device, device_id)
    if dev is None:
        raise NotFound("Equipement introuvable")
    dev.revoked_at = utcnow()
    await db.commit()
    return {"id": dev.id, "revoked_at": dev.revoked_at}
