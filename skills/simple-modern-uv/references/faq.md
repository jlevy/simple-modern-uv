# FAQ: Common Problems

Failure modes seen in real setups and migrations, with fixes.
Check here before improvising.

## Build Fails: “This does not appear to be a Git project”

`uv-dynamic-versioning` reads the version from git.
The project must be a git repo with at least one commit before `uv build` (or any
build-backend invocation, including the editable install during `uv sync`) can resolve a
version. Fix:
`git init --initial-branch=main && git add . && git commit -m "Initial commit"`.

## Version Is 0.0.0, 0.1.devN, or Otherwise Wrong

No git tag yet: dynamic versioning derives the version from the latest `v*` tag.

- New project: tag `v0.1.0` when ready to release; dev versions before that are normal
  and harmless for CI.
- Migrated package already on PyPI at X.Y.Z: the first tag must be **greater** than
  X.Y.Z (e.g. `vX.Y.(Z+1)`), or the publish will be rejected as a duplicate/downgrade.
- Tag exists but ignored: tags must look like `v1.2.3`; also check CI uses
  `fetch-depth: 0` (the template’s workflows do) so tags are available.
- `importlib.metadata` still reports an old version after committing or tagging: the
  editable install’s metadata is captured at sync time and uv won’t refresh it on its
  own. Run `UV_CONFIG_FILE="$PWD/uv.toml" uv sync --reinstall-package <module>` (and sync
  only after the first commit on new projects).

## `uv sync` Fails on Python Version

The template requires Python 3.11+. `UV_CONFIG_FILE="$PWD/uv.toml" uv python install`
downloads a managed interpreter; pin one for the project with
`UV_CONFIG_FILE="$PWD/uv.toml" uv python pin 3.12` (writes `.python-version`). If uv
itself errors with “required-version”, upgrade uv: the template supports the reviewed uv
0.13 line (`>=0.13.10,<0.14`), matching its pinned CI toolchain.
Versions older than uv 0.9.17 may instead fail while parsing the relative duration
`"14 days"`, before they can report the project’s required version.
Treat that parse error the same way and upgrade uv first.

## Ruff Rewrites Python Blocks in Markdown

Ruff 0.16 and later include Markdown by default and can format Python code fences.
The template gives Flowmark ownership of Markdown and sets
`[tool.ruff] extend-exclude = ["*.md"]` so the tools do not compete.
Add that setting when updating a project that adopted Ruff separately or predates this
template policy.

## Lint or BasedPyright Fails After a Template Update (`E402`, Ignore Comments)

Recent template updates tightened two defaults in `pyproject.toml`: Ruff no longer
ignores `E402` (module-level import not at top of file), and BasedPyright sets
`reportIgnoreCommentWithoutRule = "error"` and
`reportUnnecessaryTypeIgnoreComment = "error"`. Because Copier applies clean hunks to
untouched template lines, updating an existing project can surface pre-existing code
immediately on `make check`.

Note that BasedPyright defaults `enableTypeIgnoreComments` to false, so the common
trigger is an unqualified `# pyright: ignore` (rather than `# type: ignore`), or a
suppression whose error is already gone.

Fix the code where practical: move imports to the top of the module, qualify real
suppressions with their exact rule (`# pyright: ignore[reportUnknownMemberType]`), and
delete unnecessary suppressions.
If legacy code cannot be cleaned up immediately, keep the global defaults strict and add
a scoped override (for example `[tool.ruff.lint.per-file-ignores]`) with a comment and
tracker ID to ratchet out later.

## BasedPyright Erupts with Hundreds of Errors on Legacy Code

Expected on first run over older code.
Don’t rewrite the codebase to satisfy it, and don’t turn it off:

1. Start from the template’s `[tool.basedpyright]` block, which already relaxes the
   noisiest rules.
2. Temporarily disable the loudest remaining categories (uncomment the provided
   `report*` lines, e.g. `reportUnknownVariableType = false`), leaving a comment to
   ratchet later.
3. BasedPyright defaults `enableTypeIgnoreComments` to `false`, so mypy-style
   `# type: ignore` comments are ignored by default.
   Convert real suppressions to rule-qualified `# pyright: ignore[ruleName]` comments
   (preferred; the template sets `reportIgnoreCommentWithoutRule = "error"` and
   `reportUnnecessaryTypeIgnoreComment = "error"`), or temporarily set
   `enableTypeIgnoreComments = true` under `[tool.basedpyright]` during migration and
   ratchet it off later.
   Prefer fixing real findings over suppressing them.

## codespell Flags Names or Legacy Prose

Add exceptions in `pyproject.toml`: `[tool.codespell] ignore-words-list = "word1,word2"`
or `skip = "path1,path2"`.

## Conflicts During `copier update`

Copier writes inline conflict markers by default (or `*.rej` files when invoked with
`--conflict rej`) where the template and local edits collide.
Resolve every conflict marker (and delete any `*.rej` files), keeping the project’s
intent, then re-run `make check`. A dirty working tree also blocks updates; commit or
stash first.

## `publish.yml` Came Back or License Reverted After an Update

The project predates the `publish_to_pypi` and `package_license` questions and the
update filled them with defaults.
Re-run the update passing the project’s reality, e.g.
`uvx --exclude-newer "14 days" copier@9.19.1 update --data publish_to_pypi=false`, and
see “Reconciling New Questions on Update” in [customize.md](customize.md).

## Publish Workflow Fails with OIDC or Permission Errors

Check three things in order:

1. The `pypi` environment exists in GitHub repository **Settings → Environments**.
2. The one-time PyPI Trusted Publisher matches the exact GitHub owner, **repository
   name** (not package name if they differ), workflow filename (`publish.yml`), and
   environment name (`pypi`).
3. The run was triggered by a published GitHub Release (`release: [published]`).

Follow `docs/publishing.md` in the project; no API tokens are needed.

## Lockfile Resolution Seems Stale or Refuses a Brand-New Release

The checked-in `uv.toml` sets a 14-day supply-chain cooling-off window, so releases
newer than that are deliberately invisible.
The Makefile and CI select that file exclusively with `UV_CONFIG_FILE` (without setting
`UV_EXCLUDE_NEWER` in generated workflows), keeping `uv.toml` as the single source of
truth so stricter project cooldowns are never silently overridden.
(In `publish.yml`, `jobs.validate` and `jobs.build` set `UV_CONFIG_FILE`, while the
checkout-free `jobs.publish` job sets `UV_NO_CONFIG: "1"` because no `uv.toml` is on
disk.) This is a balanced default against newly compromised or broken releases; do not
disable the global gate to pull in a fresh package.

For an approved exception (such as a CVE fix or a first-party package you maintain), add
a package-scoped entry in `uv.toml` (for example
`exclude-newer-package = { my-pkg = "2026-12-14T18:00:00Z" }` for a third-party release,
or `false` only for a standing first-party exemption), resolve only that package with
`UV_CONFIG_FILE="$PWD/uv.toml" uv lock --upgrade-package my-pkg`, and commit `uv.toml`
and `uv.lock` together so `--locked` CI stays reproducible.
Remove time-bounded third-party exceptions once the release clears the normal window.

## Tests Pass Locally but CI Fails on a Python Version

The CI matrix runs 3.11–3.15. Most failures are version-specific syntax/stdlib use; run
the failing version locally with
`UV_CONFIG_FILE="$PWD/uv.toml" uv run --python 3.11 pytest`.

<!-- This document follows common-doc-guidelines.md.
See github.com/jlevy/practical-prose and review guidelines before editing.
-->
