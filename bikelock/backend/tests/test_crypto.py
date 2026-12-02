import os
from datetime import datetime, timedelta, timezone

import pytest

from app.core.crypto import (
    TOKEN_PREFIX, Signer, TokenError, b64u_dec, b64u_enc, load_public_key_pem, to_epoch, verify_reservation_token,
)
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

NOW = datetime.now(timezone.utc)


def _signer():
    return Signer(Ed25519PrivateKey.generate(), "k1")


def _payload(**kw):
    p = {"v": 1, "kid": "k1", "rid": "r1", "tid": "t1", "hid": "h1", "car": 1, "hk": 1,
         "vf": to_epoch(NOW - timedelta(minutes=5)), "vt": to_epoch(NOW + timedelta(minutes=30)),
         "exp": to_epoch(NOW + timedelta(hours=10)), "n": "nonce1"}
    p.update(kw)
    return p


def test_valid_token():
    s = _signer()
    tok = s.sign(TOKEN_PREFIX, _payload())
    assert verify_reservation_token(tok, s.public_key, now=NOW, expected_hook_id="h1")["rid"] == "r1"


def test_tampered_payload_rejected():
    s = _signer()
    h, body, sig = s.sign(TOKEN_PREFIX, _payload()).split(".")
    forged = b64u_enc(b64u_dec(body).replace(b'"hid":"h1"', b'"hid":"h2"'))
    with pytest.raises(TokenError) as e:
        verify_reservation_token(f"{h}.{forged}.{sig}", s.public_key, now=NOW)
    assert e.value.code == "SIGNATURE_INVALID"


def test_other_key_rejected():
    tok = _signer().sign(TOKEN_PREFIX, _payload())
    with pytest.raises(TokenError) as e:
        verify_reservation_token(tok, _signer().public_key, now=NOW)
    assert e.value.code == "SIGNATURE_INVALID"


@pytest.mark.parametrize("kw,code", [
    ({"hid": "other"}, "WRONG_HOOK"),
    ({"vt": to_epoch(NOW - timedelta(minutes=1))}, "EXPIRED"),
    ({"vf": to_epoch(NOW + timedelta(minutes=10))}, "NOT_YET_VALID"),
    ({"exp": to_epoch(NOW - timedelta(seconds=1))}, "EXPIRED"),
])
def test_rejections(kw, code):
    s = _signer()
    tok = s.sign(TOKEN_PREFIX, _payload(**kw))
    with pytest.raises(TokenError) as e:
        verify_reservation_token(tok, s.public_key, now=NOW, expected_hook_id="h1")
    assert e.value.code == code


def test_manifest_extends_window_and_revokes():
    s = _signer()
    tok = s.sign(TOKEN_PREFIX, _payload(vt=to_epoch(NOW - timedelta(minutes=1))))
    ext = {"reservations": [{"rid": "r1", "n": "nonce1", "vf": 0, "vt": to_epoch(NOW + timedelta(minutes=20))}]}
    assert verify_reservation_token(tok, s.public_key, now=NOW, manifest=ext)
    with pytest.raises(TokenError) as e:
        verify_reservation_token(tok, s.public_key, now=NOW, manifest={"revoked": ["nonce1"]})
    assert e.value.code == "REVOKED"


def test_malformed():
    s = _signer()
    with pytest.raises(TokenError) as e:
        verify_reservation_token("garbage", s.public_key, now=NOW)
    assert e.value.code == "MALFORMED"
