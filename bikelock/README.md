# BikeLock — Backend (FastAPI) + QR signés Ed25519

Prototype backend du système de stationnement vélo embarqué (TER 2N NG) : réservation d'un crochet,
émission d'un **jeton signé (contenu du QR)**, vérification **hors-ligne** par l'ESP32, resynchronisation
des événements. Il suit `Architecture_générale_du_système.docx`, `PLP35.docx` (CdC) et `Base-de-donnes.sql`.

## 1. Architecture

```
 App mobile ──HTTPS+JWT──▶ API FastAPI ──▶ PostgreSQL
   (génère le QR)             │  signe les jetons (clé PRIVÉE Ed25519)
                              │
                     manifeste signé ▼   ▲ événements (idempotents)
                        ESP32 (clé PUBLIQUE seule) ── UART ── Lecteur QR
                        vérifie hors-ligne ──▶ verrou 24 V
```

| Besoin (docs) | Où dans le code |
|---|---|
| POST /reservations, 401 / 409 / 201, attribution atomique d'un crochet | `api/routes/reservations.py`, `services/reservations.py` |
| Jeton signé Ed25519 → QR | `core/crypto.py`, `services/tokens.py` |
| Vérification locale ESP32 (signature, crochet, fenêtre, révocation) | `core/crypto.py::verify_reservation_token` (référence), `scripts/esp32_sim.py` |
| Panne réseau : paquet signé, journal, accusé, purge | `services/devices.py` (`/devices/me/manifest`, `/devices/me/events`) |
| Retard SNCF → fenêtre prolongeable | `POST /admin/trips/{id}/delay` |
| Schéma BD | `models/*` (miroir de `Base-de-donnes.sql`) |

## 2. Signature, pas chiffrement

Le jeton est **signé** (Ed25519, asymétrique), pas chiffré : son contenu est lisible, mais **infalsifiable**.
C'est le bon outil ici : l'ESP32 n'a besoin que de la clé publique (32 octets) ; s'il est volé, personne ne
peut forger de QR. Chiffrer le QR n'apporterait rien (le contenu n'est pas secret) et obligerait à
embarquer une clé secrète dans chaque équipement.
Si vous voulez aussi **chiffrer le manifeste** envoyé aux ESP32 (le document parle de « paquet signé chiffré »),
l'étape suivante est un chiffrement asymétrique par appareil (X25519 + XChaCha20-Poly1305, « sealed box »)
avec la clé publique de chaque device — voir §10.

### Format
```
BL1.<payload_b64url>.<signature_b64url>          (jeton de réservation = contenu du QR)
BM1.<payload_b64url>.<signature_b64url>          (manifeste envoyé à un ESP32)
signature = Ed25519( ASCII("BL1.<payload_b64url>") )
```
Payload du jeton (JSON compact) : `v, kid, rid, tid, hid, car, hk, vf, vt, exp, n`
(réservation, trajet, crochet, n° voiture/crochet, fenêtre précise, plafond de sécurité, nonce).

### Règle de vérification côté ESP32 (dans l'ordre)
1. format `BL1.x.y` + **signature** valide → sinon `MALFORMED` / `SIGNATURE_INVALID`
2. `now ≤ exp` (plafond) → sinon `EXPIRED`
3. `hid` == identifiant du crochet de **cet** ESP32 → sinon `WRONG_HOOK`
4. `n` absent de `manifest.revoked` → sinon `REVOKED`
5. fenêtre : celle du **manifeste** si la réservation y figure (prolongée en cas de retard), sinon `vf/vt` du jeton
   → `NOT_YET_VALID` / `EXPIRED`

Les `reason_code` correspondent à la colonne `events.reason_code`. Le QR reste inchangé en cas de retard : seule
la fenêtre du manifeste est prolongée.

## 3. Arborescence

```
bikelock/
├── docker-compose.yml        # db (Postgres 16) + backend (+ keygen, adminer en profils)
├── .env.example  → .env      # secrets / paramètres
├── Makefile                  # raccourcis
├── secrets/                  # clés Ed25519 (JAMAIS commitées)
├── docs/                     # y déposer vos .docx / .sql de référence
└── backend/
    ├── Dockerfile · requirements*.txt · pytest.ini
    ├── app/
    │   ├── main.py                   # app, lifespan, handler d'erreurs, /health, clé publique
    │   ├── core/    config.py · crypto.py (Ed25519) · security.py (Argon2id + JWT)
    │   ├── db/      base.py · session.py · types.py (timestamptz UTC)
    │   ├── models/  user · train (units/hooks/trips) · reservation (+tokens) · device (+events)
    │   ├── schemas/ auth · reservation · device · admin
    │   ├── services/ reservations · tokens · devices · fleet · errors
    │   ├── api/     deps.py · routes/ auth · trips · reservations · devices · admin
    │   └── scripts/ gen_keys.py · seed.py · esp32_sim.py
    └── tests/       test_crypto.py · test_flow.py
```

