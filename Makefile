# Kida Makefile
# Wraps uv commands to ensure Python 3.14t is used

PYTHON_VERSION ?= 3.14t
VENV_DIR ?= .venv

.PHONY: all help setup install verify-personas test test-cov test-thread test-async test-safety test-rc-safety lint lint-fix format format-check ty check-runtime-imports check-internal-imports check-template-privacy preflight source-map graphify-baseline package-smoke verify-stability verify-rc clean shell docs docs-serve build publish release gh-release action-tag

all: help

help:
	@echo "Kida Development CLI"
	@echo "===================="
	@echo "Python Version: $(PYTHON_VERSION)"
	@echo ""
	@echo "Available commands:"
	@echo "  make setup      - Create virtual environment with Python $(PYTHON_VERSION)"
	@echo "  make install    - Install dependencies in development mode"
	@echo "  make verify-personas - Run persona verification checks (CHIRP=..., FURATENA=... adds downstream suites)"
	@echo "  make test       - Run the test suite"
	@echo "  make test-cov   - Run tests with coverage report"
	@echo "  make test-thread - Run thread safety stress tests"
	@echo "  make test-async - Run async feature tests"
	@echo "  make test-safety - Run focused safety/concurrency tests"
	@echo "  make lint       - Run ruff linter"
	@echo "  make lint-fix   - Run ruff linter with auto-fix"
	@echo "  make format     - Run ruff formatter"
	@echo "  make format-check - Check ruff formatting"
	@echo "  make ty         - Run ty type checker (fast, Rust-based)"
	@echo "  make check-runtime-imports - Reject third-party imports under src/kida"
	@echo "  make check-internal-imports - Reject new cross-package private imports"
	@echo "  make check-template-privacy - Reject new private Template attribute access"
	@echo "  make preflight  - Cheap checks before the full suite (lint, types, import gates)"
	@echo "  make source-map - Build the optional Graphify index of committed source"
	@echo "  make graphify-baseline - Write docs/audit/graphify-baseline.md (report, not a gate)"
	@echo "  make package-smoke - Build artifacts and smoke-test installed wheel"
	@echo "  make verify-stability - Run the full local stability gate"
	@echo "  make verify-rc  - Alias for verify-stability"
	@echo "  make docs       - Build documentation site (see docs/architecture-guide.md)"
	@echo "  make docs-serve - Start dev server for docs (see docs/architecture-guide.md)"
	@echo "  make build      - Build distribution packages"
	@echo "  make publish    - Publish to PyPI (uses .env for token)"
	@echo "  make release    - Build and publish in one step"
	@echo "  make gh-release - Create GitHub release (triggers PyPI via workflow), uses site release notes"
	@echo "  make action-tag - Move the v0 floating action tag to the current version"
	@echo "  make clean      - Remove venv, build artifacts, and caches"
	@echo "  make shell      - Start a shell with the environment activated"

setup:
	@echo "Creating virtual environment with Python $(PYTHON_VERSION)..."
	uv venv --python $(PYTHON_VERSION) $(VENV_DIR)

install:
	@echo "Installing dependencies..."
	@if [ ! -d "$(VENV_DIR)" ]; then \
		echo "Error: $(VENV_DIR) not found. Run 'make setup' first."; \
		exit 1; \
	fi
	@bash -c 'source "$(VENV_DIR)/bin/activate" && uv sync --active --group dev --frozen'

verify-personas:
	PYTHON_GIL=0 uv run python scripts/verify/persona_checks.py author
	PYTHON_GIL=0 uv run python scripts/verify/persona_checks.py integrator
	PYTHON_GIL=0 uv run python scripts/verify/persona_checks.py security
	PYTHON_GIL=0 uv run python scripts/verify/persona_checks.py downstream $(if $(CHIRP),--chirp $(CHIRP),) $(if $(FURATENA),--furatena $(FURATENA),)

test:
	uv run python -m pytest -q --tb=short

test-cov:
	uv run python -m pytest --cov=kida --cov-report=term-missing --cov-fail-under=83

test-thread:
	@echo "Running thread safety stress tests..."
	PYTHON_GIL=0 uv run python -m pytest \
		tests/test_kida_stress_test.py \
		tests/test_randomized_thread_stress.py \
		-v --tb=short

test-async:
	@echo "Running async feature tests..."
	PYTHON_GIL=0 uv run python -m pytest tests/test_kida_async_features.py -v --tb=short

test-safety:
	@echo "Running focused safety/concurrency tests..."
	PYTHON_GIL=0 uv run python -m pytest \
		tests/test_render_surface_parity.py \
		tests/test_sandbox_fuzz.py \
		tests/test_bytecode_cache_concurrency.py \
		tests/test_lru_cache_concurrency.py \
		tests/test_kida_stress_test.py \
		tests/test_randomized_thread_stress.py \
		-q --tb=short

test-rc-safety: test-safety

lint:
	@echo "Running ruff linter..."
	uv run ruff check .

lint-fix:
	@echo "Running ruff linter with auto-fix..."
	uv run ruff check . --fix

format:
	@echo "Running ruff formatter..."
	uv run ruff format .

format-check:
	@echo "Checking ruff formatting..."
	uv run ruff format --check .

ty:
	@echo "Running ty type checker (Astral, Rust-based)..."
	uv run ty check src/kida/ action_support/

check-runtime-imports:
	@echo "Checking production imports for undeclared runtime dependencies..."
	uv run python scripts/check_runtime_imports.py

check-internal-imports:
	@echo "Checking for new cross-package private imports..."
	uv run python scripts/check_internal_imports.py

check-template-privacy:
	@echo "Checking for new private Template attribute access..."
	uv run python scripts/check_template_privacy.py

