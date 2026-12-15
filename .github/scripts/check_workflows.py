"""
Structural YAML validators for generated and repository GitHub Actions workflows.

Workflow security and gate properties are structural: action SHA pins, job timeouts,
cache modes, concurrency cancellation rules, supply-chain env isolation, and
least-privilege job permissions. Parsing YAML avoids line-regex false positives
(comments, block scalars, flow maps) and catches invariants placed on the wrong job.
"""

from __future__ import annotations

import argparse
import re
import shlex
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any, TypeGuard

import yaml

SHA_PIN_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_./-]+)?@[0-9a-f]{40}$")
EXACT_SEMVER_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
ENV_EXPR_RE = re.compile(r"^\$\{\{\s*env\.([A-Za-z_][A-Za-z0-9_]*)\s*\}\}$")
IMAGE_DIGEST_RE = re.compile(r"^[^\s@]+@sha256:[0-9a-f]{64}$")
GHA_EXPR_RE = re.compile(r"\$\{\{.*?\}\}", re.DOTALL)
HEREDOC_START_RE = re.compile(r"<<-?\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?")
ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
ALWAYS_IF_RE = re.compile(r"\balways\s*\(\s*\)", re.IGNORECASE)
FALSE_IF_RE = re.compile(r"^(?:\$\{\{\s*)?false(?:\s*\}\})?$", re.IGNORECASE)

EXPECTED_PYTHON_MATRIX = ["3.11", "3.12", "3.13", "3.14", "3.15"]
PUBLISH_JOBS = ["validate", "build", "publish"]
GENERATED_CI_JOBS = ("build", "package")

MIN_ARTIFACT_RETENTION_DAYS = 5
MAX_ARTIFACT_RETENTION_DAYS = 90

UV_CONFIG_WORKSPACE_VALUE = "${{ github.workspace }}/uv.toml"
UV_EXCLUDE_NEWER_VALUE = "14 days"
DEFAULT_BRANCH_SAVE_CACHE_EXPR = (
    "github.ref == format('refs/heads/{0}', github.event.repository.default_branch)"
)

CHECKOUT_ACTION = "actions/checkout"
SETUP_UV_ACTION = "astral-sh/setup-uv"
UPLOAD_ARTIFACT_ACTION = "actions/upload-artifact"
DOWNLOAD_ARTIFACT_ACTION = "actions/download-artifact"
CACHE_ACTION_PREFIX = "actions/cache"

CROSS_RUN_ARTIFACT_INPUTS = ("repository", "run-id", "github-token")
FORBIDDEN_SUPPLY_CHAIN_ENV_VARS = frozenset(
    {
        "UV_INDEX",
        "UV_INDEX_URL",
        "UV_EXTRA_INDEX_URL",
        "UV_DEFAULT_INDEX",
        "UV_FIND_LINKS",
        "UV_INDEX_STRATEGY",
        "UV_INSECURE_HOST",
    }
)
FORBIDDEN_PUBLISH_ENV_VARS = frozenset(
    {
        "UV_PUBLISH_TOKEN",
        "UV_PUBLISH_USERNAME",
        "UV_PUBLISH_PASSWORD",
        "UV_PUBLISH_URL",
        "UV_PUBLISH_INDEX",
    }
)
FORBIDDEN_PUBLISH_ENV_RE = re.compile(
    r"\b(?:" + "|".join(sorted(FORBIDDEN_PUBLISH_ENV_VARS)) + r")\b"
)

SHELL_PREFIX_KEYWORDS = frozenset(
    {"if", "then", "elif", "else", "do", "while", "until", "time", "!"}
)
UV_KNOWN_SUBCOMMANDS = frozenset(
    {
        "auth",
        "run",
        "init",
        "add",
        "remove",
        "version",
        "sync",
        "lock",
        "export",
        "tree",
        "format",
        "check",
        "audit",
        "tool",
        "python",
        "pip",
        "venv",
        "build",
        "publish",
        "workspace",
        "cache",
        "self",
        "help",
    }
)
UV_GLOBAL_VALUE_FLAGS = frozenset(
    {
        "--cache-dir",
        "--color",
        "--allow-insecure-host",
        "--directory",
        "--project",
        "--config-file",
        "--python-preference",
        "--python-fetch",
        "--link-mode",
        "--keyring-provider",
        "--default-index",
        "--index",
        "--index-url",
        "--extra-index-url",
        "-i",
    }
)
UV_GLOBAL_BOOL_FLAGS = frozenset(
    {
        "-n",
        "--no-cache",
        "-q",
        "--quiet",
        "-v",
        "--verbose",
        "--system-certs",
        "--offline",
        "--no-progress",
        "--no-config",
        "--managed-python",
        "--no-managed-python",
        "--no-python-downloads",
        "-h",
        "--help",
        "-V",
        "--version",
    }
)
FORBIDDEN_UV_PUBLISH_LONG_FLAGS = frozenset(
    {
        "--token",
        "--username",
        "--password",
        "--publish-url",
        "--index",
        "--allow-insecure-host",
        "--config-file",
        "--keyring-provider",
    }
)
FORBIDDEN_UV_PUBLISH_SHORT_FLAGS = frozenset({"t", "u", "p"})
UV_PUBLISH_BOOL_SHORT_FLAGS = frozenset({"n", "q", "v", "h"})
UV_PUBLISH_VALUE_FLAGS = frozenset(
    {
        "--cache-dir",
        "--color",
        "--directory",
        "--project",
        "--check-url",
    }
)


def _is_strict_int(value: Any) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_mapping(value: Any) -> TypeGuard[dict[Any, Any]]:
    return isinstance(value, dict)


def _is_list(value: Any) -> TypeGuard[list[Any]]:
    return isinstance(value, list)


def _action_name(uses: str) -> str:
    return uses.split("@", 1)[0].lower()


def _get_on(workflow: dict[Any, Any], label: str, failures: list[str]) -> Any:
    """Return workflow `on` mapping, rejecting YAML 1.1 dual `'on'` + `True` keys."""
    has_str_on = "on" in workflow
    has_bool_true = any(k is True for k in workflow)
    if has_str_on and has_bool_true:
        failures.append(
            f'{label}: workflow defines both quoted `"on"` and unquoted `on` (YAML 1.1 True)'
        )
        return workflow["on"]
    if has_str_on:
        return workflow["on"]
    if has_bool_true:
        return workflow[True]
    return None


def _normalize_with(
    step: dict[Any, Any],
    label: str,
    job_name: str,
    uses: str,
    failures: list[str] | None = None,
) -> dict[str, Any] | None:
    """Lowercase `with` keys and optionally record non-mapping or duplicate-key failures."""
    raw = step.get("with")
    if raw is None:
        return {}
    if not _is_mapping(raw):
        if failures is not None:
            failures.append(f"{label}: job `{job_name}` action `{uses}` has non-mapping `with`")
        return None
    normalized: dict[str, Any] = {}
    for key, val in raw.items():
        if not isinstance(key, str):
            if failures is not None:
                failures.append(
                    f"{label}: job `{job_name}` action `{uses}` has non-string `with` key {key!r}"
                )
            continue
        low = key.lower()
        if low in normalized:
            if failures is not None:
                failures.append(
                    f"{label}: job `{job_name}` action `{uses}` has duplicate "
                    f"case-insensitive `with` key `{low}`"
                )
            continue
        normalized[low] = val
    return normalized


def _strip_inline_shell_comment(line: str) -> str:
    in_single = False
    in_double = False
    escaped = False
    for idx, ch in enumerate(line):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and not in_single:
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
            continue
        if ch == '"' and not in_single:
            in_double = not in_double
            continue
        if ch == "#" and not in_single and not in_double:
            if idx == 0 or line[idx - 1] in (" ", "\t"):
                return line[:idx].rstrip()
    return line.rstrip()


