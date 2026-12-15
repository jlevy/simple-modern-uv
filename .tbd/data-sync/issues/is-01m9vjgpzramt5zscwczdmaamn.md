---
type: is
id: is-01m9vjgpzramt5zscwczdmaamn
title: "PR #37 A7: BasedPyright ignore-comment rules default to warning not error"
kind: bug
status: closed
priority: 3
version: 3
delegate: antigravity-19c6adc4@macbookpro
labels: []
dependencies: []
parent_id: is-01m9vjfhnjav4asg15k81t07p4
hold: null
hold_until: null
review: null
created_at: 2026-12-15T00:44:23.415Z
updated_at: 2026-12-15T01:17:16.522Z
started_at: 2026-12-15T00:49:35.898Z
closed_at: 2026-12-15T01:17:16.522Z
close_reason: Fixed in commit 58f340983e4500b66fc8fd88f550fe5d041f84b1; verified by local negative probes + 3-variant renders and green GitHub CI run 49436472038 (6/6).
resolution: null
duplicate_of: null
---
Severity: Low. PR #37 Review A (https://github.com/jlevy/simple-modern-uv/pull/37#pullrequestreview-6341271011). Location: template/pyproject.toml.jinja:163-185. Explicitly set reportIgnoreCommentWithoutRule and reportUnnecessaryTypeIgnoreComment to error.
