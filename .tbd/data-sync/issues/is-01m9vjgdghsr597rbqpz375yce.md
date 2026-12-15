---
type: is
id: is-01m9vjgdghsr597rbqpz375yce
title: "PR #37 A2: Release build job never verifies distribution version matches tag_name"
kind: bug
status: closed
priority: 1
version: 3
delegate: antigravity-19c6adc4@macbookpro
labels: []
dependencies: []
parent_id: is-01m9vjfhnjav4asg15k81t07p4
hold: null
hold_until: null
review: null
created_at: 2026-12-15T00:44:13.705Z
updated_at: 2026-12-15T01:17:16.267Z
started_at: 2026-12-15T00:49:22.847Z
closed_at: 2026-12-15T01:17:16.267Z
close_reason: Fixed in commit 58f340983e4500b66fc8fd88f550fe5d041f84b1; verified by local negative probes + 3-variant renders and green GitHub CI run 49436472038 (6/6).
resolution: null
duplicate_of: null
---
Severity: High. PR #37 Review A (https://github.com/jlevy/simple-modern-uv/pull/37#pullrequestreview-6341271011). Location: template/.github/workflows/{% if publish_to_pypi %}publish.yml{% endif %}:111-140. Assert 1 .whl + 1 .tar.gz, verify both metadata versions match RELEASE_TAG, and check importlib.metadata.version + console_scripts entry points.
