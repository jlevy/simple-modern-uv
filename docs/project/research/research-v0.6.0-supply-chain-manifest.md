# Research: v0.6.0 Supply-Chain Manifest

**Frozen:** 2026-12-14T17:45:53Z

**Eligibility cutoff:** 2026-11-30T17:45:53Z (14 days)

**Status:** Frozen for the v0.6.0 candidate

## Scope and Decision Rule

This manifest freezes the 2026-12-14 toolchain currency, CI/release-engineering
hardening, and Python 3.15 adoption pass.
Implementation does not chase releases published after the freeze.
A third-party version is eligible only when its first non-yanked artifact was published
on or before the 14-day cutoff, its canonical source and intervening release notes are
reviewable, and known advisories have been assessed.
Per maintainer authorization in this cycle, first-party packages maintained by `jlevy`
(`get-tbd`, `flowmark-rs`, `funlog`) are exempt from the 14-day cool-off; only
`get-tbd@0.14.0` used that exemption (`flowmark-rs@0.4.0` and `funlog@0.2.1` already
cleared the cutoff).

The candidate is numbered **v0.6.0** per `updating.md`’s minor/patch rule because it
changes the rendered shape and defaults (three-job `publish.yml`, explicit Hatchling
sdist allowlist, rendered `docs/publishing.md`, `make check`, Python 3.15 matrix, and
tightened `E402`/BasedPyright ignore-comment defaults).
No Copier question keys change; existing `.copier-answers.yml` files remain valid.

## Frozen Python and Tool Candidates

