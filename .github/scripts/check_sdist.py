"""
Validate the contents of a built source distribution (`.tar.gz`).

Verifies that user-facing source, tests, docs, and metadata ship in the archive
while repository-management files (workflows, agent integrations, local tooling)
do not leak into published sdists.
"""

from __future__ import annotations

import argparse
import sys
import tarfile
from pathlib import Path

REQUIRED_EXACT = ("PKG-INFO", "README.md", "pyproject.toml")
REQUIRED_PREFIXES = ("src/", "tests/", "docs/")

FORBIDDEN_EXACT = (
    "AGENTS.md",
    "CLAUDE.md",
    "Makefile",
    "uv.toml",
    "uv.lock",
    ".copier-answers.yml",
)
FORBIDDEN_PREFIXES = (
    ".github/",
    "devtools/",
    ".tbd/",
    ".claude/",
    ".codex/",
    ".agents/",
)


def validate_sdist(archive_path: Path, *, expect_license: bool) -> list[str]:
    """Inspect a `.tar.gz` sdist and return any contract violations."""
    failures: list[str] = []
    if not archive_path.is_file():
        return [f"sdist archive not found: {archive_path}"]

    try:
        with tarfile.open(archive_path, "r:gz") as tf:
            members = [m.name for m in tf.getmembers() if m.isfile()]
    except (OSError, tarfile.TarError) as exc:
        return [f"failed to read sdist archive {archive_path}: {exc}"]

    if not members:
        return [f"sdist archive contains no files: {archive_path}"]

    roots = {m.split("/", 1)[0] for m in members}
    if len(roots) != 1:
        return [f"sdist must have a single top-level directory, found: {sorted(roots)}"]

    rel_paths = {m.split("/", 1)[1] for m in members if "/" in m}

    for req in REQUIRED_EXACT:
        if req not in rel_paths:
            failures.append(f"sdist missing required file: {req}")

    for prefix in REQUIRED_PREFIXES:
        if not any(p.startswith(prefix) for p in rel_paths):
            failures.append(f"sdist missing required directory content under `{prefix}`")

    has_license = "LICENSE" in rel_paths
    if expect_license and not has_license:
        failures.append("sdist missing expected `LICENSE` file")
    if not expect_license and has_license:
        failures.append("sdist unexpectedly contains `LICENSE` for a no-license render")

    for forbidden in FORBIDDEN_EXACT:
        if forbidden in rel_paths:
            failures.append(f"sdist must not include repository-management file: {forbidden}")

    for path in sorted(rel_paths):
        for prefix in FORBIDDEN_PREFIXES:
            if path.startswith(prefix):
                failures.append(f"sdist must not include `{path}` (forbidden prefix `{prefix}`)")

    return failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate built sdist archive contents.")
    parser.add_argument("archive", type=Path, help="Path to the built .tar.gz archive.")
    parser.add_argument(
        "--expect-license",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Whether LICENSE must be present (use --no-expect-license for no-license renders).",
    )
    args = parser.parse_args(argv)

    failures = validate_sdist(args.archive, expect_license=args.expect_license)
    if failures:
        for failure in failures:
            print(f"FAIL: {failure}", file=sys.stderr)
        return 1

    print(f"OK: sdist validated ({args.archive.name})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
