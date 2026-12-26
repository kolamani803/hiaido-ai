.PHONY: dev down api migrate bootstrap-db seed-db seed-demo seed-m1 demo-token approver-token test test-isolation lint typecheck security quality release-evidence backup-rehearse prototype

dev:
	@test -f .env || cp .env.example .env
	docker compose --env-file .env --profile lite up -d --wait

down:
	@test -f .env || cp .env.example .env
	docker compose --env-file .env --profile lite down

migrate:
	uv run $(if $(wildcard .env),--env-file .env,) alembic -c services/api/alembic.ini upgrade head

bootstrap-db: migrate
	uv run $(if $(wildcard .env),--env-file .env,) python -m enterprise_ai_ops.db.bootstrap

seed-db: bootstrap-db
	uv run $(if $(wildcard .env),--env-file .env,) python -m enterprise_ai_ops.simulation.seed

seed-demo: seed-db

seed-m1: seed-db
	uv run --env-file .env python -m enterprise_ai_ops.simulation.bootstrap_m1

demo-token:
	@COMMAND=token uv run --env-file .env python -m enterprise_ai_ops.simulation.bootstrap_m1

approver-token:
	@COMMAND=approver-token uv run --env-file .env python -m enterprise_ai_ops.simulation.bootstrap_m1

api:
	uv run --env-file .env uvicorn enterprise_ai_ops.api.main:app --host 127.0.0.1 --port 8000

test:
	uv run python -m unittest discover -s tests -p 'test_*.py'
	node --test tests/frontend/*.test.mjs

test-isolation:
	@if [ -z "$$TEST_DATABASE_URL" ]; then \
		echo "TEST_DATABASE_URL is required (use the migrated local runtime DATABASE_URL)"; \
		exit 2; \
	fi
	uv run pytest -m integration tests/integration -q

quality:
	uv run python -m enterprise_ai_ops.quality.evaluator quality/m4-a2a-corpus-v1.json

release-evidence:
	uv run python scripts/generate_sbom.py --output docs/release/sbom.cdx.json
	uv run python scripts/generate_release_evidence.py --output docs/release/release-manifest.json

backup-rehearse:
	sh scripts/rehearse_backup_restore.sh

lint:
	uvx ruff check .
	uvx ruff format --check .

typecheck:
	uv run mypy services/api/src packages/security-common/src

security:
	uvx bandit -r services packages -q
	uvx pip-audit

prototype:
	@printf '%s\n' 'Open prototypes/index.html in a browser.'
