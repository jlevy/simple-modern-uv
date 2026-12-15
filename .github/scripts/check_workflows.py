"""Validate repository and generated GitHub Actions workflow invariants."""

from __future__ import annotations

import pathlib
import re
import shlex
import sys
from typing import Any, TypeGuard

import yaml

SHA_PIN_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*@[0-9a-f]{40}$")
ENV_REF_RE = re.compile(r"^\$\{\{\s*env\.([A-Za-z_][A-Za-z0-9_]*)\s*\}\}$")
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.-]+)?$")
INLINE_PY_RE = re.compile(r"(?:^|\s)python3?\s+-\s+<<")

CHECKOUT_ACTION = "actions/checkout"
SETUP_UV_ACTION = "astral-sh/setup-uv"
UPLOAD_ACTION = "actions/upload-artifact"
DOWNLOAD_ACTION = "actions/download-artifact"
EXPECTED_PYTHON_MATRIX = ["3.11", "3.12", "3.13", "3.14", "3.15"]
EXPECTED_UV_CONFIG = "${{ github.workspace }}/uv.toml"
FORBIDDEN_TRIGGERS = {"pull_request_target", "workflow_run"}
FORBIDDEN_DOWNLOAD_INPUTS = {"repository", "run-id", "github-token"}
FORBIDDEN_PUBLISH_ENV = {
    "UV_PUBLISH_TOKEN",
    "UV_PUBLISH_USERNAME",
    "UV_PUBLISH_PASSWORD",
    "UV_PUBLISH_URL",
    "UV_PUBLISH_INDEX",
}
FORBIDDEN_PUBLISH_FLAGS = {
    "-t",
    "--token",
    "-u",
    "--username",
    "-p",
    "--password",
    "--publish-url",
    "--index",
    "--keyring-provider",
}


def _is_dict(val: object) -> TypeGuard[dict[Any, Any]]:
    return isinstance(val, dict)


def _is_list(val: object) -> TypeGuard[list[Any]]:
    return isinstance(val, list)


def _is_strict_int(val: object) -> TypeGuard[int]:
    return isinstance(val, int) and not isinstance(val, bool)


def _action_name(uses: object) -> str:
    return uses.split("@", 1)[0].lower() if isinstance(uses, str) else ""


def _step_with(step: dict[str, Any]) -> dict[str, Any]:
    raw = step.get("with")
    if not _is_dict(raw):
        return {}
    return {str(k).lower(): v for k, v in raw.items()}


def _job_steps(job: dict[Any, Any]) -> list[dict[Any, Any]]:
    steps: object = job.get("steps")
    return [s for s in steps if _is_dict(s)] if _is_list(steps) else []


def _steps_for(job: dict[str, Any], action: str) -> list[dict[str, Any]]:
    return [s for s in _job_steps(job) if _action_name(s.get("uses")) == action]


