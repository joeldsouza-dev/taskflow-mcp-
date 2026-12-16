.PHONY: install lint fmt fmt-check typecheck test test-integration check up up-entra down logs token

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

up-entra:
	docker compose --env-file .env.entra -f docker-compose.yml -f docker-compose.entra.yml up -d --build --wait mcp jaeger

down:
	docker compose down -v

logs:
	docker compose logs -f mcp

token:
	scripts/get-token.sh $(CLIENT)
