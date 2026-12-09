.PHONY: install test lint ingest backfill

install:
	pip install -e ".[dev]"

test:
	pytest

lint:
	ruff check src tests

# Download the last 7 days (what the daily pipeline does)
ingest:
	python -m aem.data.omie update --days 7

# Download the full history since 2019
backfill:
	python -m aem.data.omie backfill --start 2019-01-01
