"""Scenarios de la documentation : reservation, scan hors-ligne, resynchronisation, retard."""
from datetime import datetime, timedelta, timezone

from app.core.crypto import MANIFEST_PREFIX, TokenError, load_public_key_pem, verify_reservation_token, verify_signed
import os
from pathlib import Path
import pytest

from tests.conftest import make_user

PUB = lambda: load_public_key_pem(Path(os.environ["ED25519_PUBLIC_KEY_PATH"]).read_bytes())


def book(client, h, trip_id, **kw):
    return client.post("/reservations", headers=h, json={"trip_id": trip_id, **kw})


def test_requires_auth(client, world):
    r = client.post("/reservations", json={"trip_id": world["trip"]["id"]})
    assert r.status_code == 401


def test_reservation_and_token_verifiable(client, world):
    h = make_user(client)
    r = book(client, h, world["trip"]["id"])
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["reservation"]["status"] == "CONFIRMED"
    hook_id = body["reservation"]["hook_id"]
    p = verify_reservation_token(body["token"], PUB(), now=datetime.now(timezone.utc) + timedelta(hours=1),
                                 expected_hook_id=hook_id)
    assert p["rid"] == body["reservation"]["id"]
    # GET /token redonne exactement le meme QR (Ed25519 deterministe)
    again = client.get(f"/reservations/{body['reservation']['id']}/token", headers=h).json()
    assert again["token"] == body["token"]
    assert client.get(f"/reservations/{body['reservation']['id']}/qr.png", headers=h).headers["content-type"] == "image/png"


def test_no_double_booking_and_sold_out(client, world):
    tid = world["trip"]["id"]
    users = [make_user(client, str(i)) for i in range(3)]
    ok1, ok2, full = (book(client, u, tid) for u in users)
    assert ok1.status_code == ok2.status_code == 201
    assert ok1.json()["reservation"]["hook_id"] != ok2.json()["reservation"]["hook_id"]
    assert full.status_code == 409 and "place" in full.json()["detail"]
    assert book(client, users[0], tid).status_code == 409  # deja reserve


def test_cancel_frees_hook_and_revokes(client, world):
    tid = world["trip"]["id"]
    a, b, c = (make_user(client, x) for x in "abc")
    r1 = book(client, a, tid).json()
    book(client, b, tid)
    assert book(client, c, tid).status_code == 409
    assert client.delete(f"/reservations/{r1['reservation']['id']}", headers=a).status_code == 200
    assert book(client, c, tid).status_code == 201


def test_other_user_cannot_read(client, world):
    a, b = make_user(client, "a"), make_user(client, "b")
    r = book(client, a, world["trip"]["id"]).json()
    assert client.get(f"/reservations/{r['reservation']['id']}", headers=b).status_code == 404


def test_device_sync_offline_scan_and_events(client, world):
    dev_h = {"X-Device-Fingerprint": world["fp"]}
    hook1 = world["hooks"][0]["id"]
    h = make_user(client)
    r = book(client, h, world["trip"]["id"]).json()
    assert r["reservation"]["hook_id"] == hook1  # 1er crochet libre

    m = client.get("/devices/me/manifest", headers=dev_h)
    assert m.status_code == 200
    manifest = verify_signed(MANIFEST_PREFIX, m.json()["manifest"], PUB())
    assert [x["rid"] for x in manifest["reservations"]] == [r["reservation"]["id"]]

    # ESP32 hors-ligne : horloge = heure de depart, tout est verifie localement
    t_scan = datetime.fromtimestamp(manifest["now"], timezone.utc) + timedelta(hours=1, minutes=5)
    verify_reservation_token(r["token"], PUB(), now=t_scan, expected_hook_id=hook1, manifest=manifest)
    with pytest.raises(TokenError) as e:  # mauvais crochet
        verify_reservation_token(r["token"], PUB(), now=t_scan, expected_hook_id=world["hooks"][1]["id"])
    assert e.value.code == "WRONG_HOOK"

    # Retour du reseau : evenements en lot, idempotents
    rid = r["reservation"]["id"]
    now = datetime.now(timezone.utc).isoformat()
    evs = [{"event_uid": "e1", "type": "LOCK", "reservation_id": rid, "occurred_at": now},
           {"event_uid": "e2", "type": "UNLOCK", "reservation_id": rid, "occurred_at": now},
           {"event_uid": "e3", "type": "REFUSED", "reason_code": "SIGNATURE_INVALID", "occurred_at": now}]
    a1 = client.post("/devices/me/events", headers=dev_h, json={"events": evs}).json()
    assert a1 == {"acked": ["e1", "e2", "e3"], "duplicates": 0}
    a2 = client.post("/devices/me/events", headers=dev_h, json={"events": evs}).json()
    assert a2["duplicates"] == 3 and a2["acked"] == ["e1", "e2", "e3"]
    assert client.get(f"/reservations/{rid}", headers=h).json()["status"] == "COMPLETED"


def test_device_auth_and_revocation(client, world):
    assert client.get("/devices/me/manifest").status_code == 401
    assert client.get("/devices/me/manifest", headers={"X-Device-Fingerprint": "nope"}).status_code == 401
    assert client.post(f"/admin/devices/{world['device']['id']}/revoke", headers={"X-Admin-Key": "x"}).status_code == 403
    client.post(f"/admin/devices/{world['device']['id']}/revoke", headers={"X-Admin-Key": "test-admin"})
    assert client.get("/devices/me/manifest", headers={"X-Device-Fingerprint": world["fp"]}).status_code == 401


def test_delay_extends_window_in_manifest(client, world):
    h = make_user(client)
    r = book(client, h, world["trip"]["id"]).json()
    before = r["reservation"]["valid_to"]
    ext = client.post(f"/admin/trips/{world['trip']['id']}/delay", headers={"X-Admin-Key": "test-admin"},
                      json={"delay_minutes": 30}).json()
    assert ext["reservations_extended"] == 1
    after = client.get(f"/reservations/{r['reservation']['id']}", headers=h).json()["valid_to"]
    assert after > before
    manifest = verify_signed(MANIFEST_PREFIX, client.get("/devices/me/manifest", headers={"X-Device-Fingerprint": world["fp"]}).json()["manifest"], PUB())
    # le QR d'origine (vt ancien) est accepte grace a la fenetre prolongee du manifeste
    t = datetime.fromisoformat(before.replace("Z", "+00:00")) + timedelta(minutes=20)
    verify_reservation_token(r["token"], PUB(), now=t, manifest=manifest)


def test_reissue_revokes_old_token(client, world):
    h = make_user(client)
    r = book(client, h, world["trip"]["id"]).json()
    new = client.post(f"/reservations/{r['reservation']['id']}/token/reissue", headers=h).json()
    assert new["token"] != r["token"]
    manifest = verify_signed(MANIFEST_PREFIX, client.get("/devices/me/manifest", headers={"X-Device-Fingerprint": world["fp"]}).json()["manifest"], PUB())
    now = datetime.now(timezone.utc) + timedelta(hours=1, minutes=5)
    with pytest.raises(TokenError) as e:
        verify_reservation_token(r["token"], PUB(), now=now, manifest=manifest)
    assert e.value.code == "REVOKED"
    verify_reservation_token(new["token"], PUB(), now=now, manifest=manifest)


def test_public_key_endpoint(client):
    j = client.get("/.well-known/bikelock-public-key").json()
    assert j["alg"] == "Ed25519" and len(j["public_key_b64"]) == 44
