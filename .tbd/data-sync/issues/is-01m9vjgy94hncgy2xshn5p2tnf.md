---
type: is
id: is-01m9vjgy94hncgy2xshn5p2tnf
title: "PR #37 B2: Cross-job artifact handoff lacks digest/file-set enforcement and --clear"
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
created_at: 2026-12-15T00:44:30.876Z
updated_at: 2026-12-15T01:17:16.662Z
started_at: 2026-12-15T00:49:45.520Z
closed_at: 2026-12-15T01:17:16.662Z
close_reason: Fixed in commit 58f340983e4500b66fc8fd88f550fe5d041f84b1; verified by local negative probes + 3-variant renders and green GitHub CI run 49436472038 (6/6).
resolution: null
duplicate_of: null
---
Severity: Medium. PR #37 Review B (https://github.com/jlevy/simple-modern-uv/pull/37#pullrequestreview-6341520886). Location: template/.github/workflows/{% if publish_to_pypi %}publish.yml{% endif %}:108-110,141-152,166-184. Use --clear, pass artifact-id and dist-sha256 outputs from build to publish, download via artifact-ids, assert exactly 2 files and verify sha256sum -c before publish.
