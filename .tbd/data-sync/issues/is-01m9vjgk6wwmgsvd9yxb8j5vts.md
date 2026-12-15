---
type: is
id: is-01m9vjgk6wwmgsvd9yxb8j5vts
title: "PR #37 A5: Packaging and wheel smoke-test never run in ci.yml"
kind: bug
status: closed
priority: 2
version: 3
delegate: antigravity-19c6adc4@macbookpro
labels: []
dependencies: []
parent_id: is-01m9vjfhnjav4asg15k81t07p4
hold: null
hold_until: null
review: null
created_at: 2026-12-15T00:44:19.547Z
updated_at: 2026-12-15T01:17:16.396Z
started_at: 2026-12-15T00:49:30.578Z
closed_at: 2026-12-15T01:17:16.396Z
close_reason: Fixed in commit 58f340983e4500b66fc8fd88f550fe5d041f84b1; verified by local negative probes + 3-variant renders and green GitHub CI run 49436472038 (6/6).
resolution: null
duplicate_of: null
---
Severity: Medium. PR #37 Review A (https://github.com/jlevy/simple-modern-uv/pull/37#pullrequestreview-6341271011). Location: template/.github/workflows/ci.yml, publish.yml. Add locked build + isolated wheel smoke-test verification to ci.yml.
