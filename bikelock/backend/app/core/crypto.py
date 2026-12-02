"""Signature asymetrique Ed25519 des jetons de reservation (QR) et des manifestes.

Format compact, adapte a un QR code et a un microcontroleur :

    BL1.<payload_b64url>.<signature_b64url>

- payload   : JSON compact UTF-8 (voir services/tokens.py pour les champs)
- signature : Ed25519 sur les octets ASCII de "BL1.<payload_b64url>"

Le backend detient la cle PRIVEE. L'ESP32 ne contient que la cle PUBLIQUE (32 octets)
et verifie localement, sans reseau. Le QR est lisible mais infalsifiable.
Ce module n'importe rien du reste de l'application (hors get_signer) : il peut etre
copie tel quel dans un simulateur ou un outil de test.
"""
from __future__ import annotations

import base64
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

TOKEN_PREFIX = "BL1"      # jeton de reservation
MANIFEST_PREFIX = "BM1"   # manifeste envoye a un equipement


class TokenError(Exception):
    """Erreur de verification. `code` correspond aux reason_code de la table events."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


def b64u_enc(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64u_dec(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def to_epoch(dt: datetime) -> int:
    return int(dt.astimezone(timezone.utc).timestamp())


# ----------------------------------------------------------------- signature
class Signer:
    def __init__(self, private_key: Ed25519PrivateKey, key_id: str):
        self._priv = private_key
        self.key_id = key_id
        self.public_key = private_key.public_key()

    @classmethod
    def from_pem_file(cls, path: str, key_id: str) -> "Signer":
        p = Path(path)
        if not p.exists():
            raise RuntimeError(
                f"Cle privee Ed25519 introuvable : {path}. Lancez `make keys` d'abord."
            )
        key = serialization.load_pem_private_key(p.read_bytes(), password=None)
        if not isinstance(key, Ed25519PrivateKey):
            raise RuntimeError("La cle fournie n'est pas une cle Ed25519")
        return cls(key, key_id)

    def sign(self, prefix: str, payload: dict[str, Any]) -> str:
        body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
        head = f"{prefix}.{b64u_enc(body)}"
        sig = self._priv.sign(head.encode("ascii"))
        return f"{head}.{b64u_enc(sig)}"

    def public_raw_b64(self) -> str:
        raw = self.public_key.public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        return base64.b64encode(raw).decode()

    def public_pem(self) -> str:
        return self.public_key.public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        ).decode()


def load_public_key_pem(pem: bytes) -> Ed25519PublicKey:
    key = serialization.load_pem_public_key(pem)
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError("Cle publique non Ed25519")
    return key


# -------------------------------------------------------------- verification
def verify_signed(prefix: str, token: str, public_key: Ed25519PublicKey) -> dict[str, Any]:
    """Verifie le format + la signature, retourne le payload. Ne verifie PAS les dates."""
    parts = token.strip().split(".")
    if len(parts) != 3 or parts[0] != prefix:
        raise TokenError("MALFORMED", "format attendu PREFIX.payload.signature")
    try:
        sig = b64u_dec(parts[2])
        public_key.verify(sig, f"{parts[0]}.{parts[1]}".encode("ascii"))
    except InvalidSignature:
        raise TokenError("SIGNATURE_INVALID")
    except Exception as exc:  # base64 invalide, etc.
        raise TokenError("MALFORMED", str(exc))
    try:
        return json.loads(b64u_dec(parts[1]))
    except Exception as exc:
        raise TokenError("MALFORMED", str(exc))


def verify_reservation_token(
    token: str,
    public_key: Ed25519PublicKey,
    *,
    now: datetime,
    expected_hook_id: str | None = None,
    manifest: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Logique executee par l'ESP32 (ici en Python pour tests/simulation).

    Ordre : signature -> plafond `exp` -> crochet -> revocation -> fenetre.
    La fenetre fait foi dans le manifeste (prolongee en cas de retard) ; a defaut
    on retombe sur la fenetre embarquee dans le jeton.
    """
    p = verify_signed(TOKEN_PREFIX, token, public_key)
    t = to_epoch(now)

    if t > p["exp"]:
        raise TokenError("EXPIRED", "plafond de securite depasse")
    if expected_hook_id is not None and p["hid"] != expected_hook_id:
        raise TokenError("WRONG_HOOK")

    vf, vt = p["vf"], p["vt"]
    if manifest is not None:
        if p["n"] in set(manifest.get("revoked", [])):
            raise TokenError("REVOKED")
        for r in manifest.get("reservations", []):
            if r["rid"] == p["rid"] and r["n"] == p["n"]:
                vf, vt = r["vf"], r["vt"]
                break
    if t < vf:
        raise TokenError("NOT_YET_VALID")
    if t > vt:
        raise TokenError("EXPIRED", "hors fenetre de reservation")
    return p


# ------------------------------------------------------------- singleton app
_signer: Signer | None = None


def get_signer() -> Signer:
    global _signer
    if _signer is None:
        from app.core.config import get_settings

        s = get_settings()
        _signer = Signer.from_pem_file(s.ed25519_private_key_path, s.key_id)
    return _signer
