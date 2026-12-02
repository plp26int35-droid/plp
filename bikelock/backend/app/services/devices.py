"""Synchronisation avec les controleurs ESP32 : manifeste descendant, evenements montants."""
import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import MANIFEST_PREFIX, Signer, to_epoch
from app.models import Device, Event, Hook, Reservation, Token
from app.models.enums import (
    ACTIVE_RESERVATION, EVT_FAULT, EVT_LOCK, EVT_UNLOCK, HOOK_DEFAUT, RES_COMPLETED, RES_CONFIRMED,
)
from app.schemas.device import DeviceEventIn
from app.services.tokens import utcnow


async def build_manifest(db: AsyncSession, signer: Signer, device: Device) -> str:
    """Paquet signe pour un crochet : reservations valides + nonces revoques + heure serveur.

    L'ESP32 regle son RTC sur `now`, stocke le tout en flash, et s'en sert hors-ligne.
    """
    now = utcnow()
    rows = (
        await db.execute(
            select(Reservation, Token)
            .join(Token, Token.reservation_id == Reservation.id)
            .where(
                Reservation.hook_id == device.hook_id,
                Reservation.status.in_(ACTIVE_RESERVATION),
                Reservation.valid_to >= now - timedelta(hours=1),
                Token.revoked_at.is_(None),
            )
        )
    ).all()
    revoked = (
        await db.scalars(
            select(Token.nonce)
            .join(Reservation, Token.reservation_id == Reservation.id)
            .where(
                Reservation.hook_id == device.hook_id,
                Token.revoked_at.is_not(None),
                Token.expires_at > now,
            )
        )
    ).all()
    payload = {
        "v": 1,
        "kid": signer.key_id,
        "did": str(device.id),
        "hid": str(device.hook_id),
        "now": to_epoch(now),
        "reservations": [
            {"rid": str(r.id), "n": t.nonce, "vf": to_epoch(r.valid_from), "vt": to_epoch(r.valid_to)}
            for r, t in rows
        ],
        "revoked": list(revoked),
    }
    device.last_sync_at = now
    await db.commit()
    return signer.sign(MANIFEST_PREFIX, payload)


async def ingest_events(
    db: AsyncSession, device: Device, events: list[DeviceEventIn]
) -> tuple[list[str], int]:
    """Idempotent : un event_uid deja recu est simplement re-acquitte."""
    now = utcnow()
    known = set()
    ids = {e.reservation_id for e in events if e.reservation_id}
    if ids:
        known = set((await db.scalars(select(Reservation.id).where(Reservation.id.in_(ids)))).all())

    acked: list[str] = []
    duplicates = 0
    for ev in events:
        rid = ev.reservation_id if ev.reservation_id in known else None
        try:
            async with db.begin_nested():
                db.add(
                    Event(
                        device_id=device.id, event_uid=ev.event_uid, reservation_id=rid,
                        type=ev.type, reason_code=ev.reason_code,
                        occurred_at=ev.occurred_at, received_at=now,
                    )
                )
                await db.flush()
        except IntegrityError:
            duplicates += 1
        else:
            await _side_effects(db, device, ev.type, rid, ev)
        acked.append(ev.event_uid)
    device.last_sync_at = now
    await db.commit()
    return acked, duplicates


async def _side_effects(db: AsyncSession, device: Device, etype: str, rid: uuid.UUID | None, ev) -> None:
    if etype == EVT_FAULT:
        hook = await db.get(Hook, device.hook_id)
        if hook:
            hook.status = HOOK_DEFAUT
    if rid is None:
        return
    if etype == EVT_LOCK:
        tok = await db.scalar(
            select(Token).where(Token.reservation_id == rid, Token.revoked_at.is_(None), Token.used_at.is_(None))
        )
        if tok:
            tok.used_at = ev.occurred_at  # 1er verrouillage = jeton "consomme"
    elif etype == EVT_UNLOCK:
        res = await db.get(Reservation, rid)
        if res and res.status == RES_CONFIRMED:
            res.status = RES_COMPLETED
