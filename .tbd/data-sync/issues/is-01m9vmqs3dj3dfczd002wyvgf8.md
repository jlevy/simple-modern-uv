---
type: is
id: is-01m9vmqs3dj3dfczd002wyvgf8
title: "PR #38 B5: Reject tar-slip roots, path normalization tricks, DIRTYPE/FIFO members, and duplicate entries in check_sdist.py"
kind: bug
status: closed
priority: 2
version: 2
labels: []
dependencies: []
parent_id: is-01m9vmpkgpbh6ebwzxw9ttek3y
review: null
created_at: 2026-12-15T01:23:12.086Z
updated_at: 2026-12-15T01:45:32.835Z
closed_at: 2026-12-15T01:45:32.835Z
close_reason: "Fixed in ab760dbf91afb45781333ff134b154062ac57c89 on PR #38; verified by make check (46/46 unittest, Ruff E,F,W,I,B,UP, BasedPyright 4/4 files 0 errors/0 warnings) and GitHub Actions run 49440621223 (11/11 passing)"
resolution: null
duplicate_of: null
---
Severity: Medium. Review B: https://github.com/jlevy/simple-modern-uv/pull/38#pullrequestreview-6341390615. Location: .github/scripts/check_sdist.py.
