---
project: <repo-name>
slug: <feature-slug>
complexity: C1 # C0 | C1 | C2 | C3
task_id: ""
owner_role: "Project-Lead"
updated_at: "YYYY-MM-DD HH:MM"
---

# Goal (Owner intent in 2–3 lines)
- ...

# Scope Fence (Prevent scope drift & over-engineering)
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
- [ ] PR-1 (`C1`): <goal> | branch: `-` | pr: `-` | sha: `-` | task_id: `-`
- [ ] PR-2 (`C2`): <goal> | branch: `-` | pr: `-` | sha: `-` | task_id: `-`

# File Ownership Matrix (Fill only when parallelizing disjoint modules)
- `worker-1` (`<tier>`): `<path glob 1>` — <ownership>
- `worker-2` (`<tier>`): `<path glob 2>` — <ownership>
- `verifier` (`<light/medium>`): read-only checks (CI + smoke + browser check, HIGH-only block)

# Decisions Locked (Already approved by Owner — do not re-ask)
- YYYY-MM-DD: ...

# Handoff State (Cross-runner & 40% Context Handoff SSOT)
- **Last Runner**: `claude-code | antigravity | grok-cli | codex | orca`
- **Branch / Head SHA**: `-`
- **Checks Run**: `-`
- **NOT_RUN**: `-`
- **Next Exact Step**: `-`
- **Blocker**: `none`
