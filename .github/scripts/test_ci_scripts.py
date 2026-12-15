"""Positive and negative unit tests for .github/scripts/ CI validators."""

from __future__ import annotations

import copy
import io
import pathlib
import tarfile
import tempfile
import unittest
from typing import Any

import check_sdist
import check_skill_links
import check_workflows
import yaml

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
REPO_CI = REPO_ROOT / ".github" / "workflows" / "ci.yml"
TEMPLATE_CI = REPO_ROOT / "template" / ".github" / "workflows" / "ci.yml"
TEMPLATE_PUBLISH = (
    REPO_ROOT
    / "template"
    / ".github"
    / "workflows"
    / "{% if publish_to_pypi %}publish.yml{% endif %}"
)


def _load(path: pathlib.Path) -> dict[Any, Any]:
    data: object = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert check_workflows._is_dict(data)  # pyright: ignore[reportPrivateUsage]
    return data


def _make_sdist(
    dest: pathlib.Path, members: dict[str, bytes], *, symlink: str | None = None
) -> None:
    with tarfile.open(dest, "w:gz") as tf:
        for name, content in members.items():
            info = tarfile.TarInfo(name=name)
            info.size = len(content)
            tf.addfile(info, io.BytesIO(content))
        if symlink is not None:
            sinfo = tarfile.TarInfo(name=symlink)
            sinfo.type = tarfile.SYMTYPE
            sinfo.linkname = "/etc/passwd"
            tf.addfile(sinfo)


class WorkflowChecksTests(unittest.TestCase):
    def test_real_workflows_and_parity_pass(self) -> None:
        self.assertEqual(check_workflows.validate_file("repo-ci", REPO_CI), [])
        self.assertEqual(check_workflows.validate_file("generated-ci", TEMPLATE_CI), [])
        self.assertEqual(check_workflows.validate_file("generated-publish", TEMPLATE_PUBLISH), [])
        self.assertEqual(
            check_workflows.validate_uv_parity([REPO_CI, TEMPLATE_CI, TEMPLATE_PUBLISH]), []
        )

    def test_rejects_unpinned_action_and_inline_python(self) -> None:
        ci = copy.deepcopy(_load(TEMPLATE_CI))
        ci["jobs"]["build"]["steps"][0]["uses"] = "actions/checkout@v7"
        ci["jobs"]["build"]["steps"].append({"run": "python - <<'PY'\nprint(1)\nPY"})
        errs = check_workflows.validate_generated_ci(ci, "ci")
        self.assertTrue(any("unpinned action" in e for e in errs))
        self.assertTrue(any("inline Python heredoc" in e for e in errs))

    def test_rejects_uv_exclude_newer_in_generated_ci(self) -> None:
        ci = copy.deepcopy(_load(TEMPLATE_CI))
        ci["env"]["UV_EXCLUDE_NEWER"] = "14 days"
        errs = check_workflows.validate_generated_ci(ci, "ci")
        self.assertTrue(any("UV_EXCLUDE_NEWER" in e for e in errs))

    def test_rejects_publish_security_regressions(self) -> None:
        pub = copy.deepcopy(_load(TEMPLATE_PUBLISH))
        pub["env"] = {"UV_CONFIG_FILE": "${{ github.workspace }}/uv.toml"}
        pub["jobs"]["publish"]["steps"].insert(
            0, {"uses": "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1"}
        )
        pub["jobs"]["publish"]["steps"][-1]["run"] = "uv publish --token $SECRET"
        errs = check_workflows.validate_generated_publish(pub, "publish")
        self.assertTrue(any("workflow-level `UV_CONFIG_FILE`" in e for e in errs))
        self.assertTrue(any("must not run `actions/checkout`" in e for e in errs))
        self.assertTrue(any("--trusted-publishing" in e for e in errs))
        self.assertTrue(any("--token" in e for e in errs))

    def test_rejects_malformed_yaml_and_cli_exit_code(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            bad = pathlib.Path(td) / "bad.yml"
            bad.write_text("", encoding="utf-8")
            self.assertNotEqual(check_workflows.main(["generated-ci", str(bad)]), 0)


class SdistChecksTests(unittest.TestCase):
    def test_valid_sdist_and_negative_probes(self) -> None:
        base = {
            "pkg-0.1.0/PKG-INFO": b"Name: pkg\nVersion: 0.1.0\n",
            "pkg-0.1.0/README.md": b"# pkg\n",
            "pkg-0.1.0/pyproject.toml": b"[project]\nname='pkg'\n",
            "pkg-0.1.0/LICENSE": b"MIT\n",
            "pkg-0.1.0/src/pkg/__init__.py": b"",
        }
        with tempfile.TemporaryDirectory() as td:
            good = pathlib.Path(td) / "good.tar.gz"
            _make_sdist(good, base)
            self.assertEqual(check_sdist.validate_sdist(good, expect_license=True), [])
            self.assertNotEqual(check_sdist.validate_sdist(good, expect_license=False), [])

            leaked = pathlib.Path(td) / "leaked.tar.gz"
            _make_sdist(
                leaked, {**base, "pkg-0.1.0/AGENTS.md": b"secret"}, symlink="pkg-0.1.0/link"
            )
            errs = check_sdist.validate_sdist(leaked, expect_license=True)
            self.assertTrue(any("unexpected root file" in e for e in errs))
            self.assertTrue(any("non-regular archive member" in e for e in errs))

            tarslip = pathlib.Path(td) / "slip.tar.gz"
            _make_sdist(tarslip, {**base, "pkg-0.1.0/../evil": b"x"})
            self.assertTrue(
                any(
                    "non-canonical" in e
                    for e in check_sdist.validate_sdist(tarslip, expect_license=True)
                )
            )


class SkillLinkChecksTests(unittest.TestCase):
    def test_real_skill_bundle_passes(self) -> None:
        self.assertEqual(check_skill_links.validate_skill_bundle(REPO_ROOT), [])

    def test_rejects_broken_escaping_and_unclosed_fence(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            refs = root / "skills" / "simple-modern-uv" / "references"
            refs.mkdir(parents=True)
            (root / "README.md").write_text(
                "npx --yes skills@1.5.18 add jlevy/simple-modern-uv --skill simple-modern-uv\n",
                encoding="utf-8",
            )
            (refs / "ok.md").write_text("```md\n[ignored](missing.md)\n```\n", encoding="utf-8")
            (root / "skills" / "simple-modern-uv" / "SKILL.md").write_text(
                "\n".join(
                    [
                        "[1](references/ok.md)",
                        "[2](references/missing.md)",
                        "[3](../../README.md)",
                        "[4](references/ok.md)",
                        "[5](references/ok.md)",
                        "```sh",
                        "unclosed",
                    ]
                ),
                encoding="utf-8",
            )
            errs = check_skill_links.validate_skill_bundle(root)
            self.assertTrue(any("broken or non-file link" in e for e in errs))
            self.assertTrue(any("escapes skill directory" in e for e in errs))
            self.assertTrue(any("unclosed fenced code block" in e for e in errs))


if __name__ == "__main__":
    unittest.main()
