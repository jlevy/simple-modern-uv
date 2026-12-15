# Updating a Template-Managed Project

Use this workflow only when the project contains `.copier-answers.yml` from
simple-modern-uv. If it does not, choose selective adoption or full migration instead of
inventing template lineage.

## Inspect Before Updating

Require a clean working tree and work on a branch.
Read `.copier-answers.yml`, inspect the project’s actual license and publishing state,
and compare its answer keys with the current `copier.yml`.

When the template has questions the project has never answered, pass explicit `--data`
values matching the project’s existing behavior.
Defaults describe a fresh project and must not silently re-license a package or restore
a deliberately removed publish workflow.
See [customize.md](customize.md) for the reconciliation rules.

## Apply the Update

Update **directly** from the recorded template revision to the target revision,
including across multiple releases.
Copier’s three-way merge reconstructs the prior render, computes local project changes,
and reapplies them to the target.
Use an intermediate tag only when a release explicitly declares a staging step or when
diagnosing a difficult conflict; do not make every project reconcile obsolete
intermediate states.

```bash
uvx --exclude-newer "14 days" copier@9.19.1 update --defaults --skip-answered
```

Add reviewed `--data key=value` arguments for missing answers or intentional changes.
Use a specific `--vcs-ref` when the user requests a pinned template release.

Inspect the complete diff.
Resolve every inline conflict marker (Copier’s default) and any `*.rej` file (when
running with `--conflict rej`) while preserving the project’s intent.
Check the template release notes, but treat the actual rendered diff as the change under
review.

## Reconcile Tooling and Policy Changes

- **Preserve stricter established settings:** If the project already enforces stricter
  Ruff, BasedPyright, sdist, or CI rules than the template, keep the project’s stricter
  configuration instead of relaxing it back to the template defaults.
- **When the template tightens defaults:** Dropping a Ruff ignore (such as `E402`) or
  enforcing BasedPyright checks (such as `reportIgnoreCommentWithoutRule = "error"` and
  `reportUnnecessaryTypeIgnoreComment = "error"`) applies cleanly to updating projects
  and can surface existing violations on `make check`. Fix genuine issues first; if a
  legacy module needs a temporary deferral, narrow the suppression to the affected file
  or rule and add a comment with a tracker ID so it ratchets out later, rather than
  loosening the project-wide floor silently.
  See [faq.md](faq.md).
- **Remove legacy `UV_NO_CONFIG` workarounds:** Once the update supplies `uv.toml` and
  explicit `UV_CONFIG_FILE` settings, remove any legacy `UV_NO_CONFIG` environment
  variables or wrappers from local workflows and checkout-based CI jobs.
  Those workarounds disable the checked-in `uv.toml` policy that owns
  `required-version`, `exclude-newer`, and package-scoped `exclude-newer-package`
  exceptions. Keep `UV_NO_CONFIG: "1"` only on checkout-free jobs such as `jobs.publish`
  in `publish.yml` that have no `uv.toml` on disk.
- **Trusted Publisher environment:** If `publish.yml` upgraded to the three-job
  `validate → build → publish` pipeline with `environment: pypi`, create the `pypi`
  environment in GitHub repository settings and bind the project’s PyPI Trusted
  Publisher to `pypi` (see `docs/publishing.md`).

## Verify and Report

Run `make install` and `make check`; for publishable projects, also run `make build` and
confirm the narrowed sdist contains only the intended package files.
Validate any changed workflow YAML and confirm `.copier-answers.yml` records the
intended template revision and answers.

Report upstream changes adopted unchanged, local adaptations retained, relevant features
deferred, and superseded files removed.
The result remains full template-managed even when documented project-specific
deviations are preserved.

<!-- This document follows common-doc-guidelines.md.
See github.com/jlevy/practical-prose and review guidelines before editing.
-->