def _has_trailing_line_continuation(line: str) -> bool:
    count = 0
    for ch in reversed(line):
        if ch == "\\":
            count += 1
        else:
            break
    return count % 2 == 1


def _active_shell_lines(run_text: str) -> list[str]:
    """Return logical non-empty active shell lines with `#` comments stripped."""
    active: list[str] = []
    heredoc_delim: str | None = None
    pending = ""
    for raw_line in run_text.splitlines():
        if heredoc_delim is not None:
            if raw_line.strip() == heredoc_delim:
                heredoc_delim = None
            continue
        combined = f"{pending} {raw_line.lstrip()}" if pending else raw_line
        stripped_combined = combined.strip()
        cleaned = _strip_inline_shell_comment(combined).strip()
        if not cleaned:
            pending = ""
            continue
        if (
            raw_line.endswith("\\")
            and cleaned == stripped_combined
            and _has_trailing_line_continuation(cleaned)
        ):
            pending = cleaned[:-1].rstrip()
            continue
        pending = ""
        active.append(cleaned)
        match = HEREDOC_START_RE.search(cleaned)
        if match:
            heredoc_delim = match.group(1)
    if pending:
        active.append(pending)
    return active


def _split_shell_segments(line: str) -> list[str]:
    """Split a shell line on unquoted command separators in linear O(n) time."""
    segments: list[str] = []
    buf: list[str] = []
    in_single = False
    in_double = False
    escaped = False
    n = len(line)
    for idx, ch in enumerate(line):
        if escaped:
            buf.append(ch)
            escaped = False
            continue
        if ch == "\\" and not in_single:
            buf.append(ch)
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
            buf.append(ch)
            continue
        if ch == '"' and not in_single:
            in_double = not in_double
            buf.append(ch)
            continue
        if not in_single and not in_double:
            if ch in (";", "|", "(", ")", "`"):
                seg = "".join(buf).strip()
                if seg:
                    segments.append(seg)
                buf = []
                continue
            if ch == "&":
                prev_ch = line[idx - 1] if idx > 0 else ""
                next_ch = line[idx + 1] if idx + 1 < n else ""
                if prev_ch not in (">", "<") and next_ch != ">":
                    seg = "".join(buf).strip()
                    if seg:
                        segments.append(seg)
                    buf = []
                    continue
        buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        segments.append(tail)
    return segments


def _tokenize_shell_commands(line: str) -> list[list[str]]:
    """Tokenize each simple shell command in `line` using `shlex` with a linear fallback."""
    commands: list[list[str]] = []
    for seg in _split_shell_segments(line):
        try:
            tokens = shlex.split(seg, comments=False, posix=True)
        except ValueError:
            tokens = seg.split()
        if tokens:
            commands.append(tokens)
    return commands


def _extract_uv_publish_args(tokens: Sequence[str]) -> tuple[list[str], list[str]] | None:
    """Return `(global_args, publish_args)` if `tokens` invokes `uv ... publish`, else `None`."""
    idx = 0
    n = len(tokens)
    while idx < n:
        tok = tokens[idx]
        if tok in SHELL_PREFIX_KEYWORDS or ENV_ASSIGN_RE.match(tok):
            idx += 1
            continue
        if tok in ("command", "exec", "nohup"):
            wrapper = tok
            idx += 1
            while idx < n and tokens[idx].startswith("-"):
                flag = tokens[idx]
                idx += 1
                if flag == "--":
                    break
                if wrapper == "exec" and flag == "-a" and idx < n:
                    idx += 1
            continue
        if tok == "env":
            idx += 1
            while idx < n:
                etok = tokens[idx]
                if etok == "--":
                    idx += 1
                    break
                if etok in ("-u", "--unset", "-C", "--chdir", "-S", "--split-string"):
                    idx += 2
                    continue
                if etok.startswith("-") or ENV_ASSIGN_RE.match(etok):
                    idx += 1
                    continue
                break
            continue
        break

    if idx >= n:
        return None
    cmd = tokens[idx]
    if cmd != "uv" and not cmd.endswith("/uv"):
        return None

    global_args: list[str] = []
    j = idx + 1
    prev_unknown_flag = False
    while j < n:
        tok = tokens[j]
        if tok == "--":
            return None
        if tok in UV_GLOBAL_VALUE_FLAGS:
            global_args.append(tok)
            if j + 1 < n:
                global_args.append(tokens[j + 1])
                j += 2
            else:
                j += 1
            prev_unknown_flag = False
            continue
        if tok.startswith("-"):
            global_args.append(tok)
            prev_unknown_flag = "=" not in tok and tok not in UV_GLOBAL_BOOL_FLAGS
            j += 1
            continue
        if tok == "publish":
            return global_args, list(tokens[j + 1 :])
        if tok in UV_KNOWN_SUBCOMMANDS:
            return None
        if prev_unknown_flag:
            global_args.append(tok)
            prev_unknown_flag = False
            j += 1
            continue
        return None
    return None


def _validate_uv_publish_invocation(
    global_args: Sequence[str],
    publish_args: Sequence[str],
    raw_line: str,
    label: str,
) -> list[str]:
    failures: list[str] = []
    forbidden_found: list[str] = []

    for tok in global_args:
        if tok.startswith("--"):
            flag_name = tok.split("=", 1)[0]
            if flag_name in FORBIDDEN_UV_PUBLISH_LONG_FLAGS:
                forbidden_found.append(flag_name)

    tp_values: list[str | None] = []
    j = 0
    m = len(publish_args)
    while j < m:
        tok = publish_args[j]
        if tok == "--":
            break
        if tok == "--trusted-publishing":
            if j + 1 < m:
                tp_values.append(publish_args[j + 1])
                j += 2
            else:
                tp_values.append(None)
                j += 1
            continue
        if tok.startswith("--trusted-publishing="):
            tp_values.append(tok.split("=", 1)[1])
            j += 1
            continue
        if tok.startswith("--"):
            flag_name = tok.split("=", 1)[0]
            if flag_name in FORBIDDEN_UV_PUBLISH_LONG_FLAGS:
                forbidden_found.append(flag_name)
                if "=" not in tok and j + 1 < m:
                    j += 2
                else:
                    j += 1
                continue
            if (
                flag_name in UV_PUBLISH_VALUE_FLAGS
                and "=" not in tok
                and j + 1 < m
                and not publish_args[j + 1].startswith("-")
            ):
                j += 2
                continue
            j += 1
            continue
        if tok.startswith("-") and len(tok) >= 2:
            consumed_next = False
            for idx_ch, ch in enumerate(tok[1:]):
                if ch in FORBIDDEN_UV_PUBLISH_SHORT_FLAGS:
                    forbidden_found.append(f"-{ch}")
                    if idx_ch == len(tok) - 2 and j + 1 < m:
                        consumed_next = True
                    break
                if ch not in UV_PUBLISH_BOOL_SHORT_FLAGS:
                    break
            j += 2 if consumed_next else 1
            continue
        j += 1

    if not tp_values:
        failures.append(
            f"{label}: every active `uv publish` invocation must pass "
            f"`--trusted-publishing always`, got {raw_line!r}"
        )
    elif tp_values != ["always"]:
        failures.append(
            f"{label}: `uv publish` must pass `--trusted-publishing always` once without "
            f"conflicting overrides (got {tp_values!r} in {raw_line!r})"
        )

    if forbidden_found:
        uniq = ", ".join(f"`{flag}`" for flag in dict.fromkeys(forbidden_found))
        failures.append(
            f"{label}: `uv publish` must use OIDC Trusted Publishing without forbidden "
            f"flags ({uniq}), got {raw_line!r}"
        )

    return failures


