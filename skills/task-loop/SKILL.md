---
name: task-loop
description: F-Team Software Factory execution loop across Claude Code, Codex, Antigravity, Grok CLI, and Orca workers. Enforces 7-stage pipeline separation, Decision-Before-Ask (f-decide), anti-drop backlog (f-task-sync), frozen scope contracts, Codemap-First & Reuse-First craft, C0-C3 complexity-tiered testing and review (cross-runner ship-review skill), Same-SHA direct squash merge, post-merge cleanup, and event-driven SRE handoff.
---

# F-Team Software Factory Task Loop

Use this loop for all feature development, maintenance, and release execution across **Orca**, **Claude Code**, **Codex**, **Antigravity**, and **Grok CLI**.

## 1. Pipeline Blueprint & Role Separation (Default 7-Stage Software Preset)
**Default Software Blueprint (Default Preset — NOT a hardcoded limit)**:
```text
dispatch (aliases: triage, assign) -> spec -> dev -> test -> review -> deploy (aliases: sre, ship) -> done
```
> **Running a non-software or custom workflow (content/video, research analysis, marketing, ops, or a 3–8 stage software variant)?** The 7-stage software pipeline above is simply the out-of-the-box Default Preset. Run [`pipeline-builder`](../pipeline-builder/SKILL.md) (5-question interview) to generate your custom **3–8 stage** dynamic pipeline (`sensing.worktree_roles = false`, `sensing.pr_ci = false` for non-software workflows) while keeping the exact same anti-drop tracking, Decision Brain, model tiering, and tiered review discipline.

- **Update in place, never duplicate**: When appending requirements to an unstarted/queued task (`waiting`/`ready`/`todo`) on the same topic, prefer `f-task-sync update <id> --append-note "<requirement>" [--title "<title>"]` in place (state omitted = current state kept, no spurious transition) rather than creating a duplicate task via `add`. Paired with `tt`: prefer `tt-sync update` in-place rather than `tt-sync add`.
- **Chief Dispatcher (`dispatch`)**: Anti-drop intake (`f-task-sync add <project> "<title>" --stage dispatch --complexity <C0-C3>`), backlog check (`f-task-sync board`), anomaly triage (`f-notify unread`), and routing. **NEVER writes code or breaks down engineering subtasks.**
- **Project Commander (`spec -> dev -> test -> review -> done`)**: Owns scoping, contracts, slicing, testing, review coordination, same-SHA squash merge, and cleanup.
- **Deployment & Ops SRE (`deploy`)**: 0-token idle, event-woken; read-only checks auto-complete; high-risk production mutations MUST run read-only Preflight -> `block` awaiting Owner approval -> execute & verify.

