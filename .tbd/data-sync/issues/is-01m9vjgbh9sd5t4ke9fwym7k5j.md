---
type: is
id: is-01m9vjgbh9sd5t4ke9fwym7k5j
title: "PR #37 A1: Workflow-level UV_CONFIG_FILE breaks checkout-free publish job"
kind: bug
status: closed
priority: 0
version: 3
delegate: antigravity-19c6adc4@macbookpro
labels: []
dependencies: []
parent_id: is-01m9vjfhnjav4asg15k81t07p4
hold: null
hold_until: null
review: null
created_at: 2026-12-15T00:44:11.688Z
updated_at: 2026-12-15T01:17:16.243Z
started_at: 2026-12-15T00:49:20.546Z
closed_at: 2026-12-15T01:17:16.243Z
close_reason: Fixed in commit 58f340983e4500b66fc8fd88f550fe5d041f84b1; verified by local negative probes + 3-variant renders and green GitHub CI run 49436472038 (6/6).
resolution: null
duplicate_of: null
---
Severity: Blocker. PR #37 Review A (https://github.com/jlevy/simple-modern-uv/pull/37#pullrequestreview-6341271011). Location: template/.github/workflows/{% if publish_to_pypi %}publish.yml{% endif %}:26,154-188. Move UV_CONFIG_FILE to validate/build jobs and set UV_NO_CONFIG=1 on publish.
