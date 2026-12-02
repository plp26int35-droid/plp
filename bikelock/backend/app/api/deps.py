import hmac
import uuid

import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models import Device, User
from app.services.tokens import utcnow

oauth2 = OAuth2PasswordBearer(tokenUrl="/auth/login")


async def get_current_user(token: str = Depends(oauth2), db: AsyncSession = Depends(get_db)) -> User:
    err = HTTPException(
        status.HTTP_401_UNAUTHORIZED, "Authentification requise", headers={"WWW-Authenticate": "Bearer"}
    )
    try:
        user_id = uuid.UUID(decode_access_token(token))
    except (jwt.PyJWTError, ValueError):
        raise err
    user = await db.get(User, user_id)
    if user is None:
        raise err
    return user


async def require_admin(x_admin_key: str = Header(default="")) -> None:
    if not hmac.compare_digest(x_admin_key, get_settings().admin_api_key):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Cle admin invalide")


async def get_device(
    x_device_fingerprint: str = Header(default=""), db: AsyncSession = Depends(get_db)
) -> Device:
    """PROTOTYPE : l'equipement s'identifie par l'empreinte de son certificat.

    En production, le certificat client est valide par le reverse proxy (mTLS) et seule
    l'empreinte verifiee est transmise au backend. Un en-tete libre n'est PAS une
    authentification suffisante hors environnement de dev.
    """
    dev = await db.scalar(select(Device).where(Device.cert_fingerprint == x_device_fingerprint))
    if dev is None or dev.revoked_at is not None or dev.cert_expires_at < utcnow():
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Equipement non autorise")
    return dev
