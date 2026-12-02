from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://bikelock:bikelock@db:5432/bikelock"
    auto_create_tables: bool = True

    # Auth utilisateur (JWT d'acces, HS256)
    jwt_secret: str = "dev-only-change-me"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 30
    admin_api_key: str = "dev-admin-key"

    # Cles Ed25519 pour signer les jetons de reservation / manifestes
    ed25519_private_key_path: str = "/keys/ed25519_private.pem"
    ed25519_public_key_path: str = "/keys/ed25519_public.pem"
    key_id: str = "k1"

    # Regles metier
    window_before_departure_min: int = 15
    window_after_arrival_min: int = 10
    token_ceiling_hours: int = 48


@lru_cache
def get_settings() -> Settings:
    return Settings()
