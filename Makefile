.PHONY: install install-dev test lint typecheck format check clean docs help

# Default target
help:
	@echo "Lead Gen Factory — dev commands"
	@echo ""
	@echo "  make install      Install package (production deps)"
	@echo "  make install-dev  Install package + dev deps + pre-commit hooks"
	@echo "  make test         Run test suite"
	@echo "  make lint         Lint with ruff"
	@echo "  make typecheck    Type check with mypy"
	@echo "  make format       Auto-format with ruff"
	@echo "  make check        lint + typecheck + test (full local CI)"
	@echo "  make docs         Serve docs locally (requires mkdocs)"
	@echo "  make clean        Remove build artifacts"

install:
	pip install -e .
	playwright install chromium

install-dev:
	pip install -e ".[dev]"
	pip install pre-commit mkdocs-material
	pre-commit install
	playwright install chromium

test:
	python -m pytest tests/ -q --tb=short

lint:
	ruff check src/ tests/

typecheck:
	mypy src/ --ignore-missing-imports

format:
	ruff format src/ tests/
	ruff check src/ tests/ --fix

# Run the full local CI suite before pushing
check: lint typecheck test
	@echo "All checks passed."

docs:
	mkdocs serve

clean:
	rm -rf dist/ build/ *.egg-info site/ .pytest_cache/ .mypy_cache/
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