def _step_run_text(job: dict[Any, Any]) -> list[str]:
    """Return active (comment-stripped) shell text for each `run` step in `job`."""
    steps = job.get("steps")
    if not _is_list(steps):
        return []
    out: list[str] = []
    for step in steps:
        if _is_mapping(step) and isinstance(step.get("run"), str):
            out.append("\n".join(_active_shell_lines(step["run"])))
    return out


def _step_run_lines(job: dict[Any, Any]) -> list[str]:
    """Return active (comment-stripped) shell lines across all `run` steps in `job`."""
    steps = job.get("steps")
    if not _is_list(steps):
        return []
    lines: list[str] = []
    for step in steps:
        if _is_mapping(step) and isinstance(step.get("run"), str):
            lines.extend(_active_shell_lines(step["run"]))
    return lines


def _step_uses(job: dict[Any, Any]) -> list[dict[Any, Any]]:
    steps = job.get("steps")
    if not _is_list(steps):
        return []
    return [s for s in steps if _is_mapping(s) and isinstance(s.get("uses"), str)]


def _steps_for_action(job: dict[Any, Any], action: str) -> list[dict[Any, Any]]:
    target = action.lower()
    return [s for s in _step_uses(job) if _action_name(s["uses"]) == target]


def _resolve_env_value(
    raw: Any,
    step_env: dict[Any, Any],
    job_env: dict[Any, Any],
    wf_env: dict[Any, Any],
) -> tuple[str | None, str | None]:
    """Resolve a literal string or `${{ env.<VAR> }}` expression to its literal value."""
    if not isinstance(raw, str):
        return None, f"expected string, got {raw!r}"
    if "${{" not in raw:
        return raw, None
    match = ENV_EXPR_RE.fullmatch(raw.strip())
    if not match:
        return (
            None,
            f"disallowed expression {raw!r}; only exact literal or `${{{{ env.<VAR> }}}}` allowed",
        )
    var_name = match.group(1)
    if var_name in step_env:
        resolved = step_env[var_name]
    elif var_name in job_env:
        resolved = job_env[var_name]
    elif var_name in wf_env:
        resolved = wf_env[var_name]
    else:
        return None, f"expression {raw!r} references undefined env var `{var_name}`"
    if not isinstance(resolved, str) or "${{" in resolved:
        return None, f"expression {raw!r} resolved to non-literal {resolved!r}"
    return resolved, None


def _validate_container_image(image: Any, where: str, label: str) -> list[str]:
    if not isinstance(image, str) or not IMAGE_DIGEST_RE.fullmatch(image.strip()):
        return [
            f"{label}: {where} image must be pinned to an immutable `@sha256:<64-hex>` digest, "
            f"got {image!r}"
        ]
    return []


def _validate_env_map(
    env: Any,
    where: str,
    label: str,
    *,
    allow_uv_config_file: bool = False,
    allow_uv_exclude_newer: bool = False,
    allow_uv_no_config: bool = False,
    forbid_uv_publish_auth: bool = False,
) -> list[str]:
    if env is None:
        return []
    if not _is_mapping(env):
        return [f"{label}: {where} `env` must be a YAML mapping"]

    failures: list[str] = []
    seen_upper: set[str] = set()
    for raw_key in env:
        if not isinstance(raw_key, str):
            failures.append(f"{label}: {where} `env` has non-string key {raw_key!r}")
            continue
        upper = raw_key.upper()
        if upper in seen_upper:
            failures.append(f"{label}: {where} `env` has duplicate case-insensitive key `{upper}`")
            continue
        seen_upper.add(upper)
        if upper in FORBIDDEN_SUPPLY_CHAIN_ENV_VARS:
            failures.append(f"{label}: {where} `env` must not set `{raw_key}`")
        if upper == "UV_CONFIG_FILE" and not allow_uv_config_file:
            failures.append(f"{label}: {where} `env` must not set or override `UV_CONFIG_FILE`")
        if upper == "UV_EXCLUDE_NEWER" and not allow_uv_exclude_newer:
            failures.append(f"{label}: {where} `env` must not set or override `UV_EXCLUDE_NEWER`")
        if upper == "UV_NO_CONFIG" and not allow_uv_no_config:
            failures.append(f"{label}: {where} `env` must not set `UV_NO_CONFIG`")
        if upper in FORBIDDEN_PUBLISH_ENV_VARS and forbid_uv_publish_auth:
            failures.append(f"{label}: {where} `env` must not set `{raw_key}`")
    return failures


def _is_disallowed_if(cond: Any) -> bool:
    if cond is False:
        return True
    if not isinstance(cond, str):
        return True
    stripped = cond.strip()
    return bool(ALWAYS_IF_RE.search(stripped) or FALSE_IF_RE.fullmatch(stripped))


def _validate_job_gating(
    job: dict[Any, Any],
    job_name: str,
    label: str,
    *,
    allow_job_if: bool = False,
    allow_step_if: bool = False,
) -> list[str]:
    failures: list[str] = []
    if "continue-on-error" in job and job.get("continue-on-error") is not False:
        failures.append(
            f"{label}: job `{job_name}` must not set `continue-on-error` to "
            f"{job.get('continue-on-error')!r}"
        )
    if "if" in job:
        cond = job.get("if")
        if not allow_job_if or _is_disallowed_if(cond):
            failures.append(f"{label}: job `{job_name}` must not bypass gating with `if: {cond!r}`")

    steps = job.get("steps")
    if _is_list(steps):
        for idx, step in enumerate(steps):
            if not _is_mapping(step):
                continue
            step_label = str(step.get("name") or step.get("uses") or f"step[{idx}]")
            if "continue-on-error" in step and step.get("continue-on-error") is not False:
                failures.append(
                    f"{label}: job `{job_name}` step `{step_label}` must not set "
                    f"`continue-on-error` to {step.get('continue-on-error')!r}"
                )
            if "if" in step:
                cond = step.get("if")
                if not allow_step_if or _is_disallowed_if(cond):
                    failures.append(
                        f"{label}: job `{job_name}` step `{step_label}` must not bypass gating "
                        f"with `if: {cond!r}`"
                    )
    return failures


def _normalize_needs(needs: Any) -> list[str] | None:
    if isinstance(needs, str):
        return [needs]
    if _is_list(needs) and all(isinstance(item, str) for item in needs):
        return [str(item) for item in needs]
    return None


def _validate_save_cache(
    with_map: dict[str, Any],
    label: str,
    job_name: str,
    *,
    expected_ref_exprs: tuple[str, ...],
) -> list[str]:
    failures: list[str] = []
    save_cache = with_map.get("save-cache")
    if not isinstance(save_cache, str):
        failures.append(
            f"{label}: job `{job_name}` setup-uv `save-cache` must be a default-branch `push` "
            f"expression, got {save_cache!r}"
        )
    else:
        has_push = "github.event_name == 'push'" in save_cache
        has_and = "&&" in save_cache
        has_or = "||" in save_cache
        has_ref = any(expr in save_cache for expr in expected_ref_exprs)
        if not (has_push and has_and and has_ref) or has_or:
            failures.append(
                f"{label}: job `{job_name}` setup-uv `save-cache` must be strictly gated on "
                f"default-branch `push` with `&&` (no `||`), got {save_cache!r}"
            )
    if with_map.get("prune-cache") is not False:
        failures.append(
            f"{label}: job `{job_name}` setup-uv must set explicit `prune-cache: false`"
        )
    return failures


