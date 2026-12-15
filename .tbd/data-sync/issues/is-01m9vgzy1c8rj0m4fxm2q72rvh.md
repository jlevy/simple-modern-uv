---
type: is
id: is-01m9vgzy1c8rj0m4fxm2q72rvh
title: "PR #36 B3: Remove redundant UV_EXCLUDE_NEWER from generated workflows and Makefile"
kind: bug
status: closed
priority: 2
version: 3
delegate: antigravity-fae08324@macbookpro
labels: []
dependencies: []
parent_id: is-01m9vgyrzbkmb1h0mvmcd1spye
hold: null
hold_until: null
review: null
created_at: 2026-12-15T00:17:45.003Z
updated_at: 2026-12-15T00:35:59.883Z
started_at: 2026-12-15T00:18:10.255Z
closed_at: 2026-12-15T00:35:59.883Z
close_reason: "Fixed in commit 9db27d5f529e2b871d59a4835628287532927597 on PR #36; CI run 49430111777 passed 6/6; marked disposition replies posted (#issuecomment-7718874998, #issuecomment-7718876600, #issuecomment-7718878032)."
resolution: null
duplicate_of: null
---
PR #36 Review B (Medium): https://github.com/jlevy/simple-modern-uv/pull/36#pullrequestreview-6341415984 (template/.github/workflows/ci.yml:25, publish.yml:16, template/Makefile:13-14, skills/simple-modern-uv/references/faq.md:91-92). Rely on uv.toml selected via UV_CONFIG_FILE as single source of truth so stricter exclude-newer settings are never silently downgraded.
