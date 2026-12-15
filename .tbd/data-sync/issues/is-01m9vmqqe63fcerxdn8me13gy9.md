---
type: is
id: is-01m9vmqqe63fcerxdn8me13gy9
title: "PR #38 B3: Reject job/step env overrides of uv supply-chain vars and add workflow-level UV_EXCLUDE_NEWER to repo ci.yml"
kind: bug
status: closed
priority: 2
version: 2
labels: []
dependencies: []
parent_id: is-01m9vmpkgpbh6ebwzxw9ttek3y
review: null
created_at: 2026-12-15T01:23:10.389Z
updated_at: 2026-12-15T01:45:32.818Z
closed_at: 2026-12-15T01:45:32.818Z
close_reason: "Fixed in ab760dbf91afb45781333ff134b154062ac57c89 on PR #38; verified by make check (46/46 unittest, Ruff E,F,W,I,B,UP, BasedPyright 4/4 files 0 errors/0 warnings) and GitHub Actions run 49440621223 (11/11 passing)"
resolution: null
duplicate_of: null
---
Severity: Medium. Review B: https://github.com/jlevy/simple-modern-uv/pull/38#pullrequestreview-6341390615. Locations: .github/scripts/check_workflows.py, .github/workflows/ci.yml.