def _validate_checkout_fetch_depth(
    job: dict[Any, Any],
    job_name: str,
    label: str,
) -> list[str]:
    failures: list[str] = []
    checkouts = _steps_for_action(job, CHECKOUT_ACTION)
    if len(checkouts) != 1:
        failures.append(
            f"{label}: job `{job_name}` must have exactly 1 `actions/checkout` step, "
            f"found {len(checkouts)}"
        )
        return failures
    with_map = _normalize_with(checkouts[0], label, job_name, checkouts[0]["uses"])
    if with_map is None:
        return failures
    fetch_depth = with_map.get("fetch-depth")
    if not (_is_strict_int(fetch_depth) and fetch_depth == 0):
        failures.append(
            f"{label}: job `{job_name}` checkout must set `fetch-depth: 0` for dynamic "
            f"versioning, got {fetch_depth!r}"
        )
    return failures


def validate_common_workflow(workflow: Any, label: str) -> list[str]:
    """Check invariants required on every workflow in this repository and template."""
    failures: list[str] = []
    if not _is_mapping(workflow):
        return [f"{label}: workflow root must be a YAML mapping"]

    raw_wf_env = workflow.get("env")
    if raw_wf_env is not None and not _is_mapping(raw_wf_env):
        failures.append(f"{label}: workflow `env` must be a YAML mapping")
        wf_env: dict[Any, Any] = {}
    else:
        wf_env = raw_wf_env or {}

    jobs = workflow.get("jobs")
    if not _is_mapping(jobs) or not jobs:
        return [*failures, f"{label}: workflow must define a non-empty `jobs` mapping"]

    runner_jobs = 0
    action_steps = 0

    for job_name, job in jobs.items():
        if not _is_mapping(job):
            failures.append(f"{label}: job `{job_name}` must be a mapping")
            continue

        raw_job_env = job.get("env")
        if raw_job_env is not None and not _is_mapping(raw_job_env):
            failures.append(f"{label}: job `{job_name}` `env` must be a YAML mapping")
            job_env: dict[Any, Any] = {}
        else:
            job_env = raw_job_env or {}

        if "uses" in job:
            job_uses = job["uses"]
            if not isinstance(job_uses, str) or not SHA_PIN_RE.fullmatch(job_uses):
                failures.append(
                    f"{label}: reusable workflow job `{job_name}` `uses: {job_uses!r}` must be "
                    "pinned to a full 40-hex commit SHA"
                )

        if "container" in job:
            container = job["container"]
            if isinstance(container, str):
                failures.extend(
                    _validate_container_image(container, f"job `{job_name}` container", label)
                )
            elif _is_mapping(container):
                failures.extend(
                    _validate_container_image(
                        container.get("image"), f"job `{job_name}` container", label
                    )
                )
            else:
                failures.append(
                    f"{label}: job `{job_name}` `container` must be a string or mapping"
                )

        if "services" in job:
            services = job["services"]
            if not _is_mapping(services):
                failures.append(f"{label}: job `{job_name}` `services` must be a mapping")
            else:
                for svc_name, svc in services.items():
                    if not _is_mapping(svc):
                        failures.append(
                            f"{label}: job `{job_name}` service `{svc_name}` must be a mapping"
                        )
                    else:
                        failures.extend(
                            _validate_container_image(
                                svc.get("image"),
                                f"job `{job_name}` service `{svc_name}`",
                                label,
                            )
                        )

        if "runs-on" in job:
            runner_jobs += 1
            timeout = job.get("timeout-minutes")
            if not _is_strict_int(timeout) or timeout <= 0:
                failures.append(
                    f"{label}: runner job `{job_name}` must set a positive integer "
                    "`timeout-minutes`"
                )

        steps = job.get("steps")
        if steps is not None and not _is_list(steps):
            failures.append(f"{label}: job `{job_name}` `steps` must be a list")
            continue

        for idx, step in enumerate(steps or []):
            if not _is_mapping(step):
                failures.append(f"{label}: job `{job_name}` step[{idx}] must be a mapping")
                continue

            raw_step_env = step.get("env")
            if raw_step_env is not None and not _is_mapping(raw_step_env):
                failures.append(
                    f"{label}: job `{job_name}` step[{idx}] `env` must be a YAML mapping"
                )
                step_env: dict[Any, Any] = {}
            else:
                step_env = raw_step_env or {}

            if "run" in step:
                run_val = step["run"]
                if not isinstance(run_val, str):
                    failures.append(f"{label}: job `{job_name}` step[{idx}] `run` must be a string")
                elif GHA_EXPR_RE.search(run_val):
                    step_label = str(step.get("name") or f"step[{idx}]")
                    failures.append(
                        f"{label}: job `{job_name}` step `{step_label}` must not interpolate "
                        "`${{ ... }}` directly inside `run:` (pass values via `env:`)"
                    )

            if "uses" not in step:
                continue

            uses = step["uses"]
            if not isinstance(uses, str):
                failures.append(f"{label}: job `{job_name}` step[{idx}] `uses` must be a string")
                continue

            if uses.startswith("./"):
                failures.append(
                    f"{label}: job `{job_name}` local action `{uses}` is disallowed in "
                    "hardened workflows"
                )
                continue

            if uses.startswith("docker://"):
                failures.extend(
                    _validate_container_image(
                        uses[len("docker://") :], f"job `{job_name}` docker action", label
                    )
                )
                continue

            action_steps += 1
            if not SHA_PIN_RE.fullmatch(uses):
                failures.append(
                    f"{label}: job `{job_name}` action `{uses}` must be pinned to a full "
                    "40-hex commit SHA"
                )

            action = _action_name(uses)
            with_map = _normalize_with(step, label, job_name, uses, failures)
            if with_map is None:
                continue

            if action == CHECKOUT_ACTION and with_map.get("persist-credentials") is not False:
                failures.append(
                    f"{label}: job `{job_name}` checkout must set `persist-credentials: false`"
                )

            if action == SETUP_UV_ACTION:
                if with_map.get("require-checksums") is not True:
                    failures.append(
                        f"{label}: job `{job_name}` setup-uv must set `require-checksums: true`"
                    )
                ver_val, ver_err = _resolve_env_value(
                    with_map.get("version"), step_env, job_env, wf_env
                )
                if ver_err is not None or ver_val is None or not EXACT_SEMVER_RE.fullmatch(ver_val):
                    detail = ver_err or f"got {ver_val!r}"
                    failures.append(
                        f"{label}: job `{job_name}` setup-uv must pin an exact `version` ({detail})"
                    )
                chk_val, chk_err = _resolve_env_value(
                    with_map.get("checksum"), step_env, job_env, wf_env
                )
                if chk_err is not None or chk_val is None or not SHA256_RE.fullmatch(chk_val):
                    detail = chk_err or f"got {chk_val!r}"
                    failures.append(
                        f"{label}: job `{job_name}` setup-uv must provide a 64-hex `checksum` "
                        f"({detail})"
                    )

    if runner_jobs == 0:
        failures.append(f"{label}: expected at least one runner job")
    if action_steps == 0:
        failures.append(f"{label}: expected at least one pinned action step")

    return failures


def _validate_pr_concurrency(workflow: dict[Any, Any], label: str) -> list[str]:
    failures: list[str] = []
    conc = workflow.get("concurrency")
    if not _is_mapping(conc):
        return [f"{label}: workflow must define `concurrency` to cancel superseded PR runs"]
    group = conc.get("group")
    cancel = conc.get("cancel-in-progress")
    if not isinstance(group, str) or not (
        "github.event_name == 'pull_request'" in group
        and "pr-" in group
        and "github.event.pull_request.number" in group
        and "run-" in group
        and "github.run_id" in group
    ):
        failures.append(
            f"{label}: concurrency `group` must isolate PR runs by `pull_request.number` "
            "(`pr-`) and non-PR runs by `github.run_id` (`run-`)"
        )
    if (
        not isinstance(cancel, str)
        or cancel.strip() != "${{ github.event_name == 'pull_request' }}"
    ):
        failures.append(
            f"{label}: concurrency `cancel-in-progress` must be "
            "`${{ github.event_name == 'pull_request' }}`, got "
            f"{cancel!r}"
        )
    return failures


