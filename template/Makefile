# Makefile for easy development workflows.
# See docs/development.md for docs.
# Note GitHub Actions call uv directly, not this Makefile.

.DEFAULT_GOAL := default

# Use only the checked-in uv.toml (which sets required-version and exclude-newer).
# Otherwise uv merges user- and system-level settings into uv.lock, and hardcoding
# UV_EXCLUDE_NEWER here would silently override stricter exclude-newer settings in
# uv.toml. Per-invocation overrides like `UV_EXCLUDE_NEWER="30 days" make upgrade`
# still take precedence over uv.toml.
UV_CONFIG_FILE := $(CURDIR)/uv.toml
export UV_CONFIG_FILE

.PHONY: default install lint lint-check test check upgrade build clean

default: install lint test

install:
	uv sync --all-extras --all-groups

lint:
	uv run python devtools/lint.py

# Check-only lint, matching CI (does not modify files).
lint-check:
	uv run python devtools/lint.py --check

test:
	uv run pytest

# Verify-only handoff gate, matching CI (does not modify files).
check:
	uv lock --check
	uv run --locked python devtools/lint.py --check
	uv run --locked pytest

upgrade:
	uv sync --upgrade --all-extras --all-groups

build: install
	uv build --no-build-isolation

clean:
	-rm -rf dist/
	-rm -rf *.egg-info/
	-rm -rf .pytest_cache/
	-rm -rf .ruff_cache/
	-rm -rf .mypy_cache/
	-rm -rf .venv/
	-find . -type d -name "__pycache__" -exec rm -rf {} +
