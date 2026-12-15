# Research: uv Changes Relevant to This Template

**Last updated:** 2026-12-14

**Author:** Joshua Levy (with agent assistance)

**Status:** Maintained (review at each dependency-update cycle; see
[updating.md](../../../updating.md))

## Overview

This template was created in March 2025, when uv was on 0.6.x. This living doc tracks
uv’s evolution since then, focused on what matters to the template: defaults, build
backends, publishing, supply-chain features, and anything that would change the
template’s recommendations.
At the v0.6.0 dependency freeze (2026-12-14T17:45:53Z), the latest uv was **0.13.15**.
The template pins **0.13.10** (published 2026-11-24), the newest version clearing the
14-day supply-chain cutoff (2026-11-30T17:45:53Z). See the
[v0.6.0 release manifest](research-v0.6.0-supply-chain-manifest.md) for dates, hashes,
and provenance.

## Timeline of Notable Changes

- **0.6.x (Feb–Apr 2025)**: `uv publish` stabilized out of preview (the template’s
  publish flow rests on this).
  Lockfile gained a `revision` field.
  Stricter validation of extras and dependency groups.
- **0.7.x (Apr–Jul 2025)**: `uv version` redesigned to read/bump the *project* version
  (`uv self version` shows uv’s own); `--bump major/minor/patch` added.
  Auth failures (401/403) now halt index search.
  **`uv_build` declared stable** (0.7.19): a fast build backend, pure-Python only.
- **0.8.x (Jul–Oct 2025)**: **`uv_build` became the default backend for
  `uv init --package`/`--lib`** (hatchling remains fully supported).
  `uv python install` installs versioned executables (`python3.13`) onto PATH by
  default. **`uv format` introduced** (preview; delegates to a pinned Ruff).
- **0.9.x (Oct 2025–Feb 2026)**: default Python bumped to **3.14** (3.14.0 final, Oct
  2025); free-threaded 3.14+ usable without opt-in.
  As of 0.9.17, `exclude-newer` and `UV_EXCLUDE_NEWER` accept relative durations like
  `"14 days"` (generated `uv.toml` and repo CI rely on this).
- **0.10.x (Feb–Mar 2026)**: `uv python upgrade`, `uv add --bounds`, and
  `uv workspace list/dir` stabilized.
  `uv venv` requires `--clear` to overwrite.
  `uv format` moved to Ruff 0.15 and the 2026 style.
- **0.11.x (Mar–Jul 2026)**: TLS moved to OS-native verification (`--native-tls`
  deprecated in favor of `--system-certs`). **`uv audit`** (preview; announced
  2026-06-08): scans `uv.lock` against the OSV database, with
  `--ignore`/`--ignore-until-fixed`. Opt-in **malware checks** on `uv add`/`uv sync` via
  `UV_MALWARE_CHECK=1` (0.11.16+). **`uv check`** (0.11.18, preview): runs Astral’s ty
  type checker. Archive-handling hardening against parser differentials (0.11.25,
  0.11.28), JSON output for `uv tree`, `uv lock --refresh`, and frozen-sync
  improvements.
- **0.12.x (Jul–Oct 2026)**: resolver prefers stable releases and falls back to
  prereleases only when necessary.
  Stricter validation for hash directives, archive/wheel paths, `pylock.toml`, and
  publish filenames; MD5-only hash checking rejected.
  `uv audit` added preferred advisory ID ordering (PYSEC, GHSA, CVE) and
  `--no-default-groups` support; `uv publish --trusted-publishing` CLI flags gained
  explicit precedence over config.
- **0.13.0–0.13.10 (Oct–Nov 2026, adopted in v0.6.0)**:
  - **Python 3.15 is now the default stable Python version** (0.13.0, Oct 2026; managed
    builds updated to CPython 3.15.2 in 0.13.10).
  - Replaced `astral-tokio-tar` with `tar-codec`, rejecting hard links and unsupported
    tar extensions; honors `--require-hashes` inside included constraints files; updates
    cache entry format for faster performance.
  - **0.13.2–0.13.8**: honors `--exclude-newer` even when a newer wheel is cached,
    honors per-index `exclude-newer-package`, deduplicates aliased OSV records in
    `uv audit`, fixes **GHSA-hq85-5cpj-mr62** in **0.13.4** (removes the compromised
    `emSign ECC Root CA - G3` certificate via `webpki-root-certs 1.0.10`), and drops
    Python 3.9/3.10 Docker images.
  - **0.13.10 (2026-11-24)**: addresses **GHSA-vjvj-3m3f-fgmm**, updates
    `webpki-root-certs` to `1.0.12` (removing additional eMudhra C1/C3 certs), validates
    that dependency requirements in `uv.lock` match locked versions, explains *why*
    `uv.lock` needs updating when `--locked` rejects it, reports missing lockfile
    entries, and rejects wheels whose ZIP data descriptor and central directory disagree
    on compressed size.
