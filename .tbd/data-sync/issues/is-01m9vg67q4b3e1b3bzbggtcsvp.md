---
type: is
id: is-01m9vg67q4b3e1b3bzbggtcsvp
title: "Confirm 7 named tbd policy grants in AGENTS.md before merging PR #35"
kind: task
status: closed
priority: 1
version: 2
labels: []
dependencies: []
parent_id: is-01m9ttzhgta9m6yr378bbr0r1j
review: null
created_at: 2026-12-15T00:03:42.946Z
updated_at: 2026-12-15T02:10:25.098Z
closed_at: 2026-12-15T02:10:25.098Z
close_reason: "User confirmed all 7 recommended tbd policy grants in AGENTS.md (github-workflows: granted, github-editing: granted, github-merge: confirm-session, github-stacked-prs: granted, subagents: granted, pr-review-requirements: standard, decisions: tentative; pr-delivery and linear unanswered) in session on 2026-12-15."
resolution: null
duplicate_of: null
---
Tracks PR #35 finding **A1 (High)** from [Review A](https://github.com/jlevy/simple-modern-uv/pull/35#pullrequestreview-6341210108) (and cross-referenced by [Review B](https://github.com/jlevy/simple-modern-uv/pull/35#pullrequestreview-6341348445)).

- **Location:** `AGENTS.md:39-58`
- **Reason deferred:** Although the user asked to follow all recommended `tbd` grants, the merge gate in `tbd guidelines agent-policy-grants` and `tbd shortcut review-and-merge-prs` requires explicit user confirmation naming each changed policy and value before merging PR #35 promotes them onto `main` as standing consent.
- **Policies to confirm by name before merge:**
  - `github-workflows`: unanswered → `granted`
  - `github-editing`: unanswered → `granted`
  - `github-merge`: unanswered → `confirm-session`
  - `github-stacked-prs`: unanswered → `granted`
  - `subagents`: unanswered → `granted`
  - `pr-review-requirements`: unanswered → `standard`
  - `decisions`: unanswered → `tentative`
  - *(Unchanged / left unanswered: `linear` → effective `not-granted`; `pr-delivery` → effective `ask`.)*
- **Waits on:** Explicit named user confirmation of all 7 policy pairs (or requested adjustments) before merging PR #35.
