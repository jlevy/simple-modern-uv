"""
Validate portable agent skill bundle links and README installation selector.

Replaces inline shell link-checking loops with a tested Python gate that follows
CommonMark fenced-block and link-destination rules, enforces path/symlink
boundaries, and fails loudly if no reference files or relative links exist.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

MIN_RELATIVE_LINKS = 5
EXTERNAL_SCHEMES = ("http://", "https://", "mailto:")

BACKTICK_OPEN_RE = re.compile(r"^ {0,3}(`{3,})[^`]*$")
TILDE_OPEN_RE = re.compile(r"^ {0,3}(~{3,}).*$")
FENCE_CLOSE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})\s*$")

LINK_RE = re.compile(
    r"\]\(\s*"
    r"(?:<([^>#\r\n]+?)(?:#[^>\r\n]*)?>|([^)<>\s#]+)(?:#[^)\s]*)?)"
    r"(?:\s+(?:\"[^\"\r\n]*\"|'[^'\r\n]*'|\([^()\r\n]*\)))?"
    r"\s*\)"
)


def _strip_fenced_blocks(text: str) -> tuple[str, int | None]:
    """
    Remove CommonMark fenced code blocks so example snippets do not look like links.

    Returns `(stripped_text, unclosed_start_line)` where `unclosed_start_line` is the
    1-based line number of an unclosed opening fence, or `None` when balanced.
    """
    out: list[str] = []
    fence_char = ""
    fence_len = 0
    open_line: int | None = None

    for lineno, line in enumerate(text.splitlines(), start=1):
        if not fence_char:
            match = BACKTICK_OPEN_RE.match(line) or TILDE_OPEN_RE.match(line)
            if match:
                token = match.group(1)
                fence_char = token[0]
                fence_len = len(token)
                open_line = lineno
                continue
            out.append(line)
        else:
            close_match = FENCE_CLOSE_RE.match(line)
            if close_match:
                token = close_match.group(1)
                if token[0] == fence_char and len(token) >= fence_len:
                    fence_char = ""
                    fence_len = 0
                    open_line = None
                    continue

    return "\n".join(out), open_line


def validate_skill_bundle(repo_root: Path) -> list[str]:
    """Validate skill files, relative links, symlinks, and README skill installation flag."""
    failures: list[str] = []
    skill_dir = repo_root / "skills" / "simple-modern-uv"
    skill_md = skill_dir / "SKILL.md"
    refs_dir = skill_dir / "references"

    if skill_dir.is_symlink():
        return [f"skill directory must not be a symlink: {skill_dir}"]
    if skill_md.is_symlink():
        return [f"skill entrypoint must not be a symlink: {skill_md}"]
    if not skill_md.is_file():
        return [f"missing skill entrypoint: {skill_md}"]

    skill_root_resolved = skill_dir.resolve()
    if not skill_md.resolve().is_relative_to(skill_root_resolved):
        return [f"skill entrypoint escapes skill bundle directory: {skill_md}"]

    ref_files: list[Path] = []
    if refs_dir.is_symlink():
        failures.append(f"references directory must not be a symlink: {refs_dir}")
    elif refs_dir.is_dir():
        for entry in sorted(refs_dir.glob("*.md")):
            if entry.is_symlink():
                rel = entry.relative_to(repo_root)
                failures.append(f"symlink not allowed in skill bundle: {rel}")
                continue
            if not entry.resolve().is_relative_to(skill_root_resolved):
                rel = entry.relative_to(repo_root)
                failures.append(f"reference file escapes skill bundle directory: {rel}")
                continue
            if entry.is_file():
                ref_files.append(entry)

    if not ref_files:
        failures.append(f"expected at least one reference file under {refs_dir}")

    files_to_check = [skill_md, *ref_files]
    checked_links = 0

    for md_file in files_to_check:
        rel = md_file.relative_to(repo_root)
        try:
            raw = md_file.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            failures.append(f"failed to read {rel}: {exc}")
            continue

        body, unclosed_line = _strip_fenced_blocks(raw)
        if unclosed_line is not None:
            failures.append(f"unclosed fenced code block in {rel} starting at line {unclosed_line}")

        for match in LINK_RE.finditer(body):
            target = match.group(1) or match.group(2)
            if not target:
                continue
            if target.lower().startswith(EXTERNAL_SCHEMES):
                continue
            if Path(target).is_absolute() or target.startswith("/"):
                failures.append(f"absolute link target not allowed: {rel} -> {target}")
                continue

            candidate = md_file.parent / target
            resolved = candidate.resolve()
            if not resolved.exists():
                failures.append(f"broken relative link: {rel} -> {target}")
            elif not resolved.is_relative_to(skill_root_resolved):
                failures.append(f"relative link escapes skill bundle directory: {rel} -> {target}")
            elif candidate.is_symlink():
                failures.append(f"relative link targets a symlink: {rel} -> {target}")
            elif not resolved.is_file():
                failures.append(
                    f"relative link must target a file, not a directory: {rel} -> {target}"
                )
            else:
                checked_links += 1

    if checked_links < MIN_RELATIVE_LINKS:
        failures.append(
            f"expected at least {MIN_RELATIVE_LINKS} relative skill links to verify "
            f"non-vacuously, found {checked_links}"
        )

    readme = repo_root / "README.md"
    if not readme.is_file():
        failures.append("missing README.md")
    else:
        try:
            readme_text = readme.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            failures.append(f"failed to read README.md: {exc}")
        else:
            if "--skill simple-modern-uv --yes" not in readme_text:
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
