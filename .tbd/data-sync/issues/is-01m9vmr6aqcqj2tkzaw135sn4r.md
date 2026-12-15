---
type: is
id: is-01m9vmr6aqcqj2tkzaw135sn4r
title: "PR #38 A10: Enforce UV_VERSION/UV_CHECKSUM parity across workflows and artifact upload/download contract"
kind: task
status: closed
priority: 3
version: 2
labels: []
dependencies: []
parent_id: is-01m9vmpkgpbh6ebwzxw9ttek3y
review: null
created_at: 2026-12-15T01:23:25.654Z
updated_at: 2026-12-15T01:45:32.927Z
closed_at: 2026-12-15T01:45:32.927Z
close_reason: "Fixed in ab760dbf91afb45781333ff134b154062ac57c89 on PR #38; verified by make check (46/46 unittest, Ruff E,F,W,I,B,UP, BasedPyright 4/4 files 0 errors/0 warnings) and GitHub Actions run 49440621223 (11/11 passing)"
resolution: null
duplicate_of: null
---
Severity: Suggestion. Review A: https://github.com/jlevy/simple-modern-uv/pull/38#pullrequestreview-6341227379. Locations: .github/scripts/check_workflows.py, test_ci_scripts.py, .github/workflows/ci.yml.
