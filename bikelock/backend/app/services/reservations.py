import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import Hook, Reservation, Token, Trip, User
from app.models.enums import (
    ACTIVE_RESERVATION, HOOK_EN_SERVICE, RES_CANCELLED, RES_CONFIRMED, TRIP_CANCELLED,
)
from app.services import tokens
from app.services.errors import AlreadyReserved, InvalidState, NoHookAvailable, NotFound, TripNotBookable


def window_for(trip: Trip):
    s = get_settings()
    vf = trip.scheduled_departure - timedelta(minutes=s.window_before_departure_min)
    vt = trip.scheduled_arrival + timedelta(minutes=(trip.delay_minutes or 0) + s.window_after_arrival_min)
    return vf, vt


async def _pick_free_hook(db: AsyncSession, trip: Trip, preferred_car: int | None) -> Hook | None:
    taken = select(Reservation.hook_id).where(
        Reservation.trip_id == trip.id, Reservation.status.in_(ACTIVE_RESERVATION)
    )
    stmt = (
        select(Hook)
        .where(Hook.unit_id == trip.unit_id, Hook.status == HOOK_EN_SERVICE, Hook.id.not_in(taken))
        .order_by(Hook.car_number, Hook.hook_number)
        .limit(1)
        # Verrou de ligne : deux requetes concurrentes ne prennent jamais le meme crochet.
        # (ignore par SQLite ; l'index unique partiel reste le garde-fou final)
        .with_for_update(skip_locked=True)
    )
    if preferred_car is not None:
        preferred = await db.scalar(stmt.where(Hook.car_number == preferred_car))
        if preferred is not None:
            return preferred
    return await db.scalar(stmt)


async def create_reservation(
    db: AsyncSession, user: User, trip_id: uuid.UUID, preferred_car: int | None = None
) -> tuple[Reservation, Token]:
    trip = await db.get(Trip, trip_id)
    if trip is None:
        raise NotFound("Trajet introuvable")
    now = tokens.utcnow()
    _, vt = window_for(trip)
    if trip.status == TRIP_CANCELLED or vt < now:
        raise TripNotBookable()

    dup = await db.scalar(
        select(Reservation.id).where(
            Reservation.user_id == user.id,
            Reservation.trip_id == trip.id,
            Reservation.status.in_(ACTIVE_RESERVATION),
        ).limit(1)
    )
    if dup:
        raise AlreadyReserved()

    for _ in range(3):  # reessaie si l'index unique detecte une course
        try:
            async with db.begin_nested():  # SAVEPOINT : operation atomique
                hook = await _pick_free_hook(db, trip, preferred_car)
                if hook is None:
                    raise NoHookAvailable()
                vf, vt = window_for(trip)
                res = Reservation(
                    user_id=user.id, trip=trip, hook=hook,
                    status=RES_CONFIRMED, valid_from=vf, valid_to=vt, created_at=now,
                )
                db.add(res)
                await db.flush()
                tok = await tokens.issue_token(db, res)
        except IntegrityError:
            continue
        await db.commit()
        return res, tok
    raise NoHookAvailable()


async def get_user_reservation(db: AsyncSession, user: User, reservation_id: uuid.UUID) -> Reservation:
    res = await db.scalar(
        select(Reservation).where(Reservation.id == reservation_id, Reservation.user_id == user.id)
    )
    if res is None:
        raise NotFound("Reservation introuvable")
    return res


async def cancel_reservation(db: AsyncSession, res: Reservation) -> Reservation:
    if res.status not in ACTIVE_RESERVATION:
        raise InvalidState("Reservation deja terminee ou annulee")
    res.status = RES_CANCELLED
    await tokens.revoke_tokens(db, res)
    await db.commit()
    return res


async def apply_trip_delay(db: AsyncSession, trip: Trip, delay_minutes: int) -> int:
    """Met a jour le retard et prolonge la fenetre des reservations actives.

    Pas de re-emission de QR : la fenetre fait foi dans le manifeste envoye aux ESP32,
    le QR deja affiche par l'appli reste valable.
    """
    from app.models.enums import TRIP_DELAYED, TRIP_SCHEDULED

    trip.delay_minutes = delay_minutes
    trip.status = TRIP_DELAYED if delay_minutes > 0 else TRIP_SCHEDULED
    _, vt = window_for(trip)
    rows = (
        await db.scalars(
            select(Reservation).where(
                Reservation.trip_id == trip.id, Reservation.status.in_(ACTIVE_RESERVATION)
            )
        )
    ).all()
    for r in rows:
        r.valid_to = vt
    await db.commit()
    return len(rows)
