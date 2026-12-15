---
name: task-loop
description: F-Team Software Factory execution loop across Claude Code, Antigravity, Grok Build CLI, Codex, and Orca workers. Enforces anti-drop backlog check (f-task-sync), frozen scope contracts, Codemap-First & Reuse-First craft, C0-C3 complexity-tiered testing and review, sequential vertical PR slicing, and post-merge branch/worktree cleanup.
---

# F-Team Software Factory Task Loop

Use this loop for all feature development and maintenance across **Orca / Antigravity**, **Claude Code**, **Grok Build CLI**, and **Codex**.

## 1. Anti-Drop Intake & Check
- Before dispatching or starting work, run `f-task-sync board <project>` to inspect all remaining open tasks so nothing assigned by the Owner is dropped.
- When given multiple tasks at once, immediately register each one with:
  ```bash
  f-task-sync add <project> "<title>" --complexity <C0|C1|C2|C3> --runner <runner>
  ```

## 2. Scope Lock & Engineering Craft
- **Codemap First**: Before grepping blindly, read `docs/CODEMAP.md` (<=160 lines; generate or refresh via `f-codemap . --write` when modules or shared helpers change) to locate entrypoints and reusable helpers in one pass.
- **Reuse First (Search-Before-Write)**: Before writing a new helper, service, or UI component, check `docs/CODEMAP.md` and adjacent shared modules to reuse or extend existing code. Follow the **Rule of Three** (keep 1–2 occurrences simple; extract shared abstractions on the 3rd repetition or for critical invariants).
- **Maintainability Bar**: Keep functions focused with typed boundaries, separate pure business logic from I/O (HTTP/DB/FS), never silently swallow errors, keep schemas/enums SSOT, and remove dead code left behind by refactors.
- **Scope Freeze**: Read the actual repository code first. If requirements are genuinely ambiguous, run 1–2 concise rounds of `grill-me` (high-risk trade-offs only). Freeze a <=60-line contract at `${FTEAM_ACTIVE_DIR:-~/.local/share/f-team/active}/<project>/<slug>.md` using `templates/active-contract.template.md`:
  - `goal`, `in_scope`, `out_of_scope`, `invariants`, `acceptance_flows`, `pr_slices`, `file_ownership`, `decisions_locked`, `handoff_state`.
- Any runner switching sessions or approaching **40% context usage** updates this same contract file so the next runner resumes with zero lost state.

## 3. Complexity Index (C0–C3) — Governs Testing, Review & Effort

| Tier | Objective Criteria (any match upgrades) | Testing (L2 + L3) | Review (L5) | Effort |
|---|---|---|---|---|
| **C0 Trivial** | Docs/comments/copy/tiny CSS, <=30 LOC & <=2 files, no logic/interface/config change | L2 CI green + author self-check | No independent review / Architect / UI Director; CI green -> merge | `low/medium` |
| **C1 Small** | Scoped bug fix or small UI/API tweak in existing module, <=200 LOC & <=5 files, no schema/auth/cross-service | L2 CI + affected happy-path smoke + 1 regression test for bug fix (single browser check if UI) | 1 lightweight independent review (`HIGH`-only block, checks contract); no Architect / UI Director -> merge | `medium` |
| **C2 Medium** | Multi-file feature (>200 LOC or >5 files), new UI page/flow, new API endpoint, no underlying arch/high-risk data | L2 CI + happy path + critical failure paths + real browser check for new UI (0 console errors) | Standard independent review (`HIGH`-only block); add `UI-Director` ONLY for major new page/redesign; no Architect unless escalated | `medium` (review `high`) |
| **C3 Large / High-Risk** | DB schema/migration, auth/PII/security/payments, cross-system contract, core engine refactor, CI/hooks/deploy/packaging | L2 CI + full core flows + high-risk/idempotency/security tests + explicit `NOT_RUN` | Independent review + **`Architect` final gate** (+ Owner approval gate for prod switch / packaging / irreversible ops) | `high` (`xhigh` only if stuck) |

- Review verdicts are strictly **`SHIP | NEEDS_WORK | BLOCKED`**. Block merge **ONLY on `HIGH` findings**, failed required checks, or dishonest tests; report `MED`/`LOW` items as non-blocking `ADVISORY` notes.

## 4. Autonomous Commander Execution & 3-Stage Auto-Lint
- **Commander orchestration**: The Project Lead (Flow A) or Architect (Flow B & C3) drives scoping, slicing, verification, and cleanup without requiring manual slash commands on every step:
  - **C0 / C1 / overlapping-file C2**: Default to sequential vertical PR slices via a single worker (eliminates O(N^2) rebase churn and protects single-account token budgets).
  - **Multi-module C2 / C3 with disjoint file boundaries**: Lock a mutually exclusive `File Ownership Matrix` in the active contract before fanning out parallel isolated worktree workers (up to 2–3 tracks), then dispatch a read-only Verifier worker (CI + core smoke + browser check). Bounce `HIGH` defects back to builders (max 2 fix loops) before merging.
- **Built-in 3-stage L2 Auto-Lint (0 tokens)**:
  1. `f-pre-commit` (symlinked at `.git/hooks/pre-commit`, runs automatically on every commit across all worktrees).
  2. `f-check <dir>` before opening any PR (full stack lint + typecheck).
  3. `.github/workflows/ci.yml` on GitHub Actions as the final clean-room L2 gate.
- **Slice transition write-back (1 command per step)**:
  - Start: `f-task-sync update <id> running --runner <runner>`
  - Open PR: `f-task-sync update <id> review --pr <N> --sha <head>`
  - After squash merge (`gh pr merge --squash --delete-branch`):
    1. `f-verify-merge <repo> <merge_sha>`
    2. `f-gc <repo> --pr <N>`
    3. `f-task-sync update <id> done --sha <merge_sha>`
    4. Update the active contract and immediately proceed to the next PR slice unless blocked by a red-line decision.

## 5. Escalation & Anomaly Reporting
- Never silently drop a failure or park in silence after 3 failed hypotheses.
- Report operational blockers or anomalies to the Assistant hub via:
  ```bash
  f-notify send --source <project> --key <stable-key> --severity warn --title "<summary>" --body "<evidence>"
  ```
