"""
Validate portable agent skill bundle links and README installation selector.

Replaces inline shell link-checking loops with a tested Python gate that ignores
fenced code blocks and fails loudly if no reference files or relative links exist.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

LINK_RE = re.compile(r"\]\(([^)#\s]+)(?:#[^)\s]*)?\)")
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")


def _strip_fenced_blocks(text: str) -> str:
    """Remove fenced code blocks so example snippets do not look like Markdown links."""
    out: list[str] = []
    fence_char = ""
    fence_len = 0
    for line in text.splitlines():
        match = FENCE_RE.match(line)
        if match:
            token = match.group(1)
            if not fence_char:
                fence_char = token[0]
                fence_len = len(token)
                continue
            if token[0] == fence_char and len(token) >= fence_len:
                fence_char = ""
                fence_len = 0
                continue
        if not fence_char:
            out.append(line)
    return "\n".join(out)


def validate_skill_bundle(repo_root: Path) -> list[str]:
    """Validate skill files, relative links, and README skill installation flag."""
    failures: list[str] = []
    skill_dir = repo_root / "skills" / "simple-modern-uv"
    skill_md = skill_dir / "SKILL.md"
    refs_dir = skill_dir / "references"

    if not skill_md.is_file():
        return [f"missing skill entrypoint: {skill_md}"]

    ref_files = sorted(refs_dir.glob("*.md")) if refs_dir.is_dir() else []
    if not ref_files:
        failures.append(f"expected at least one reference file under {refs_dir}")

    files_to_check = [skill_md, *ref_files]
    checked_links = 0
    skill_root_resolved = skill_dir.resolve()

    for md_file in files_to_check:
        body = _strip_fenced_blocks(md_file.read_text(encoding="utf-8"))
        for match in LINK_RE.finditer(body):
            target = match.group(1)
            if target.startswith(("http://", "https://", "mailto:")):
                continue
            checked_links += 1
            resolved = (md_file.parent / target).resolve()
            if not resolved.exists():
                rel = md_file.relative_to(repo_root)
                failures.append(f"broken relative link: {rel} -> {target}")
            elif not resolved.is_relative_to(skill_root_resolved):
                rel = md_file.relative_to(repo_root)
                failures.append(f"relative link escapes skill bundle directory: {rel} -> {target}")

    if checked_links < 5:
        failures.append(
            f"expected at least 5 relative skill links to verify non-vacuously, found {checked_links}"
        )

    readme = repo_root / "README.md"
    if not readme.is_file():
        failures.append("missing README.md")
    elif "--skill simple-modern-uv --yes" not in readme.read_text(encoding="utf-8"):
        failures.append("README.md must select `--skill simple-modern-uv --yes`")

    return failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate skill bundle links and README selector.")
    parser.add_argument(
        "repo_root",
        nargs="?",
        type=Path,
        default=Path("."),
        help="Repository root directory (default: current directory).",
    )
    args = parser.parse_args(argv)

    failures = validate_skill_bundle(args.repo_root)
    if failures:
        for failure in failures:
            print(f"FAIL: {failure}", file=sys.stderr)
        return 1

    print(f"OK: skill bundle links validated ({args.repo_root})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