def _validate_ci_triggers(workflow: dict[Any, Any], label: str) -> list[str]:
    failures: list[str] = []
    on = _get_on(workflow, label, failures)
    if not _is_mapping(on):
        failures.append(f"{label}: `on` must be a mapping containing `push` and `pull_request`")
        return failures
    if set(on) != {"push", "pull_request"}:
        failures.append(
            f"{label}: `on` must contain only `push` and `pull_request`, got {sorted(map(str, on))}"
        )
    push_cfg = on.get("push")
    if not _is_mapping(push_cfg):
        failures.append(f"{label}: `on.push` must be a mapping with branch restrictions")
        return failures
    branches = push_cfg.get("branches")
    if (
        not _is_list(branches)
        or not branches
        or not all(isinstance(b, str) and b.strip() and "*" not in b for b in branches)
    ):
        failures.append(
            f"{label}: `on.push.branches` must be a non-empty list of explicit branch names, "
            f"got {branches!r}"
        )
    return failures


def _validate_readonly_job_permissions(
    job: dict[Any, Any],
    job_name: str,
    label: str,
) -> list[str]:
    if "permissions" not in job:
        return []
    perms = job.get("permissions")
    if perms not in ({}, {"contents": "read"}):
        return [
            f"{label}: job `{job_name}` must not escalate `permissions` beyond "
            f"`{{'contents': 'read'}}`, got {perms!r}"
        ]
    return []


def validate_generated_ci(workflow: Any) -> list[str]:
    """Validate rendered `.github/workflows/ci.yml` for generated projects."""
    label = "generated ci.yml"
    if not _is_mapping(workflow):
        return [f"{label}: workflow root must be a YAML mapping"]

    failures = validate_common_workflow(workflow, label)
    failures.extend(_validate_pr_concurrency(workflow, label))
    failures.extend(_validate_ci_triggers(workflow, label))

    if workflow.get("permissions") != {"contents": "read"}:
        failures.append(
            f"{label}: workflow permissions must be {{'contents': 'read'}}, "
            f"got {workflow.get('permissions')!r}"
        )

    wf_env = workflow.get("env")
    failures.extend(
        _validate_env_map(
            wf_env,
            "workflow",
            label,
            allow_uv_config_file=True,
            allow_uv_exclude_newer=False,
            allow_uv_no_config=False,
            forbid_uv_publish_auth=True,
        )
    )
    if not _is_mapping(wf_env) or wf_env.get("UV_CONFIG_FILE") != UV_CONFIG_WORKSPACE_VALUE:
        failures.append(f"{label}: workflow `UV_CONFIG_FILE` must be `{UV_CONFIG_WORKSPACE_VALUE}`")

    jobs = workflow.get("jobs")
    if not _is_mapping(jobs):
        return failures

    for job_name, job in jobs.items():
        if not _is_mapping(job):
            continue
        failures.extend(_validate_readonly_job_permissions(job, str(job_name), label))
        failures.extend(
            _validate_job_gating(job, str(job_name), label, allow_job_if=False, allow_step_if=False)
        )
        failures.extend(
            _validate_env_map(
                job.get("env"),
                f"job `{job_name}`",
                label,
                allow_uv_config_file=False,
                allow_uv_exclude_newer=False,
                allow_uv_no_config=False,
                forbid_uv_publish_auth=True,
            )
        )
        steps = job.get("steps")
        if _is_list(steps):
            for idx, step in enumerate(steps):
                if _is_mapping(step):
                    failures.extend(
                        _validate_env_map(
                            step.get("env"),
                            f"job `{job_name}` step[{idx}]",
                            label,
                            allow_uv_config_file=False,
                            allow_uv_exclude_newer=False,
                            allow_uv_no_config=False,
                            forbid_uv_publish_auth=True,
                        )
                    )

    build = jobs.get("build")
    if not _is_mapping(build):
        failures.append(f"{label}: expected `build` job")
    else:
        strategy = build.get("strategy")
        matrix = strategy.get("matrix") if _is_mapping(strategy) else None
        py_versions = matrix.get("python-version") if _is_mapping(matrix) else None
        if py_versions != EXPECTED_PYTHON_MATRIX:
            failures.append(
                f"{label}: expected python-version matrix {EXPECTED_PYTHON_MATRIX}, "
                f"got {py_versions!r}"
            )

        failures.extend(_validate_checkout_fetch_depth(build, "build", label))

        setup_uv_steps = _steps_for_action(build, SETUP_UV_ACTION)
        if len(setup_uv_steps) != 1:
            failures.append(f"{label}: expected exactly 1 setup-uv step in `build`")
        else:
            with_map = _normalize_with(setup_uv_steps[0], label, "build", setup_uv_steps[0]["uses"])
            if with_map is not None:
                if with_map.get("python-version") != "${{ matrix.python-version }}":
                    failures.append(
                        f"{label}: `build` setup-uv must bind `python-version` to "
                        "`${{ matrix.python-version }}`, "
                        f"got {with_map.get('python-version')!r}"
                    )
                if with_map.get("enable-cache") is not True:
                    failures.append(f"{label}: `build` setup-uv must set `enable-cache: true`")
                failures.extend(
                    _validate_save_cache(
                        with_map,
                        label,
                        "build",
                        expected_ref_exprs=(DEFAULT_BRANCH_SAVE_CACHE_EXPR,),
                    )
                )

        runs = _step_run_text(build)
        if not any("uv sync --locked --all-extras --all-groups" in r for r in runs):
            failures.append(
                f"{label}: `build` must run `uv sync --locked --all-extras --all-groups`"
            )
        if not any("uv run --locked python devtools/lint.py --check" in r for r in runs):
            failures.append(
                f"{label}: `build` must run `uv run --locked python devtools/lint.py --check`"
            )
        if not any("uv run --locked pytest" in r for r in runs):
            failures.append(f"{label}: `build` must run `uv run --locked pytest`")

    package = jobs.get("package")
    if not _is_mapping(package):
        failures.append(f"{label}: expected `package` job")
    else:
        failures.extend(_validate_checkout_fetch_depth(package, "package", label))
        pkg_uv = _steps_for_action(package, SETUP_UV_ACTION)
        if len(pkg_uv) != 1:
            failures.append(f"{label}: expected exactly 1 setup-uv step in `package`")
        else:
            with_map = _normalize_with(pkg_uv[0], label, "package", pkg_uv[0]["uses"])
            if with_map is not None and with_map.get("enable-cache") is not False:
                failures.append(f"{label}: `package` setup-uv must set `enable-cache: false`")

        pkg_runs = _step_run_text(package)
        if not any("uv sync --locked --only-group build" in r for r in pkg_runs):
            failures.append(f"{label}: `package` must run `uv sync --locked --only-group build`")
        if not any("uv build --clear --no-build-isolation --offline" in r for r in pkg_runs):
            failures.append(
                f"{label}: `package` must run `uv build --clear --no-build-isolation --offline`"
            )
        if not any(
            "uv export --locked --no-default-groups --no-emit-project" in r for r in pkg_runs
        ):
            failures.append(
                f"{label}: `package` must export locked runtime deps for the wheel smoke test"
            )
        if not any("--require-hashes --no-deps" in r for r in pkg_runs):
            failures.append(
                f"{label}: `package` wheel smoke test must install runtime deps with "
                "`--require-hashes --no-deps`"
            )

    return failures


