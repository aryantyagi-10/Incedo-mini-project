.PHONY: test lint security eval docker-test all-checks seed

PYTHON ?= python

test:
	$(PYTHON) -m pytest --cov=src --cov-report=term-missing

lint:
	$(PYTHON) -m ruff check src eval tests scripts
	$(PYTHON) -m ruff format --check src eval tests scripts
	$(PYTHON) -m mypy src

security:
	$(PYTHON) scripts/check_secrets.py
	$(PYTHON) -m bandit -r src -c pyproject.toml
	$(PYTHON) -m pip_audit

eval:
	$(PYTHON) -m eval.run --mode offline

docker-test:
	docker compose build
	docker compose up -d
	$(PYTHON) scripts/smoke_test.py
	docker compose down -v

all-checks: lint security test eval

seed:
	$(PYTHON) -m src.db.seed
