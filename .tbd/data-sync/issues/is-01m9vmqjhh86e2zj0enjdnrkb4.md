---
type: is
id: is-01m9vmqjhh86e2zj0enjdnrkb4
title: "PR #38 A2: Eliminate render-test cache key mismatch and 3.12 leg save-race"
kind: bug
status: closed
priority: 2
version: 2
labels: []
dependencies: []
parent_id: is-01m9vmpkgpbh6ebwzxw9ttek3y
review: null
created_at: 2026-12-15T01:23:05.388Z
updated_at: 2026-12-15T01:45:32.775Z
closed_at: 2026-12-15T01:45:32.775Z
close_reason: "Fixed in ab760dbf91afb45781333ff134b154062ac57c89 on PR #38; verified by make check (46/46 unittest, Ruff E,F,W,I,B,UP, BasedPyright 4/4 files 0 errors/0 warnings) and GitHub Actions run 49440621223 (11/11 passing)"
resolution: null
duplicate_of: null
---
Severity: Medium. Review A: https://github.com/jlevy/simple-modern-uv/pull/38#pullrequestreview-6341227379. Location: .github/workflows/ci.yml:107-115.
