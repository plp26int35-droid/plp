from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.routes import admin, auth, devices, reservations, trips
from app.core.config import get_settings
from app.core.crypto import Signer, get_signer
from app.db.base import Base
from app.db.session import engine
from app.services.errors import DomainError
import app.models  # noqa: F401  (enregistre les tables)


@asynccontextmanager
async def lifespan(_: FastAPI):
    get_signer()  # echoue vite si la cle Ed25519 est absente
    if get_settings().auto_create_tables:
        # Dev uniquement. Pour la prod : migrations Alembic (voir README).
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


app = FastAPI(
    title="BikeLock API",
    version="0.1.0",
    description="Reservation de crochets velo en train + jetons QR signes Ed25519.",
    lifespan=lifespan,
)


@app.exception_handler(DomainError)
async def domain_error_handler(_: Request, exc: DomainError):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.get("/health", tags=["meta"])
async def health():
    return {"status": "ok"}


@app.get("/.well-known/bikelock-public-key", tags=["meta"])
async def public_key():
    """Cle publique de verification (a embarquer dans le firmware ESP32)."""
    s: Signer = get_signer()
    return {"kid": s.key_id, "alg": "Ed25519", "public_key_b64": s.public_raw_b64(), "pem": s.public_pem()}


for r in (auth.router, trips.router, reservations.router, devices.router, admin.router):
    app.include_router(r)
