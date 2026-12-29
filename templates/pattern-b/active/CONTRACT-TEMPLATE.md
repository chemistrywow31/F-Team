---
project: <repo-name>
slug: <feature-slug>
stage: spec # dispatch | spec | dev | test | review | deploy | done
complexity: C1 # C0 | C1 | C2 | C3
task_id: ""
owner_role: "Project-Lead"
updated_at: "YYYY-MM-DD HH:MM"
---

# Goal (Owner intent in 2–3 lines)
- ...
- **Success Signal (Optional)**: <who can complete what, and how to observe it>
- **Before / After (Optional)**: Fill only when claiming faster/fewer/cheaper improvement under the same conditions (mark `unmeasured` if no baseline exists).

# Scope Fence (Prevent drift & over-engineering)
- **In Scope**:
  - ...
- **Out of Scope (Explicitly NOT doing)**:
  - ...

# Invariants & Red Lines (Must never break)
- ...

# Core Acceptance Flows (Main flows + high-risk failure paths only)
1. ...
2. ...

# Ordered PR Slices (Sequential vertical slices by default)
- [ ] PR-1 (`C1`): <goal> | branch: `-` | pr: `-` | head_sha: `-` | merge_sha: `-` | task_id: `-`
- [ ] PR-2 (`C2`): <goal> | branch: `-` | pr: `-` | head_sha: `-` | merge_sha: `-` | task_id: `-`

# File Ownership Matrix (Fill ONLY when parallelizing disjoint modules)
- `worker-1` (`<tier>`): `<path glob 1>` — <ownership>
- `worker-2` (`<tier>`): `<path glob 2>` — <ownership>
- `verifier` (`read-only`): CI + smoke + browser check (`HIGH`-only block)

# Decisions Locked (`f-decide` citations & Owner approvals — do not re-ask)
- YYYY-MM-DD: <policy citation or Owner decision>

# Handoff State (Cross-runner & 40% Context Handoff SSOT)
- **Last Runner**: `claude-code | codex | antigravity | grok-cli | orca`
- **Branch / Head SHA**: `-`
- **Checks Run**: `-`
- **NOT_RUN**: `-`
- **Next Exact Step**: `-`
- **Blocker**: `none`
