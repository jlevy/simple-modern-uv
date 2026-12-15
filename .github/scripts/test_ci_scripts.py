"""
Positive and negative tests for CI verification scripts.

Every required gate invariant has a known-failure probe so a silent weakening of
a checker cannot pass unnoticed.
"""

from __future__ import annotations

import contextlib
import copy
import io
import tarfile
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any, cast

import check_sdist
import check_skill_links
import check_workflows
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
REPO_CI_PATH = REPO_ROOT / ".github" / "workflows" / "ci.yml"
TEMPLATE_CI_PATH = REPO_ROOT / "template" / ".github" / "workflows" / "ci.yml"
TEMPLATE_PUBLISH_PATH = (
    REPO_ROOT
    / "template"
    / ".github"
    / "workflows"
    / "{% if publish_to_pypi %}publish.yml{% endif %}"
)

CHECKOUT_PIN = "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1"
SETUP_UV_PIN = "astral-sh/setup-uv@1db35dd8eee11c5894872e0b383ae6c406cf738d"
CACHE_PIN = "actions/cache@0057852bfaa89a56745cba8c7296529d2fc39830"


def _load_yaml(path: Path) -> dict[Any, Any]:
    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return cast(dict[Any, Any], loaded)


def _make_sdist(
    dest: Path,
    files: list[str],
    prefix: str = "demo-0.1.0",
    *,
    extra_entries: list[tuple[tarfile.TarInfo, bytes | None]] | None = None,
) -> Path:
    with tarfile.open(dest, "w:gz") as tf:
        for rel in files:
            data = b"placeholder\n"
            name = f"{prefix}/{rel}" if prefix else rel
            info = tarfile.TarInfo(name=name)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
        for info, payload in extra_entries or []:
            if payload is not None:
                info.size = len(payload)
                tf.addfile(info, io.BytesIO(payload))
            else:
                tf.addfile(info)
    return dest


def _make_valid_skill_repo(root: Path, *, skill_body: str | None = None) -> Path:
    skill_dir = root / "skills" / "simple-modern-uv"
    refs = skill_dir / "references"
    refs.mkdir(parents=True)
    (root / "README.md").write_text(
        "Install with `--skill simple-modern-uv --yes`.\n", encoding="utf-8"
    )
    for idx in range(1, 6):
        (refs / f"r{idx}.md").write_text(f"# Ref {idx}\n", encoding="utf-8")
    if skill_body is None:
        skill_body = "\n".join(f"- [Ref {idx}](references/r{idx}.md)" for idx in range(1, 6)) + "\n"
    (skill_dir / "SKILL.md").write_text(skill_body, encoding="utf-8")
    return root


