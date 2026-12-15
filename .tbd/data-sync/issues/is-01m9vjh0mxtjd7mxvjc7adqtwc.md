---
type: is
id: is-01m9vjh0mxtjd7mxvjc7adqtwc
title: "PR #37 B3: release published triggers PyPI upload without PEP 440 pre-release consistency check"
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
created_at: 2026-12-15T00:44:33.270Z
updated_at: 2026-12-15T01:17:16.701Z
started_at: 2026-12-15T00:49:48.131Z
closed_at: 2026-12-15T01:17:16.701Z
close_reason: Fixed in commit 58f340983e4500b66fc8fd88f550fe5d041f84b1; verified by local negative probes + 3-variant renders and green GitHub CI run 49436472038 (6/6).
resolution: null
duplicate_of: null
---
Severity: Medium. PR #37 Review B (https://github.com/jlevy/simple-modern-uv/pull/37#pullrequestreview-6341520886). Location: template/.github/workflows/{% if publish_to_pypi %}publish.yml{% endif %}:7-8, publishing.md.jinja. Fail if RELEASE_PRERELEASE mismatches Version(version).is_prerelease and document in publishing.md.jinja.
