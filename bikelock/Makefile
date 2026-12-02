.PHONY: keys up down logs seed test psql reset

keys:      ## Genere la paire de cles Ed25519 dans ./secrets
	docker compose --profile setup run --rm keygen

up:        ## Demarre db + backend
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f backend

seed:      ## Donnees de demo (rame, crochets, trajets, device, user)
	docker compose exec backend python -m app.scripts.seed

test:      ## Tests (SQLite, sans Postgres)
	docker compose run --rm --no-deps --user root -e DATABASE_URL=sqlite+aiosqlite:////tmp/t.db backend sh -c "pip install -q -r requirements-dev.txt && pytest -q"

psql:
	docker compose exec db psql -U $${POSTGRES_USER:-bikelock} -d $${POSTGRES_DB:-bikelock}

reset:     ## ATTENTION : supprime la base
	docker compose down -v
