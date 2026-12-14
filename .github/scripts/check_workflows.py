"""
Structural YAML validators for generated and repository GitHub Actions workflows.

Workflow security and gate properties are structural: action SHA pins, job timeouts,
cache modes, concurrency cancellation rules, and least-privilege job permissions.
Parsing YAML avoids line-regex false positives (comments, block scalars, flow maps)
and catches invariants placed on the wrong job.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any

import yaml

SHA_PIN_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_./-]+)?@[0-9a-f]{40}$")
EXACT_SEMVER_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

EXPECTED_PYTHON_MATRIX = ["3.11", "3.12", "3.13", "3.14", "3.15"]
PUBLISH_JOBS = ["validate", "build", "publish"]


def _get_on(workflow: dict[Any, Any]) -> Any:
    """Return the workflow `on` mapping (YAML 1.1 parses unquoted `on` as True)."""
    if "on" in workflow:
        return workflow["on"]
    return workflow.get(True)


def _step_run_text(job: dict[str, Any]) -> list[str]:
    steps = job.get("steps")
    if not isinstance(steps, list):
        return []
    return [s["run"] for s in steps if isinstance(s, dict) and isinstance(s.get("run"), str)]


def _step_uses(job: dict[str, Any]) -> list[dict[str, Any]]:
    steps = job.get("steps")
    if not isinstance(steps, list):
        return []
    return [s for s in steps if isinstance(s, dict) and isinstance(s.get("uses"), str)]


def validate_common_workflow(workflow: dict[Any, Any], label: str) -> list[str]:
    """Check invariants required on every workflow in this repository and template."""
    failures: list[str] = []
    if not isinstance(workflow, dict):
        return [f"{label}: workflow root must be a YAML mapping"]

    jobs = workflow.get("jobs")
    if not isinstance(jobs, dict) or not jobs:
        return [f"{label}: workflow must define a non-empty `jobs` mapping"]

    runner_jobs = 0
    action_steps = 0

    for job_name, job in jobs.items():
        if not isinstance(job, dict):
            failures.append(f"{label}: job `{job_name}` must be a mapping")
            continue

        if "runs-on" in job:
            runner_jobs += 1
            timeout = job.get("timeout-minutes")
            if not isinstance(timeout, int) or isinstance(timeout, bool) or timeout <= 0:
                failures.append(
                    f"{label}: runner job `{job_name}` must set a positive integer `timeout-minutes`"
                )

        for step in _step_uses(job):
            uses = step["uses"]
            if uses.startswith(("./", "docker://")):
                continue
            action_steps += 1
            if not SHA_PIN_RE.fullmatch(uses):
                failures.append(
                    f"{label}: job `{job_name}` action `{uses}` must be pinned to a full 40-hex commit SHA"
                )

            action_name = uses.split("@", 1)[0]
            with_map = step.get("with") or {}
            if not isinstance(with_map, dict):
                failures.append(f"{label}: job `{job_name}` action `{uses}` has non-mapping `with`")
                continue

            if (
                action_name == "actions/checkout"
                and with_map.get("persist-credentials") is not False
            ):
                failures.append(
                    f"{label}: job `{job_name}` checkout must set `persist-credentials: false`"
                )

            if action_name == "astral-sh/setup-uv":
                if with_map.get("require-checksums") is not True:
                    failures.append(
                        f"{label}: job `{job_name}` setup-uv must set `require-checksums: true`"
                    )
                version = with_map.get("version")
                checksum = with_map.get("checksum")
                if not isinstance(version, str) or (
                    not EXACT_SEMVER_RE.fullmatch(version) and not version.startswith("${{")
                ):
                    failures.append(
                        f"{label}: job `{job_name}` setup-uv must pin an exact `version`, got {version!r}"
                    )
                if not isinstance(checksum, str) or (
                    not SHA256_RE.fullmatch(checksum) and not checksum.startswith("${{")
                ):
                    failures.append(
                        f"{label}: job `{job_name}` setup-uv must provide a 64-hex `checksum`, got {checksum!r}"
                    )

    if runner_jobs == 0:
        failures.append(f"{label}: expected at least one runner job")
    if action_steps == 0:
        failures.append(f"{label}: expected at least one pinned action step")

    return failures


def _validate_pr_concurrency(workflow: dict[Any, Any], label: str) -> list[str]:
    failures: list[str] = []
    conc = workflow.get("concurrency")
    if not isinstance(conc, dict):
        return [f"{label}: workflow must define `concurrency` to cancel superseded PR runs"]
    group = str(conc.get("group", ""))
    cancel = str(conc.get("cancel-in-progress", ""))
    if "pull_request" not in group or "run-" not in group or "pr-" not in group:
        failures.append(
            f"{label}: concurrency `group` must isolate PR runs (`pr-`) from non-PR runs (`run-`)"
        )
    if cancel.strip() != "${{ github.event_name == 'pull_request' }}":
        failures.append(
            f"{label}: concurrency `cancel-in-progress` must be "
            "`${{ github.event_name == 'pull_request' }}`, got "
            f"{cancel!r}"
        )
    return failures


def validate_generated_ci(workflow: dict[Any, Any]) -> list[str]:
    """Validate rendered `.github/workflows/ci.yml` for generated projects."""
    label = "generated ci.yml"
    failures = validate_common_workflow(workflow, label)
    failures.extend(_validate_pr_concurrency(workflow, label))

    on = _get_on(workflow)
    if not isinstance(on, dict) or "push" not in on or "pull_request" not in on:
        failures.append(f"{label}: `on` must include both `push` and `pull_request`")

    if workflow.get("permissions") != {"contents": "read"}:
        failures.append(
            f"{label}: workflow permissions must be {{'contents': 'read'}}, "
            f"got {workflow.get('permissions')!r}"
        )

    env = workflow.get("env") or {}
    if env.get("UV_CONFIG_FILE") != "${{ github.workspace }}/uv.toml":
        failures.append(f"{label}: `UV_CONFIG_FILE` must be `${{{{ github.workspace }}}}/uv.toml`")
    if env.get("UV_EXCLUDE_NEWER") != "14 days":
        failures.append(f'{label}: `UV_EXCLUDE_NEWER` must be `"14 days"`')

    jobs = workflow.get("jobs") or {}
    build = jobs.get("build")
    if not isinstance(build, dict):
        failures.append(f"{label}: expected `build` job")
        return failures

    matrix = build.get("strategy", {}).get("matrix", {})
    py_versions = matrix.get("python-version")
    if py_versions != EXPECTED_PYTHON_MATRIX:
        failures.append(
            f"{label}: expected python-version matrix {EXPECTED_PYTHON_MATRIX}, got {py_versions!r}"
        )

    setup_uv_steps = [
        s for s in _step_uses(build) if s["uses"].split("@", 1)[0] == "astral-sh/setup-uv"
    ]
    if len(setup_uv_steps) != 1:
        failures.append(f"{label}: expected exactly 1 setup-uv step in `build`")
    else:
        with_map = setup_uv_steps[0].get("with") or {}
        save_cache = str(with_map.get("save-cache", ""))
        if "github.event_name == 'push'" not in save_cache or "refs/heads/main" not in save_cache:
            failures.append(
                f"{label}: setup-uv `save-cache` must be gated on default-branch `push`, "
                f"got {save_cache!r}"
            )
        if with_map.get("prune-cache") is not False:
            failures.append(f"{label}: setup-uv must set explicit `prune-cache: false`")

    runs = _step_run_text(build)
    if not any("uv sync --locked --all-extras --all-groups" in r for r in runs):
        failures.append(f"{label}: `build` must run `uv sync --locked --all-extras --all-groups`")
    if not any("devtools/lint.py --check" in r for r in runs):
        failures.append(f"{label}: `build` must run `devtools/lint.py --check`")
    if not any("uv run pytest" in r for r in runs):
        failures.append(f"{label}: `build` must run `uv run pytest`")

    return failures


def validate_generated_publish(workflow: dict[Any, Any]) -> list[str]:
    """Validate rendered `.github/workflows/publish.yml` for generated projects."""
    label = "generated publish.yml"
    failures = validate_common_workflow(workflow, label)

    on = _get_on(workflow) or {}
    if not isinstance(on, dict) or list(on) != ["release"]:
        failures.append(
            f"{label}: expected only a `release` trigger, got {list(on) if isinstance(on, dict) else on!r}"
        )
    elif (on.get("release") or {}).get("types") != ["published"]:
        failures.append(f"{label}: `release` trigger must be restricted to `types: [published]`")

    if workflow.get("permissions") != {}:
        failures.append(
            f"{label}: workflow-level `permissions` must be `{{}}`, got {workflow.get('permissions')!r}"
        )

    if workflow.get("cache-mode") != "none":
        failures.append(
            f"{label}: workflow-level `cache-mode` must be `none`, got {workflow.get('cache-mode')!r}"
        )

    conc = workflow.get("concurrency")
    if not isinstance(conc, dict):
        failures.append(f"{label}: workflow must define release-scoped `concurrency`")
    else:
        if conc.get("cancel-in-progress") is not False:
            failures.append(f"{label}: publish concurrency must set `cancel-in-progress: false`")
        if conc.get("queue") != "max":
            failures.append(f"{label}: publish concurrency must set `queue: max`")
        if "github.event.release.tag_name" not in str(conc.get("group", "")):
            failures.append(f"{label}: publish concurrency `group` must key on release tag_name")

    env = workflow.get("env") or {}
    if env.get("UV_CONFIG_FILE") != "${{ github.workspace }}/uv.toml":
        failures.append(f"{label}: `UV_CONFIG_FILE` must be `${{{{ github.workspace }}}}/uv.toml`")
    if env.get("UV_EXCLUDE_NEWER") != "14 days":
        failures.append(f'{label}: `UV_EXCLUDE_NEWER` must be `"14 days"`')

    jobs = workflow.get("jobs") or {}
    if list(jobs) != PUBLISH_JOBS:
        failures.append(f"{label}: expected jobs {PUBLISH_JOBS}, got {list(jobs)}")
        return failures

    validate_job = jobs["validate"]
    build_job = jobs["build"]
    publish_job = jobs["publish"]

    if build_job.get("needs") != "validate":
        failures.append(f"{label}: `build` must depend on `validate`")
    if publish_job.get("needs") != "build":
        failures.append(f"{label}: `publish` must depend on `build`")

    for name in ("validate", "build"):
        if jobs[name].get("permissions") != {"contents": "read"}:
            failures.append(
                f"{label}: `{name}` permissions must be {{'contents': 'read'}}, "
                f"got {jobs[name].get('permissions')!r}"
            )
        if "environment" in jobs[name]:
            failures.append(f"{label}: `{name}` must not declare `environment`")

    if publish_job.get("permissions") != {"id-token": "write"}:
        failures.append(
            f"{label}: `publish` permissions must be exactly {{'id-token': 'write'}}, "
            f"got {publish_job.get('permissions')!r}"
        )
    if publish_job.get("environment") != "pypi":
        failures.append(
            f"{label}: `publish` must declare `environment: pypi`, "
            f"got {publish_job.get('environment')!r}"
        )

    for name in PUBLISH_JOBS:
        for step in _step_uses(jobs[name]):
            action = step["uses"].split("@", 1)[0]
            if (
                action == "astral-sh/setup-uv"
                and (step.get("with") or {}).get("enable-cache") is not False
            ):
                failures.append(f"{label}: `{name}` setup-uv must set `enable-cache: false`")

    validate_runs = _step_run_text(validate_job)
    if not any("uv sync --locked --all-extras --all-groups" in r for r in validate_runs):
        failures.append(
            f"{label}: `validate` must run `uv sync --locked --all-extras --all-groups`"
        )
    if not any("devtools/lint.py --check" in r for r in validate_runs):
        failures.append(f"{label}: `validate` must run `devtools/lint.py --check`")
    if not any("uv run pytest" in r for r in validate_runs):
        failures.append(f"{label}: `validate` must run `uv run pytest`")

    build_runs = _step_run_text(build_job)
    if not any("uv sync --locked --only-group build" in r for r in build_runs):
        failures.append(f"{label}: `build` must run `uv sync --locked --only-group build`")
    if not any("uv build --no-build-isolation" in r for r in build_runs):
        failures.append(f"{label}: `build` must run `uv build --no-build-isolation`")
    if not any("uv run --isolated --no-project --with" in r for r in build_runs):
        failures.append(f"{label}: `build` must smoke-test the built wheel outside the source tree")
    if not any("sha256sum dist/*" in r for r in build_runs):
        failures.append(f"{label}: `build` must log `sha256sum dist/*`")

    upload_steps = [
        s for s in _step_uses(build_job) if s["uses"].split("@", 1)[0] == "actions/upload-artifact"
    ]
    if len(upload_steps) != 1:
        failures.append(f"{label}: `build` must upload `dist` via `actions/upload-artifact`")
    else:
        uw = upload_steps[0].get("with") or {}
        retention = uw.get("retention-days")
        if not isinstance(retention, int) or retention < 5:
            failures.append(
                f"{label}: `build` upload-artifact `retention-days` must be >= 5, got {retention!r}"
            )
        if uw.get("if-no-files-found") != "error":
            failures.append(f"{label}: `build` upload-artifact must set `if-no-files-found: error`")

    publish_actions = [s["uses"].split("@", 1)[0] for s in _step_uses(publish_job)]
    if "actions/checkout" in publish_actions:
        failures.append(f"{label}: `publish` must not check out the repository")
    if "actions/download-artifact" not in publish_actions:
        failures.append(f"{label}: `publish` must download `dist` via `actions/download-artifact`")

    publish_runs = _step_run_text(publish_job)
    if not any("sha256sum dist/*" in r for r in publish_runs):
        failures.append(f"{label}: `publish` must log `sha256sum dist/*` before uploading")
    if not any("uv publish --trusted-publishing always" in r for r in publish_runs):
        failures.append(f"{label}: `publish` must run `uv publish --trusted-publishing always`")

    return failures


def validate_repo_ci(workflow: dict[Any, Any]) -> list[str]:
    """Validate this template repository's own `.github/workflows/ci.yml`."""
    label = "repo ci.yml"
    failures = validate_common_workflow(workflow, label)
    failures.extend(_validate_pr_concurrency(workflow, label))

    if workflow.get("permissions") != {"contents": "read"}:
        failures.append(
            f"{label}: workflow permissions must be {{'contents': 'read'}}, "
            f"got {workflow.get('permissions')!r}"
        )

    jobs = workflow.get("jobs") or {}
    preflight = jobs.get("publish-preflight")
    if not isinstance(preflight, dict):
        failures.append(f"{label}: expected `publish-preflight` job")
    else:
        if preflight.get("permissions") != {}:
            failures.append(
                f"{label}: `publish-preflight` must declare `permissions: {{}}`, "
                f"got {preflight.get('permissions')!r}"
            )
        if preflight.get("cache-mode") != "none":
            failures.append(
                f"{label}: `publish-preflight` must declare `cache-mode: none`, "
                f"got {preflight.get('cache-mode')!r}"
            )

    return failures


def validate_file(mode: str, path: Path) -> list[str]:
    """Load and validate one YAML workflow file according to `mode`."""
    try:
        workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        return [f"{path}: failed to load YAML: {exc}"]

    validators = {
        "generated-ci": validate_generated_ci,
        "generated-publish": validate_generated_publish,
        "repo-ci": validate_repo_ci,
    }
    return validators[mode](workflow)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate GitHub Actions workflow invariants.")
    parser.add_argument(
        "mode",
        choices=["generated-ci", "generated-publish", "repo-ci"],
        help="Which workflow contract to enforce.",
    )
    parser.add_argument("path", type=Path, help="Path to the workflow YAML file.")
    args = parser.parse_args(argv)

    failures = validate_file(args.mode, args.path)
    if failures:
        for failure in failures:
            print(f"FAIL: {failure}", file=sys.stderr)
        return 1

    print(f"OK: {args.mode} ({args.path})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
