---
type: is
id: is-01m9vgzyy5fq9xwv68h2kpws0f
title: "PR #36 A2 / Stack #40 A7: Update template/docs/development.md.jinja supply-chain policy and uv audit"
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
created_at: 2026-12-15T00:17:45.923Z
updated_at: 2026-12-15T00:35:59.951Z
started_at: 2026-12-15T00:18:11.044Z
closed_at: 2026-12-15T00:35:59.951Z
close_reason: "Fixed in commit 9db27d5f529e2b871d59a4835628287532927597 on PR #36; CI run 49430111777 passed 6/6; marked disposition replies posted (#issuecomment-7718874998, #issuecomment-7718876600, #issuecomment-7718878032)."
resolution: null
duplicate_of: null
---
PR #36 Review A (Medium): https://github.com/jlevy/simple-modern-uv/pull/36#pullrequestreview-6341234329 and cross-filed Stack #40 PR #39 A7 (Medium): https://github.com/jlevy/simple-modern-uv/pull/36#issuecomment-7717905031 (template/docs/development.md.jinja:95-114). Replace global UV_EXCLUDE_NEWER=0 days with package-scoped exclude-newer-package (distinguishing timestamped third-party exceptions from standing first-party = false exemptions) and document uv audit with --config-file uv.toml.