## 4. Démarrage (5 commandes)

Prérequis : Docker + Docker Compose v2.

```bash
cp .env.example .env            # puis changer les secrets : JWT_SECRET = $(openssl rand -hex 32)
make keys                       # génère secrets/ed25519_private.pem + ed25519_public.pem
make up                         # build + démarre db et backend
make seed                       # rame, crochets, 2 trajets, 1 device, 1 user de démo
open http://localhost:8000/docs # Swagger
```
Sans `make` : `docker compose --profile setup run --rm keygen`, `docker compose up -d --build`,
`docker compose exec backend python -m app.scripts.seed`.
Vérification : `curl localhost:8000/health` → `{"status":"ok"}`.
Le backend refuse de démarrer si la clé privée est absente (message explicite).

## 5. Tester le scénario complet (curl)

```bash
API=http://localhost:8000
# 1) Connexion (user de démo créé par le seed)
TOKEN=$(curl -s -X POST $API/auth/login -d 'username=demo@bikelock.dev&password=demo12345' | jq -r .access_token)
AUTH="Authorization: Bearer $TOKEN"

# 2) Trajets
curl -s -H "$AUTH" $API/trips | jq
TRIP=<id d'un trajet>

# 3) Réserver  → 201 {reservation, token}   (409 si plus de place, 401 sans JWT)
curl -s -X POST -H "$AUTH" -H 'Content-Type: application/json' -d "{\"trip_id\":\"$TRIP\"}" $API/reservations | tee /tmp/res.json | jq
curl -s -H "$AUTH" $API/reservations/$(jq -r .reservation.id /tmp/res.json)/qr.png -o qr.png   # QR de test

# 4) Simuler l'ESP32 (vérification locale, sans réseau)
HOOK=$(jq -r .reservation.hook_id /tmp/res.json); TOK=$(jq -r .token /tmp/res.json)
docker compose exec backend python -m app.scripts.esp32_sim --pubkey /keys/ed25519_public.pem --hook-id $HOOK --token "$TOK"
#   ⚠ ACCEPTE seulement dans la fenêtre [départ−15 min ; arrivée+10 min]. Hors fenêtre → REFUSE reason_code=NOT_YET_VALID

# 5) Côté équipement : manifeste puis événements (en-tête = empreinte du certificat)
DEV="X-Device-Fingerprint: dev-fp-0001"
curl -s -H "$DEV" $API/devices/me/manifest | jq
curl -s -X POST -H "$DEV" -H 'Content-Type: application/json' $API/devices/me/events -d '{"events":[
  {"event_uid":"esp-0001","type":"LOCK","reservation_id":"<RID>","occurred_at":"2026-12-02T10:00:00Z"}]}'

# 6) Retard de 20 min (admin) : prolonge les fenêtres sans changer les QR
curl -s -X POST -H 'X-Admin-Key: <ADMIN_API_KEY>' -H 'Content-Type: application/json' -d '{"delay_minutes":20}' $API/admin/trips/$TRIP/delay
```
Note : le crochet de démo qui porte le device est **voiture 1 / crochet 1** : c'est le premier attribué.

## 6. Endpoints

| Méthode | Route | Auth | Rôle |
|---|---|---|---|
| POST | `/auth/register`, `/auth/login` | – | compte, JWT d'accès (30 min) |
| GET | `/trips` | JWT | trajets à venir |
| POST | `/reservations` | JWT | réserve + attribue un crochet + jeton signé |
| GET | `/reservations`, `/reservations/{id}` | JWT | mes réservations |
| DELETE | `/reservations/{id}` | JWT | annule (révoque le jeton) |
| GET | `/reservations/{id}/token` · `/qr.png` | JWT | jeton courant (même QR) / image de test |
| POST | `/reservations/{id}/token/reissue` | JWT | révoque l'ancien jeton, en émet un nouveau |
| GET | `/devices/me/manifest` | device | paquet signé (réservations, révoqués, heure) |
| POST | `/devices/me/events` | device | journal ESP32, idempotent |
| GET | `/.well-known/bikelock-public-key` | – | clé publique à embarquer dans le firmware |
| POST | `/admin/units`, `/admin/trips`, `/admin/devices`, `/admin/trips/{id}/delay`, `/admin/devices/{id}/revoke` | `X-Admin-Key` | gestion (prototype) |

## 7. Intégration firmware ESP32