def validate_generated_publish(workflow: Any) -> list[str]:
    """Validate rendered `.github/workflows/publish.yml` for generated projects."""
    label = "generated publish.yml"
    if not _is_mapping(workflow):
        return [f"{label}: workflow root must be a YAML mapping"]

    failures = validate_common_workflow(workflow, label)

    on = _get_on(workflow, label, failures)
    if not _is_mapping(on) or list(on) != ["release"]:
        found = list(on) if _is_mapping(on) else on
        failures.append(f"{label}: expected only a `release` trigger, got {found!r}")
    else:
        rel_cfg = on.get("release")
        if not _is_mapping(rel_cfg) or rel_cfg.get("types") != ["published"]:
            failures.append(
                f"{label}: `release` trigger must be restricted to `types: [published]`"
            )

    if workflow.get("permissions") != {}:
        failures.append(
            f"{label}: workflow-level `permissions` must be `{{}}`, "
            f"got {workflow.get('permissions')!r}"
        )

    if workflow.get("cache-mode") != "none":
        failures.append(
            f"{label}: workflow-level `cache-mode` must be `none`, "
            f"got {workflow.get('cache-mode')!r}"
        )

    conc = workflow.get("concurrency")
    if not _is_mapping(conc):
        failures.append(f"{label}: workflow must define release-scoped `concurrency`")
    else:
        if conc.get("cancel-in-progress") is not False:
            failures.append(f"{label}: publish concurrency must set `cancel-in-progress: false`")
        if conc.get("queue") != "max":
            failures.append(f"{label}: publish concurrency must set `queue: max`")
        if "github.event.release.tag_name" not in str(conc.get("group", "")):
            failures.append(f"{label}: publish concurrency `group` must key on release tag_name")

    # Workflow-level env must NOT set UV_CONFIG_FILE (breaks checkout-free `publish`)
    # or UV_EXCLUDE_NEWER (single source of truth is `uv.toml`).
    failures.extend(
        _validate_env_map(
            workflow.get("env"),
            "workflow",
            label,
            allow_uv_config_file=False,
            allow_uv_exclude_newer=False,
            allow_uv_no_config=False,
            forbid_uv_publish_auth=True,
        )
    )

    jobs = workflow.get("jobs")
    if not _is_mapping(jobs) or list(jobs) != PUBLISH_JOBS:
        found = list(jobs) if _is_mapping(jobs) else jobs
        failures.append(f"{label}: expected jobs {PUBLISH_JOBS}, got {found!r}")
        return failures

    validate_job = jobs["validate"]
    build_job = jobs["build"]
    publish_job = jobs["publish"]
    if not (_is_mapping(validate_job) and _is_mapping(build_job) and _is_mapping(publish_job)):
        return failures

    if _normalize_needs(build_job.get("needs")) != ["validate"]:
        failures.append(f"{label}: `build` must depend on `validate`")
    if _normalize_needs(publish_job.get("needs")) != ["build"]:
        failures.append(f"{label}: `publish` must depend on `build`")

    for name in PUBLISH_JOBS:
        job = jobs[name]
        failures.extend(
            _validate_job_gating(job, name, label, allow_job_if=False, allow_step_if=False)
        )
        if "cache-mode" in job and job.get("cache-mode") != "none":
            failures.append(
                f"{label}: `{name}` must not override `cache-mode` to {job.get('cache-mode')!r}"
            )
        for step in _step_uses(job):
            if _action_name(step["uses"]).startswith(CACHE_ACTION_PREFIX):
                failures.append(f"{label}: `{name}` must not use cache action `{step['uses']}`")
        setup_uv_steps = _steps_for_action(job, SETUP_UV_ACTION)
        if len(setup_uv_steps) != 1:
            failures.append(f"{label}: `{name}` must define exactly 1 `astral-sh/setup-uv` step")
        else:
            with_map = _normalize_with(setup_uv_steps[0], label, name, setup_uv_steps[0]["uses"])
            if with_map is not None and with_map.get("enable-cache") is not False:
                failures.append(f"{label}: `{name}` setup-uv must set `enable-cache: false`")

        steps = job.get("steps")
        if _is_list(steps):
            for idx, step in enumerate(steps):
                if _is_mapping(step):
                    failures.extend(
                        _validate_env_map(
                            step.get("env"),
                            f"job `{name}` step[{idx}]",
                            label,
                            allow_uv_config_file=False,
                            allow_uv_exclude_newer=False,
                            allow_uv_no_config=False,
                            forbid_uv_publish_auth=True,
                        )
                    )

    for name in ("validate", "build"):
        job = jobs[name]
        if job.get("permissions") != {"contents": "read"}:
            failures.append(
                f"{label}: `{name}` permissions must be {{'contents': 'read'}}, "
                f"got {job.get('permissions')!r}"
            )
        if "environment" in job:
            failures.append(f"{label}: `{name}` must not declare `environment`")
        job_env = job.get("env")
        failures.extend(
            _validate_env_map(
                job_env,
                f"job `{name}`",
                label,
                allow_uv_config_file=True,
                allow_uv_exclude_newer=False,
                allow_uv_no_config=False,
                forbid_uv_publish_auth=True,
            )
        )
        if not _is_mapping(job_env) or job_env.get("UV_CONFIG_FILE") != UV_CONFIG_WORKSPACE_VALUE:
            failures.append(
                f"{label}: `{name}` must set `UV_CONFIG_FILE` to `{UV_CONFIG_WORKSPACE_VALUE}`"
            )
        failures.extend(_validate_checkout_fetch_depth(job, name, label))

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
    pub_env = publish_job.get("env")
    failures.extend(
        _validate_env_map(
            pub_env,
            "job `publish`",
            label,
            allow_uv_config_file=False,
            allow_uv_exclude_newer=False,
            allow_uv_no_config=True,
            forbid_uv_publish_auth=True,
        )
    )
    if not _is_mapping(pub_env) or pub_env.get("UV_NO_CONFIG") != "1":
        failures.append(f'{label}: checkout-free `publish` job must set `env.UV_NO_CONFIG: "1"`')

    validate_runs = _step_run_text(validate_job)
    if not any("uv sync --locked --all-extras --all-groups" in r for r in validate_runs):
        failures.append(
            f"{label}: `validate` must run `uv sync --locked --all-extras --all-groups`"
        )
    if not any("uv run --locked python devtools/lint.py --check" in r for r in validate_runs):
        failures.append(
            f"{label}: `validate` must run `uv run --locked python devtools/lint.py --check`"
        )
    if not any("uv run --locked pytest" in r for r in validate_runs):
        failures.append(f"{label}: `validate` must run `uv run --locked pytest`")

    build_runs = _step_run_text(build_job)
    if not any("uv sync --locked --only-group build" in r for r in build_runs):
        failures.append(f"{label}: `build` must run `uv sync --locked --only-group build`")
    if not any("uv build --clear --no-build-isolation --offline" in r for r in build_runs):
        failures.append(
            f"{label}: `build` must run `uv build --clear --no-build-isolation --offline`"
        )
    if not any("uv export --locked --no-default-groups --no-emit-project" in r for r in build_runs):
        failures.append(
            f"{label}: `build` must export locked runtime deps for the wheel smoke test"
        )
    if not any("--require-hashes --no-deps" in r for r in build_runs):
        failures.append(
            f"{label}: `build` wheel smoke test must install runtime deps with "
            "`--require-hashes --no-deps`"
        )
    if not any("sha256sum dist/*" in r for r in build_runs):
        failures.append(f"{label}: `build` must record `sha256sum dist/*`")
    if not any("sha256sum -c" in r for r in build_runs):
        failures.append(
            f"{label}: `build` must re-verify `dist/` with `sha256sum -c` after smoke-testing"
        )

    build_outputs = build_job.get("outputs")
    if not _is_mapping(build_outputs):
        failures.append(f"{label}: `build` must expose `outputs` (`artifact-id`, `dist-sha256`)")
    else:
        if build_outputs.get("artifact-id") != "${{ steps.upload.outputs.artifact-id }}":
            failures.append(
                f"{label}: `build` output `artifact-id` must forward "
                "`${{ steps.upload.outputs.artifact-id }}`"
            )
        if build_outputs.get("dist-sha256") != "${{ steps.verify.outputs.dist-sha256 }}":
            failures.append(
                f"{label}: `build` output `dist-sha256` must forward "
                "`${{ steps.verify.outputs.dist-sha256 }}`"
            )

    upload_steps = _steps_for_action(build_job, UPLOAD_ARTIFACT_ACTION)
    upload_name: str | None = None
    if len(upload_steps) != 1:
        failures.append(f"{label}: `build` must upload `dist` via `actions/upload-artifact`")
    else:
        upload_step = upload_steps[0]
        if upload_step.get("id") != "upload":
            failures.append(f"{label}: `build` upload-artifact step must set `id: upload`")
        uw = _normalize_with(upload_step, label, "build", upload_step["uses"])
        if uw is not None:
            upload_name = uw.get("name") if isinstance(uw.get("name"), str) else None
            if upload_name != "dist":
                failures.append(
                    f"{label}: `build` upload-artifact `name` must be `'dist'`, "
                    f"got {uw.get('name')!r}"
                )
            if uw.get("path") != "dist/*":
                failures.append(
                    f"{label}: `build` upload-artifact `path` must be `'dist/*'`, "
                    f"got {uw.get('path')!r}"
                )
            retention = uw.get("retention-days")
            if not (
                _is_strict_int(retention)
                and MIN_ARTIFACT_RETENTION_DAYS <= retention <= MAX_ARTIFACT_RETENTION_DAYS
            ):
                failures.append(
                    f"{label}: `build` upload-artifact `retention-days` must be an integer in "
                    f"{MIN_ARTIFACT_RETENTION_DAYS}..{MAX_ARTIFACT_RETENTION_DAYS}, "
                    f"got {retention!r}"
                )
            if uw.get("if-no-files-found") != "error":
                failures.append(
                    f"{label}: `build` upload-artifact must set `if-no-files-found: error`"
                )

    if _steps_for_action(publish_job, CHECKOUT_ACTION):
        failures.append(f"{label}: `publish` must not check out the repository")

    download_steps = _steps_for_action(publish_job, DOWNLOAD_ARTIFACT_ACTION)
    if len(download_steps) != 1:
        failures.append(
            f"{label}: `publish` must have exactly 1 `actions/download-artifact` step, "
            f"found {len(download_steps)}"
        )
    else:
        dw = _normalize_with(download_steps[0], label, "publish", download_steps[0]["uses"])
        if dw is not None:
            for forbidden_input in CROSS_RUN_ARTIFACT_INPUTS:
                if forbidden_input in dw:
                    failures.append(
                        f"{label}: `publish` download-artifact must not set cross-run/cross-repo "
                        f"input `{forbidden_input}`"
                    )
            if dw.get("artifact-ids") != "${{ needs.build.outputs.artifact-id }}":
                failures.append(
                    f"{label}: `publish` download-artifact must pin "
                    "`artifact-ids: ${{ needs.build.outputs.artifact-id }}`, "
                    f"got {dw.get('artifact-ids')!r}"
                )
            if "name" in dw and upload_name is not None and dw.get("name") != upload_name:
                failures.append(
                    f"{label}: `publish` download-artifact `name` ({dw.get('name')!r}) "
                    f"does not match upload `name` ({upload_name!r})"
                )
            if dw.get("path") != "dist":
                failures.append(
                    f"{label}: `publish` download-artifact `path` must be `'dist'`, "
                    f"got {dw.get('path')!r}"
                )

    publish_runs = _step_run_text(publish_job)
    if not any("sha256sum -c" in r for r in publish_runs):
        failures.append(
            f"{label}: `publish` must verify build checksums with `sha256sum -c` before uploading"
        )
    if not any('"-ne 2"' in r or "-ne 2" in r for r in publish_runs):
        failures.append(
            f"{label}: `publish` must enforce an exact 2-file (1 wheel + 1 sdist) count in `dist/`"
        )

    publish_lines = _step_run_lines(publish_job)
    uv_publish_count = 0
    for line in publish_lines:
        forbidden_envs = list(dict.fromkeys(FORBIDDEN_PUBLISH_ENV_RE.findall(line)))
        if forbidden_envs:
            names = ", ".join(f"`{name}`" for name in forbidden_envs)
            failures.append(
                f"{label}: `publish` must use OIDC Trusted Publishing without {names}, got {line!r}"
            )
        for tokens in _tokenize_shell_commands(line):
            parsed = _extract_uv_publish_args(tokens)
            if parsed is None:
                continue
            uv_publish_count += 1
            global_args, publish_args = parsed
            failures.extend(_validate_uv_publish_invocation(global_args, publish_args, line, label))
    if uv_publish_count == 0:
        failures.append(
            f"{label}: `publish` must run an active `uv publish --trusted-publishing always`"
        )

    return failures