def _active_run_lines(job: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    for step in _job_steps(job):
        run = step.get("run")
        if isinstance(run, str):
            for raw in run.splitlines():
                stripped = raw.strip()
                if stripped and not stripped.startswith("#"):
                    lines.append(stripped)
    return lines


def _resolve_env(raw: object, *envs: object) -> str | None:
    if not isinstance(raw, str):
        return None
    m = ENV_REF_RE.match(raw.strip())
    if not m:
        return raw.strip()
    key = m.group(1)
    for env in envs:
        if _is_dict(env) and isinstance(env.get(key), str):
            return str(env[key]).strip()
    return None


def _load_workflow(path: pathlib.Path) -> tuple[dict[Any, Any] | None, list[str]]:
    try:
        raw = path.read_text(encoding="utf-8")
        data: object = yaml.safe_load(raw)
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        return None, [f"{path}: failed to load YAML: {exc}"]
    if not _is_dict(data):
        return None, [f"{path}: workflow YAML must be a mapping"]
    if "on" in data and True in data:
        return None, [f"{path}: duplicate YAML 1.1 trigger keys (`on` and `true`)"]
    return data, []


def _triggers(data: dict[Any, Any]) -> dict[Any, Any]:
    raw: object = data.get("on") if "on" in data else data.get(True)
    if isinstance(raw, str):
        return {raw: None}
    if _is_list(raw):
        return {str(item): None for item in raw}
    return raw if _is_dict(raw) else {}


def _all_env_keys(data: dict[str, Any]) -> set[str]:
    keys: set[str] = set()
    if _is_dict(data.get("env")):
        keys.update(str(k) for k in data["env"])
    jobs = data.get("jobs")
    if _is_dict(jobs):
        for job in jobs.values():
            if not _is_dict(job):
                continue
            if _is_dict(job.get("env")):
                keys.update(str(k) for k in job["env"])
            for step in _job_steps(job):
                if _is_dict(step.get("env")):
                    keys.update(str(k) for k in step["env"])
    return keys


def _validate_common(
    data: dict[str, Any], label: str, *, forbid_inline_py: bool
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    failures: list[str] = []
    triggers = _triggers(data)
    for bad in FORBIDDEN_TRIGGERS & set(triggers):
        failures.append(f"{label}: forbidden trigger `{bad}`")
    if not _is_dict(data.get("concurrency")):
        failures.append(f"{label}: missing top-level `concurrency`")

    raw_jobs = data.get("jobs")
    if not _is_dict(raw_jobs) or not raw_jobs:
        return {}, [*failures, f"{label}: missing `jobs` mapping"]

    wf_env = data.get("env")
    jobs: dict[str, dict[str, Any]] = {}
    for jname, job in raw_jobs.items():
        if not _is_dict(job):
            failures.append(f"{label}: job `{jname}` must be a mapping")
            continue
        jobs[jname] = job
        tm = job.get("timeout-minutes")
        if not _is_strict_int(tm) or tm <= 0:
            failures.append(f"{label}: job `{jname}` must set positive `timeout-minutes`")
        job_env = job.get("env")
        for step in _job_steps(job):
            uses = step.get("uses")
            if uses is not None and (not isinstance(uses, str) or not SHA_PIN_RE.match(uses)):
                failures.append(f"{label}: job `{jname}` unpinned action `{uses}`")
            run = step.get("run")
            if isinstance(run, str):
                if "${{" in run:
                    failures.append(f"{label}: job `{jname}` interpolates `${{{{` inside `run:`")
                if forbid_inline_py and INLINE_PY_RE.search(run):
                    failures.append(f"{label}: job `{jname}` contains inline Python heredoc")
            act = _action_name(uses)
            w = _step_with(step)
            if act == CHECKOUT_ACTION and w.get("persist-credentials") is not False:
                failures.append(
                    f"{label}: job `{jname}` checkout must set `persist-credentials: false`"
                )
            if act == SETUP_UV_ACTION:
                ver = _resolve_env(w.get("version"), step.get("env"), job_env, wf_env)
                csum = _resolve_env(w.get("checksum"), step.get("env"), job_env, wf_env)
                if not ver or not SEMVER_RE.match(ver):
                    failures.append(f"{label}: job `{jname}` setup-uv `version` must be pinned")
                if not csum or not HEX64_RE.match(csum):
                    failures.append(f"{label}: job `{jname}` setup-uv `checksum` must be SHA-256")
                if w.get("require-checksums") is not True:
                    failures.append(
                        f"{label}: job `{jname}` setup-uv must set `require-checksums: true`"
                    )
    return jobs, failures


def validate_repo_ci(data: dict[str, Any], label: str) -> list[str]:
    jobs, failures = _validate_common(data, label, forbid_inline_py=False)
    triggers = _triggers(data)
    push_cfg = triggers.get("push")
    if not _is_dict(push_cfg) or not push_cfg.get("branches"):
        failures.append(f"{label}: `on.push` must restrict `branches`")
    if data.get("permissions") != {"contents": "read"}:
        failures.append(f"{label}: top-level permissions must be `contents: read`")
    wf_env = data.get("env")
    if not _is_dict(wf_env) or not isinstance(wf_env.get("UV_EXCLUDE_NEWER"), str):
        failures.append(f"{label}: repo CI must set workflow-level `UV_EXCLUDE_NEWER`")
    for required in (
        "format-check",
        "ci-scripts-test",
        "render-test",
        "update-path",
        "skill-validate",
    ):
        if required not in jobs:
            failures.append(f"{label}: missing required job `{required}`")
    return failures


def validate_generated_ci(data: dict[str, Any], label: str) -> list[str]:
    jobs, failures = _validate_common(data, label, forbid_inline_py=True)
    triggers = _triggers(data)
    if set(triggers) != {"push", "pull_request"}:
        failures.append(f"{label}: expected triggers `push` and `pull_request`")
    if data.get("permissions") != {"contents": "read"}:
        failures.append(f"{label}: permissions must be `contents: read`")
    wf_env = data.get("env")
    if not _is_dict(wf_env) or wf_env.get("UV_CONFIG_FILE") != EXPECTED_UV_CONFIG:
        failures.append(f"{label}: must set `UV_CONFIG_FILE: {EXPECTED_UV_CONFIG}`")
    if "UV_EXCLUDE_NEWER" in _all_env_keys(data):
        failures.append(f"{label}: must not set `UV_EXCLUDE_NEWER` (uv.toml owns cooldown)")

    build = jobs.get("build")
    if list(jobs) != ["build"] or build is None:
        return [*failures, f"{label}: expected single `build` job, got {list(jobs)}"]

    strategy: object = build.get("strategy")
    matrix: object = strategy.get("matrix") if _is_dict(strategy) else None
    if not _is_dict(matrix) or matrix.get("python-version") != EXPECTED_PYTHON_MATRIX:
        failures.append(f"{label}: expected python-version matrix {EXPECTED_PYTHON_MATRIX}")

    checkouts = _steps_for(build, CHECKOUT_ACTION)
    if len(checkouts) != 1 or _step_with(checkouts[0]).get("fetch-depth") != 0:
        failures.append(f"{label}: `build` checkout must set `fetch-depth: 0`")

    uv_steps = _steps_for(build, SETUP_UV_ACTION)
    if len(uv_steps) != 1:
        failures.append(f"{label}: expected 1 setup-uv step in `build`")
    else:
        w = _step_with(uv_steps[0])
        save_cache = str(w.get("save-cache", ""))
        if "github.event_name == 'push'" not in save_cache or "default_branch" not in save_cache:
            failures.append(f"{label}: `build` save-cache must gate on default-branch push")

    runs = _active_run_lines(build)
    for cmd in (
        "uv sync --locked --all-extras --all-groups",
        "uv run --locked python devtools/lint.py --check",
        "uv run --locked pytest",
    ):
        if not any(cmd in line for line in runs):
            failures.append(f"{label}: `build` must run `{cmd}`")
    return failures


def _validate_publish_command(lines: list[str], label: str) -> list[str]:
    failures: list[str] = []
    found_publish = False
    for line in lines:
        try:
            tokens = shlex.split(line)
        except ValueError:
            tokens = line.split()
        if not tokens or tokens[0] != "uv" or "publish" not in tokens:
            continue
        found_publish = True
        pub_args = tokens[tokens.index("publish") + 1 :]
        if "--trusted-publishing" not in pub_args:
            failures.append(f"{label}: `uv publish` must pass `--trusted-publishing always`")
        else:
            idx = pub_args.index("--trusted-publishing")
            if idx + 1 >= len(pub_args) or pub_args[idx + 1] != "always":
                failures.append(f"{label}: `--trusted-publishing` must be `always`")
        for tok in pub_args:
            flag = tok.split("=", 1)[0]
            if flag in FORBIDDEN_PUBLISH_FLAGS:
                failures.append(f"{label}: `uv publish` must not use `{flag}`")
    if not found_publish:
        failures.append(f"{label}: `publish` job must run `uv publish --trusted-publishing always`")
    return failures


def validate_generated_publish(data: dict[str, Any], label: str) -> list[str]:
    jobs, failures = _validate_common(data, label, forbid_inline_py=True)
    triggers = _triggers(data)
    rel = triggers.get("release")
    if set(triggers) != {"release"} or not _is_dict(rel) or rel.get("types") != ["published"]:
        failures.append(f"{label}: trigger must be strictly `release: types: [published]`")
    if data.get("permissions") != {}:
        failures.append(f"{label}: top-level permissions must be `{{}}`")
    if data.get("cache-mode") != "none":
        failures.append(f"{label}: must set `cache-mode: none`")
    conc = data.get("concurrency")
    if (
        not _is_dict(conc)
        or conc.get("cancel-in-progress") is not False
        or conc.get("queue") != "max"
    ):
        failures.append(
            f"{label}: concurrency must set `cancel-in-progress: false` and `queue: max`"
        )

    all_envs = _all_env_keys(data)
    if "UV_EXCLUDE_NEWER" in all_envs:
        failures.append(f"{label}: must not set `UV_EXCLUDE_NEWER`")
    for bad_env in sorted(FORBIDDEN_PUBLISH_ENV & all_envs):
        failures.append(f"{label}: must not set `{bad_env}`")
    if _is_dict(data.get("env")) and "UV_CONFIG_FILE" in data["env"]:
        failures.append(f"{label}: must not set workflow-level `UV_CONFIG_FILE`")

    if list(jobs) != ["build", "publish"]:
        return [*failures, f"{label}: expected jobs `['build', 'publish']`, got {list(jobs)}"]

    build, pub = jobs["build"], jobs["publish"]
    if build.get("permissions") != {"contents": "read"}:
        failures.append(f"{label}: `build` permissions must be `contents: read`")
    b_env = build.get("env")
    if not _is_dict(b_env) or b_env.get("UV_CONFIG_FILE") != EXPECTED_UV_CONFIG:
        failures.append(f"{label}: `build` must set `UV_CONFIG_FILE: {EXPECTED_UV_CONFIG}`")
    b_checkouts = _steps_for(build, CHECKOUT_ACTION)
    if len(b_checkouts) != 1 or _step_with(b_checkouts[0]).get("fetch-depth") != 0:
        failures.append(f"{label}: `build` checkout must set `fetch-depth: 0`")
    for jname, job in (("build", build), ("publish", pub)):
        uv_steps = _steps_for(job, SETUP_UV_ACTION)
        if len(uv_steps) != 1 or _step_with(uv_steps[0]).get("enable-cache") is not False:
            failures.append(f"{label}: `{jname}` must have 1 setup-uv with `enable-cache: false`")

    b_runs = _active_run_lines(build)
    for cmd in (
        "uv sync --locked --all-extras --all-groups",
        "uv run --locked python devtools/lint.py --check",
        "uv run --locked pytest",
        "uv sync --locked --only-group build",
        "uv build --clear --no-build-isolation --offline",
    ):
        if not any(cmd in line for line in b_runs):
            failures.append(f"{label}: `build` must run `{cmd}`")

    uploads = _steps_for(build, UPLOAD_ACTION)
    if len(uploads) != 1:
        failures.append(f"{label}: `build` must have 1 upload-artifact step")
    else:
        uw = _step_with(uploads[0])
        ret = uw.get("retention-days")
        if uploads[0].get("id") != "upload" or not _is_strict_int(ret) or ret < 1:
            failures.append(
                f"{label}: upload-artifact needs `id: upload` and integer `retention-days`"
            )
        if uw.get("if-no-files-found") != "error":
            failures.append(f"{label}: upload-artifact must set `if-no-files-found: error`")
    b_out = build.get("outputs")
    if not _is_dict(b_out) or b_out.get("artifact-id") != "${{ steps.upload.outputs.artifact-id }}":
        failures.append(f"{label}: `build` must output `artifact-id`")

    if pub.get("needs") not in ("build", ["build"]):
        failures.append(f"{label}: `publish` must depend on `build`")
    if pub.get("environment") != "pypi":
        failures.append(f"{label}: `publish` must target `environment: pypi`")
    if pub.get("permissions") != {"id-token": "write"}:
        failures.append(f"{label}: `publish` permissions must be strictly `id-token: write`")
    p_env = pub.get("env")
    if not _is_dict(p_env) or p_env.get("UV_NO_CONFIG") != "1" or "UV_CONFIG_FILE" in p_env:
        failures.append(f'{label}: `publish` must set `UV_NO_CONFIG: "1"` without `UV_CONFIG_FILE`')
    if _steps_for(pub, CHECKOUT_ACTION):
        failures.append(f"{label}: `publish` must not run `actions/checkout`")
    downloads = _steps_for(pub, DOWNLOAD_ACTION)
    if len(downloads) != 1:
        failures.append(f"{label}: `publish` must have 1 download-artifact step")
    else:
        dw = _step_with(downloads[0])
        if (
            dw.get("artifact-ids") != "${{ needs.build.outputs.artifact-id }}"
            or dw.get("path") != "dist"
        ):
            failures.append(f"{label}: download-artifact must pin `artifact-ids` and `path: dist`")
        for bad_in in sorted(FORBIDDEN_DOWNLOAD_INPUTS & set(dw)):
            failures.append(f"{label}: download-artifact must not set `{bad_in}`")
    failures.extend(_validate_publish_command(_active_run_lines(pub), label))
    return failures


def validate_uv_parity(paths: list[pathlib.Path]) -> list[str]:
    pins: dict[str, set[tuple[str | None, str | None]]] = {}
    failures: list[str] = []
    for path in paths:
        data, errs = _load_workflow(path)
        if errs or data is None:
            failures.extend(errs)
            continue
        wf_env = data.get("env")
        jobs = data.get("jobs")
        if not _is_dict(jobs):
            continue
        found: set[tuple[str | None, str | None]] = set()
        for job in jobs.values():
            if not _is_dict(job):
                continue
            for step in _steps_for(job, SETUP_UV_ACTION):
                w = _step_with(step)
                ver = _resolve_env(w.get("version"), step.get("env"), job.get("env"), wf_env)
                csum = _resolve_env(w.get("checksum"), step.get("env"), job.get("env"), wf_env)
                found.add((ver, csum))
        if not found:
            failures.append(f"{path}: no setup-uv steps found")
        pins[str(path)] = found
    all_pins = {p for s in pins.values() for p in s}
    if len(all_pins) != 1:
        failures.append(f"UV pin mismatch across workflows: {pins}")
    return failures


def validate_file(mode: str, path: pathlib.Path) -> list[str]:
    data, errs = _load_workflow(path)
    if errs or data is None:
        return errs
    if mode == "repo-ci":
        return validate_repo_ci(data, str(path))
    if mode == "generated-ci":
        return validate_generated_ci(data, str(path))
    if mode == "generated-publish":
        return validate_generated_publish(data, str(path))
    return [f"unknown mode: {mode}"]


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) >= 2 and args[0] == "parity":
        failures = validate_uv_parity([pathlib.Path(p) for p in args[1:]])
    elif len(args) == 2 and args[0] in ("repo-ci", "generated-ci", "generated-publish"):
        failures = validate_file(args[0], pathlib.Path(args[1]))
    else:
        print(
            "usage: check_workflows.py <repo-ci|generated-ci|generated-publish> <file>\n"
            "   or: check_workflows.py parity <file1> <file2> [...]",
            file=sys.stderr,
        )
        return 2
    if failures:
        for msg in failures:
            print(f"FAIL: {msg}", file=sys.stderr)
        return 1
    print(f"OK: {args[0]} ({', '.join(args[1:])})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
