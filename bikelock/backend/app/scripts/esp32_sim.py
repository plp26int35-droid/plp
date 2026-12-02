"""Simulateur du controleur ESP32 cote verification (aucun reseau requis).

Exemples (dans le conteneur backend) :
  python -m app.scripts.esp32_sim --pubkey /keys/ed25519_public.pem \
      --hook-id <HOOK_UUID> --token 'BL1.xxx.yyy' [--manifest 'BM1.xxx.yyy']
Code retour 0 = ACCEPTE, 1 = REFUSE (avec reason_code).
"""
import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

from app.core.crypto import MANIFEST_PREFIX, TokenError, load_public_key_pem, verify_reservation_token, verify_signed


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pubkey", required=True)
    ap.add_argument("--token", required=True)
    ap.add_argument("--hook-id", required=True, help="identifiant du crochet de CET ESP32")
    ap.add_argument("--manifest")
    a = ap.parse_args()
    pub = load_public_key_pem(Path(a.pubkey).read_bytes())
    try:
        manifest = verify_signed(MANIFEST_PREFIX, a.manifest, pub) if a.manifest else None
        p = verify_reservation_token(a.token, pub, now=datetime.now(timezone.utc),
                                     expected_hook_id=a.hook_id, manifest=manifest)
    except TokenError as e:
        print(f"REFUSE  reason_code={e.code}  LED rouge + bip")
        return 1
    print(f"ACCEPTE reservation={p['rid']} voiture={p['car']} crochet={p['hk']}  -> commande verrou 24 V, LED verte")
    return 0


if __name__ == "__main__":
    sys.exit(main())
