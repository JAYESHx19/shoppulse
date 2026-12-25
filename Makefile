.PHONY: setup lint format test migrate seed run clean

PYTHON ?= python

setup:
	$(PYTHON) -m pip install -e ".[dev]"
	@if not exist .env copy .env.example .env

lint:
	$(PYTHON) -m ruff check .
	$(PYTHON) -m black --check .

format:
	$(PYTHON) -m ruff check --fix .
	$(PYTHON) -m black .

test:
	$(PYTHON) -m pytest -v

migrate:
	$(PYTHON) -m alembic upgrade head

seed:
	$(PYTHON) -m app.seed

run:
	$(PYTHON) -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

clean:
	@echo "Cleaning local caches..."
	$(PYTHON) -c "import shutil, pathlib; [shutil.rmtree(p, ignore_errors=True) for p in pathlib.Path('.').rglob('__pycache__')]"