def validate_repo_ci(workflow: Any) -> list[str]:
    """Validate this template repository's own `.github/workflows/ci.yml`."""
    label = "repo ci.yml"
    if not _is_mapping(workflow):
        return [f"{label}: workflow root must be a YAML mapping"]

    failures = validate_common_workflow(workflow, label)
    failures.extend(_validate_pr_concurrency(workflow, label))
    failures.extend(_validate_ci_triggers(workflow, label))

    if workflow.get("permissions") != {"contents": "read"}:
        failures.append(
            f"{label}: workflow permissions must be {{'contents': 'read'}}, "
            f"got {workflow.get('permissions')!r}"
        )

    wf_env = workflow.get("env")
    failures.extend(
        _validate_env_map(
            wf_env,
            "workflow",
            label,
            allow_uv_config_file=False,
            allow_uv_exclude_newer=True,
            allow_uv_no_config=False,
            forbid_uv_publish_auth=True,
        )
    )
    if not _is_mapping(wf_env) or wf_env.get("UV_EXCLUDE_NEWER") != UV_EXCLUDE_NEWER_VALUE:
        failures.append(
            f'{label}: workflow `env.UV_EXCLUDE_NEWER` must be `"{UV_EXCLUDE_NEWER_VALUE}"`'
        )

    jobs = workflow.get("jobs")
    if not _is_mapping(jobs):
        return failures

    for job_name, job in jobs.items():
        if not _is_mapping(job):
            continue
        name = str(job_name)
        failures.extend(_validate_readonly_job_permissions(job, name, label))
        failures.extend(
            _validate_job_gating(job, name, label, allow_job_if=False, allow_step_if=True)
        )
        is_preflight = name == "publish-preflight"
        failures.extend(
            _validate_env_map(
                job.get("env"),
                f"job `{name}`",
                label,
                allow_uv_config_file=False,
                allow_uv_exclude_newer=False,
                allow_uv_no_config=is_preflight,
                forbid_uv_publish_auth=True,
            )
        )
        steps = job.get("steps")
        if _is_list(steps):
            for idx, step in enumerate(steps):
                if _is_mapping(step):
                    failures.extend(
                        _validate_env_map(
                            step.get("env"),
                            f"job `{name}` step[{idx}]",
                            label,
                            allow_uv_config_file=False,
                            allow_uv_exclude_newer=False,
                            allow_uv_no_config=False,
                            forbid_uv_publish_auth=True,
                        )
                    )

        for step in _steps_for_action(job, SETUP_UV_ACTION):
            with_map = _normalize_with(step, label, name, step["uses"])
            if with_map is not None and with_map.get("enable-cache") is True:
                failures.extend(
                    _validate_save_cache(
                        with_map,
                        label,
                        name,
                        expected_ref_exprs=(
                            "github.ref == 'refs/heads/main'",
                            DEFAULT_BRANCH_SAVE_CACHE_EXPR,
                        ),
                    )
                )

    preflight = jobs.get("publish-preflight")
    if not _is_mapping(preflight):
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
        pf_env = preflight.get("env")
        if not _is_mapping(pf_env) or pf_env.get("UV_NO_CONFIG") != "1":
            failures.append(
                f'{label}: `publish-preflight` must mirror `publish` with `env.UV_NO_CONFIG: "1"`'
            )
        if _steps_for_action(preflight, CHECKOUT_ACTION):
            failures.append(f"{label}: `publish-preflight` must not check out the repository")
        for step in _step_uses(preflight):
            if _action_name(step["uses"]).startswith(CACHE_ACTION_PREFIX):
                failures.append(
                    f"{label}: `publish-preflight` must not use cache action `{step['uses']}`"
                )
        pf_uv = _steps_for_action(preflight, SETUP_UV_ACTION)
        if len(pf_uv) != 1:
            failures.append(f"{label}: `publish-preflight` must define exactly 1 setup-uv step")
        else:
            with_map = _normalize_with(pf_uv[0], label, "publish-preflight", pf_uv[0]["uses"])
            if with_map is not None and with_map.get("enable-cache") is not False:
                failures.append(
                    f"{label}: `publish-preflight` setup-uv must set `enable-cache: false`"
                )
        pf_dl = _steps_for_action(preflight, DOWNLOAD_ARTIFACT_ACTION)
        if len(pf_dl) != 1:
            failures.append(
                f"{label}: `publish-preflight` must have exactly 1 `actions/download-artifact` step"
            )
        else:
            dw = _normalize_with(pf_dl[0], label, "publish-preflight", pf_dl[0]["uses"])
            if dw is not None:
                for forbidden_input in CROSS_RUN_ARTIFACT_INPUTS:
                    if forbidden_input in dw:
                        failures.append(
                            f"{label}: `publish-preflight` download-artifact must not set "
                            f"`{forbidden_input}`"
                        )
                if dw.get("artifact-ids") != "${{ steps.upload.outputs.artifact-id }}":
                    failures.append(
                        f"{label}: `publish-preflight` download-artifact must pin "
                        "`artifact-ids: ${{ steps.upload.outputs.artifact-id }}`, "
                        f"got {dw.get('artifact-ids')!r}"
                    )
        pf_runs = _step_run_text(preflight)
        if not any("uv publish --dry-run" in r for r in pf_runs):
            failures.append(
                f"{label}: `publish-preflight` must exercise `uv publish --dry-run` in the "
                "checkout-free environment"
            )

    return failures


