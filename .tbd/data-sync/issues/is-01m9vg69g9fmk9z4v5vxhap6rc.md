---
type: is
id: is-01m9vg69g9fmk9z4v5vxhap6rc
title: "Upstream: harden get-tbd ensure-gh-cli.sh PATH shadowing, curl redirects/timeouts, and closing-hook stdin cap"
kind: chore
status: open
priority: 3
version: 1
labels: []
dependencies: []
parent_id: is-01m9ttzhgta9m6yr378bbr0r1j
created_at: 2026-12-15T00:03:44.776Z
updated_at: 2026-12-15T00:03:44.776Z
---
Tracks upstream `get-tbd` follow-up for PR #35 findings **B1 (Low)** and **B2 (Suggestion)** from [Review B](https://github.com/jlevy/simple-modern-uv/pull/35#pullrequestreview-6341348445).

Both sets of scripts are verbatim `get-tbd@0.14.0` outputs overwritten by `tbd setup --auto`, so they must not be hand-edited in PR #35 and instead belong in an upstream `get-tbd` PR/release.

### B1 (Low) — `ensure-gh-cli.sh` `PATH` shadowing edge cases
- **Locations:** `.claude/scripts/ensure-gh-cli.sh:35,321-335,465-760` and `.codex/ensure-gh-cli.sh:35,321-335,465-760`
- **Fixes for upstream `get-tbd`:**
  1. Change line 323 from `if [ -n "$GH_RESOLVED_VERSION" ] && ! version_ge "$GH_RESOLVED_VERSION" "$GH_MIN_VERSION"; then` to `if [ -z "$GH_RESOLVED_VERSION" ] || ! version_ge "$GH_RESOLVED_VERSION" "$GH_MIN_VERSION"; then` so an unreadable/empty `--version` from a shadowing `gh` does not silence the shadowing warning.
  2. Set `GH_BIN="$HOME/.local/bin/gh"` when `NEED_INSTALL=1` (after printing the user-facing `PATH` shadowing warning) and invoke `"$GH_BIN"` for the script's own `auth status`, `extension`, `stack`, and `skill` operations instead of calling bare `gh` through an older/vulnerable shadowing binary.

### B2 (Suggestion) — Defense-in-depth `curl` flags and closing-hook stdin cap
- **Locations:** `.claude/scripts/ensure-gh-cli.sh:271,277`, `.codex/ensure-gh-cli.sh:271,277`, `.claude/hooks/tbd-closing-reminder.sh:182`, and `.codex/tbd-closing-reminder.sh:182`
- **Fixes for upstream `get-tbd`:**
  1. Add `--proto '=https' --proto-redir '=https' --max-time 120` (and `--connect-timeout 15` on line 271) to the `gh` download `curl` invocations in `ensure-gh-cli.sh` to match the `gh-stack` download calls at lines 592 and 596.
  2. Cap hook stdin reads in `tbd-closing-reminder.sh:182` to match `tbd hook`'s `1 MiB` (`MAX_HOOK_STDIN_BYTES`) limit instead of unbounded `fs.readFileSync(0, "utf8")`.

- **Waits on:** Upstream fix in `get-tbd` and subsequent `tbd setup --auto` refresh in this repository.
