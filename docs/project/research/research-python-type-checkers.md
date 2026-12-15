# Research: Python Type Checkers for simple-modern-uv

**Last updated:** 2026-12-14

**Author:** Joshua Levy (with agent assistance)

**Status:** Maintained

## Overview

The `simple-modern-uv` README recommends
[BasedPyright](https://github.com/detachhead/basedpyright) for type checking and
discusses Mypy, BasedMypy, and Pyright along the way.
That recommendation was based on hands-on experience trying the available checkers, but
the available tools have changed: Astral’s [ty](https://github.com/astral-sh/ty) reached
1.0, and Meta’s [Pyrefly](https://pyrefly.org/) is stable at 1.5.x.

This doc collects the current state of the major Python type checkers, looks for an
*objective* way to compare how much of the type system each one actually supports, and
checks whether the README’s recommendation still holds.
The motivating decision: should the template switch its default type checker, and if
not, what would need to change for us to revisit?

The short answer: **BasedPyright (`1.40.x`) remains the default for v0.6.0, but `ty`
reached stable 1.0 in December 2026 and now warrants a dedicated evaluation in the next
cycle.** On 2026-12-01 Astral released `ty 1.0.0` (reporting ~95% typing conformance and
built-in Pydantic, Django, attrs, and pytest support; `1.4.0` shipped 2026-12-10).
Because `ty 1.x` is still inside the 14-day supply-chain cool-off at the 2026-12-14
freeze and replacing the default type checker is a major breaking change for updating
projects, v0.6.0 keeps BasedPyright and queues a dedicated `ty` evaluation once `1.x`
clears cool-off.

## Questions to Answer

1. What is the current state (maturity, speed, editor support, license) of each major
   type checker: Mypy, BasedMypy, Pyright, BasedPyright, ty, and Pyrefly?
2. Is there an objective, repeatable way to measure how many type-system features /
   checks each checker supports?
3. How closely do ty and Pyrefly now match BasedPyright’s type-system coverage?
4. What would have to change for the template to switch its default to ty?

## Scope

- **Included:** Static type checkers usable on general Python projects, focused on
  type-system coverage, maturity, speed, editor/LSP support, and license.
- **Excluded:** Runtime type enforcement (e.g. `typeguard`, `beartype`), linters that
  are not type checkers (Ruff, Flake8), and IDE-only heuristics.
  Speed numbers are summarized from published benchmarks rather than re-measured here.

## Findings

### The objective measure: the official typing conformance suite

The most objective, vendor-neutral measure is the
[Python typing conformance test suite](https://github.com/python/typing/tree/main/conformance),
maintained in the `python/typing` repository.
It validates checkers against the official
[typing specification](https://typing.readthedocs.io/en/latest/spec/) rather than any
one tool’s behavior, so “the reference implementation passes” is not the bar — the
*written spec* is.

How it works:

- Tests are grouped into **21 categories** that mirror the spec: annotations, generics,
  qualifiers, protocols, overloads, type narrowing, dataclasses, TypedDicts, tuples,
  named tuples, and more.
- Each test file marks expected errors with special comments (`# E` for a required
  error, `# E?` for an allowed-but-optional error).
- Each test is scored **Pass** (fully spec-compliant), **Partial** (compliant except in
  documented areas), or **Unsupported** (feature not implemented).
- Official results currently cover six checkers: **mypy, pyright, pyrefly, ty,
  pycroscope, and zuban.**

Two caveats that matter when reading any headline percentage:

- **“Pass” is strict.** A checker that mostly handles a feature but misses an edge case
  scores Partial, not Pass.
  Different blog posts aggregate “Pass only” vs “Pass + Partial” differently, which is
  why reported numbers vary by source.
- **Conformance ≠ usefulness.** The suite measures spec coverage, not real-world
  ergonomics, false-positive rate, or how strict the *default* configuration is.
  A low score on a beta tool often reflects deliberately-not-yet-implemented features,
  not bugs.

### Approximate conformance scores (updated December 2026)

These are full-`Pass` rates on the conformance suite, drawn from the official results
and vendor release notes.
Treat them as a moving snapshot — the suite and the tools both change frequently — and
as approximate rather than exact.

| Checker | Approx. full-Pass conformance | Notes |
| --- | --- | --- |
| Pyright | ~98% | Highest of any checker; the mature baseline. |
| BasedPyright | ~98% (inherits Pyright) | Not scored separately; rebases on Pyright frequently (`v1.40.2` eligible). |
| ty | ~95% (at v1.0.0, Dec 2026) | Exited beta 2026-12-01 (latest `1.4.0`); jumped from ~29–53% during beta. |
| Pyrefly | ~90%+ (v1.5.0 eligible) | Stable since May 2026; strong Rust alternative. |
| Zuban | ~69% full Pass (Aug 2025 analysis) | Newer; strong for its age. |
| mypy | ~57–58% | Reference-era implementation; lower than its reputation suggests. |

Sources differ on exact figures and dates, so the ranking matters more than the
decimals. As of December 2026, **Pyright/BasedPyright still lead, while `ty 1.0` and
Pyrefly have closed almost the entire conformance gap.**

### Per-checker state

- **Mypy** — The original and still-common checker, the closest thing to a reference
  implementation historically.
  Mature and widely integrated, but slower than the Rust checkers and, perhaps
  surprisingly, only mid-pack on strict spec conformance (~57–58%). Microsoft’s Mypy
  VSCode extension is licensed only for use in VSCode, which is a problem for VSCode
  forks like Cursor and Windsurf.

- **BasedMypy** — A community fork of Mypy that adds stricter defaults and extra
  features on top of Mypy’s engine.
  Inherits Mypy’s speed profile and ecosystem.

- **Pyright** — Microsoft’s checker, written in TypeScript.
  The conformance leader (~98%) and fast relative to Mypy.
  Its first-party editor experience ships as **Pylance**, which is proprietary and
  restricted to official VSCode, again an issue for forks.

- **BasedPyright** — A community fork of Pyright that tracks upstream closely (frequent
  rebases, roughly biweekly releases) and adds stricter defaults plus Pylance-style LSP
  features under an open-source license.
  It inherits Pyright’s ~98% conformance, works in Cursor and other VSCode forks, and is
  the most mature non-Microsoft, non-Astral option.
  **This is the template’s current choice.**

- **ty** — Astral’s checker (makers of uv and Ruff), written in Rust.
  Reached
  [stable 1.0.0 on 2026-12-01](https://github.com/astral-sh/ty/releases/tag/1.0.0)
  (latest `1.4.0` on 2026-12-10), passing ~95% of Python’s typing conformance suite with
  built-in Pydantic, Django, attrs, and pytest support, return-type inference, and an
  open-source language server.
  Benchmarks report it as the fastest checker on 16 of 18 benchmark projects (1.46x
  faster than Pyrefly).
  At the 2026-12-14 v0.6.0 freeze, `ty 1.x` is 13 days old (still inside the 14-day
  supply-chain cool-off; the newest eligible release is `0.0.114`).

- **Pyrefly** — Meta’s Rust checker, the successor to its internal Pyre.
  Reached 1.0.0 in May 2026 (now `1.5.0` eligible, `1.5.3` latest), in the same
  10–50x-faster speed class as ty, with 90%+ conformance.
  Strong, well-funded option alongside ty.

## Key Insights

- **The conformance gap has largely closed.** During its June 2026 beta (`0.0.x`), ty
  trailed BasedPyright sharply (~53% vs.
  ~98% full Pass). With `ty 1.0.0` (December 2026), ty jumped to ~95% full Pass alongside
  Pyrefly (~90%+), while Pyright and BasedPyright still lead at ~98%. Coverage alone no
  longer rules ty out; the remaining questions for this template are supply-chain
  cool-off, real-world strictness and false-positive parity, and the breaking migration
  cost for updating projects.

- **Speed is not the deciding factor for this template.** ty and Pyrefly win decisively
  on speed, but a minimal template’s bottleneck is correctness and low false-positive
  noise during CI, not checker wall-clock time on a tiny codebase.
  Correctness, predictable defaults, and migration stability still outweigh raw checker
  speed at template scale.

- **License and editor compatibility quietly matter.** Part of why BasedPyright beats
  raw Pyright for this template is that Pyright’s best editor experience (Pylance) is
  restricted to official VSCode, while BasedPyright’s LSP works in Cursor and Windsurf.
  ty and Pyrefly both ship permissively licensed language servers, which removes this
  friction now that both have reached 1.0 and 90–95% conformance.

- **The field converged quickly.** Two Rust checkers (ty and Pyrefly) and Zuban all
  appeared or matured within about a year.
  Both Pyrefly (1.0 in May 2026, ~90%+) and ty (1.0 in December 2026, ~95%) closed the
  beta conformance gap rapidly, so this default should be re-evaluated after `ty 1.x`
  clears cool-off rather than treated as permanent.

## Comparison Matrix

| Criterion | Mypy | BasedMypy | Pyright | BasedPyright | ty | Pyrefly |
| --- | --- | --- | --- | --- | --- | --- |
| Maintainer | python/community | community fork | Microsoft | community fork | Astral | Meta |
| Language | Python | Python | TypeScript | TypeScript | Rust | Rust |
| Maturity | mature | mature | mature | mature | stable (1.0, Dec 2026; inside cool-off) | stable (1.0, May 2026) |
| Conformance (full Pass) | ~57–58% | inherits Mypy | ~98% | ~98% (inherits Pyright) | ~95% (v1.0.0) | ~90%+ |
| Speed | baseline | baseline | faster than Mypy | ≈ Pyright | 10–60x faster | 10–50x faster |
| Language server | MS extension | via Mypy | Pylance | open LSP | open LSP | open LSP |
| Works in VSCode forks | restricted | restricted | restricted (Pylance) | yes | yes | yes |
| Strict-by-default extras | `--strict` | yes | configurable | yes (adds rules) | configurable (built-in framework support) | configurable |

## Options Considered

### Option A: Keep BasedPyright (recommended)

**Description:** No change.
BasedPyright stays the template default.

**Pros:**
- Highest practical coverage (~98%, inherited from Pyright).
- Mature, actively maintained, predictable.
- Open-source LSP that works across VSCode and its forks (Cursor, Windsurf).
- Stricter defaults than raw Pyright, which suits a “done right” template.

**Cons:**
- Slower than the Rust checkers (irrelevant at template scale, relevant on large code).
- Not from the Astral toolchain, so it is a separate tool from uv/Ruff.

### Option B: Switch to ty

**Description:** Adopt Astral’s ty as the default, consolidating on the Astral
toolchain.

**Pros:**
- 10–60x faster than Mypy; fast incremental analysis and open-source language server.
- Reached stable `1.0.0` in December 2026 (~95% typing conformance) with built-in
  Pydantic, Django, attrs, and pytest support.
- Natural fit with uv and Ruff, which the template already uses.

**Cons:**
- Still inside the 14-day supply-chain cool-off at the 2026-12-14 freeze (`1.0.0`
  shipped 2026-12-01; newest eligible release is beta `0.0.114`).
- Breaking migration for updating downstream projects: replaces `[tool.basedpyright]`
  configuration and `# pyright: ignore[rule]` suppressions across existing repositories.
- Real-world strictness defaults, false-positive rate, and downstream behavior on
  `simple-modern-uv` projects have not yet been benchmarked end to end.

### Eliminated Options

- **Mypy / BasedMypy:** Eliminated as the default for the same reasons the README
  already gives — the Microsoft Mypy extension is restricted to official VSCode, and
  Mypy’s conformance is mid-pack.
  Still a fine choice for teams already standardized on it.
- **Pyright (raw):** Eliminated in favor of BasedPyright, which adds open LSP features
  and stricter defaults while inheriting Pyright’s coverage.
- **Pyrefly / Zuban:** Not eliminated on merit — Pyrefly in particular is promising —
  but out of scope as a *default* today.
  Revisit alongside ty.

## Recommendations (December 2026 Update)

- **Keep BasedPyright (`>=1.40.2`) as the v0.6.0 template default.** It remains the
  highest-conformance, mature baseline, and switching every updating project’s type
  checker is a breaking migration that should be its own deliberate decision rather than
  bundled into a tooling refresh—especially while `ty 1.x` is still inside the 14-day
  cool-off window.
- **Evaluate `ty 1.x` as a dedicated follow-up after cool-off.** The two exit criteria
  defined in June 2026 (stable non-`0.0.x` release and conformance within a few points
  of Pyright/BasedPyright) have now been met (`1.0.0`, ~95%). Once a `1.x` patch clears
  the 14-day window, benchmark false positives/negatives and strictness defaults on a
  rendered template and at least two real downstream projects before deciding whether to
  switch defaults or offer a documented migration path.

## Next Steps

- [x] Re-check conformance numbers and `ty` stability at the v0.6.0 dependency-update
  cycle (2026-12-14).
- [ ] Once `ty 1.x` clears the 14-day cool-off, run a dedicated comparison against
  BasedPyright on the template stub and real downstream projects (`simple-modern-uv`
  follow-up).

## Methodology

Initial research conducted 2026-06-01 via web search and source review; refreshed
2026-12-14 for the v0.6.0 cycle using PyPI metadata, GitHub release notes (including
`ty 1.0.0` and `1.4.0` and `pyrefly 1.5.x`), and the official `python/typing`
conformance suite. The primary, authoritative source is the official `python/typing`
conformance suite and its results; secondary sources (vendor release notes, vendor
blogs, independent comparisons) were used for speed benchmarks and dates and are flagged
as such. Several third-party pages from the June 2026 pass could not be fetched directly
(HTTP 403); their figures were taken from search-result summaries and cross-checked
against the official suite where possible.
Exact conformance percentages drift as the suite and tools evolve, so figures are
reported as approximate with dates; the *ranking* is more stable than the decimals.

## References

- [Python typing conformance suite (python/typing)](https://github.com/python/typing/tree/main/conformance)
  — official, authoritative
- [Python typing specification](https://typing.readthedocs.io/en/latest/spec/) —
  official
- [ty 1.0.0 release notes (GitHub)](https://github.com/astral-sh/ty/releases/tag/1.0.0)
  — vendor (Astral, 2026-12-01)
- [ty repository](https://github.com/astral-sh/ty) — vendor (Astral)
- [ty: an extremely fast Python type checker (Astral blog)](https://astral.sh/blog/ty) —
  vendor
- [BasedPyright](https://github.com/detachhead/basedpyright) — project
- [Pyright](https://github.com/microsoft/pyright) — vendor (Microsoft)
- [Pyrefly](https://pyrefly.org/) and
  [Pyrefly conformance comparison](https://pyrefly.org/blog/typing-conformance-comparison/)
  — vendor (Meta)
- [How do Mypy, Pyright, and ty compare? (pydevtools)](https://pydevtools.com/handbook/explanation/how-do-mypy-pyright-and-ty-compare/)
  — independent
- [How Well Do New Python Type Checkers Conform? (sinon.github.io)](https://sinon.github.io/future-python-type-checkers/)
  — independent
- [ty vs mypy vs pyright (danilchenko.dev)](https://www.danilchenko.dev/posts/ty-vs-mypy-vs-pyright/)
  — independent
- [Python type checker ty now in beta (InfoWorld)](https://www.infoworld.com/article/4108979/python-type-checker-ty-now-in-beta.html)
  — press (historical beta coverage, 2026)

<!-- This document follows common-doc-guidelines.md.
See github.com/jlevy/practical-prose and review guidelines before editing.
-->
