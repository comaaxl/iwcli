.PHONY: install dev lint format typecheck test check build

install:
	uv tool install --force .

dev:
	uv sync --extra dev

lint:
	uv run ruff check src tests

format:
	uv run ruff format src tests

typecheck:
	uv run mypy src/

test:
	uv run pytest

check: lint typecheck test

build:
	uv build --wheel

