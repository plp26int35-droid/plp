from datetime import timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models import Trip, User
from app.models.enums import TRIP_CANCELLED
from app.schemas.reservation import TripOut
from app.services.tokens import utcnow

router = APIRouter(prefix="/trips", tags=["trips"])


@router.get("", response_model=list[TripOut])
async def list_trips(
    origin: str | None = None, destination: str | None = None,
    _: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
):
    """Trajets a venir (non annules)."""
    q = select(Trip).where(Trip.status != TRIP_CANCELLED, Trip.scheduled_arrival >= utcnow() - timedelta(hours=1))
    if origin:
        q = q.where(Trip.origin.ilike(origin))
    if destination:
        q = q.where(Trip.destination.ilike(destination))
    return (await db.scalars(q.order_by(Trip.scheduled_departure).limit(100))).all()
