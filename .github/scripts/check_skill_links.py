"""Verify relative Markdown links in the portable skill bundle and README selector."""

from __future__ import annotations

import pathlib
import re
import sys

LINK_RE = re.compile(r"!?\[[^\]]*\]\((?:<([^>]+)>|([^)\s]+))(?:\s+[\"'][^\"']*[\"'])?\)")
FENCE_OPEN_RE = re.compile(r"^[ ]{0,3}(`{3,}|~{3,})(.*)$")
SCHEME_RE = re.compile(r"^[a-z][a-z0-9+.-]*:", re.IGNORECASE)
MIN_SKILL_LINKS = 5
README_SKILL_RE = re.compile(
    r"skills@1\.5\.18[\s\\]+add[\s\\]+jlevy/simple-modern-uv[\s\\]+--skill[\s\\]+simple-modern-uv"
)


def _strip_fenced_blocks(text: str, path: pathlib.Path) -> tuple[list[str], list[str]]:
    out: list[str] = []
    fence_char: str | None = None
    fence_len = 0
    for line in text.splitlines():
        if fence_char is None:
            m = FENCE_OPEN_RE.match(line)
            if m:
                marker, info = m.group(1), m.group(2)
                if marker[0] == "`" and "`" in info:
                    out.append(line)
                else:
                    fence_char, fence_len = marker[0], len(marker)
            else:
                out.append(line)
        else:
            close_re = re.compile(rf"^[ ]{{0,3}}{re.escape(fence_char)}{{{fence_len},}}[ \t]*$")
            if close_re.match(line):
                fence_char, fence_len = None, 0
    if fence_char is not None:
        return out, [f"{path}: unclosed fenced code block"]
    return out, []


def validate_skill_bundle(repo_root: pathlib.Path) -> list[str]:
    failures: list[str] = []
    skill_dir = repo_root / "skills" / "simple-modern-uv"
    if not skill_dir.is_dir() or skill_dir.is_symlink():
        return [f"{skill_dir}: missing or symlinked skill directory"]

    root_resolved = skill_dir.resolve()
    md_files = [skill_dir / "SKILL.md", *sorted((skill_dir / "references").glob("*.md"))]
    checked_links = 0

    for md in md_files:
        if not md.is_file() or md.is_symlink():
            failures.append(f"{md}: missing or symlinked Markdown file")
            continue
        try:
            text = md.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            failures.append(f"{md}: failed to read UTF-8: {exc}")
            continue
        prose_lines, fence_errs = _strip_fenced_blocks(text, md)
        failures.extend(fence_errs)
        for line in prose_lines:
            for match in LINK_RE.finditer(line):
                target = (match.group(1) or match.group(2) or "").strip()
                if not target or target.startswith("#") or SCHEME_RE.match(target):
                    continue
                rel = target.split("#", 1)[0].split("?", 1)[0]
                if not rel:
                    continue
                if rel.startswith("/"):
                    failures.append(f"{md}: absolute link target `{target}`")
                    continue
                checked_links += 1
                candidate = md.parent / rel
                if candidate.is_symlink():
                    failures.append(f"{md}: symlink link target `{target}`")
                    continue
                resolved = candidate.resolve()
                if not resolved.is_relative_to(root_resolved):
                    failures.append(f"{md}: link escapes skill directory: `{target}`")
                elif not resolved.is_file():
                    failures.append(f"{md}: broken or non-file link: `{target}`")

    if checked_links < MIN_SKILL_LINKS:
        failures.append(
            f"expected at least {MIN_SKILL_LINKS} relative links, found {checked_links}"
        )

    readme = repo_root / "README.md"
    try:
        readme_text = readme.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        failures.append(f"{readme}: failed to read: {exc}")
    else:
        if not README_SKILL_RE.search(readme_text):
            failures.append(
                f"{readme}: missing pinned `skills@1.5.18 ... --skill simple-modern-uv`"
            )
    return failures


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: check_skill_links.py <repo-root>", file=sys.stderr)
        return 2
    failures = validate_skill_bundle(pathlib.Path(args[0]))
    if failures:
        for msg in failures:
            print(f"FAIL: {msg}", file=sys.stderr)
        return 1
    print(f"OK: skill bundle links validated ({args[0]})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