preflight: lint format-check check-runtime-imports check-internal-imports check-template-privacy ty
	@echo "✓ Preflight passed (full suite not run)"

source-map:
	@echo "Building the optional Graphify source map for HEAD..."
	uv run python scripts/source_map.py build

graphify-baseline:
	uv run python scripts/graphify_baseline.py --package src/kida --graphify --out docs/audit/graphify-baseline.md

package-smoke:
	@echo "Building and smoke-testing package artifacts..."
	uv run python scripts/package_smoke.py

verify-stability: lint format-check ty check-runtime-imports check-internal-imports check-template-privacy test-cov test-safety package-smoke
	@echo "✓ Stability verification gate passed"

verify-rc: verify-stability

DOCS_FURA = PYTHON_GIL=0 uv run --no-project --isolated --python 3.14t --with-requirements site/publisher.txt fura --app-root site

docs:
	$(DOCS_FURA) check --content-only --warnings-as-errors
	$(DOCS_FURA) build --full --base-path /kida --base-url https://lbliii.github.io/kida

docs-serve:
	@echo "Starting documentation dev server..."
	$(DOCS_FURA) serve

# =============================================================================
# Build & Release
# =============================================================================

build:
	@echo "Building distribution packages..."
	rm -rf dist/
	uv build
	@echo "✓ Built:"
	@ls -la dist/

publish:
	@echo "Publishing to PyPI..."
	@if [ -f .env ]; then \
		export $$(cat .env | xargs) && uv publish; \
	else \
		echo "Warning: No .env file found, trying without token..."; \
		uv publish; \
	fi

release: build publish
	@echo "✓ Release complete"

# Create GitHub release from site release notes; triggers python-publish workflow → PyPI
# Strips YAML frontmatter (--- ... ---) from notes before passing to gh
gh-release:
	@VERSION=$$(grep '^version = ' pyproject.toml | sed 's/version = "\(.*\)"/\1/'); \
	PROJECT=$$(grep -m1 '^name = ' pyproject.toml | sed 's/name = "\(.*\)"/\1/'); \
	TAG="v$$VERSION"; \
	NOTES="site/content/releases/$$VERSION.md"; \
	if [ -n "$$(git status --porcelain)" ]; then echo "Error: working tree is not clean."; exit 1; fi; \
	if [ ! -f "$$NOTES" ]; then echo "Error: $$NOTES not found"; exit 1; fi; \
	if gh release view "$$TAG" >/dev/null 2>&1; then echo "Error: release $$TAG already exists"; exit 1; fi; \
	git fetch origin main --tags; \
	LOCAL=$$(git rev-parse HEAD); \
	REMOTE=$$(git rev-parse origin/main); \
	if [ "$$LOCAL" != "$$REMOTE" ]; then \
		echo "Error: HEAD must match origin/main before releasing."; \
		echo "HEAD=$$LOCAL"; \
		echo "origin/main=$$REMOTE"; \
		exit 1; \
	fi; \
	REMOTE_TAG=$$(git ls-remote origin "refs/tags/$$TAG" | awk '{print $$1}'); \
	if [ -n "$$REMOTE_TAG" ] && [ "$$REMOTE_TAG" != "$$LOCAL" ]; then \
		echo "Error: remote $$TAG points at $$REMOTE_TAG, not $$LOCAL"; \
		exit 1; \
	fi; \
	git tag -f "$$TAG" HEAD; \
	if [ -z "$$REMOTE_TAG" ]; then git push origin "$$TAG"; fi; \
	echo "Creating release $$TAG for $$PROJECT..."; \
	awk '/^---$$/{c++;next}c>=2' "$$NOTES" | gh release create "$$TAG" \
		--verify-tag \
		--target main \
		--title "$$PROJECT $$VERSION" \
		-F -; \
	echo "✓ GitHub release $$TAG created (PyPI publish will run via workflow)"; \
	$(MAKE) action-tag

# Move the floating major action tag so `uses: lbliii/kida@v0` tracks the latest release.
# Requires a clean working tree. Skips if the tag already points to the target.
action-tag:
	@if [ -n "$$(git status --porcelain)" ]; then \
		echo "Error: working tree is not clean. Commit or stash changes first."; \
		exit 1; \
	fi; \
	VERSION=$$(grep '^version = ' pyproject.toml | sed 's/version = "\(.*\)"/\1/'); \
	MAJOR=$$(echo $$VERSION | cut -d. -f1); \
	CURRENT=$$(git rev-parse v$$MAJOR 2>/dev/null || echo ""); \
	TARGET=$$(git rev-parse v$$VERSION 2>/dev/null || echo ""); \
	if [ "$$CURRENT" = "$$TARGET" ] && [ -n "$$CURRENT" ]; then \
		echo "✓ v$$MAJOR already points to v$$VERSION"; \
		exit 0; \
	fi; \
	echo "Moving action tag v$$MAJOR → v$$VERSION..."; \
	git tag -f v$$MAJOR v$$VERSION; \
	git push -f origin v$$MAJOR; \
	echo "✓ v$$MAJOR now points to v$$VERSION"

# =============================================================================
# Cleanup
# =============================================================================

clean:
	rm -rf $(VENV_DIR)
	rm -rf build/ dist/ *.egg-info src/*.egg-info
	rm -rf site/public
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".ruff_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".ty_cache" -exec rm -rf {} + 2>/dev/null || true

shell:
	@echo "Activating environment with GIL disabled..."
	@bash -c 'source $(VENV_DIR)/bin/activate && export PYTHON_GIL=0 && echo "✓ venv active, GIL disabled" && exec bash'
