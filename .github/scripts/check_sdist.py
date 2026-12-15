"""
Validate the contents of a built source distribution (`.tar.gz`).

Enforces a strict member allowlist matching `template/pyproject.toml.jinja` and
rejects archive-traversal tricks, duplicate entries, and non-regular file types
(symlinks, hardlinks, FIFOs, devices).
"""

from __future__ import annotations

import argparse
import re
import sys
import tarfile
import zlib
from pathlib import Path

TOP_DIR_RE = re.compile(r"^[A-Za-z0-9._-]+$")

REQUIRED_EXACT = ("PKG-INFO", "README.md", "pyproject.toml")
REQUIRED_PREFIXES = ("src/", "tests/", "docs/")

BASE_ALLOWED_EXACT = frozenset({"PKG-INFO", "README.md", "pyproject.toml", ".gitignore"})
ALLOWED_PREFIXES = ("src/", "tests/", "docs/")
ALLOWED_DIR_ROOTS = frozenset({"src", "tests", "docs"})


def _member_type_label(member: tarfile.TarInfo) -> str:
    if member.issym():
        return "symlink"
    if member.islnk():
        return "hardlink"
    if member.isfifo():
        return "fifo"
    if member.ischr():
        return "char-device"
    if member.isblk():
        return "block-device"
    return f"type={member.type!r}"


def validate_sdist(archive_path: Path, *, expect_license: bool) -> list[str]:
    """Inspect every TarInfo entry of a `.tar.gz` sdist and return contract violations."""
    failures: list[str] = []
    if not archive_path.is_file():
        return [f"sdist archive not found: {archive_path}"]

    try:
        with tarfile.open(archive_path, "r:gz") as tf:
            members = tf.getmembers()
    except (OSError, tarfile.TarError, EOFError, zlib.error) as exc:
        return [f"failed to read sdist archive {archive_path}: {exc}"]

    if not members:
        return [f"sdist archive contains no entries: {archive_path}"]

    seen_names: set[str] = set()
    roots: set[str] = set()
    rel_files: list[str] = []

    for member in members:
        raw_name = member.name
        if not (member.isreg() or member.isdir()):
            failures.append(
                f"sdist must not contain non-regular entry `{raw_name}` "
                f"({_member_type_label(member)})"
            )
            continue

        if not raw_name or "\x00" in raw_name or "\\" in raw_name or raw_name.startswith("/"):
            failures.append(f"sdist contains unsafe member path: {raw_name!r}")
            continue

        if member.isdir():
            norm_name = raw_name[:-1] if raw_name.endswith("/") else raw_name
        else:
            if raw_name.endswith("/"):
                failures.append(f"sdist regular file has trailing slash: {raw_name!r}")
                continue
            norm_name = raw_name

        parts = norm_name.split("/")
        if any(part in ("", ".", "..") for part in parts):
            failures.append(f"sdist contains unnormalized or traversal path: {raw_name!r}")
            continue

        top = parts[0]
        if not TOP_DIR_RE.fullmatch(top) or top in (".", ".."):
            failures.append(f"sdist contains invalid top-level directory name: {top!r}")
            continue
        roots.add(top)

        if norm_name in seen_names:
            failures.append(f"sdist contains duplicate archive member: {norm_name!r}")
            continue
        seen_names.add(norm_name)

        if member.isdir():
            if len(parts) > 1 and parts[1] not in ALLOWED_DIR_ROOTS:
                rel_dir = "/".join(parts[1:])
                failures.append(f"sdist contains unexpected directory outside allowlist: {rel_dir}")
            continue

        if len(parts) < 2:
            failures.append(f"sdist file must live under the top-level directory: {raw_name!r}")
            continue

        rel_files.append("/".join(parts[1:]))

    if not rel_files:
        if not failures:
            failures.append(f"sdist archive contains no regular files: {archive_path}")
        return failures

    if len(roots) != 1:
        failures.append(f"sdist must have a single top-level directory, found: {sorted(roots)}")

    rel_set = set(rel_files)

    for req in REQUIRED_EXACT:
        if req not in rel_set:
            failures.append(f"sdist missing required file: {req}")

    for prefix in REQUIRED_PREFIXES:
        if not any(p.startswith(prefix) for p in rel_set):
            failures.append(f"sdist missing required directory content under `{prefix}`")

    has_license = "LICENSE" in rel_set
    if expect_license and not has_license:
        failures.append("sdist missing expected `LICENSE` file")
    if not expect_license and has_license:
        failures.append("sdist unexpectedly contains `LICENSE` for a no-license render")

    allowed_exact: frozenset[str] = (
        BASE_ALLOWED_EXACT | frozenset({"LICENSE"}) if expect_license else BASE_ALLOWED_EXACT
    )
    for path in sorted(rel_set):
        if path == "LICENSE" and not expect_license:
            continue
        if path not in allowed_exact and not path.startswith(ALLOWED_PREFIXES):
            failures.append(f"sdist contains unexpected file outside allowlist: {path}")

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
