"""Jetons de reservation (contenu du QR).

Payload (cles courtes pour garder un QR compact) :
    v   version du format (1)
    kid identifiant de la cle de signature
    rid reservation_id          tid trip_id
    hid hook_id (crochet)       car/hk numero de voiture / de crochet (affichage)
    vf/vt fenetre precise (epoch s) au moment de l'emission
    exp plafond de securite (epoch s)   n nonce (unique, pour revocation)
"""
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.crypto import TOKEN_PREFIX, Signer, to_epoch
from app.models import Hook, Reservation, Token


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def sign_token(signer: Signer, res: Reservation, hook: Hook, token: Token) -> str:
    payload = {
        "v": 1,
        "kid": signer.key_id,
        "rid": str(res.id),
        "tid": str(res.trip_id),
        "hid": str(res.hook_id),
        "car": hook.car_number,
        "hk": hook.hook_number,
        "vf": to_epoch(res.valid_from),
        "vt": to_epoch(res.valid_to),
        "exp": to_epoch(token.expires_at),
        "n": token.nonce,
    }
    return signer.sign(TOKEN_PREFIX, payload)


def new_token_row(res: Reservation) -> Token:
    ceiling = res.valid_to + timedelta(hours=get_settings().token_ceiling_hours)
    return Token(reservation_id=res.id, nonce=secrets.token_urlsafe(16), expires_at=ceiling)


async def issue_token(db: AsyncSession, res: Reservation) -> Token:
    tok = new_token_row(res)
    db.add(tok)
    await db.flush()
    return tok


async def current_token(db: AsyncSession, res: Reservation) -> Token | None:
    return await db.scalar(
        select(Token)
        .where(Token.reservation_id == res.id, Token.revoked_at.is_(None))
        .order_by(Token.expires_at.desc())
        .limit(1)
    )


async def revoke_tokens(db: AsyncSession, res: Reservation) -> None:
    rows = (
        await db.scalars(
            select(Token).where(Token.reservation_id == res.id, Token.revoked_at.is_(None))
        )
    ).all()
    now = utcnow()
    for t in rows:
        t.revoked_at = now


async def reissue_token(db: AsyncSession, res: Reservation) -> Token:
    await revoke_tokens(db, res)
    return await issue_token(db, res)