| Component | Prior declaration | Frozen decision | Published (UTC) | Source and rationale |
| --- | --- | --- | --- | --- |
| uv | 0.12.0 | **Update to [0.13.10](https://github.com/astral-sh/uv/releases/tag/0.13.10)** | 2026-11-24 | Newest eligible Astral release; addresses GHSA-vjvj-3m3f-fgmm, defaults to Python 3.15, validates locked requirements, and explains `--locked` mismatches |
| Copier | 9.17.0 | **Update to [9.19.1](https://github.com/copier-org/copier/releases/tag/v9.19.1)** | 2026-10-13 | Latest release; Windows SCP trust-check fix, Git <2.43.1 compatibility, and multi-pattern excludes |
| Flowmark | 0.3.2 | **Update to [0.4.0](https://github.com/jlevy/flowmark-rs/releases/tag/v0.4.0)** | 2026-09-04 | Latest canonical first-party release (also clears 14-day cutoff); source-exact Markdown preservation |
| pytest | >=9.1.1 | **Raise to [>=9.2.0](https://github.com/pytest-dev/pytest/releases/tag/9.2.0)** | 2026-10-27 | Latest release; stricter `-c` and plugin-import exit codes; `tmp_path_retention_policy = "failed"` preserved |
| pytest-sugar | >=1.1.1 | Keep >=1.1.1 | 2025-08-23 | Already latest |
| Ruff | >=0.16.1 | **Raise to [>=0.17.6](https://github.com/astral-sh/ruff/releases/tag/0.17.6)** | 2026-11-19 | Newest eligible release; Python 3.15 syntax default, signed macOS/Windows binaries, `F406` enabled |
| codespell | >=2.4.3 | Keep >=2.4.3 | 2026-07-15 | Already latest |
| Rich | >=15.0.0 | Keep >=15.0.0 | 2026-04-12 | Already latest |
| basedpyright | >=1.39.9 | **Raise to [>=1.40.2](https://github.com/DetachHead/basedpyright/releases/tag/v1.40.2)** | 2026-10-04 | Latest release; tracks Pyright 1.1.414 and drops EOL Python 3.8/3.9 |
| funlog | >=0.2.1 | Keep >=0.2.1 | 2025-03-28 | Already latest |
| Hatchling | 1.31.0 | **Pin [1.33.0](https://github.com/pypa/hatch/releases/tag/hatchling-v1.33.0)** | 2026-10-28 | Latest release; official Python 3.15 support and core metadata 2.5 |
| uv-dynamic-versioning | 0.14.0 | **Pin [0.14.1](https://github.com/ninoseki/uv-dynamic-versioning/releases/tag/v0.14.1)** | 2026-08-18 | Latest release; removes monkeypatch |
| PyYAML (repo CI only) | — | **Pin 6.0.4** | 2026-11-20 | Latest eligible release; powers `.github/scripts/check_workflows.py` in this repo’s own CI and Makefile only |
| skills installer | 1.5.18 | **Update to [1.9.1](https://github.com/vercel-labs/skills/releases/tag/v1.9.1)** | 2026-11-27 | Newest eligible release; atomic lockfile writes and agent-detection fixes; requires Node >=22.20 (Node 18/20 are EOL) |
| skills-ref | 0.1.5 | Keep 0.1.5 | 2025-12-27 | Already latest |
| get-tbd (repo only) | 0.1.29 (`f04`) | **Update to 0.14.0 (`f08`)** | 2026-12-09 | Explicit first-party (`jlevy`) cool-off exemption; migrates repo integration to `f08`, adds Antigravity hooks, and upstreams the `gh auth status` fix |

Python support advances from 3.11–3.14 to **3.11–3.15** (CPython 3.15.2 is final and uv
0.13’s default stable Python).

## Frozen GitHub Actions

| Action | Frozen version | Full commit | Release state | Decision |
| --- | --- | --- | --- | --- |
| `actions/checkout` | [v7.0.1](https://github.com/actions/checkout/releases/tag/v7.0.1) | `3d3c42e5aac5ba805825da76410c181273ba90b1` | Not immutable | Retain verified full-SHA pin with `persist-credentials: false` |
| `astral-sh/setup-uv` | [v10.4.0](https://github.com/astral-sh/setup-uv/releases/tag/v10.4.0) | `1db35dd8eee11c5894872e0b383ae6c406cf738d` | Immutable | Adopt eligible v10 release; enable `require-checksums: true` and default-branch-only `save-cache` in CI |
| `actions/upload-artifact` | [v7.0.2](https://github.com/actions/upload-artifact/releases/tag/v7.0.2) | `cf430e030ddbb5b0abf93d22962f4752f3646cd9` | Not immutable | Full-SHA pin for `build → publish` artifact hand-off (`retention-days: 7`, `if-no-files-found: error`) |
| `actions/download-artifact` | [v8.0.2](https://github.com/actions/download-artifact/releases/tag/v8.0.2) | `9000827ccba6bdab643e8b6fd33ac0654aef8333` | Not immutable | Full-SHA pin for same-run artifact download in zero-checkout `publish` job |
| `pypa/gh-action-pypi-publish` | [v1.14.3](https://github.com/pypa/gh-action-pypi-publish/releases/tag/v1.14.3) | `7245906fb61fa33a13554f9d5fb856fe61758086` | Immutable | Documented commented alternative in `publish.yml` for projects wanting PEP 740 attestations today |

`setup-uv v10.4.0` bundles known checksums through uv `0.13.9`, not `0.13.10`. Linux
workflows therefore supply the official `uv-x86_64-unknown-linux-gnu` SHA-256 directly
(`bf65ac1a0af10f92c522d91ac096c7c0a39657647b155577e7836c2cbbb4526c`) together with
`require-checksums: true` so the action refuses to install any unverified binary.
The downloaded archive matched that SHA-256 and passed
`gh attestation verify --repo astral-sh/uv`.

## Provenance and Advisory Results

- Batch OSV queries (`https://api.osv.dev/v1/querybatch`) returned **0 advisories** for
  every selected direct PyPI and npm version (including `PyYAML 6.0.4`).
- `uv audit --locked --preview-features audit-command` on the rendered project’s
  25-package lockfile (24 third-party packages plus the project package) reported no
  known vulnerabilities and no adverse project statuses.
- Reviewed PyPI source-distribution SHA-256 values:
  - `uv 0.13.10`: `30e75714a9cff3aa56281c7bf533a4e93cb5bdfcc0325d3aae54b9106460bd63`
  - `copier 9.19.1`: `3fe48c38a290c90dfa67cfc7811bc3f576c03f59d3a1e6a09a8d46c2f0403988`
  - `flowmark-rs 0.4.0`:
    `6a2f90e015a7f83f18922999bbdccddd576709c62af2a8113c39ee71dd9fe96b`
  - `pytest 9.2.0`: `97c4f3b1f3c7414aa36465e09b8220f1d03627993bd51b1282e193753c80557b`
  - `ruff 0.17.6`: `2b04276561331300325040bdca21460770029ec574d4c479099e39e8ad1ed43c`
  - `basedpyright 1.40.2`:
    `d4db36d095230379acc66c7e5fba7e4b50ca902f6e803d696782dd031cb8d7d7`
  - `hatchling 1.33.0`:
    `4c422bd4d554fcff5de5b73e9596f85e41e9f97f7e553d8f7595ecb31a627bef`
  - `uv-dynamic-versioning 0.14.1`:
    `8642db686ce5c50417035e7a257ac73b7e5c3a7a32c33e45bd7e36ba22eeb648`
  - `PyYAML 6.0.4` (repo CI only):
    `e24bf71af8a432d7808fabff134d38dfe16d3cbb41f2873bb4b1e42422de0a1a`
- Reviewed npm registry integrity and provenance:
  - `skills@1.9.1`:
    `sha512-apCGOld13FyVhv3282T/PmDKdtaH/UI5idOGvzAfhOEsFu5lR5ih+oaYk8QbruH8Zyxh2DgBJORnnmOpz5s1Rw==`
    (npm provenance present; resolves cleanly under
    `NPM_CONFIG_BEFORE=2026-11-30T17:45:53Z` with `NPM_CONFIG_IGNORE_SCRIPTS=true`)
  - `get-tbd@0.14.0` (first-party `jlevy` cool-off exemption):
    `sha512-Yrtw0TkhC5xRrHi2pNyz6kU7EjmLg3l+k5cA3+Jo56mph26nfGfewZpoFm3uJAVUI5GKIO5V9swGsdaYeLAaEg==`
    (npm provenance present)
  - `skills-ref@0.1.5`: unchanged from the v0.4.0 manifest.

## Explicit Deferrals

The following releases were younger than the 2026-11-30 cutoff and are deferred without
exception:

- `uv 0.13.11` through `0.13.15` (including `0.13.14`’s `pypi-attestations` preview)
- `astral-sh/setup-uv v10.4.1` and `v10.4.2`
- `ruff 0.17.7`
- `skills 1.10.0`, `1.10.1`, and `1.11.0`
- `ty 1.0.0` through `1.4.0` (2026-12-01 to 2026-12-10) and `pyrefly 1.5.1–1.5.3`

Architectural deferrals (not declined):

- **Native PEP 740 PyPI attestations:** Kept `uv publish --trusted-publishing always` as
  the default rather than adopting `pypa/gh-action-pypi-publish` right as `uv 0.13.14`
  landed native `pypi-attestations` in preview.
  Projects needing PEP 740 attestations immediately can uncomment the reviewed
  SHA-pinned `pypa/gh-action-pypi-publish@v1.14.3` step in `publish.yml`.
- **Default type checker (`ty 1.x` vs BasedPyright):** `ty` met the earlier exit
  criteria on 2026-12-01 (`1.0.0`, ~95% typing conformance), but sits inside the 14-day
  cool-off and represents a breaking downstream migration.
  Evaluate in a dedicated follow-up cycle once `ty 1.x` clears cool-off.
- **`uv audit` in generated CI:** Remains behind `--preview-features audit-command` in
  `uv 0.13.10`; keep it as a release-time check in `updating.md` until stabilized.

## Validation Summary

Local verification before submitting the stacked PRs confirmed:

1. `make check` passed: `flowmark-rs@0.4.0` (including conditional `*.md*.jinja`),
   `ruff@0.17.6` lint and format on `.github/scripts/`, 18/18 positive and negative
   probes in `.github/scripts/test_ci_scripts.py`, YAML structural checks on repo and
   generated workflows, and skill bundle link verification.
   `basedpyright 1.40.2` reported 0 errors on `.github/scripts/`.
2. Fresh `default`, `no-publish-proprietary`, and `no-license` renders passed
   `flowmark-rs@0.4.0 --auto --check .`, `make install`, `make check` (covering
   `codespell` over `README.md` and `docs/`, Ruff, BasedPyright, and pytest),
   `uv sync --locked --only-group build`, `uv build --no-build-isolation`, narrowed
   sdist inspection (10.8 KiB with LICENSE, 10.3 KiB without; zero leaked
   repository-management files), and isolated wheel smoke-installs outside the source
   tree.
3. Candidate dependencies synced and passed Ruff, BasedPyright, codespell, and pytest on
   both Python 3.11 and Python 3.15.
4. Direct Copier `9.19.1` updates from `v0.5.0`, `v0.4.0`, and `v0.2.20` converged with
   fresh renders with zero `.rej` files, and the customized `v0.5.0` fixture verified
   that local edits survive while `E402`, `reportIgnoreCommentWithoutRule`, and
   `reportUnnecessaryTypeIgnoreComment` fail loudly until fixed.
5. `skills@1.9.1 --version` and `skills-ref@0.1.5 validate skills/simple-modern-uv`
   passed under `NPM_CONFIG_IGNORE_SCRIPTS=true` and
   `NPM_CONFIG_BEFORE=2026-11-30T17:45:53Z`.

Candidate acceptance requires every template-repository CI job across the stacked PRs
(and the downstream `jlevy/simple-modern-uv-template` Python 3.11–3.15 matrix before
cutting the `v0.6.0` GitHub Release) to pass.

<!-- This document follows common-doc-guidelines.md.
See github.com/jlevy/practical-prose and review guidelines before editing.
-->
