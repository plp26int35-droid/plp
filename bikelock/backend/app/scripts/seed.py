"""Donnees de demo : 1 rame, crochets, 2 trajets, 1 device, 1 utilisateur."""
import asyncio
from datetime import timedelta

from sqlalchemy import select

from app.core.security import hash_password
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.models import Device, Hook, TrainUnit, Trip, User
from app.models.enums import TRIP_SCHEDULED
from app.services import fleet
from app.services.tokens import utcnow

LABEL = "TER 2N NG numero 123"
FINGERPRINT = "dev-fp-0001"


async def main() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with SessionLocal() as db:
        unit = await db.scalar(select(TrainUnit).where(TrainUnit.label == LABEL))
        if unit is None:
            unit = await fleet.create_unit_with_hooks(db, LABEL, cars=2, hooks_per_car=4)
        now = utcnow()
        for i, (num, o, d) in enumerate([("TER 85001", "Valenciennes", "Lille-Flandres"),
                                         ("TER 85003", "Lille-Flandres", "Valenciennes")]):
            dep = now + timedelta(hours=2 + 3 * i)
            exists = await db.scalar(select(Trip).where(Trip.train_number == num, Trip.service_date == dep.date()))
            if not exists:
                db.add(Trip(train_number=num, service_date=dep.date(), unit_id=unit.id, origin=o, destination=d,
                            scheduled_departure=dep, scheduled_arrival=dep + timedelta(hours=1),
                            delay_minutes=0, status=TRIP_SCHEDULED))
        if not await db.scalar(select(User).where(User.email == "demo@bikelock.dev")):
            db.add(User(email="demo@bikelock.dev", password_hash=hash_password("demo12345"), created_at=now))
        hook = await db.scalar(select(Hook).where(Hook.unit_id == unit.id, Hook.car_number == 1, Hook.hook_number == 1))
        if not await db.scalar(select(Device).where(Device.hook_id == hook.id)):
            db.add(Device(hook_id=hook.id, cert_fingerprint=FINGERPRINT,
                          cert_expires_at=now + timedelta(days=365), firmware_version="sim-0.1"))
        await db.commit()
        print("[ok] seed termine")
        print(f"  user      : demo@bikelock.dev / demo12345")
        print(f"  device    : X-Device-Fingerprint: {FINGERPRINT}  (crochet voiture 1 / n°1, id={hook.id})")
        print(f"  unit      : {unit.id}")


if __name__ == "__main__":
    asyncio.run(main())
