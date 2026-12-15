"""Verify built sdist archives contain only expected project files."""

from __future__ import annotations

import argparse
import pathlib
import posixpath
import sys
import tarfile
import zlib

ALLOWED_ROOT_FILES = {"PKG-INFO", "README.md", "pyproject.toml", ".gitignore"}
ALLOWED_TOP_DIRS = {"src", "tests", "docs"}


def validate_sdist(archive_path: pathlib.Path, *, expect_license: bool) -> list[str]:
    failures: list[str] = []
    try:
        with tarfile.open(archive_path, "r:gz") as tf:
            members = tf.getmembers()
    except (OSError, tarfile.TarError, EOFError, zlib.error) as exc:
        return [f"{archive_path}: failed to read tar.gz: {exc}"]

    if not members:
        return [f"{archive_path}: empty sdist archive"]

    roots: set[str] = set()
    rel_files: list[str] = []
    seen: set[str] = set()
    for m in members:
        raw = m.name
        if not raw or raw.startswith("/") or "\\" in raw or "\x00" in raw:
            failures.append(f"{archive_path}: unsafe archive path `{raw}`")
            continue
        raw_parts = raw.rstrip("/").split("/")
        norm = posixpath.normpath(raw.rstrip("/"))
        parts = norm.split("/")
        if (
            ".." in raw_parts
            or "." in raw_parts
            or parts[0] in ("", ".")
            or raw.startswith("./")
            or "//" in raw
        ):
            failures.append(f"{archive_path}: non-canonical archive path `{raw}`")
            continue
        if norm in seen:
            failures.append(f"{archive_path}: duplicate archive member `{norm}`")
            continue
        seen.add(norm)
        roots.add(parts[0])
        if not (m.isreg() or m.isdir()):
            failures.append(f"{archive_path}: non-regular archive member `{raw}`")
            continue
        if m.isdir():
            if len(parts) > 1 and parts[1] not in ALLOWED_TOP_DIRS:
                failures.append(f"{archive_path}: unexpected directory `{norm}`")
            continue
        if len(parts) < 2:
            failures.append(f"{archive_path}: top-level file outside root `{raw}`")
            continue
        rel = "/".join(parts[1:])
        rel_files.append(rel)
        top = parts[1]
        if len(parts) == 2:
            allowed_root = ALLOWED_ROOT_FILES | (
                {"LICENSE"} if expect_license else frozenset[str]()
            )
            if top not in allowed_root:
                failures.append(f"{archive_path}: unexpected root file `{rel}`")
        elif top not in ALLOWED_TOP_DIRS:
            failures.append(f"{archive_path}: unexpected file `{rel}`")

    if len(roots) != 1:
        failures.append(f"{archive_path}: expected 1 top-level directory, got {sorted(roots)}")

    file_set = set(rel_files)
    for req in ("pyproject.toml", "README.md", "PKG-INFO"):
        if req not in file_set:
            failures.append(f"{archive_path}: missing required file `{req}`")
    if not any(f.startswith("src/") and f.endswith(".py") for f in file_set):
        failures.append(f"{archive_path}: missing Python source under `src/`")
    if expect_license and "LICENSE" not in file_set:
        failures.append(f"{archive_path}: expected `LICENSE` in sdist")
    if not expect_license and "LICENSE" in file_set:
        failures.append(f"{archive_path}: unexpected `LICENSE` in sdist")
    return failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate sdist allowlist.")
    parser.add_argument("--expect-license", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("archive", type=pathlib.Path)
    ns = parser.parse_args(argv)
    failures = validate_sdist(ns.archive, expect_license=ns.expect_license)
    if failures:
        for msg in failures:
            print(f"FAIL: {msg}", file=sys.stderr)
        return 1
    print(f"OK: sdist validated ({ns.archive})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