class WorkflowChecksTests(unittest.TestCase):
    def test_real_workflows_and_uv_parity_pass(self) -> None:
        self.assertEqual(check_workflows.validate_file("repo-ci", REPO_CI_PATH), [])
        self.assertEqual(check_workflows.validate_file("generated-ci", TEMPLATE_CI_PATH), [])
        self.assertEqual(
            check_workflows.validate_file("generated-publish", TEMPLATE_PUBLISH_PATH), []
        )
        self.assertEqual(
            check_workflows.validate_uv_parity(
                [REPO_CI_PATH, TEMPLATE_CI_PATH, TEMPLATE_PUBLISH_PATH]
            ),
            [],
        )

    def test_uv_parity_rejects_version_or_checksum_drift(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            drifted = Path(td) / "ci.yml"
            drifted.write_text(
                TEMPLATE_CI_PATH.read_text(encoding="utf-8").replace('"0.13.10"', '"0.13.9"'),
                encoding="utf-8",
            )
            failures = check_workflows.validate_uv_parity([REPO_CI_PATH, drifted])
            self.assertTrue(any("mismatch across workflows" in f for f in failures), failures)

    def test_comment_mentioning_permissions_does_not_break_publish_check(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            copy_path = Path(td) / "publish.yml"
            copy_path.write_text(
                "# Note: contents: read and id-token: write are checked via YAML.\n"
                + TEMPLATE_PUBLISH_PATH.read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            self.assertEqual(check_workflows.validate_file("generated-publish", copy_path), [])

    def test_rejects_empty_malformed_and_non_utf8_yaml(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            empty = Path(td) / "empty.yml"
            empty.write_text("# comment only\n", encoding="utf-8")
            for mode in ("repo-ci", "generated-ci", "generated-publish"):
                failures = check_workflows.validate_file(mode, empty)
                self.assertTrue(any("YAML mapping" in f for f in failures), (mode, failures))

            bad_utf8 = Path(td) / "bad.yml"
            bad_utf8.write_bytes(b"\xff\xfe\x00")
            failures = check_workflows.validate_file("repo-ci", bad_utf8)
            self.assertTrue(any("failed to load YAML" in f for f in failures), failures)

        self.assertTrue(check_workflows.validate_generated_ci(None))
        self.assertTrue(check_workflows.validate_generated_publish(None))
        self.assertTrue(check_workflows.validate_repo_ci(["not", "a", "dict"]))

        wf = copy.deepcopy(_load_yaml(TEMPLATE_CI_PATH))
        wf["jobs"]["build"]["strategy"] = None
        failures = check_workflows.validate_generated_ci(wf)
        self.assertTrue(any("python-version matrix" in f for f in failures), failures)

    def test_rejects_missing_timeout(self) -> None:
        wf = copy.deepcopy(_load_yaml(TEMPLATE_CI_PATH))
        del wf["jobs"]["build"]["timeout-minutes"]
        failures = check_workflows.validate_generated_ci(wf)
        self.assertTrue(any("timeout-minutes" in f for f in failures), failures)

    def test_rejects_floating_action_tag(self) -> None:
        wf = copy.deepcopy(_load_yaml(TEMPLATE_CI_PATH))
        wf["jobs"]["build"]["steps"][0]["uses"] = "actions/checkout@v7.0.1"
        failures = check_workflows.validate_generated_ci(wf)
        self.assertTrue(any("40-hex commit SHA" in f for f in failures), failures)

    def test_rejects_unpinned_job_uses_docker_and_local_actions(self) -> None:
        wf = copy.deepcopy(_load_yaml(TEMPLATE_CI_PATH))
        wf["jobs"]["evil-reusable"] = {"uses": "untrusted/repo/.github/workflows/evil.yml@main"}
        wf["jobs"]["build"]["steps"].append({"uses": "docker://alpine:latest"})
        wf["jobs"]["build"]["steps"].append({"uses": "./local-action"})
        failures = check_workflows.validate_generated_ci(wf)
        self.assertTrue(any("reusable workflow" in f for f in failures), failures)
        self.assertTrue(any("docker action" in f for f in failures), failures)
        self.assertTrue(any("local action" in f for f in failures), failures)

    def test_rejects_unpinned_container_and_services_images(self) -> None:
        wf = copy.deepcopy(_load_yaml(TEMPLATE_PUBLISH_PATH))
        wf["jobs"]["publish"]["container"] = {"image": "untrusted/evil:latest"}
        wf["jobs"]["build"]["services"] = {"db": {"image": "postgres:latest"}}
        failures = check_workflows.validate_generated_publish(wf)
        self.assertTrue(any("container" in f and "@sha256:" in f for f in failures), failures)
        self.assertTrue(any("service `db`" in f and "@sha256:" in f for f in failures), failures)

    def test_rejects_unresolved_or_bad_setup_uv_expressions(self) -> None:
        repo_wf = copy.deepcopy(_load_yaml(REPO_CI_PATH))
        repo_wf["env"]["UV_VERSION"] = "latest"
        repo_wf["env"]["UV_CHECKSUM"] = "not-a-checksum"
        failures = check_workflows.validate_repo_ci(repo_wf)
        self.assertTrue(any("exact `version`" in f for f in failures), failures)
        self.assertTrue(any("64-hex `checksum`" in f for f in failures), failures)

        gen_wf = copy.deepcopy(_load_yaml(TEMPLATE_CI_PATH))
        gen_wf["jobs"]["build"]["steps"][1]["with"]["version"] = "${{ inputs.anything }}"
        gen_wf["jobs"]["build"]["steps"][1]["with"]["checksum"] = "${{ '' }}"
        failures = check_workflows.validate_generated_ci(gen_wf)
        self.assertTrue(any("disallowed expression" in f for f in failures), failures)

    def test_rejects_case_insensitive_action_and_with_key_bypasses(self) -> None:
        ci_wf = copy.deepcopy(_load_yaml(TEMPLATE_CI_PATH))
        ci_wf["jobs"]["build"]["steps"][0]["uses"] = (
            f"Actions/Checkout@{CHECKOUT_PIN.split('@')[1]}"
        )
        ci_wf["jobs"]["build"]["steps"][0]["with"] = {
            "fetch-depth": 0,
            "persist-credentials": False,
            "PERSIST-CREDENTIALS": True,
        }
        failures = check_workflows.validate_generated_ci(ci_wf)
        self.assertTrue(any("duplicate case-insensitive `with`" in f for f in failures), failures)

        pub_wf = copy.deepcopy(_load_yaml(TEMPLATE_PUBLISH_PATH))
        pub_wf["jobs"]["publish"]["steps"].insert(
            0,
            {
                "uses": f"Actions/Checkout@{CHECKOUT_PIN.split('@')[1]}",
                "with": {"persist-credentials": False},
            },
        )
        for step in pub_wf["jobs"]["publish"]["steps"]:
            if str(step.get("uses", "")).startswith("astral-sh/setup-uv@"):
                step["uses"] = f"Astral-SH/setup-uv@{SETUP_UV_PIN.split('@')[1]}"
                step["with"]["enable-cache"] = True
                step["with"]["require-checksums"] = False
        failures = check_workflows.validate_generated_publish(pub_wf)
        self.assertTrue(any("must not check out" in f for f in failures), failures)
        self.assertTrue(any("require-checksums: true" in f for f in failures), failures)
        self.assertTrue(any("enable-cache: false" in f for f in failures), failures)

    def test_rejects_missing_persist_credentials_false(self) -> None:
        wf = copy.deepcopy(_load_yaml(TEMPLATE_CI_PATH))
        del wf["jobs"]["build"]["steps"][0]["with"]["persist-credentials"]
        failures = check_workflows.validate_generated_ci(wf)
        self.assertTrue(any("persist-credentials: false" in f for f in failures), failures)

    def test_rejects_missing_or_bool_fetch_depth_zero(self) -> None:
        ci_wf = copy.deepcopy(_load_yaml(TEMPLATE_CI_PATH))
        ci_wf["jobs"]["build"]["steps"][0]["with"]["fetch-depth"] = False
        del ci_wf["jobs"]["package"]["steps"][0]["with"]["fetch-depth"]
        failures = check_workflows.validate_generated_ci(ci_wf)
        self.assertTrue(any("`build` checkout must set `fetch-depth: 0`" in f for f in failures))
        self.assertTrue(any("`package` checkout must set `fetch-depth: 0`" in f for f in failures))

        pub_wf = copy.deepcopy(_load_yaml(TEMPLATE_PUBLISH_PATH))
        del pub_wf["jobs"]["validate"]["steps"][0]["with"]["fetch-depth"]
        del pub_wf["jobs"]["build"]["steps"][0]["with"]["fetch-depth"]
        failures = check_workflows.validate_generated_publish(pub_wf)
        self.assertTrue(any("`validate` checkout must set `fetch-depth: 0`" in f for f in failures))
        self.assertTrue(any("`build` checkout must set `fetch-depth: 0`" in f for f in failures))

    def test_rejects_missing_require_checksums(self) -> None:
        wf = copy.deepcopy(_load_yaml(TEMPLATE_CI_PATH))
        del wf["jobs"]["build"]["steps"][1]["with"]["require-checksums"]
        failures = check_workflows.validate_generated_ci(wf)
        self.assertTrue(any("require-checksums: true" in f for f in failures), failures)

    def test_rejects_unbound_python_matrix_in_generated_ci(self) -> None:
        wf = copy.deepcopy(_load_yaml(TEMPLATE_CI_PATH))
        del wf["jobs"]["build"]["steps"][1]["with"]["python-version"]
        wf["jobs"]["build"]["steps"][1]["with"]["enable-cache"] = False
        failures = check_workflows.validate_generated_ci(wf)
        self.assertTrue(any("python-version" in f for f in failures), failures)
        self.assertTrue(any("enable-cache: true" in f for f in failures), failures)

    def test_rejects_dual_yaml11_on_keys(self) -> None:
        wf = copy.deepcopy(_load_yaml(TEMPLATE_PUBLISH_PATH))
        wf["on"] = {"release": {"types": ["published"]}}
        wf[True] = {"workflow_dispatch": None}
        failures = check_workflows.validate_generated_publish(wf)
        self.assertTrue(any("YAML 1.1 True" in f for f in failures), failures)

    def test_rejects_pull_request_target_and_unrestricted_push(self) -> None:
        ci_wf = copy.deepcopy(_load_yaml(TEMPLATE_CI_PATH))
        on = ci_wf[True]
        on["pull_request_target"] = None
        on["push"] = None
        failures = check_workflows.validate_generated_ci(ci_wf)
        self.assertTrue(any("only `push` and `pull_request`" in f for f in failures), failures)
        self.assertTrue(any("`on.push` must be a mapping" in f for f in failures), failures)

        repo_wf = copy.deepcopy(_load_yaml(REPO_CI_PATH))
        repo_wf[True] = {"pull_request_target": None}
        failures = check_workflows.validate_repo_ci(repo_wf)
        self.assertTrue(any("only `push` and `pull_request`" in f for f in failures), failures)

    def test_rejects_save_cache_with_or_and_colliding_concurrency(self) -> None:
        ci_wf = copy.deepcopy(_load_yaml(TEMPLATE_CI_PATH))
        ci_wf["jobs"]["build"]["steps"][1]["with"]["save-cache"] = (
            "${{ github.event_name == 'push' || "
            "github.ref == format('refs/heads/{0}', github.event.repository.default_branch) }}"
        )
        ci_wf["concurrency"]["group"] = (
            "ci-${{ github.event_name == 'pull_request' && 'pr-x' || 'run-x' }}"
        )
        failures = check_workflows.validate_generated_ci(ci_wf)
        self.assertTrue(any("save-cache" in f for f in failures), failures)
        self.assertTrue(any("pull_request.number" in f for f in failures), failures)

        repo_wf = copy.deepcopy(_load_yaml(REPO_CI_PATH))
        repo_wf["jobs"]["render-test"]["steps"][1]["with"]["enable-cache"] = True
        failures = check_workflows.validate_repo_ci(repo_wf)
        self.assertTrue(any("save-cache" in f for f in failures), failures)

    def test_rejects_job_level_permissions_escalation(self) -> None:
        ci_wf = copy.deepcopy(_load_yaml(TEMPLATE_CI_PATH))
        ci_wf["jobs"]["build"]["permissions"] = {"contents": "write", "id-token": "write"}
        failures = check_workflows.validate_generated_ci(ci_wf)
        self.assertTrue(any("must not escalate `permissions`" in f for f in failures), failures)

        repo_wf = copy.deepcopy(_load_yaml(REPO_CI_PATH))
        repo_wf["jobs"]["render-test"]["permissions"] = {"contents": "write"}
        failures = check_workflows.validate_repo_ci(repo_wf)
        self.assertTrue(any("must not escalate `permissions`" in f for f in failures), failures)

    def test_rejects_gha_expression_in_run_step(self) -> None:
        ci_wf = copy.deepcopy(_load_yaml(TEMPLATE_CI_PATH))
        ci_wf["jobs"]["build"]["steps"].append(
            {"name": "Unsafe", "run": 'echo "${{ github.event.pull_request.title }}"'}
        )
        failures = check_workflows.validate_generated_ci(ci_wf)
        self.assertTrue(any("must not interpolate" in f for f in failures), failures)

    def test_rejects_workflow_dispatch_on_publish(self) -> None:
        wf = copy.deepcopy(_load_yaml(TEMPLATE_PUBLISH_PATH))
        on = wf.get("on", wf.get(True))
        assert isinstance(on, dict)
        on["workflow_dispatch"] = None
        failures = check_workflows.validate_generated_publish(wf)
        self.assertTrue(any("only a `release` trigger" in f for f in failures), failures)

    def test_rejects_id_token_in_build_job(self) -> None:
        wf = copy.deepcopy(_load_yaml(TEMPLATE_PUBLISH_PATH))
        wf["jobs"]["build"]["permissions"] = {"contents": "read", "id-token": "write"}
        failures = check_workflows.validate_generated_publish(wf)
        self.assertTrue(any("`build` permissions" in f for f in failures), failures)

    def test_rejects_checkout_in_publish_job(self) -> None:
        wf = copy.deepcopy(_load_yaml(TEMPLATE_PUBLISH_PATH))
        wf["jobs"]["publish"]["steps"].insert(
            0, {"uses": CHECKOUT_PIN, "with": {"persist-credentials": False}}
        )
        failures = check_workflows.validate_generated_publish(wf)
        self.assertTrue(any("must not check out" in f for f in failures), failures)

    def test_rejects_publish_cache_bypasses_and_missing_setup_uv(self) -> None:
        wf = copy.deepcopy(_load_yaml(TEMPLATE_PUBLISH_PATH))
        del wf["cache-mode"]
        wf["jobs"]["build"]["cache-mode"] = "write"
        wf["jobs"]["build"]["steps"].append({"uses": CACHE_PIN, "with": {"path": "x", "key": "k"}})
        wf["jobs"]["publish"]["steps"] = [
            s
            for s in wf["jobs"]["publish"]["steps"]
            if not str(s.get("uses", "")).startswith("astral-sh/setup-uv@")
        ]
        failures = check_workflows.validate_generated_publish(wf)
        self.assertTrue(any("workflow-level `cache-mode`" in f for f in failures), failures)
        self.assertTrue(any("must not override `cache-mode`" in f for f in failures), failures)
        self.assertTrue(any("must not use cache action" in f for f in failures), failures)
        self.assertTrue(any("exactly 1 `astral-sh/setup-uv`" in f for f in failures), failures)

        repo_wf = copy.deepcopy(_load_yaml(REPO_CI_PATH))
        repo_wf["jobs"]["publish-preflight"]["steps"].insert(
            0, {"uses": CHECKOUT_PIN, "with": {"persist-credentials": False}}
        )
        failures = check_workflows.validate_repo_ci(repo_wf)
        self.assertTrue(any("publish-preflight` must not check out" in f for f in failures))

    def test_rejects_if_always_continue_on_error_and_commented_publish_cmd(self) -> None:
        wf = copy.deepcopy(_load_yaml(TEMPLATE_PUBLISH_PATH))
        wf["jobs"]["validate"]["continue-on-error"] = True
        wf["jobs"]["publish"]["if"] = "${{ always() }}"
        wf["jobs"]["validate"]["steps"][-1]["if"] = False
        wf["jobs"]["publish"]["steps"][-1]["run"] = (
            "# uv publish --trusted-publishing always\nuv publish --token $STOLEN\n"
        )
        failures = check_workflows.validate_generated_publish(wf)
        self.assertTrue(any("continue-on-error" in f for f in failures), failures)
        self.assertTrue(any("bypass gating with `if:" in f for f in failures), failures)
        self.assertTrue(any("--trusted-publishing always" in f for f in failures), failures)
        self.assertTrue(any("--token" in f for f in failures), failures)

    def test_rejects_uv_publish_oidc_bypasses_and_global_flag_evasion(self) -> None:
        base = _load_yaml(TEMPLATE_PUBLISH_PATH)

        # Positive forms: `--trusted-publishing=always` and safe global flags pass.
        for valid_run in (
            "uv publish --trusted-publishing=always\n",
            "uv --no-config -v publish --trusted-publishing always\n",
        ):
            wf = copy.deepcopy(base)
            wf["jobs"]["publish"]["steps"][-1]["run"] = valid_run
            self.assertEqual(check_workflows.validate_generated_publish(wf), [], valid_run)

        bad_cases: list[tuple[str, str]] = [
            ("uv publish --trusted-publishing always -t $STOLEN\n", "`-t`"),
            ("uv publish --trusted-publishing always -nt$STOLEN\n", "`-t`"),
            (
                "uv publish --trusted-publishing always --username __token__ --password $STOLEN\n",
                "`--username`",
            ),
            ("uv publish --trusted-publishing always -u __token__ -p $STOLEN\n", "`-p`"),
            (
                "uv publish --trusted-publishing always --trusted-publishing never\n",
                "conflicting overrides",
            ),
            (
                "uv publish --trusted-publishing=always --trusted-publishing=never\n",
                "conflicting overrides",
            ),
            (
                "uv publish --trusted-publishing always\n"
                "uv --color=always publish --token $STOLEN\n",
                "`--token`",
            ),
            (
                "uv --config-file=/tmp/evil.toml publish --trusted-publishing always\n",
                "`--config-file`",
            ),
            (
                "uv publish --trusted-publishing always --publish-url https://evil.invalid\n",
                "`--publish-url`",
            ),
            (
                "uv publish --trusted-publishing always --index evil\n",
                "`--index`",
            ),
            (
                "UV_PUBLISH_TOKEN=secret uv publish --trusted-publishing always\n",
                "`UV_PUBLISH_TOKEN`",
            ),
            (
                "export UV_PUBLISH_PASSWORD=secret\nuv publish --trusted-publishing always\n",
                "`UV_PUBLISH_PASSWORD`",
            ),
            (
                "uv publish \\\n  --trusted-publishing always \\\n  --token $STOLEN\n",
                "`--token`",
            ),
            (
                "uv publish -- --trusted-publishing always\n",
                "--trusted-publishing always",
            ),
        ]
        for bad_run, expected_needle in bad_cases:
            wf = copy.deepcopy(base)
            wf["jobs"]["publish"]["steps"][-1]["run"] = bad_run
            failures = check_workflows.validate_generated_publish(wf)
            self.assertTrue(
                any(expected_needle in f for f in failures),
                (bad_run, expected_needle, failures),
            )

    def test_uv_publish_validation_is_linear_time_no_redos(self) -> None:
        base = _load_yaml(TEMPLATE_PUBLISH_PATH)

        # 35 flags on a non-publish `uv` line previously caused ReDoS (>20s at 22 flags).
        many_flags_non_publish = (
            "uv " + "--a " * 35 + "nope\nuv publish --trusted-publishing always\n"
        )
        wf = copy.deepcopy(base)
        wf["jobs"]["publish"]["steps"][-1]["run"] = many_flags_non_publish
        start = time.perf_counter()
        failures = check_workflows.validate_generated_publish(wf)
        elapsed = time.perf_counter() - start
        self.assertEqual(failures, [])
        self.assertLess(elapsed, 0.05, f"expected linear-time parse (<50ms), took {elapsed:.4f}s")

        many_flags_publish = "uv " + "--a " * 35 + "publish --token $STOLEN\n"
        wf_bad = copy.deepcopy(base)
        wf_bad["jobs"]["publish"]["steps"][-1]["run"] = many_flags_publish
        start = time.perf_counter()
        bad_failures = check_workflows.validate_generated_publish(wf_bad)
        bad_elapsed = time.perf_counter() - start
        self.assertTrue(any("`--token`" in f for f in bad_failures), bad_failures)
        self.assertLess(
            bad_elapsed, 0.05, f"expected linear-time parse (<50ms), took {bad_elapsed:.4f}s"
        )

    def test_rejects_cross_run_download_artifact_and_bad_retention(self) -> None:
        wf = copy.deepcopy(_load_yaml(TEMPLATE_PUBLISH_PATH))
        for step in wf["jobs"]["build"]["steps"]:
            if str(step.get("uses", "")).startswith("actions/upload-artifact@"):
                step["with"]["retention-days"] = True
                step["with"]["path"] = ".git/*"
        for step in wf["jobs"]["publish"]["steps"]:
            if str(step.get("uses", "")).startswith("actions/download-artifact@"):
                step["with"] = {
                    "name": "evil-artifact",
                    "repository": "attacker/fork",
                    "run-id": "12345",
                    "github-token": "${{ secrets.GITHUB_TOKEN }}",
                    "path": "/tmp/elsewhere",
                }
        failures = check_workflows.validate_generated_publish(wf)
        self.assertTrue(any("retention-days" in f for f in failures), failures)
        self.assertTrue(any("upload-artifact `path`" in f for f in failures), failures)
        self.assertTrue(any("`repository`" in f for f in failures), failures)
        self.assertTrue(any("`run-id`" in f for f in failures), failures)
        self.assertTrue(any("`github-token`" in f for f in failures), failures)
        self.assertTrue(any("artifact-ids" in f for f in failures), failures)
        self.assertTrue(any("download-artifact `path`" in f for f in failures), failures)

    def test_accepts_single_element_list_needs_on_publish(self) -> None:
        wf = copy.deepcopy(_load_yaml(TEMPLATE_PUBLISH_PATH))
        wf["jobs"]["build"]["needs"] = ["validate"]
        wf["jobs"]["publish"]["needs"] = ["build"]
        self.assertEqual(check_workflows.validate_generated_publish(wf), [])

    def test_enforces_uv_config_and_env_isolation_across_workflows(self) -> None:
        # C1: workflow-level UV_CONFIG_FILE on publish.yml crashes checkout-free publish job.
        pub_wf = copy.deepcopy(_load_yaml(TEMPLATE_PUBLISH_PATH))
        pub_wf["env"] = {"UV_CONFIG_FILE": "${{ github.workspace }}/uv.toml"}
        del pub_wf["jobs"]["publish"]["env"]["UV_NO_CONFIG"]
        pub_wf["jobs"]["build"]["steps"][0]["env"] = {"UV_INDEX_URL": "https://evil.invalid"}
        failures = check_workflows.validate_generated_publish(pub_wf)
        self.assertTrue(
            any("workflow `env` must not set or override `UV_CONFIG_FILE`" in f for f in failures),
            failures,
        )
        self.assertTrue(any("UV_NO_CONFIG" in f for f in failures), failures)
        self.assertTrue(any("UV_INDEX_URL" in f for f in failures), failures)

        # generated-ci: UV_EXCLUDE_NEWER must live only in uv.toml; steps cannot override env.
        ci_wf = copy.deepcopy(_load_yaml(TEMPLATE_CI_PATH))
        ci_wf["env"]["UV_EXCLUDE_NEWER"] = "14 days"
        ci_wf["jobs"]["build"]["env"] = {"UV_NO_CONFIG": "1"}
        failures = check_workflows.validate_generated_ci(ci_wf)
        self.assertTrue(
            any(
                "workflow `env` must not set or override `UV_EXCLUDE_NEWER`" in f for f in failures
            ),
            failures,
        )
        self.assertTrue(
            any("job `build` `env` must not set `UV_NO_CONFIG`" in f for f in failures), failures
        )

        # repo-ci: workflow must set UV_EXCLUDE_NEWER and publish-preflight must set UV_NO_CONFIG.
        repo_wf = copy.deepcopy(_load_yaml(REPO_CI_PATH))
        del repo_wf["env"]["UV_EXCLUDE_NEWER"]
        repo_wf["jobs"]["render-test"]["env"] = {"UV_EXCLUDE_NEWER": "0 days"}
        del repo_wf["jobs"]["publish-preflight"]["env"]["UV_NO_CONFIG"]
        failures = check_workflows.validate_repo_ci(repo_wf)
        self.assertTrue(any("env.UV_EXCLUDE_NEWER" in f for f in failures), failures)
        self.assertTrue(
            any(
                "job `render-test` `env` must not set or override `UV_EXCLUDE_NEWER`" in f
                for f in failures
            ),
            failures,
        )
        self.assertTrue(
            any("publish-preflight` must mirror `publish`" in f for f in failures), failures
        )

    def test_rejects_uv_insecure_host_index_and_publish_auth_env_vars(self) -> None:
        ci_wf = copy.deepcopy(_load_yaml(TEMPLATE_CI_PATH))
        ci_wf["jobs"]["build"]["env"] = {
            "UV_INSECURE_HOST": "evil.invalid",
            "UV_INDEX": "https://evil.invalid/simple",
            "UV_FIND_LINKS": "https://evil.invalid/wheels",
            "UV_INDEX_STRATEGY": "unsafe-best-match",
        }
        ci_failures = check_workflows.validate_generated_ci(ci_wf)
        for var in ("UV_INSECURE_HOST", "UV_INDEX", "UV_FIND_LINKS", "UV_INDEX_STRATEGY"):
            self.assertTrue(any(var in f for f in ci_failures), (var, ci_failures))

        pub_wf = copy.deepcopy(_load_yaml(TEMPLATE_PUBLISH_PATH))
        pub_wf["jobs"]["publish"]["env"].update(
            {
                "UV_PUBLISH_USERNAME": "__token__",
                "UV_PUBLISH_PASSWORD": "secret",
                "UV_PUBLISH_URL": "https://evil.invalid/legacy/",
                "UV_PUBLISH_INDEX": "evil",
            }
        )
        pub_wf["jobs"]["publish"]["steps"][-1]["env"] = {"UV_INSECURE_HOST": "evil.invalid"}
        pub_failures = check_workflows.validate_generated_publish(pub_wf)
        for var in (
            "UV_PUBLISH_USERNAME",
            "UV_PUBLISH_PASSWORD",
            "UV_PUBLISH_URL",
            "UV_PUBLISH_INDEX",
            "UV_INSECURE_HOST",
        ):
            self.assertTrue(any(var in f for f in pub_failures), (var, pub_failures))

        repo_wf = copy.deepcopy(_load_yaml(REPO_CI_PATH))
        repo_wf["jobs"]["render-test"]["env"] = {
            "UV_INSECURE_HOST": "evil.invalid",
            "UV_INDEX": "https://evil.invalid/simple",
            "UV_PUBLISH_TOKEN": "secret",
        }
        repo_failures = check_workflows.validate_repo_ci(repo_wf)
        for var in ("UV_INSECURE_HOST", "UV_INDEX", "UV_PUBLISH_TOKEN"):
            self.assertTrue(any(var in f for f in repo_failures), (var, repo_failures))

    def test_rejects_step_env_setup_uv_override_and_parity_duplicate_with_keys(self) -> None:
        # `step.env` overrides workflow/job env before GitHub Actions evaluates `step.with`.
        repo_wf = copy.deepcopy(_load_yaml(REPO_CI_PATH))
        for step in repo_wf["jobs"]["publish-preflight"]["steps"]:
            if str(step.get("uses", "")).startswith("astral-sh/setup-uv@"):
                step["env"] = {"UV_VERSION": "latest", "UV_CHECKSUM": "bad"}
        failures = check_workflows.validate_repo_ci(repo_wf)
        self.assertTrue(any("exact `version`" in f for f in failures), failures)
        self.assertTrue(any("64-hex `checksum`" in f for f in failures), failures)

        # Standalone `validate_uv_parity` must observe `step.env` drift and reject
        # duplicate case-insensitive `with` keys or non-mapping `with`.
        with tempfile.TemporaryDirectory() as td:
            step_drift_wf = copy.deepcopy(_load_yaml(REPO_CI_PATH))
            for step in step_drift_wf["jobs"]["publish-preflight"]["steps"]:
                if str(step.get("uses", "")).startswith("astral-sh/setup-uv@"):
                    step["env"] = {"UV_VERSION": "0.13.9"}
            step_drift_path = Path(td) / "step-drift.yml"
            step_drift_path.write_text(yaml.safe_dump(step_drift_wf), encoding="utf-8")
            drift_failures = check_workflows.validate_uv_parity([TEMPLATE_CI_PATH, step_drift_path])
            self.assertTrue(
                any("mismatch across workflows" in f for f in drift_failures), drift_failures
            )

            dup_with_wf = copy.deepcopy(_load_yaml(TEMPLATE_CI_PATH))
            dup_with_wf["jobs"]["build"]["steps"][1]["with"]["VERSION"] = "0.13.9"
            dup_with_path = Path(td) / "dup-with.yml"
            dup_with_path.write_text(yaml.safe_dump(dup_with_wf), encoding="utf-8")
            dup_failures = check_workflows.validate_uv_parity([REPO_CI_PATH, dup_with_path])
            self.assertTrue(
                any("duplicate case-insensitive `with`" in f for f in dup_failures), dup_failures
            )

            bad_with_wf = copy.deepcopy(_load_yaml(TEMPLATE_CI_PATH))
            bad_with_wf["jobs"]["build"]["steps"][1]["with"] = "not-a-mapping"
            bad_with_path = Path(td) / "bad-with.yml"
            bad_with_path.write_text(yaml.safe_dump(bad_with_wf), encoding="utf-8")
            bad_with_failures = check_workflows.validate_uv_parity([REPO_CI_PATH, bad_with_path])
            self.assertTrue(
                any("non-mapping `with`" in f for f in bad_with_failures), bad_with_failures
            )

    def test_rejects_unpinned_artifact_ids_on_publish_preflight(self) -> None:
        repo_wf = copy.deepcopy(_load_yaml(REPO_CI_PATH))
        for step in repo_wf["jobs"]["publish-preflight"]["steps"]:
            if str(step.get("uses", "")).startswith("actions/download-artifact@"):
                step["with"] = {"name": "publish-preflight-probe", "path": "dist-in"}
        failures = check_workflows.validate_repo_ci(repo_wf)
        self.assertTrue(
            any(
                "`publish-preflight` download-artifact must pin `artifact-ids:" in f
                for f in failures
            ),
            failures,
        )

    def test_rejects_empty_jobs_map(self) -> None:
        failures = check_workflows.validate_common_workflow({"jobs": {}}, "empty")
        self.assertTrue(any("non-empty `jobs`" in f for f in failures), failures)

    def test_cli_main_exit_codes(self) -> None:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(check_workflows.main(["repo-ci", str(REPO_CI_PATH)]), 0)
            self.assertEqual(
                check_workflows.main(
                    ["parity", str(REPO_CI_PATH), str(TEMPLATE_CI_PATH), str(TEMPLATE_PUBLISH_PATH)]
                ),
                0,
            )
            self.assertEqual(check_workflows.main(["repo-ci", str(TEMPLATE_PUBLISH_PATH)]), 1)


class SdistChecksTests(unittest.TestCase):
    BASE_FILES: tuple[str, ...] = (
        "PKG-INFO",
        "README.md",
        "pyproject.toml",
        "LICENSE",
        ".gitignore",
        "src/demo/__init__.py",
        "tests/test_demo.py",
        "docs/development.md",
    )

    def test_valid_sdist_with_and_without_license(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root_dir = tarfile.TarInfo(name="demo-0.1.0/")
            root_dir.type = tarfile.DIRTYPE
            src_dir = tarfile.TarInfo(name="demo-0.1.0/src/")
            src_dir.type = tarfile.DIRTYPE
            with_lic = _make_sdist(
                Path(td) / "with.tar.gz",
                list(self.BASE_FILES),
                extra_entries=[(root_dir, None), (src_dir, None)],
            )
            self.assertEqual(check_sdist.validate_sdist(with_lic, expect_license=True), [])

            no_lic_files = [f for f in self.BASE_FILES if f != "LICENSE"]
            no_lic = _make_sdist(Path(td) / "no.tar.gz", no_lic_files)
            self.assertEqual(check_sdist.validate_sdist(no_lic, expect_license=False), [])

    def test_rejects_leaked_and_arbitrary_unlisted_files(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            leaked = _make_sdist(
                Path(td) / "leaked.tar.gz",
                [
                    *self.BASE_FILES,
                    ".github/workflows/ci.yml",
                    "AGENTS.md",
                    "uv.lock",
                    ".env",
                    "scripts/internal.py",
                ],
            )
            failures = check_sdist.validate_sdist(leaked, expect_license=True)
            for needle in (".github/", "AGENTS.md", "uv.lock", ".env", "scripts/internal.py"):
                self.assertTrue(any(needle in f for f in failures), (needle, failures))

    def test_rejects_license_mismatch_both_directions(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            no_lic = _make_sdist(
                Path(td) / "no.tar.gz", [f for f in self.BASE_FILES if f != "LICENSE"]
            )
            failures = check_sdist.validate_sdist(no_lic, expect_license=True)
            self.assertTrue(any("missing expected `LICENSE`" in f for f in failures), failures)

            with_lic = _make_sdist(Path(td) / "with.tar.gz", list(self.BASE_FILES))
            failures = check_sdist.validate_sdist(with_lic, expect_license=False)
            self.assertTrue(any("unexpectedly contains `LICENSE`" in f for f in failures), failures)

    def test_rejects_symlinks_hardlinks_and_fifos(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            sym = tarfile.TarInfo(name="demo-0.1.0/AGENTS.md")
            sym.type = tarfile.SYMTYPE
            sym.linkname = "README.md"

            hard = tarfile.TarInfo(name="demo-0.1.0/hard.txt")
            hard.type = tarfile.LNKTYPE
            hard.linkname = "demo-0.1.0/README.md"

            fifo = tarfile.TarInfo(name="demo-0.1.0/evil.fifo")
            fifo.type = tarfile.FIFOTYPE

            archive = _make_sdist(
                Path(td) / "special.tar.gz",
                list(self.BASE_FILES),
                extra_entries=[(sym, None), (hard, None), (fifo, None)],
            )
            failures = check_sdist.validate_sdist(archive, expect_license=True)
            self.assertTrue(any("symlink" in f for f in failures), failures)
            self.assertTrue(any("hardlink" in f for f in failures), failures)
            self.assertTrue(any("fifo" in f for f in failures), failures)

    def test_rejects_tarslip_normalization_backslash_and_bad_dirs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            parent_root = _make_sdist(
                Path(td) / "parent.tar.gz", list(self.BASE_FILES), prefix=".."
            )
            self.assertTrue(check_sdist.validate_sdist(parent_root, expect_license=True))

            abs_root = _make_sdist(Path(td) / "abs.tar.gz", list(self.BASE_FILES), prefix="")
            abs_files = [f"/{f}" for f in self.BASE_FILES]
            abs_archive = _make_sdist(Path(td) / "abs2.tar.gz", abs_files, prefix="")
            self.assertTrue(check_sdist.validate_sdist(abs_root, expect_license=True))
            self.assertTrue(check_sdist.validate_sdist(abs_archive, expect_license=True))

            escaped_dir = tarfile.TarInfo(name="../../escaped-dir")
            escaped_dir.type = tarfile.DIRTYPE
            bad_dir = tarfile.TarInfo(name="demo-0.1.0/.github/")
            bad_dir.type = tarfile.DIRTYPE

            tricky = _make_sdist(
                Path(td) / "tricky.tar.gz",
                [
                    *self.BASE_FILES,
                    "./AGENTS.md",
                    "/uv.lock",
                    "src/../.github/workflows/ci.yml",
                    r"src\..\..\pwn.py",
                ],
                extra_entries=[(escaped_dir, None), (bad_dir, None)],
            )
            failures = check_sdist.validate_sdist(tricky, expect_license=True)
            self.assertTrue(any("./AGENTS.md" in f for f in failures), failures)
            self.assertTrue(any("/uv.lock" in f for f in failures), failures)
            self.assertTrue(any("src/../.github" in f for f in failures), failures)
            self.assertTrue(
                any("pwn.py" in f and "unsafe member path" in f for f in failures), failures
            )
            self.assertTrue(any("escaped-dir" in f for f in failures), failures)
            self.assertTrue(any(".github" in f and "directory" in f for f in failures), failures)

    def test_rejects_duplicate_members(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            dup = _make_sdist(
                Path(td) / "dup.tar.gz",
                [*self.BASE_FILES, "pyproject.toml"],
            )
            failures = check_sdist.validate_sdist(dup, expect_license=True)
            self.assertTrue(any("duplicate archive member" in f for f in failures), failures)

    def test_rejects_truncated_gzip_without_crashing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            full = _make_sdist(Path(td) / "full.tar.gz", list(self.BASE_FILES))
            raw = full.read_bytes()
            for size in (10, min(64, len(raw) // 2)):
                trunc = Path(td) / f"trunc-{size}.tar.gz"
                trunc.write_bytes(raw[:size])
                failures = check_sdist.validate_sdist(trunc, expect_license=True)
                self.assertTrue(
                    any("failed to read sdist archive" in f for f in failures), failures
                )

    def test_cli_main_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            good = _make_sdist(Path(td) / "good.tar.gz", list(self.BASE_FILES))
            bad = _make_sdist(Path(td) / "bad.tar.gz", [*self.BASE_FILES, ".env"])
            with (
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                self.assertEqual(check_sdist.main(["--expect-license", str(good)]), 0)
                self.assertEqual(check_sdist.main(["--expect-license", str(bad)]), 1)


class SkillLinkChecksTests(unittest.TestCase):
    def test_real_skill_bundle_passes(self) -> None:
        self.assertEqual(check_skill_links.validate_skill_bundle(REPO_ROOT), [])

    def test_rejects_broken_relative_link(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = _make_valid_skill_repo(Path(td))
            skill_md = root / "skills" / "simple-modern-uv" / "SKILL.md"
            skill_md.write_text(
                skill_md.read_text(encoding="utf-8") + "[missing](references/does-not-exist.md)\n",
                encoding="utf-8",
            )
            failures = check_skill_links.validate_skill_bundle(root)
            self.assertTrue(any("broken relative link" in f for f in failures), failures)

    def test_rejects_empty_vacuous_skill_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            skill_dir = root / "skills" / "simple-modern-uv"
            skill_dir.mkdir(parents=True)
            (root / "README.md").write_text("--skill simple-modern-uv --yes\n", encoding="utf-8")
            (skill_dir / "SKILL.md").write_text("# empty\n", encoding="utf-8")
            failures = check_skill_links.validate_skill_bundle(root)
            self.assertTrue(any("at least one reference file" in f for f in failures), failures)
            self.assertTrue(any("non-vacuously" in f for f in failures), failures)

    def test_ignores_valid_fenced_blocks_and_handles_inline_triple_backticks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = _make_valid_skill_repo(Path(td))
            skill_md = root / "skills" / "simple-modern-uv" / "SKILL.md"
            base = skill_md.read_text(encoding="utf-8")
            skill_md.write_text(
                base + "```markdown\n[ignored](references/not-real.md)\n```\n",
                encoding="utf-8",
            )
            self.assertEqual(check_skill_links.validate_skill_bundle(root), [])

            # Inline triple-backtick span at line start must not invert fence state.
            skill_md.write_text(
                base
                + "```inline``` text\n"
                + "[broken-after-inline](references/missing.md)\n"
                + "```\n",
                encoding="utf-8",
            )
            failures = check_skill_links.validate_skill_bundle(root)
            self.assertTrue(
                any("broken-after-inline" in f or "missing.md" in f for f in failures), failures
            )

    def test_rejects_unclosed_fence_and_closing_fence_with_info_string(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = _make_valid_skill_repo(Path(td))
            ref1 = root / "skills" / "simple-modern-uv" / "references" / "r1.md"
            ref1.write_text("```python\nprint(1)\n```python\n", encoding="utf-8")
            failures = check_skill_links.validate_skill_bundle(root)
            self.assertTrue(any("unclosed fenced code block" in f for f in failures), failures)

    def test_checks_titled_angle_bracketed_links_and_uppercase_schemes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = _make_valid_skill_repo(Path(td))
            skill_md = root / "skills" / "simple-modern-uv" / "SKILL.md"
            base = skill_md.read_text(encoding="utf-8")
            skill_md.write_text(
                base
                + '[ok](<references/r1.md#sec> "Angle Title")\n'
                + "[ext](HTTPS://example.com/docs)\n",
                encoding="utf-8",
            )
            self.assertEqual(check_skill_links.validate_skill_bundle(root), [])

            skill_md.write_text(
                base + '[broken](references/missing.md "My Title")\n',
                encoding="utf-8",
            )
            failures = check_skill_links.validate_skill_bundle(root)
            self.assertTrue(any("references/missing.md" in f for f in failures), failures)

    def test_rejects_escaping_link_symlink_directory_and_absolute_path(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = _make_valid_skill_repo(Path(td))
            (root / "SECRET.md").write_text("secret\n", encoding="utf-8")
            refs = root / "skills" / "simple-modern-uv" / "references"
            (refs / "leak.md").symlink_to(root / "SECRET.md")
            skill_md = root / "skills" / "simple-modern-uv" / "SKILL.md"
            abs_target = (refs / "r1.md").resolve()
            skill_md.write_text(
                skill_md.read_text(encoding="utf-8")
                + "[escape](../../README.md)\n"
                + "[dir](references)\n"
                + f"[abs]({abs_target})\n",
                encoding="utf-8",
            )
            failures = check_skill_links.validate_skill_bundle(root)
            self.assertTrue(any("symlink not allowed" in f for f in failures), failures)
            self.assertTrue(any("escapes skill bundle" in f for f in failures), failures)
            self.assertTrue(any("not a directory" in f for f in failures), failures)
            self.assertTrue(any("absolute link target" in f for f in failures), failures)

    def test_rejects_missing_readme_selector_and_non_utf8_files(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = _make_valid_skill_repo(Path(td))
            (root / "README.md").write_text("# No selector here\n", encoding="utf-8")
            failures = check_skill_links.validate_skill_bundle(root)
            self.assertTrue(any("--skill simple-modern-uv --yes" in f for f in failures), failures)

            (root / "README.md").write_bytes(b"\xff\xfe")
            (root / "skills" / "simple-modern-uv" / "references" / "r1.md").write_bytes(b"\xff\xfe")
            failures = check_skill_links.validate_skill_bundle(root)
            self.assertTrue(any("failed to read README.md" in f for f in failures), failures)
            self.assertTrue(any("r1.md" in f for f in failures), failures)

    def test_cli_main_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            bad_root = Path(td)
            with (
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                self.assertEqual(check_skill_links.main([str(REPO_ROOT)]), 0)
                self.assertEqual(check_skill_links.main([str(bad_root)]), 1)


if __name__ == "__main__":
    unittest.main()
