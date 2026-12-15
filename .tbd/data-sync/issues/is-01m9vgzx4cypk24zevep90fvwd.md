---
type: is
id: is-01m9vgzx4cypk24zevep90fvwd
title: "PR #36 B1: Revert skills@1.9.1 to skills@1.5.18 to avoid tar@7.5.24 OSV advisories"
kind: bug
status: closed
priority: 1
version: 3
delegate: antigravity-fae08324@macbookpro
labels: []
dependencies: []
parent_id: is-01m9vgyrzbkmb1h0mvmcd1spye
hold: null
hold_until: null
review: null
created_at: 2026-12-15T00:17:44.075Z
updated_at: 2026-12-15T00:35:59.673Z
started_at: 2026-12-15T00:18:09.356Z
closed_at: 2026-12-15T00:35:59.673Z
close_reason: "Fixed in commit 9db27d5f529e2b871d59a4835628287532927597 on PR #36; CI run 49430111777 passed 6/6; marked disposition replies posted (#issuecomment-7718874998, #issuecomment-7718876600, #issuecomment-7718878032)."
resolution: null
duplicate_of: null
---
PR #36 Review B (High): https://github.com/jlevy/simple-modern-uv/pull/36#pullrequestreview-6341415984 (README.md:32-34). skills@1.9.1 pulls in tar@7.5.24 with 22 OSV advisories. Revert to skills@1.5.18 (0 advisories across 2 pkgs, Node >=18).
