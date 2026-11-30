.PHONY: install test lint ingest backfill

install:
	pip install -e ".[dev]"

test:
	pytest

lint:
	ruff check src tests

# Descarga los últimos 7 días (lo que hace el pipeline diario)
ingest:
	python -m aem.data.omie update --days 7

# Descarga todo el histórico desde 2019
backfill:
	python -m aem.data.omie backfill --start 2019-01-01
