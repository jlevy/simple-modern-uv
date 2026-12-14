"""
Positive and negative tests for CI verification scripts.

Every required gate invariant has a known-failure probe so a silent weakening of
a checker cannot pass unnoticed.
"""

from __future__ import annotations

import copy
import io
import tarfile
import tempfile
import unittest
from pathlib import Path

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


def _load_yaml(path: Path) -> dict[object, object]:
    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return loaded


def _make_sdist(dest: Path, files: list[str], prefix: str = "demo-0.1.0") -> Path:
    with tarfile.open(dest, "w:gz") as tf:
        for rel in files:
            data = b"placeholder\n"
            info = tarfile.TarInfo(name=f"{prefix}/{rel}")
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
    return dest


class WorkflowChecksTests(unittest.TestCase):
    def test_real_workflows_pass(self) -> None:
        self.assertEqual(check_workflows.validate_file("repo-ci", REPO_CI_PATH), [])
        self.assertEqual(check_workflows.validate_file("generated-ci", TEMPLATE_CI_PATH), [])
        self.assertEqual(
            check_workflows.validate_file("generated-publish", TEMPLATE_PUBLISH_PATH), []
        )

    def test_comment_mentioning_permissions_does_not_break_publish_check(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            copy_path = Path(td) / "publish.yml"
            copy_path.write_text(
                "# Note: contents: read and id-token: write are checked via YAML.\n"
                + TEMPLATE_PUBLISH_PATH.read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            self.assertEqual(check_workflows.validate_file("generated-publish", copy_path), [])

    def test_rejects_missing_timeout(self) -> None:
        wf = copy.deepcopy(_load_yaml(TEMPLATE_CI_PATH))
        del wf["jobs"]["build"]["timeout-minutes"]  # type: ignore[index]
        failures = check_workflows.validate_generated_ci(wf)
        self.assertTrue(any("timeout-minutes" in f for f in failures), failures)

    def test_rejects_floating_action_tag(self) -> None:
        wf = copy.deepcopy(_load_yaml(TEMPLATE_CI_PATH))
        wf["jobs"]["build"]["steps"][0]["uses"] = "actions/checkout@v7.0.1"  # type: ignore[index]
        failures = check_workflows.validate_generated_ci(wf)
        self.assertTrue(any("40-hex commit SHA" in f for f in failures), failures)

    def test_rejects_missing_persist_credentials_false(self) -> None:
        wf = copy.deepcopy(_load_yaml(TEMPLATE_CI_PATH))
        del wf["jobs"]["build"]["steps"][0]["with"]["persist-credentials"]  # type: ignore[index]
        failures = check_workflows.validate_generated_ci(wf)
        self.assertTrue(any("persist-credentials: false" in f for f in failures), failures)

    def test_rejects_missing_require_checksums(self) -> None:
        wf = copy.deepcopy(_load_yaml(TEMPLATE_CI_PATH))
        del wf["jobs"]["build"]["steps"][1]["with"]["require-checksums"]  # type: ignore[index]
        failures = check_workflows.validate_generated_ci(wf)
        self.assertTrue(any("require-checksums: true" in f for f in failures), failures)

    def test_rejects_workflow_dispatch_on_publish(self) -> None:
        wf = copy.deepcopy(_load_yaml(TEMPLATE_PUBLISH_PATH))
        on = wf.get("on", wf.get(True))
        assert isinstance(on, dict)
        on["workflow_dispatch"] = None
        failures = check_workflows.validate_generated_publish(wf)
        self.assertTrue(any("only a `release` trigger" in f for f in failures), failures)

    def test_rejects_id_token_in_build_job(self) -> None:
        wf = copy.deepcopy(_load_yaml(TEMPLATE_PUBLISH_PATH))
        wf["jobs"]["build"]["permissions"] = {"contents": "read", "id-token": "write"}  # type: ignore[index]
        failures = check_workflows.validate_generated_publish(wf)
        self.assertTrue(any("`build` permissions" in f for f in failures), failures)

    def test_rejects_checkout_in_publish_job(self) -> None:
        wf = copy.deepcopy(_load_yaml(TEMPLATE_PUBLISH_PATH))
        wf["jobs"]["publish"]["steps"].insert(  # type: ignore[index]
            0,
            {
                "uses": "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1",
                "with": {"persist-credentials": False},
            },
        )
        failures = check_workflows.validate_generated_publish(wf)
        self.assertTrue(any("must not check out" in f for f in failures), failures)

    def test_rejects_missing_cache_mode_none_on_publish(self) -> None:
        wf = copy.deepcopy(_load_yaml(TEMPLATE_PUBLISH_PATH))
        del wf["cache-mode"]
        failures = check_workflows.validate_generated_publish(wf)
        self.assertTrue(any("cache-mode" in f for f in failures), failures)

    def test_rejects_short_artifact_retention(self) -> None:
        wf = copy.deepcopy(_load_yaml(TEMPLATE_PUBLISH_PATH))
        for step in wf["jobs"]["build"]["steps"]:  # type: ignore[index]
            if str(step.get("uses", "")).startswith("actions/upload-artifact@"):
                step["with"]["retention-days"] = 1
        failures = check_workflows.validate_generated_publish(wf)
        self.assertTrue(any("retention-days" in f for f in failures), failures)

    def test_rejects_empty_jobs_map(self) -> None:
        failures = check_workflows.validate_common_workflow({"jobs": {}}, "empty")
        self.assertTrue(any("non-empty `jobs`" in f for f in failures), failures)


class SdistChecksTests(unittest.TestCase):
    BASE_FILES = (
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
            with_lic = _make_sdist(Path(td) / "with.tar.gz", list(self.BASE_FILES))
            self.assertEqual(check_sdist.validate_sdist(with_lic, expect_license=True), [])

            no_lic_files = [f for f in self.BASE_FILES if f != "LICENSE"]
            no_lic = _make_sdist(Path(td) / "no.tar.gz", no_lic_files)
            self.assertEqual(check_sdist.validate_sdist(no_lic, expect_license=False), [])

    def test_rejects_leaked_repo_management_files(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            leaked = _make_sdist(
                Path(td) / "leaked.tar.gz",
                [*self.BASE_FILES, ".github/workflows/ci.yml", "AGENTS.md", "uv.lock"],
            )
            failures = check_sdist.validate_sdist(leaked, expect_license=True)
            self.assertTrue(any(".github/" in f for f in failures), failures)
            self.assertTrue(any("AGENTS.md" in f for f in failures), failures)
            self.assertTrue(any("uv.lock" in f for f in failures), failures)

    def test_rejects_license_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            no_lic = _make_sdist(
                Path(td) / "no.tar.gz", [f for f in self.BASE_FILES if f != "LICENSE"]
            )
            failures = check_sdist.validate_sdist(no_lic, expect_license=True)
            self.assertTrue(any("LICENSE" in f for f in failures), failures)


class SkillLinkChecksTests(unittest.TestCase):
    def test_real_skill_bundle_passes(self) -> None:
        self.assertEqual(check_skill_links.validate_skill_bundle(REPO_ROOT), [])

    def test_rejects_broken_relative_link(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            refs = root / "skills" / "simple-modern-uv" / "references"
            refs.mkdir(parents=True)
            (root / "README.md").write_text("--skill simple-modern-uv --yes\n", encoding="utf-8")
            (root / "skills" / "simple-modern-uv" / "SKILL.md").write_text(
                "[missing](references/does-not-exist.md)\n", encoding="utf-8"
            )
            (refs / "ok.md").write_text("# ok\n", encoding="utf-8")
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


if __name__ == "__main__":
    unittest.main()
