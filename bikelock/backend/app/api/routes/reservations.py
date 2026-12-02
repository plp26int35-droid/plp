import io
import uuid

import qrcode
from fastapi import APIRouter, Depends, Response
from qrcode.constants import ERROR_CORRECT_M
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.crypto import Signer, get_signer
from app.db.session import get_db
from app.models import Reservation, User
from app.schemas.reservation import (
    ReservationCreated, ReservationIn, ReservationOut, TokenResponse,
)
from app.services import reservations as svc
from app.services import tokens
from app.services.errors import InvalidState

router = APIRouter(prefix="/reservations", tags=["reservations"])


@router.post("", response_model=ReservationCreated, status_code=201)
async def create(
    body: ReservationIn, user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db), signer: Signer = Depends(get_signer),
):
    """Cree la reservation, attribue un crochet (atomique) et retourne le jeton signe."""
    res, tok = await svc.create_reservation(db, user, body.trip_id, body.preferred_car)
    return ReservationCreated(
        reservation=ReservationOut.from_model(res),
        token=tokens.sign_token(signer, res, res.hook, tok),
        token_expires_at=tok.expires_at,
    )


@router.get("", response_model=list[ReservationOut])
async def mine(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rows = await db.scalars(
        select(Reservation).where(Reservation.user_id == user.id).order_by(Reservation.created_at.desc())
    )
    return [ReservationOut.from_model(r) for r in rows.unique()]


@router.get("/{reservation_id}", response_model=ReservationOut)
async def detail(reservation_id: uuid.UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return ReservationOut.from_model(await svc.get_user_reservation(db, user, reservation_id))


@router.delete("/{reservation_id}", response_model=ReservationOut)
async def cancel(reservation_id: uuid.UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    res = await svc.get_user_reservation(db, user, reservation_id)
    return ReservationOut.from_model(await svc.cancel_reservation(db, res))


async def _active_res(db, user, reservation_id):
    res = await svc.get_user_reservation(db, user, reservation_id)
    if res.status not in ("PENDING", "CONFIRMED"):
        raise InvalidState("Reservation non active")
    return res


@router.get("/{reservation_id}/token", response_model=TokenResponse)
async def get_token(
    reservation_id: uuid.UUID, user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db), signer: Signer = Depends(get_signer),
):
    """Re-telecharge le jeton courant (Ed25519 est deterministe : meme QR qu'a la creation)."""
    res = await _active_res(db, user, reservation_id)
    tok = await tokens.current_token(db, res) or await tokens.issue_token(db, res)
    await db.commit()
    return TokenResponse(token=tokens.sign_token(signer, res, res.hook, tok), token_expires_at=tok.expires_at)


@router.post("/{reservation_id}/token/reissue", response_model=TokenResponse)
async def reissue(
    reservation_id: uuid.UUID, user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db), signer: Signer = Depends(get_signer),
):
    """Revoque l'ancien jeton (ex. telephone perdu) et en emet un nouveau."""
    res = await _active_res(db, user, reservation_id)
    tok = await tokens.reissue_token(db, res)
    await db.commit()
    return TokenResponse(token=tokens.sign_token(signer, res, res.hook, tok), token_expires_at=tok.expires_at)


@router.get("/{reservation_id}/qr.png", response_class=Response, responses={200: {"content": {"image/png": {}}}})
async def qr_png(
    reservation_id: uuid.UUID, user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db), signer: Signer = Depends(get_signer),
):
    """Aide de dev/test : image du QR. En production l'appli mobile genere le QR localement."""
    res = await _active_res(db, user, reservation_id)
    tok = await tokens.current_token(db, res) or await tokens.issue_token(db, res)
    await db.commit()
    qr = qrcode.QRCode(error_correction=ERROR_CORRECT_M, box_size=6, border=2)
    qr.add_data(tokens.sign_token(signer, res, res.hook, tok))
    buf = io.BytesIO()
    qr.make_image().save(buf, format="PNG")
    return Response(buf.getvalue(), media_type="image/png")
