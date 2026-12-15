---
type: is
id: is-01m9vjgrg4tr8vn7q7t7sk1nbe
title: "PR #37 A8: Document credential/workflow compromise recovery in publishing.md.jinja"
kind: task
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
created_at: 2026-12-15T00:44:24.959Z
updated_at: 2026-12-15T01:17:16.546Z
started_at: 2026-12-15T00:49:38.149Z
closed_at: 2026-12-15T01:17:16.546Z
close_reason: Fixed in commit 58f340983e4500b66fc8fd88f550fe5d041f84b1; verified by local negative probes + 3-variant renders and green GitHub CI run 49436472038 (6/6).
resolution: null
duplicate_of: null
---
Severity: Suggestion. PR #37 Review A (https://github.com/jlevy/simple-modern-uv/pull/37#pullrequestreview-6341271011). Location: template/docs/{% if publish_to_pypi %}publishing.md{% endif %}.jinja:169-185. Add compromise recovery bullet to ## Recovery.