1. Récupérer la clé publique : `GET /.well-known/bikelock-public-key` → `public_key_b64` (32 octets) à compiler dans le firmware.
2. Vérifier avec **libsodium** : `crypto_sign_verify_detached(sig, msg, pk)` où `msg` = la chaîne ASCII `BL1.<payload_b64url>`
   (pas besoin de décoder le payload pour vérifier) et `sig` = signature décodée en base64url (64 octets).
3. Parser le payload (ArduinoJson / cJSON), appliquer la règle du §2, commander le verrou, journaliser (FRAM) avec un `event_uid`
   unique (ex. `<device>-<compteur monotone>`), renvoyer via `POST /devices/me/events` et purger ce qui est acquitté.
4. Au retour du réseau : `GET /devices/me/manifest`, vérifier sa signature (`BM1`), régler le RTC sur `now`.
5. Taille d'un QR : ≈ 330 caractères → QR version ~11-13, lisible par un module 1D/2D standard.

## 8. Tests

```bash
make test        # 19 tests (crypto, réservation, concurrence logique, hors-ligne, retard, révocation) sur SQLite
```
Hors Docker : `cd backend && python -m venv .venv && . .venv/bin/activate && pip install -r requirements-dev.txt && pytest -q`

## 9. Différences avec le script SQL (à valider avec l'équipe)

- **Ajout** d'un index unique partiel `uq_active_hook_per_trip (trip_id, hook_id) WHERE status IN ('PENDING','CONFIRMED')` :
  garantit en base qu'un crochet ne peut jamais être double-réservé, même en cas de course. L'attribution utilise aussi
  `SELECT … FOR UPDATE SKIP LOCKED` (SQLAlchemy), donc deux requêtes simultanées prennent deux crochets différents.
- Le script est au dialecte dbdiagram/MySQL (backticks, `AUTO_INCREMENT`) mais avec des types PostgreSQL (`uuid`, `timestamptz`) :
  le prototype cible **PostgreSQL 16**.
- Pas de colonne de rôle dans `users` : les routes admin sont protégées par une clé d'API (prototype). Ajouter une colonne/table de rôles ensuite.
- `used_at` : renseigné au premier `LOCK` ; la réservation passe `COMPLETED` sur `UNLOCK`. Le même QR sert donc à verrouiller et déverrouiller
  (comme dans le diagramme de scan) ; « usage unique » = un seul cycle par réservation.
- Les tables sont créées au démarrage (`AUTO_CREATE_TABLES=true`). Pour la suite : Alembic (`alembic init`, autogenerate depuis `Base.metadata`) puis `AUTO_CREATE_TABLES=false`.

## 10. Limites du prototype / prochaines étapes

- ⚠ **Non testé sur PostgreSQL** dans ce prototype : les tests tournent sur SQLite (le verrou `SKIP LOCKED` n'y existe pas). Faire un test de charge concurrent sur Postgres.
- Authentification des ESP32 : en-tête d'empreinte = **dev seulement**. En prod : **mTLS** terminé sur un reverse proxy (Caddy/Traefik/nginx), le proxy transmet l'empreinte vérifiée.
- Refresh tokens, limitation de débit (login, réservations), vérification d'email, RGPD (suppression de compte).
- Chiffrement du manifeste par appareil (sealed box X25519) ; rotation des clés via `kid` (le firmware accepterait plusieurs clés publiques).
- Clé privée : Docker secret / KMS / HSM en production, pas un fichier monté.
- Intégration de l'API SNCF temps réel → appeler `apply_trip_delay` depuis une tâche périodique.
- Préférence de placement type ÖBB/SBB (siège proche du crochet) : `preferred_car` est déjà accepté, l'algorithme reste à écrire.
- Transport MQTT/WebSocket pour pousser le manifeste vers les ESP32 (aujourd'hui : pull HTTP).
- CI (GitHub Actions : `pytest` + `ruff`).

## 11. Dépannage

| Symptôme | Cause / solution |
|---|---|
| Backend s'arrête : « Clé privée Ed25519 introuvable » | lancer `make keys` |
| `PermissionError` sur la clé | `chmod 644 secrets/ed25519_private.pem` (dev) |
| `connection refused` à la BD au démarrage | attendre le healthcheck : `docker compose logs db` |
| Les modifications du code n'apparaissent pas | le dossier `backend/app` est monté, uvicorn est en `--reload` ; sinon `docker compose restart backend` |
| Repartir de zéro | `make reset` (supprime le volume Postgres) |
| ESP32 sim : `NOT_YET_VALID` / `EXPIRED` | normal hors fenêtre de réservation ; le seed crée des trajets à départ +2 h |
