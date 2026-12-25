.PHONY: dev down seed-demo test lint typecheck security prototype

dev:
	docker compose --profile lite up -d --wait

down:
	docker compose --profile lite down

seed-demo:
	PYTHONPATH=services/api/src:packages/security-common/src \
		uv run python -m enterprise_ai_ops.simulation.seed

test:
	uv run python -m unittest discover -s tests -p 'test_*.py'
	node --test tests/frontend/*.test.mjs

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
