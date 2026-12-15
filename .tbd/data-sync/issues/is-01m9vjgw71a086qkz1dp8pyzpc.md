---
type: is
id: is-01m9vjgw71a086qkz1dp8pyzpc
title: "PR #37 B1: Wheel smoke test live-resolves unlocked PyPI deps with write access to dist/"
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
created_at: 2026-12-15T00:44:28.765Z
updated_at: 2026-12-15T01:17:16.633Z
started_at: 2026-12-15T00:49:43.506Z
closed_at: 2026-12-15T01:17:16.633Z
close_reason: Fixed in commit 58f340983e4500b66fc8fd88f550fe5d041f84b1; verified by local negative probes + 3-variant renders and green GitHub CI run 49436472038 (6/6).
resolution: null
duplicate_of: null
---
Severity: High. PR #37 Review B (https://github.com/jlevy/simple-modern-uv/pull/37#pullrequestreview-6341520886). Location: template/.github/workflows/{% if publish_to_pypi %}publish.yml{% endif %}:111-140. Hash dist/* before smoke test, export locked hashed runtime deps, install --require-hashes --no-deps and wheel --no-deps in RUNNER_TEMP venv, verify hashes unchanged.
