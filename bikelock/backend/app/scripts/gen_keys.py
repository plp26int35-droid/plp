"""Genere la paire Ed25519 : ed25519_private.pem (SECRET) + ed25519_public.pem."""
import argparse
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="./secrets")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    priv_p, pub_p = out / "ed25519_private.pem", out / "ed25519_public.pem"
    if priv_p.exists() and not a.force:
        print(f"[!] {priv_p} existe deja (utiliser --force pour ecraser : invalide tous les QR emis)")
        return
    key = Ed25519PrivateKey.generate()
    priv_p.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    pub_p.write_bytes(
        key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
    )
    # DEV : lisible par l'utilisateur non-root du conteneur. En prod : Docker secret / KMS / HSM.
    priv_p.chmod(0o644)
    print(f"[ok] cles ecrites dans {out}/ (ne jamais committer la cle privee)")


if __name__ == "__main__":
    main()
