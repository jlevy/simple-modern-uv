# Makefile for maintaining the simple-modern-uv template repo itself.
#
# Note: this is NOT the Makefile that ships to generated projects. That one is
# template/Makefile (rendered downstream). This Makefile is only for working on
# the template repo: formatting docs and verifying CI gate scripts.

.DEFAULT_GOAL := format

# Safe default for every uv/uvx resolution invoked through this Makefile, isolated
# from any ambient UV_CONFIG_FILE or user XDG uv configuration.
UV_EXCLUDE_NEWER ?= 14 days
export UV_EXCLUDE_NEWER
unexport UV_CONFIG_FILE

# Pinned for reproducibility and supply-chain hygiene (see updating.md).
UV_TOOL_FLAGS := --isolated --no-build --no-config
UV_RUN_FLAGS := --isolated --no-project --no-build --no-config
FLOWMARK := uvx $(UV_TOOL_FLAGS) flowmark-rs@0.4.0
RUFF := uvx $(UV_TOOL_FLAGS) ruff@0.17.6
BASEDPYRIGHT_SPEC := basedpyright==1.40.2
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

# Run unit tests (including negative probes), Ruff, and BasedPyright on CI gate scripts.
test-scripts:
	$(RUFF) check --select E,F,W,I,B,UP .github/scripts
	$(RUFF) format --check .github/scripts
	uv run $(UV_RUN_FLAGS) --with $(BASEDPYRIGHT_SPEC) --with $(PYYAML_SPEC) \
		basedpyright --stats -p .github/scripts/pyrightconfig.json
	uv run $(UV_RUN_FLAGS) --with $(PYYAML_SPEC) \
		python -m unittest discover -s .github/scripts -p 'test_*.py' -v
	uv run $(UV_RUN_FLAGS) --with $(PYYAML_SPEC) \
		python .github/scripts/check_workflows.py repo-ci .github/workflows/ci.yml
	uv run $(UV_RUN_FLAGS) --with $(PYYAML_SPEC) \
		python .github/scripts/check_workflows.py generated-ci template/.github/workflows/ci.yml
	uv run $(UV_RUN_FLAGS) --with $(PYYAML_SPEC) \
		python .github/scripts/check_workflows.py generated-publish \
		'template/.github/workflows/{% if publish_to_pypi %}publish.yml{% endif %}'
	uv run $(UV_RUN_FLAGS) --with $(PYYAML_SPEC) \
		python .github/scripts/check_workflows.py parity \
		.github/workflows/ci.yml \
		template/.github/workflows/ci.yml \
		'template/.github/workflows/{% if publish_to_pypi %}publish.yml{% endif %}'
	uv run $(UV_RUN_FLAGS) python .github/scripts/check_skill_links.py .

# Verify-only local handoff gate for this repository, matching CI.
check: format-check test-scripts
