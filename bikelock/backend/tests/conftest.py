import os
import tempfile
from pathlib import Path

# Config de test AVANT l'import de l'app
_tmp = Path(tempfile.mkdtemp())
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_tmp}/test.db"
os.environ["ED25519_PRIVATE_KEY_PATH"] = str(_tmp / "ed25519_private.pem")
os.environ["ED25519_PUBLIC_KEY_PATH"] = str(_tmp / "ed25519_public.pem")
os.environ["JWT_SECRET"] = "test-secret-test-secret-test-secret-32b"
os.environ["ADMIN_API_KEY"] = "test-admin"

from app.scripts.gen_keys import main as gen_keys  # noqa: E402
import sys  # noqa: E402

sys.argv = ["gen_keys", "--out", str(_tmp)]
gen_keys()

import pytest  # noqa: E402
from datetime import datetime, timedelta, timezone  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

ADMIN = {"X-Admin-Key": "test-admin"}


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def world(client):
    """Rame de 1 voiture x 2 crochets, 1 trajet dans 1h, 1 device sur le crochet 1."""
    import uuid

    sfx = uuid.uuid4().hex[:6]
    unit = client.post("/admin/units", headers=ADMIN, json={"label": f"U-{sfx}", "cars": 1, "hooks_per_car": 2}).json()
    hooks = client.get(f"/admin/units/{unit['id']}/hooks", headers=ADMIN).json()
    dep = datetime.now(timezone.utc) + timedelta(hours=1)
    trip = client.post("/admin/trips", headers=ADMIN, json={
        "train_number": f"T{sfx}", "service_date": dep.date().isoformat(), "unit_id": unit["id"],
        "origin": "Valenciennes", "destination": "Lille",
        "scheduled_departure": dep.isoformat(), "scheduled_arrival": (dep + timedelta(hours=1)).isoformat(),
    }).json()
    fp = f"fp-{sfx}"
    dev = client.post("/admin/devices", headers=ADMIN, json={
        "hook_id": hooks[0]["id"], "cert_fingerprint": fp,
        "cert_expires_at": (dep + timedelta(days=30)).isoformat(),
    }).json()
    return {"unit": unit, "hooks": hooks, "trip": trip, "device": dev, "fp": fp}


def make_user(client, n="a"):
    import uuid

    email = f"{n}-{uuid.uuid4().hex[:6]}@test.dev"
    client.post("/auth/register", json={"email": email, "password": "password123"})
    tok = client.post("/auth/login", data={"username": email, "password": "password123"}).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}