def _extract_uv_pins(
    workflow: dict[Any, Any], label: str
) -> tuple[set[tuple[str, str]], list[str]]:
    pins: set[tuple[str, str]] = set()
    failures: list[str] = []
    raw_wf_env = workflow.get("env")
    if raw_wf_env is not None and not _is_mapping(raw_wf_env):
        failures.append(f"{label}: workflow `env` must be a YAML mapping")
        wf_env: dict[Any, Any] = {}
    else:
        wf_env = raw_wf_env or {}
    jobs = workflow.get("jobs")
    if not _is_mapping(jobs):
        return pins, [*failures, f"{label}: missing `jobs` mapping for uv pin parity check"]
    for job_name, job in jobs.items():
        if not _is_mapping(job):
            continue
        raw_job_env = job.get("env")
        if raw_job_env is not None and not _is_mapping(raw_job_env):
            failures.append(f"{label}: job `{job_name}` `env` must be a YAML mapping")
            job_env: dict[Any, Any] = {}
        else:
            job_env = raw_job_env or {}
        for step in _steps_for_action(job, SETUP_UV_ACTION):
            raw_step_env = step.get("env")
            if raw_step_env is not None and not _is_mapping(raw_step_env):
                failures.append(
                    f"{label}: job `{job_name}` action `{step['uses']}` `env` must be a "
                    "YAML mapping"
                )
                step_env: dict[Any, Any] = {}
            else:
                step_env = raw_step_env or {}
            with_map = _normalize_with(step, label, str(job_name), step["uses"], failures)
            if with_map is None:
                continue
            ver, ver_err = _resolve_env_value(with_map.get("version"), step_env, job_env, wf_env)
            chk, chk_err = _resolve_env_value(with_map.get("checksum"), step_env, job_env, wf_env)
            if ver_err or chk_err or ver is None or chk is None:
                failures.append(
                    f"{label}: job `{job_name}` unresolved setup-uv pin "
                    f"(version={ver_err or ver!r}, checksum={chk_err or chk!r})"
                )
            else:
                pins.add((ver, chk))
    if not pins and not failures:
        failures.append(f"{label}: no `astral-sh/setup-uv` steps found for parity check")
    return pins, failures


def validate_uv_parity(paths: Sequence[Path]) -> list[str]:
    """Verify every listed workflow resolves to the exact same uv version and SHA-256 checksum."""
    if len(paths) < 2:
        return ["uv parity check requires at least 2 workflow files"]

    failures: list[str] = []
    pins_by_path: dict[str, set[tuple[str, str]]] = {}
    for path in paths:
        try:
            loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
            failures.append(f"{path}: failed to load YAML: {exc}")
            continue
        if not _is_mapping(loaded):
            failures.append(f"{path}: workflow root must be a YAML mapping")
            continue
        pins, errs = _extract_uv_pins(loaded, str(path))
        failures.extend(errs)
        if pins:
            pins_by_path[str(path)] = pins

    all_pins = {pin for pin_set in pins_by_path.values() for pin in pin_set}
    if len(all_pins) > 1:
        summary = ", ".join(f"{p}={sorted(v)}" for p, v in pins_by_path.items())
        failures.append(f"uv version/checksum mismatch across workflows: {summary}")
    return failures


def validate_file(mode: str, path: Path) -> list[str]:
    """Load and validate one YAML workflow file according to `mode`."""
    try:
        workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        return [f"{path}: failed to load YAML: {exc}"]

    if not _is_mapping(workflow):
        return [f"{path}: workflow root must be a YAML mapping"]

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
        choices=["generated-ci", "generated-publish", "repo-ci", "parity"],
        help="Which workflow contract to enforce.",
    )
    parser.add_argument(
        "paths",
        nargs="+",
        type=Path,
        help="Path(s) to workflow YAML file(s) (1 file for validation, 2+ for parity).",
    )
    args = parser.parse_args(argv)

    if args.mode == "parity":
        failures = validate_uv_parity(args.paths)
    else:
        if len(args.paths) != 1:
            print(f"FAIL: mode `{args.mode}` expects exactly 1 path", file=sys.stderr)
            return 1
        failures = validate_file(args.mode, args.paths[0])

    if failures:
        for failure in failures:
            print(f"FAIL: {failure}", file=sys.stderr)
        return 1

    joined = ", ".join(str(p) for p in args.paths)
    print(f"OK: {args.mode} ({joined})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