- **0.13.11–0.13.15 (Dec 2026, deferred inside 14-day cool-off)**:
  - **0.13.13**: improved `exclude-newer-package` lockfile reuse and tighter cutoff
    validation; prevented registries from requesting Sigstore signing credentials during
    trusted publishing.
  - **0.13.14 (2026-12-10)**: introduced native **PEP 740 PyPI Publish attestations**
    during trusted publishing behind the `pypi-attestations` preview feature (and
    hardened `uv publish` exit status on malformed metadata/attestations).
  - **0.13.15 (2026-12-12)**: scoped `--allow-insecure-host` strictly to matching hosts
    during trusted publishing and attestation signing.

(Compiled from the official [uv releases](https://github.com/astral-sh/uv/releases) and
[uv changelog](https://github.com/astral-sh/uv/blob/main/CHANGELOG.md); re-verify both
sources when updating this document.)

## Decisions and Action Items for the Template

1. **Stay on hatchling with uv-dynamic-versioning** (decision).
   `uv_build` is uv’s default backend and production-stable, but it remains deliberately
   minimal without a plugin hook for git-tag dynamic versioning, which is core to this
   template’s release model.
   The build backends are exact-pinned (`hatchling==1.33.0`,
   `uv-dynamic-versioning==0.14.1`) and mirrored in a locked `build` dependency group;
   release builds install `--only-group build` and run `--no-build-isolation` so
   `uv.lock` governs the build graph.
2. **Keep resolution policy in a checked-in `uv.toml`** (adopted):
   `required-version = ">=0.13.10,<0.14"` aligns local lockfile writes with the
   security-patched CI uv 0.13.10 floor, and `exclude-newer = "14 days"` sets the
   balanced supply-chain default.
   Package-scoped exceptions use `exclude-newer-package` in `uv.toml` (timestamped
   cutoffs for temporary third-party exceptions; `false` only for standing first-party
   exemptions) so the global gate stays active and `--locked` CI reproduces the
   resolution. The Makefile and CI select `UV_CONFIG_FILE` by absolute path
   (`$(CURDIR)/uv.toml` / `${{ github.workspace }}/uv.toml`) without setting a
   workflow-level `UV_EXCLUDE_NEWER` override, so `uv.toml` remains the single source of
   truth without merging ambient user config or silently downgrading stricter project
   cooldowns. In `publish.yml`, `UV_CONFIG_FILE` is scoped to `jobs.validate` and
   `jobs.build` only; the checkout-free `jobs.publish` job sets `UV_NO_CONFIG: "1"`
   because no `uv.toml` exists on disk.
3. **Adopt Python 3.15 in CI and classifiers** (adopted in v0.6.0). Python 3.15 is final
   (3.15.2) and uv 0.13’s default stable Python; Hatchling 1.33.0 and Ruff 0.17.6
   support it natively.
   The generated CI matrix now tests Python 3.11 through 3.15, and this repository’s own
   CI tests both the 3.11 floor and 3.15 ceiling on every PR.
4. **Watch `uv audit` and native `pypi-attestations` preview features** (watch list).
   `uv audit` remains marked experimental (`--preview-features audit-command`) in
   0.13.10; keep it as a release-time verification step (`updating.md`) rather than a
   required generated CI job until it stabilizes.
   Similarly, watch `0.13.14`’s `pypi-attestations` preview: rather than switching the
   template from `uv publish` to `pypa/gh-action-pypi-publish` only to switch back, keep
   `uv publish --trusted-publishing always` as default (with the reviewed SHA-pinned
   `pypa/gh-action-pypi-publish@v1.14.3` documented in `publish.yml` for projects that
   want PEP 740 attestations immediately) and adopt native `uv` attestations once
   stabilized and past cool-off.
5. **Adopt `setup-uv v10.4.0` security controls** (adopted in v0.6.0). Pin
   `astral-sh/setup-uv` to `v10.4.0` with explicit `require-checksums: true` and the
   verified `0.13.10` Linux SHA-256; gate `save-cache` on default-branch pushes in CI;
   and enforce workflow-level `cache-mode: none` plus `enable-cache: false` in
   `publish.yml`.
6. **Keep `devtools/lint.py` over `uv format`/`uv check`** (decision).
   One verify-only entry point (`make check`: `uv lock --check`,
   `devtools/lint.py --check`, and `pytest`) runs lock verification, codespell, Ruff
   lint, Ruff format, BasedPyright, and pytest together.
   Re-evaluate `ty 1.x` separately once it clears the 14-day cool-off (see the
   [type-checker research doc](research-python-type-checkers.md)).

<!-- This document follows common-doc-guidelines.md.
See github.com/jlevy/practical-prose and review guidelines before editing.
-->
