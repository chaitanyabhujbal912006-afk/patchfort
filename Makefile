.PHONY: help check lint format typecheck test coverage clean install dev audit

help:
	@echo "patchfort - MCP server for GitHub triage"
	@echo ""
	@echo "Available targets:"
	@echo "  make check      - Run all checks (lint, format, typecheck, test, coverage)"
	@echo "  make lint       - Run ruff linter"
	@echo "  make format     - Format code with ruff"
	@echo "  make typecheck  - Run mypy type checker"
	@echo "  make test       - Run pytest"
	@echo "  make coverage   - Run tests with coverage report"
	@echo "  make audit      - Run pip-audit for security vulnerabilities"
	@echo "  make clean      - Remove build artifacts and cache"
	@echo "  make install    - Install package in development mode"
	@echo "  make dev        - Install with dev dependencies"

check: lint typecheck test

lint:
	@echo "Running ruff linter..."
	ruff check src tests

format:
	@echo "Formatting with ruff..."
	ruff format src tests
	ruff check --fix src tests

typecheck:
	@echo "Running mypy type checker..."
	mypy src

test:
	@echo "Running pytest..."
	pytest tests/

coverage:
	@echo "Running pytest with coverage..."
	pytest --cov=patchfort --cov-report=term-missing --cov-report=html tests/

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
