# Makefile for maintaining the simple-modern-uv template repo itself.
#
# Note: this is NOT the Makefile that ships to generated projects. That one is
# template/Makefile (rendered downstream). This Makefile is only for working on
# the template repo: formatting docs and verifying CI gate scripts.

.DEFAULT_GOAL := format

# Safe default for every uv/uvx resolution invoked through this Makefile.
UV_EXCLUDE_NEWER ?= 14 days
export UV_EXCLUDE_NEWER

# Pinned for reproducibility and supply-chain hygiene (see updating.md).
FLOWMARK := uvx flowmark-rs@0.4.0
RUFF := uvx ruff@0.17.6
PYYAML_SPEC := pyyaml==6.0.4

# Format all Markdown docs, including *.md.jinja and conditional *.md{% endif %}.jinja
# templates. Excluded paths (tool-managed dirs, attic/) live in .flowmarkignore.
FLOWMARK_ARGS := --auto --extend-include '*.md*.jinja'

.PHONY: format format-check test-scripts check

# Auto-format docs in place.
format:
	$(FLOWMARK) $(FLOWMARK_ARGS) --inplace --nobackup .

# Check-only, matching format but non-mutating (for verifying before a release).
format-check:
	$(FLOWMARK) $(FLOWMARK_ARGS) --check .

# Run unit tests (including negative probes) and lint checks on CI gate scripts.
test-scripts:
	$(RUFF) check .github/scripts
	$(RUFF) format --check .github/scripts
	uv run --no-project --with $(PYYAML_SPEC) python -m unittest discover -s .github/scripts -p 'test_*.py' -v
	uv run --no-project --with $(PYYAML_SPEC) python .github/scripts/check_workflows.py repo-ci .github/workflows/ci.yml
	uv run --no-project --with $(PYYAML_SPEC) python .github/scripts/check_workflows.py generated-ci template/.github/workflows/ci.yml
	uv run --no-project --with $(PYYAML_SPEC) python .github/scripts/check_workflows.py generated-publish 'template/.github/workflows/{% if publish_to_pypi %}publish.yml{% endif %}'
	uv run --no-project python .github/scripts/check_skill_links.py .

# Verify-only local handoff gate for this repository, matching CI.
check: format-check test-scripts
