.PHONY: help check lint format format-check typecheck test coverage clean install dev audit build docker run-stdio run-http inspector

help:
	@echo "patchfort - MCP server for GitHub triage"
	@echo ""
	@echo "Available targets:"
	@echo "  make check      - Run all checks (lint, format check, typecheck, coverage)"
	@echo "  make lint       - Run ruff linter"
	@echo "  make format     - Format code with ruff"
	@echo "  make typecheck  - Run mypy type checker"
	@echo "  make test       - Run pytest"
	@echo "  make coverage   - Run tests with coverage report"
	@echo "  make audit      - Run pip-audit for security vulnerabilities"
	@echo "  make clean      - Remove build artifacts and cache"
	@echo "  make install    - Install package in development mode"
	@echo "  make dev        - Install with dev dependencies"
	@echo "  make build      - Build sdist and wheel"
	@echo "  make docker     - Build Docker image"
	@echo "  make run-stdio  - Run server over stdio"
	@echo "  make run-http   - Run server over Streamable HTTP"
	@echo "  make inspector  - Launch MCP Inspector against stdio server"

check: lint format-check typecheck coverage

lint:
	@echo "Running ruff linter..."
	ruff check src tests

format:
	@echo "Formatting with ruff..."
	ruff format src tests
	ruff check --fix src tests

format-check:
	ruff format --check src tests

typecheck:
	@echo "Running mypy type checker..."
	mypy src

test:
	@echo "Running pytest..."
	pytest tests/

coverage:
	@echo "Running pytest with coverage..."
	pytest --cov --cov-report=term-missing --cov-report=html tests/

audit:
	@echo "Running pip-audit..."
	pip-audit

clean:
	@echo "Cleaning build artifacts..."
	rm -rf build dist *.egg-info .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage

install:
	uv pip install -e .

dev:
	uv pip install -e ".[dev]"

build:
	uv build

docker:
	docker build -t patchfort:dev .

run-stdio:
	uv run patchfort

run-http:
	GHTRIAGE_TRANSPORT=http uv run patchfort

inspector:
	./scripts/dev_inspector.sh
