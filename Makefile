.PHONY: install lint fmt fmt-check typecheck test test-integration check up down logs token

install:
	uv sync --locked

lint:
	uv run ruff check .

fmt:
	uv run ruff format .

fmt-check:
	uv run ruff format --check .

typecheck:
	uv run mypy

test:
	uv run pytest

test-integration:
	uv run pytest -m integration -o addopts=""

check: lint fmt-check typecheck test

up:
	docker compose up -d --build --wait

down:
	docker compose down -v

logs:
	docker compose logs -f mcp

token:
	scripts/get-token.sh $(CLIENT)