## 2. Decision-Before-Ask Loop (0-Token Decision Brain)
Before asking the human Owner ANY question, ALWAYS run a 0-token policy lookup first (standalone `f-decide` hard-evaluates `security_redline` rules first; paired `tt-mem` weighted scoring does not guarantee a `must_ask` red line outranks every higher-scoring rule):
```bash
f-decide match --project <project> --topic "<decision question>"        # standalone
tt-mem match "<decision question>" --project <project> --json           # paired with tt
```
- **Mandatory precondition before acting (`AUTO_DECIDE` or `DECIDE_AND_NOTIFY`)**: Especially in paired `tt-mem`, verify no applicable red line, policy `exceptions`, safety hook, or human-approval gate overrides the match; if a red line or approval-requiring exception applies, stop and ask the Owner instead of acting.
- **`AUTO_DECIDE`**: After passing the precondition above, execute and cite the standing policy in 1 line.
- **`DECIDE_AND_NOTIFY`**: After passing the precondition above, execute and send the Owner a concise 1-line heads-up.
- **`MUST_ASK` or `NO_MATCH_OR_CONFLICT`**: Pause and send **1 conversational, full-context Decision Card** following the standard below.
- Matching a clear primary policy automatically increments `hit_count` and `last_hit_at` (with a 30s identical-query dedupe guard); pass `--no-record-hit` for dry-run/test inspection (`--record-hit` is kept for backward compatibility).
- Periodically audit standing policies for staleness (`f-decide stale --days 90`).
- **Store selection (standalone vs. paired)**: Use `f-decide` in standalone mode and `tt-mem` for daily work when paired with `tt` (see [`docs/LLM-OPERATIONS.md`](../../docs/LLM-OPERATIONS.md#1-shared-decision-memory-query-before-you-ask)); the two stores stay separate with no automatic sync or dual-write.
- **Match-before-write & reusable rules only**: Always `match` before writing (`put` / `supersede` in the active store). Save only Owner-confirmed reusable preferences or policies—never store one-off progress or unconfirmed guesses.
- **Chinese queries & post-save verification**: In standalone `f-decide`, always pass concrete `--keywords` for Chinese policies, and re-run `match` with the real phrasing after saving to confirm it hits.

### Paired Tracker State Sync (When Paired with `tt`)
In any session (including plain chat without a bot wrapper), never leave a task stuck in `running` once you pause and hand the ball to the Owner. Keep the tracker state aligned with who is acting right now:

| Situation | Target State | Paired Command (`tt-sync`) | Why It Matters |
|---|---|---|---|
| Needs Owner decision to proceed (`MUST_ASK` / Decision Card) | `decision` | `tt-sync update <id> decision --question "<plain question>" --option "Option A::<trade-offs>" --option "Option B::<trade-offs>"` (optional: `--reason`, `--recommend`, `--fallback`) | Surfaces the task in Needs Approval instead of leaving it stuck in `running`. |
| Work finished; waiting on Owner trial/review, external reply, or schedule | `waiting` | `tt-sync update <id> waiting --wait-for "<reason>" --note "<summary>"` | Releases the project's active slot so ready tasks are not blocked by `project_busy`. |
| An agent or worker is genuinely actively executing | `running` | `tt-sync update <id> running` (or an active stage such as `dev`) | Reserves the project slot only for real active work. |

- **Leaving `decision` after the Owner replies in chat**: transition the task out of `decision` via `tt-sync update <id> <running|waiting|done>` (and save any Owner-confirmed standing policy in `tt-mem`; use `f-decide` in standalone mode). Moving a task out of `decision` in `tt` automatically retires any unanswered `open` decision card, so stale cards never linger in Needs Approval.
- **Standalone (`F-Team` without `tt`)**: use `f-task-sync update <id> decision --note "<summary>"`, `f-task-sync update <id> waiting --wait-for "<reason>" --note "<summary>"`, or `f-task-sync update <id> running` (`--question` and `--option` are `tt-sync` flags).

### Human Decision Card Writing Standard (Conversational & Full-Context Decision Prompts)
Whenever an agent pauses for human approval or a decision, write like a **real colleague giving a quick verbal briefing** (e.g., *"While working on X, we just ran into..."*) so a busy Owner can understand the full situation and decide confidently in **15 seconds** — without switching into engineering mode or scrolling back through hours of chat history.

- **Hard Red Lines**:
  - **No compressed engineering memo style**: never write terse bullet-jargon that assumes the reader remembers earlier turns.
  - **No bare internal identifiers as sole references**: never rely on raw task IDs, event/item numbers (e.g., `e8017`), tier codes (`C3`), PR numbers (`PR #4`), gate codes (`R1–R5`), commit SHAs, or internal field codes without plain-language context.
  - **No unexplained acronyms or bare file paths**: translate technical terms into user-facing effects, and explain what a component does instead of dropping a raw path.
- **Mandatory 5 Self-Contained Context Blocks**:
  1. **What this is (Project + Original Goal)**: one natural sentence jogging memory — which project this is and what we originally set out to achieve.
  2. **Where we are, what happened, and real-world impact**: current progress, the concrete blocker or discovery, and tangible impact on real users, live data, speed, or cost (e.g., could it corrupt data, slow things down, or what happens if left unchanged).
  3. **What needs your call right now (one plain question)**: frame the core choice so a non-developer can understand it immediately.
  4. **Real consequences of each option (plain-language trade-offs + recommendation)**: do not just list option titles — spell out what each option does, its upside, its cost or risk, and clearly mark the **Recommended** option and why.
  5. **Scope of this decision**: state whether this call applies only to this task, to this project, or should be saved as a standing policy in the same active store used for lookup per §2 (`f-decide put` / `f-decide supersede <old_id>` standalone; `tt-mem put` / `tt-mem supersede <old_id>` when paired—never write back to `f-decide` when paired and never auto-dual-write), then re-query with `match` to verify.

#### Bad vs. Good Decision Card Example

> **Bad (compressed engineering memo — DO NOT write this):**
> `e8017` (`C3`, `PR #4`, `9a1b2c3`) hit `R1` in `src/orders/store.py`: full-table decrypt on `idx_order_no` breaks p95 SLA.
> Choose: (A) partial col encrypt (Rec) / (B) full-row encrypt. Save policy?

> **Good (conversational & self-contained — 15-second decision):**
> While building the **Online Store** order search so support staff can look up orders in under a second, we hit a privacy trade-off. Basic search works, and we are now protecting customer phone numbers and addresses. Encrypting every full order record breaks database indexing, forcing a full scan that slows lookup from instant to several seconds as orders grow.
>
> **Your call**: Should we encrypt only sensitive customer fields, or encrypt entire order records?
> - **Option A — Encrypt only sensitive fields (Recommended)**: Order lookup stays instant while phone numbers and addresses stay encrypted; order dates and totals remain readable internally.
> - **Option B — Encrypt entire records**: Hides all order columns, but slows search dramatically and requires a separate search index later.
>
> **Scope**: Applies to **Online Store** — reply if you want this saved as a standing policy in the active store (`f-decide put` standalone; `tt-mem put` when paired, never dual-write).

## 3. Scope Lock, Engineering Craft & Root Hygiene (`spec` -> `dev`)
- **Codemap First**: Read `docs/CODEMAP.md` (<=160 lines; refresh via `f-codemap . --write` and verify via `f-codemap . --check` when adding/deleting/renaming modules; spec in [`docs/CODEMAP-SPEC.md`](../../docs/CODEMAP-SPEC.md)) before grepping blindly.
- **Reuse First & Rule of Three**: Check `docs/CODEMAP.md` and adjacent helpers before writing new utilities. Keep 1–2 repetitions simple; extract a shared abstraction on the 3rd repetition or for critical invariants.
- **Clean Craftsmanship & Modularity**: Do not stop at "just works" or quick workarounds—ship clean, clear, solid, zero-hack code with clear responsibilities and long-term maintainability (where highest quality means simple and clean, never speculative abstraction or YAGNI complexity).
  Separate pure business logic from I/O (HTTP/DB/FS); explicit error handling (never empty `except: pass`); SSOT schemas/enums; Boy Scout dead-code cleanup.
- **Subtract Before Adding & Sink Rules to Code**: Delete obsolete code and retired adapters before adding features or refactoring.
  Whenever a prose rule in `AGENTS.md` or a skill can be enforced deterministically by types, lint, tests, or hooks, sink it into code and delete the redundant prose to prevent instruction bloat.
- **Root Hygiene & Pattern B**: Work inside isolated child worktrees (`$HOME/workspaces/<project>/`); place scratch files in `$HOME/.cache/factory-tmp/<task>/`; never pollute `FTEAM_PROTECTED_ROOTS`; never leak machine-local paths/names into Git repos.
- **Restate Before Editing**: For non-trivial, ambiguous, C2/C3, or unknown-root-cause debugging work, read `docs/CODEMAP.md` and the relevant code first, then restate in 2–3 plain sentences the goal, root problem (separating observed facts from the leading hypothesis when debugging), and planned approach before editing any code.
  Align before changing code (in headless mode, record assumptions in the frozen contract); skip this entire restate step on clear, unambiguous C0/C1 edits (including obvious single-spot fixes) to avoid bureaucratic drag.
- **Prove Root Cause Before Editing**: Before fixing a bug, isolate and confirm the exact root cause with direct evidence (reproduction steps, trace output, a failing test, or the exact code path).
  While the root cause is unconfirmed, gather evidence and diagnose only—never guess-edit blindly or mask symptoms with band-aid patches.
- **Scope Freeze**: Inspect actual code first. If ambiguity remains, run 1–2 crisp rounds of `grill-me` and freeze a <=60-line contract ([template](../../templates/pattern-b/active/CONTRACT-TEMPLATE.md)) at `${FTEAM_ACTIVE_DIR:-~/.local/share/f-team/active}/<project>/<slug>.md` with `Goal`, `Scope Fence`, `Invariants`, `Core Acceptance Flows`, `Ordered PR Slices`, `File Ownership Matrix` (only for disjoint parallel tracks), `Decisions Locked`, and `Handoff State`.
- **Cheapest Decision-Changing Evidence**: For costly or high-uncertainty ambiguity, run the cheapest empirical observation that could change or overturn the decision before locking scope—instead of writing a bloated spec.
- **Challenge Your First Draft**: For non-obvious designs, plans, or fixes, do not settle for the first intuitive answer—actively critique blind spots, edge cases, and simpler alternatives, then refine until the solution genuinely holds up before delivering.
  Skip multi-round draft rituals on obvious, unambiguous C0/C1 fixes to keep the fast track lean and avoid over-engineering.
- **Accountable Direct Evidence & 2-Failure Premise Check**: Treat every delivered conclusion, plan, code change, or verdict as one you personally guarantee with direct evidence (actual command output, runtime behavior, `git diff`), never guesses or indirect proxies (`exit 0` alone, cached output, file mtime, or "it compiles").
  Verify unconfirmed details first or explicitly mark them `unknown` / `NOT_RUN`, and when a check fails unexpectedly, verify the observation method itself first.
  After 2 failed fix attempts under the same premise against the same check, stop tweaking in place, challenge the premise, and investigate a different root cause (prefer a minimal fix over a rewrite; if 3 hypotheses fail, preserve state and report via `f-notify` per §6).
- **Pre-Dev Pragmatism & Anti-Overengineering Gate**: Whenever a **C2 or C3** task involves system architecture, data model / storage layout, core refactor, or cross-module planning, BEFORE entering `dev`, run an independent pragmatism & simplicity gate (independent reviewer / second opinion at high-tier model level) against the **5 Red Flags (R1–R5)**:
  - **R1 Performance & Data-Access Suicide Anti-Patterns (Instant Veto)**: e.g., encrypting every row of a SQLite table in a way that breaks indexed lookups and forces full-table scan decryption, or hot-path synchronous blocking.
  - **R2 Over-Defense / Paranoia**: stacking redundant locks, replay ledgers, staging transactions, or multi-layer defensive loops for near-zero-probability speculative threats.
  - **R3 YAGNI Over-Abstraction**: speculative multi-layer frameworks, abstract factories, or overly fragmented wrappers for one concrete use case.
  - **R4 Ops & Operator Friction**: unnecessary always-on daemons, complex state files, or fragile state machines that require manual recovery or make deployment, debugging, and backup harder.
  - **R5 Simplicity Check**: ask whether 30%–50% of the design's complexity can be removed for equal or better real-world results.
  - **Gate Rule**: If any red flag triggers, simplify the plan before writing code (do not enter `dev`); record the gate verdict and any trimmed scope/complexity in the frozen contract.
- **Task close and 40% handoff** — Use [`memory-distill`](../memory-distill/SKILL.md) before closing or switching sessions. Retain only verified durable decisions or lessons, check for a match first and leave progress in the task.
- **40% Context Handoff**: Flush `Handoff State` to the active contract before hitting **40% context usage** or switching runners (the installed lifecycle hook reminds you where the runner exposes usage), then `f-task-sync update <id> --next "<next exact step>"`.

## 4. Complexity Index (C0–C3) & PR Code Review Policy (`test` -> `review`)

| Tier | Objective Criteria (any match upgrades) | Testing (L2 + L3) | Review Gate (L5) | Reasoning Effort |
|---|---|---|---|---|
| **C0 Trivial** | Docs/comments/copy/tiny CSS, <=30 LOC & <=2 files, no logic/interface/config change | L2 CI green + author self-check | None required; CI green -> squash merge | `low/medium` |
| **C1 Small** | Scoped bug fix or small UI/API tweak in existing module, <=200 LOC & <=5 files, no schema/auth/cross-service | L2 CI + affected happy-path smoke + 1 regression test for bug fix (single browser check if UI) | 1 lightweight independent review (`HIGH`-only block; `ship-review`, Claude Code `/ship` optional, `low/medium`) | `low/medium` |
| **C2 Medium** | Multi-file feature (>200 LOC or >5 files), new UI page/flow, new API endpoint, no underlying high-risk data | L2 CI + happy path + critical failure paths + real browser check for new UI (0 console errors) | Standard independent review (`HIGH`-only block; `ship-review`, Claude Code `/ship` optional, `medium/high`); add `UI-Director` ONLY for major new page/redesign | `medium/high` |
| **C3 High-Risk** | DB schema/migration, auth/PII/security/payments, cross-system contract, core refactor, CI/hooks/deploy/packaging | L2 CI + full core flows + security/idempotency tests + explicit `NOT_RUN` | Independent review (`ship-review`, Claude Code `/ship` optional, `high`) + **`Architect` final gate** (+ Owner approval for prod/irreversible ops) | `high` (`xhigh` only if stuck) |

- **Verdict**: Strictly **`SHIP | NEEDS_WORK | BLOCKED`**. Block merge **ONLY on `HIGH` findings**, failed required checks, leak violations, or dishonest tests; report `MED`/`LOW` as non-blocking `ADVISORY`.
- **Reviewer Tier Invariant**: **NEVER downgrade reviewer model below the builder tier.**
- **Dynamic Model Selection**: Pick tier and effort from complexity × task type — intake/routing/bulk edits: fast tier `low`; C1 build: standard `medium`; C2 spec/build/review: high tier `medium/high`; C3: highest tier `high`; lint/merge-verify/sensing: 0-token CLIs. Quota fallback order: same tier on another runner (always for review and C3) -> same model at lower effort (C0/C1 build only) -> park with `f-task-sync update <id> waiting --wait-for "quota reset <time>"`. Never downgrade silently.
- **Review Runner Routing** — the standard cross-runner entry is the [`ship-review`](../ship-review/SKILL.md) skill: 0-token `f-ship-preflight` first, one pinned 40-char `HEAD SHA`, the C1/C2/C3 checklist, then `VERDICT: SHIP | NEEDS_WORK | BLOCKED` and the exact merge commands. Always in an independent, non-author, read-only session.
  - **With a Claude subscription**: Claude Code built-in `/ship` or `ship-review`, effort matched to complexity (`C1: low/medium`, `C2: medium/high`, `C3: high`).
  - **Without a Claude subscription**: run `ship-review` directly on Codex / Antigravity / Grok at the builder's model tier or above — same procedure, zero downgrade.
  - **No-push / local-only / confidential repos**: workflow forbids remote push or PRs — use `ship-review --local-only` (`f-ship-preflight --local-only` enforces tool-level offline isolation with no git network, no `gh`, and no push inside the preflight tool itself without OS-sandboxing repo scripts; confidential or untrusted repos still require external read-only and network isolation) or an isolated local read-only session.
  - Quota limits: fall back to another high-tier runner (Codex / Antigravity / Grok) running `ship-review` in an isolated read-only session.

## 5. 3-Stage 0-Token L2, Same-SHA Direct Squash Merge & Closure Loop
- **3-Stage 0-Token L2**:
  1. `f-pre-commit` (<2s on commit: staged lint, syntax, secret guard, and `f-codemap . --check` on source A/D/R + staged `docs/CODEMAP.md`)
  2. `f-check <dir>` (full stack lint, typecheck, and `f-codemap . --check` before opening PR; set `FTEAM_SKIP_CODEMAP=1` only as an explicit visible opt-out)
  3. `.github/workflows/ci.yml` (clean-room remote CI gate)
- **0-Token Review Preflight**: before any review reasoning, `f-ship-preflight --pr <N>` (or `f-ship-preflight --local-only`) pins the `HEAD SHA`, diff stat, dirty state, secret / personal-path scan, dedicated `codemap` gate (`f-codemap --check --json`, deduped in `f-check`), L2 result and, in remote PR mode, the PR head and CI checks.
- **Auto-Relay Chains**: Queue later slices behind earlier ones with `f-task-sync add <project> "PR-2: <title>" --after <pr1_id>`; closing the parent relays the waiting child automatically.
- **Default Sequential Slicing**: `C0 / C1 / overlapping-file C2` run sequentially; multi-module `C2/C3` with mutually exclusive files lock `File Ownership Matrix` -> 2–3 isolated worktrees -> read-only Verifier (max 2 fix loops on `HIGH` defects).
- **Same-SHA Approval & Direct Squash Merge**: Once the **exact same `head SHA`** has Independent Review `SHIP` + applicable final gate (`Architect` / `UI-Director`) + CI green:
  ```bash
  gh pr merge <N> --squash --match-head-commit <head_sha> --delete-branch
  f-verify-merge <repo> <merge_sha> --require-clean
  f-gc <repo> --pr <N>
  f-task-sync update <id> done --sha <merge_sha>   # or `deploy` if handing off to SRE
  ```
  Local-only repos merge without any remote: `git merge --ff-only <head_sha>` on the local base, then `f-verify-merge <repo> <head_sha> --ref main --no-fetch --require-clean` (full sequence in `ship-review` §5).
- Update the active contract and **immediately advance to the next PR slice** unless blocked by a red-line decision.

## 6. SRE Handoff, Escalation & Anti-Rot
- **Deploy handoff**: Transition task to `deploy` (`f-task-sync update <id> deploy --sha <merge_sha>`). Never mutate production without SRE read-only Preflight -> `block` -> explicit Owner approval.
- **Anomaly reporting**: Never silently drop failures after 3 hypotheses; report via `f-notify send --source <project> --key <stable-key> --severity warn --title "<summary>" --body "<evidence>"`.
- **Anti-Rot**: Changes to background services, hooks/CLIs, runner MCP/rule mounts, non-secret configs, protected roots, or bot routing MUST update Workstation SSOT + bootstrap + read-only verify + backup in the same task and pass `f-verify` (`0 FAIL`). When `f-verify` or `f-hooks verify` reports `WARN` / `FAIL`, run the `factory-setup-doctor` skill (install -> doctor with safe repair -> smoke test) before continuing.
