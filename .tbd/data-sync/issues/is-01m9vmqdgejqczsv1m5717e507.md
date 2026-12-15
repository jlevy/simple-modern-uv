---
type: is
id: is-01m9vmqdgejqczsv1m5717e507
title: "PR #38 C1: Fix contradictory UV_CONFIG_FILE invariant in publish validator and harden publish-preflight"
kind: bug
status: closed
priority: 0
version: 2
labels: []
dependencies: []
parent_id: is-01m9vmpkgpbh6ebwzxw9ttek3y
review: null
created_at: 2026-12-15T01:23:00.228Z
updated_at: 2026-12-15T01:45:32.693Z
closed_at: 2026-12-15T01:45:32.693Z
close_reason: "Fixed in ab760dbf91afb45781333ff134b154062ac57c89 on PR #38; verified by make check (46/46 unittest, Ruff E,F,W,I,B,UP, BasedPyright 4/4 files 0 errors/0 warnings) and GitHub Actions run 49440621223 (11/11 passing)"
resolution: null
duplicate_of: null
---
Severity: Blocker. Review C: https://github.com/jlevy/simple-modern-uv/pull/38#pullrequestreview-6341598481. Locations: .github/scripts/check_workflows.py:243-248,328-337; .github/workflows/ci.yml:232-265.
