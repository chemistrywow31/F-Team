# LLM Operations Runbook — F-Team Factory Mechanisms

> **Audience**: coding and coordinator agents (Claude Code, Codex, Antigravity, Grok CLI, Orca workers) and the humans who supervise them.
> **Setup first**: follow [`AGENT-README.md`](../AGENT-README.md), or run the [`factory-setup-doctor`](../skills/factory-setup-doctor/SKILL.md) skill (install -> doctor -> smoke test). This runbook is what you do *after* `f-verify` reports `0 FAIL`.
> **Standalone vs. paired**: every mechanism works with `F-Team` alone (`f-*` CLIs). When [`tracking-task` (`tt`)](PAIRING-WITH-TRACKING-TASK.md) is installed, use the `tt-*` command in the right-hand column instead.

| # | Mechanism | Standalone (`F-Team`) | Paired (`tracking-task`) | Enforced by |
|---|---|---|---|---|
| 1 | Shared decision memory | `f-decide` | `tt-mem`, `tt-mcp` | SessionStart reminder + guardrail rule 3 |
| 2 | Anti-drop task tracking | `f-task-sync` | `tt-sync`, live board | SessionStart backlog reminder + rule 1 |
| 3 | Full `tt-*` operations | — | `tt-sync` / `tt-sense` / `tt-sre` / `tt-mem` / `tt-mail` / `tt-mcp` | §3 command map |
| 4 | Dynamic model selection | §4 routing table | `tt-track model` / `tt-track quota` | Guardrail rule 5 |
| 5 | 40% context handoff | active contract + `f-task-sync update --next` | same contract + `tt-sync update --next` | UserPromptSubmit / PostToolUse hook + rule 4 |
| 6 | Slicing and relay | `--after` chains in `f-task-sync` | `--after` chains + `tt-sense` auto-relay | Rule 1 |
| 7 | Multi-agent dispatch and review | 6-role bot roster, `ship-review` (`f-ship-preflight`), gates | + `tt-mail`, `tt-sre` | Rule 6, bot `SOUL.md` |
| 8 | Factory guardrails | `f-guard-safety.py`, `f-hooks`, `f-verify` | same | PreToolUse hook + rules 7–9 |

Guardrail rules are the managed block in [`templates/pattern-b/RUNNER-GUARDRAILS.md`](../templates/pattern-b/RUNNER-GUARDRAILS.md) that `f-hooks install` places in every runner's global rules file. Hook wiring per runner: [`06-harness-hooks.md`](06-harness-hooks.md).

---

## 1. Shared Decision Memory (query before you ask)

```bash
f-decide match --project <project> --topic "<decision question>"            # counts the hit by default
f-decide match --project <project> --topic "<question>" --no-record-hit     # dry-run / inspection
f-decide put --scope <project|*> --category <architecture|workflow|ui|ops|product|security_redline> \
  --action <AUTO_DECIDE|DECIDE_AND_NOTIFY|MUST_ASK> --title "<title>" --rule "<rule>" --keywords "<csv>"
f-decide supersede <old_id> --rule "<new rule>"
f-decide list --active-only [--scope <project>]                             # what is already decided
f-decide stale --days 90                                                    # quarterly audit of unreviewed policies
f-decide touch <id>                                                         # confirm a policy is still valid today
```

| Outcome | What you do |
|---|---|
| `AUTO_DECIDE` | Act, cite the policy in one line |
| `DECIDE_AND_NOTIFY` | Act, send the Owner a one-line notice |
| `MUST_ASK` / `NO_MATCH_OR_CONFLICT` | Stop and send one conversational, full-context Decision Card (5 self-contained blocks, zero bare internal IDs/SHAs/jargon — full standard & Bad vs. Good example in [`skills/task-loop/SKILL.md`](../skills/task-loop/SKILL.md#2-decision-before-ask-loop-0-token-decision-brain)); write the answer back with `put` or `supersede` |

- A clear primary match increments `hit_count` and `last_hit_at` automatically (30-second same-query dedupe).
- Store reusable rules only. PR status, task IDs and commit SHAs belong in the task tracker.
- Paired: `tt-mem match "<question>" --project <project> [--category <cat>] [--no-record-hit] --json`, `tt-mem put --scope <global|project:<p>> --topic "<topic>" --authority <auto_decide|decide_and_notify|must_ask> ...`, `tt-mem supersede <old_id> --decision "<rule>"`, or the same through the MCP tools `mem_match` / `mem_put`.
- **Paired tracker state sync (`tt-sync`)**: whenever a session pauses for the Owner, keep `tt` state in sync instead of leaving the task in `running`:
  - Needs Owner decision (`MUST_ASK` / Decision Card) -> `tt-sync update <id> decision --question "<plain question>" --option "Option A::<trade-offs>" --option "Option B::<trade-offs>"` (appears in Needs Approval).
  - Finished and waiting on Owner trial/review or external reply/schedule -> `tt-sync update <id> waiting --wait-for "<reason>" --note "<summary>"` (releases the project slot so `project_busy` does not block ready tasks).
  - Actively executing -> `running` only while an agent/worker is actively working.
  - After the Owner answers in chat, leave `decision` via `tt-sync update <id> <running|waiting|done>`: `tt` automatically retires any unanswered `open` decision card.

## 2. Anti-Drop Task Tracking (7 stations)

```text
dispatch (triage, assign) -> spec -> dev -> test -> review -> deploy (sre, ship) -> done
```

```bash
f-task-sync board <project>                                   # always first
f-task-sync add <project> "<title>" --stage dispatch --complexity <C0|C1|C2|C3> [--note "<detail>"]
f-task-sync add <project> "PR-2: <title>" --after <pr1_id>     # queued as waiting until pr1 closes
f-task-sync update <id> dev --runner <agent> --next "<next exact step>"
f-task-sync update <id> review --pr <N> --sha <head_sha>
f-task-sync update <id> waiting --wait-for "<reason>" --next "<unblock condition>"
f-task-sync update <id> done --sha <merge_sha>                 # auto-relays tasks waiting on <id>
f-task-sync show <id>                                          # task + appended notes
f-task-sync reconcile [--dry-run]                              # close tasks whose PR already merged; relays their waiting children
f-task-sync archive-stale --older-than-hours 24 --dry-run      # preview closing open tasks untouched for 24h (always dry-run first)
```

### Update in place — never duplicate (mandatory)

> **When more requirements arrive for the same topic and the task has not started (`waiting` / `ready` / `todo`), edit that task with `update` in place. Do not create a second task with `add`.**

```bash
f-task-sync update <id> --append-note "<added requirement>"    # state omitted = current state kept
f-task-sync update <id> --title "<clearer title>" --append-note "<why it changed>"
```

- Omitting the state is a pure edit: no stage change, no relay, no wake.
- `--append-note` accumulates; it never replaces earlier notes, including the one given to `add --note`. `--title` replaces the title.
- Use `add` only for a genuinely separate deliverable, and link it with `--after` when it depends on the first.
- Already `running` or in `review`? Append the note too, then tell the owner of that task; split a new slice only if the scope no longer fits the frozen contract.

Paired (`tt-sync update`): the same three capabilities — `--title`, `--append-note`, and an optional state that preserves the current state without a transition or wake. Check your installed version once:

```bash
tt-sync update --help | grep -q -- '--append-note' && echo "in-place update supported"
tt-sync update <id> --append-note "<added requirement>"                    # supported versions
tt-sync update <id> <current_state> --note "<added requirement>" --no-wake   # older versions
```

## 3. `tt-*` Command Map (paired mode)

| Area | Commands |
|---|---|
| Backlog | `tt-sync board [project] [--json] [--all]` · `tt-sync add <project> "<title>" [--stage] [--complexity] [--state] [--priority 0-3] [--contract] [--after] [--next] [--note] [--no-wake]` · `tt-sync update <id> [state] [--title] [--append-note] [--stage] [--pr] [--sha] [--runner] [--question] [--reason] [--option] [--recommend] [--fallback] [--after] [--wait-for] [--next] [--note] [--no-wake]` |
| Split and onboarding (upgraded `tt` only — probe with `tt onboard --help`) | `tt-sync split <parent_id> "<child title>" "<child title>" [--chain\|--parallel] [--parent-state waiting\|running\|closed]` · `tt onboard install [--harness auto\|all\|<csv>] [--dry-run]` (heartbeat hooks, Hub MCP, rules block; merges, never overwrites) · `tt onboard doctor [--strict] [--json]` · `tt onboard rules` |
| Maintenance | `tt-sync reconcile [--dry-run]` · `tt-sync archive-stale --older-than-hours 24 [--dry-run]` · `tt-sync pipelines list\|validate\|apply` |
| Sensing | `tt-sense --dry-run --no-nudge --json` (read-only pulse) · `tt-sense` (scheduled run) |
| Merge and cleanup | `tt-verify-merge <repo> <merge_sha> [--ref origin/main] [--no-fetch]` · `tt-gc <repo> --pr <N> [--dry-run]` · `tt-gc <repo> --all-merged --dry-run` |
| SRE dispatch | `tt-sre dispatch <project> "<summary>" --task-id <id> --sha <merge_sha> [--dry-run]` · `tt-sre start\|update\|block\|done <id>` |
| Memory and mail | `tt-mem put\|match\|search\|list\|supersede\|stale\|export-summary` · `tt-mail send\|inbox\|claim\|ack\|reply\|status\|flush-offline` |
| MCP and hub | `tt-mcp` (9 tools: `mem_match`, `mem_search`, `mem_put`, `mem_list`, `mail_send`, `mail_inbox`, `mail_claim`, `mail_ack`, `sense_status`) · `tt-hub-mcp` · `tt-hubd` · `tt-hub-sync status\|push\|pull\|sync` · `tt-hub-webhook-pusher` |
| Board and core | `tt-serve --port 8764` · `tt-track <subcommand>` · `tt-hook-ping.sh --runtime <r> --event <session_start\|tool_use\|stop>` |

When both installers are used, run `tt onboard install` first and `f-hooks install` after it (or simply re-run `f-hooks install`): F-Team then stops forwarding the heartbeat because the tracker's own hook already sends it. `f-hooks verify` reports `WARN` ("heartbeat is sent twice") until you do.

`tt-track` is the tracker's low-level registry with many more subcommands than F-Team workflows need; only `quota` and `model` are used here, and the full reference lives in `tracking-task/docs/LLM-TT-OPERATIONS.md`. Upgraded versions also expose `tt doctor` as a shortcut for `tt onboard doctor`.

Most of these are also reachable as `tt <subcommand>` (for example `tt sync board`, `tt mem match`). Operate the tracker only through these CLIs or MCP tools; never write its SQLite tables directly.

## 4. Dynamic Model Selection (complexity × task type × quota)

Pick the tier from the task, not from habit. Tiers are generic: map them to the models your runners offer.

| Task type | C0 | C1 | C2 | C3 |
|---|---|---|---|---|
| Intake, triage, routing, status notes | fast · `low` | fast · `low` | standard · `low` | standard · `medium` |
| Spec, contract, slicing | — | standard · `medium` | high · `medium` | highest · `high` |
| Implementation, tests | fast · `low` | standard · `medium` | high · `medium/high` | highest · `high` |
| Independent review | none | same tier as builder or higher · `low/medium` | high · `medium/high` | highest · `high` + Architect final gate |
| Mechanical bulk edits, log reading | fast · `low` | fast · `low` | standard · `low` | standard · `medium` |
| Deterministic checks (lint, merge verify, sensing) | 0-token CLI | 0-token CLI | 0-token CLI | 0-token CLI |

Quota fallback order when a runner or tier is exhausted:

1. **Same tier, different runner** in an isolated read-only session (reviews and C3 always take this path).
2. **Same model, lower effort** — building C0/C1 only; never for review, never for C3.
3. **Park the task**: `update <id> waiting --wait-for "quota reset <time>" --next "<resume step>"` and move to the next ready task.

When quota is tight or unknown, shed optional background inference, non-essential schedules, and parallel multi-attempt runs first — set `FTEAM_BG_DISTILL=0` to disable background distillation (distinct from `FTEAM_MEMORY_DISTILL_NUDGE=0`, which only silences the handoff prompt) and use existing switches rather than assuming cross-provider live cost metering or automatic load-shedding; if remaining capacity cannot cover required work, explicitly park the task in `waiting`.

**Independent review is never downgraded**: never review with a weaker tier than the builder, and never silently downgrade. Use `xhigh` effort only when a task is stuck after normal effort. Paired: record and read quota and per-task model plans with `tt-track quota set <harness> --state <ok|low|exhausted|unknown> --until <time>`, `tt-track quota check`, `tt-track model show <id>` and `tt-track model set <id> <spec|dev|ship> --harness <h> --model <m> --effort <e>`.

## 5. 40% Context Handoff

1. Freeze scope in a contract of at most 60 lines at `${FTEAM_ACTIVE_DIR:-~/.local/share/f-team/active}/<project>/<slug>.md` ([template](../templates/pattern-b/active/CONTRACT-TEMPLATE.md)).
2. After a safe stopping point, open a fresh session with a short handoff whenever you switch to an unrelated topic, hand off (the next runner does not need prior verbose output), or approach ~40% context — a session-window indicator unrelated to subscription quota; the lifecycle hook only reminds (on runners exposing transcript usage: Claude Code, and Codex when hook input carries the transcript path; elsewhere follow guardrail rule 4) and never resets the chat automatically. Commit to the feature branch and update only the tail `Handoff State` of the existing contract (keep <=60 lines; never create a second handoff file or weekly digest) — `Last Runner`, `Branch / Head SHA`, `Checks Run`, `NOT_RUN`, `Next Exact Step`, `Blocker` — recording results and unverified (`NOT_RUN`) status in place.
3. Point the tracker to the contract and next exact step only, e.g. `f-task-sync update T1 --contract "active/demo/export.md" --next "只核對跨日日期"` (paired: `tt-sync update` with the same flags; the example assumes both sides share one workspace root — in practice pass a path resolvable by both sides).
   Keep long specs, verified results, and unverified status in the contract; append only short in-place notes (`--append-note`) and never paste full specs or test logs into `--note` / `--append-note`.
4. The next session reads only `AGENTS.md` + `docs/CODEMAP.md` + the contract + `git log -n 5`. When the contract and Git disagree, Git wins.

At handoff and task close, use [`memory-distill`](../skills/memory-distill/SKILL.md) for durable, verified decisions and lessons. The first handoff reminder includes one prompt unless `FTEAM_MEMORY_DISTILL_NUDGE=0`. Preview recent transcripts with `f-memory-distill --dry-run`.

Post-conversation background distillation runs automatically in two stages unless `FTEAM_BG_DISTILL=0`: Stage 1 (`SessionEnd` on Claude Code, debounced `Stop` across runners) filters human turns with 0 tokens and enqueues only sanitized candidates; Stage 2 (`f-memory-distill-bg drain`) acquires an exclusive lock, refines via the configured LLM backend (`FTEAM_DISTILL_LLM_CMD` or PATH CLI auto-detection), validates every item through a programmatic safety gate, safely merges non-conflicting policies and optional `MEMORY.md` facts, and parks conflicts or `security_redline` proposals in `pending-conflicts.jsonl` (`0600`). Inspect pipeline health with `f-memory-distill-bg status` and review or resolve parked items with `f-memory-distill-bg conflicts` (`--resolve <id>`, `--clear-resolved`).

Tune with `FTEAM_HANDOFF_PCT` in `~/.config/f-team/config.env`.

The percentage is measured against the session's context window, resolved in this order:

1. `FTEAM_CONTEXT_WINDOW` (tokens, e.g. `500000`, `500k`, `1m`) — one size for every session.
2. The window the runner reports in its transcript (Codex does).
3. `FTEAM_MODEL_WINDOWS="<model-id pattern>=<tokens>,..."` — per model; `*` is the only wildcard, first match wins.
4. A model id that carries the `[1m]` marker.
5. Otherwise 200,000 — raised to 1,000,000 for the rest of the session once it is seen holding more than that (now, earlier, or just before a compaction).

Claude-format transcripts do not record the window, so an unconfigured extended-context session is measured against 200,000 until it grows past it. The reminder then says `of an assumed 200,000-token window` and names the setting to pin: add the model to `FTEAM_MODEL_WINDOWS` to stop the early reminders.

## 6. Slicing and Relay (no dropped ball between phases)

- Default to sequential vertical PR slices. Register all slices up front and chain them: `add ... --after <previous_id>`. Queued slices sit in `waiting` and become `ready` automatically when their prerequisite closes — by `update <id> done`, by `reconcile` (PR merged) or by `archive-stale`; each of those prints the woken ids as `"relayed"`, and a slice is woken once. A slice woken because its prerequisite was archived says so in its next action: confirm it is still needed before starting.
- Parallelise only disjoint modules: lock a `File Ownership Matrix` in the contract, fan out 2–3 isolated worktrees, then run one read-only verifier.
- After each merge: `f-verify-merge` -> `f-gc` -> `update <id> done --sha <merge_sha>` -> start the slice that was just relayed. Do not wait for a prompt.
- **Lean scripting & repeat-fix habit**: on a second identical correction, eliminate the root cause first (fix the error source, add a failing check, or add one line to an existing skill if judgment is still required); only on a third repetition of a deterministic operation (fixed input, rules, and output) evaluate an existing command or small script, recording which manual step it replaces and when to retire/remove it.
- **Honest script failures**: when a script fails, report the failure with the reproducible input; never silently re-run an LLM to patch around it or claim success.

## 7. Multi-Agent Dispatch, Review and SRE

| Step | Who | How |
|---|---|---|
| Single entry and triage | `bot:dispatcher` | Registers every request, routes it, never writes code |
| Delivery | `bot:<project>-lead` + workers | Orca workers or your runner's own subagent fan-out, each in an isolated worktree |
| Independent review | a non-author, read-only session | The [`ship-review`](../skills/ship-review/SKILL.md) skill on any runner: `f-ship-preflight --pr <N>` first, then the tiered review and `VERDICT`. Claude Code `/ship` is optional for GitHub PRs; no-push repos use `f-ship-preflight --local-only` (tool-level offline: disables git network and blocks direct `gh` inside the preflight tool itself without OS-sandboxing repo scripts; confidential or untrusted repos still need external read-only and network isolation) or a local read-only session |
| C3 final gate | `bot:architect` | Same head SHA as the review and CI |
| Major new UI | `bot:ui-director` | Real browser, zero console errors |
| Cross-host deploy | `bot:sre` | `templates/sre-webhook/` (standalone) or `tt-sre dispatch` (paired): read-only preflight -> `block` -> Owner approval -> execute |

Roster and routing: [`templates/orca-bots/ROSTER-MANIFEST.md`](../templates/orca-bots/ROSTER-MANIFEST.md).

Anomalies never get parked silently (after three failed hypotheses, report):

```bash
f-notify send --source <project> --key <stable-key> --severity warn --title "<summary>" --body "<evidence>"   # 30-minute cooldown per key
f-notify unread [--json]          # dispatcher inbox
f-notify ack <id>                 # or: f-notify ack --all
f-notify status                   # inbox path, total and unread counts
```

## 8. Factory Guardrails

| Guardrail | Mechanism | Check |
|---|---|---|
| Pattern B public/private split | Portable `AGENTS.md` in Git; machine paths in `~/.config/f-team/LOCAL-FACTORY-POINTER.md` | `guardrails_<runner>` |
| Public-repo sanitization | `tests/test_oss_sanitization.py` (+ private terms via `FTEAM_AUDIT_TERMS_FILE`), `gitleaks detect --no-git --source . --redact`, `f-pre-commit` secret guard | CI |
| Protected repo roots | `FTEAM_PROTECTED_ROOTS` + `f-guard-safety.py` | `protected_roots_hygiene`, `hook_exec_<runner>` |
| Safety red lines | `f-guard-safety.py` PreToolUse hook + declarative rules | `safety_guard_smoke`, `hooks_<runner>` |
| Workstation doctor | `f-verify` (read-only, `--strict`, `--json`), `f-hooks verify`; repair decision tree in the [`factory-setup-doctor`](../skills/factory-setup-doctor/SKILL.md) skill | exit code |

Paired repos can also run `tracking-task/scripts/audit-public` for an offline publication audit of that repository.

## Hard Do-Nots

1. Never `add` a duplicate task for a topic that already has an unstarted task — `update` it in place.
2. Never ask the Owner before running the decision lookup.
3. Never close a task before `f-verify-merge` (or `tt-verify-merge`) confirms the merge.
4. Never run `git worktree prune`, `git gc --prune` or `git reflog expire`; use `f-gc` / `tt-gc`.
5. Never put secrets, tokens or confidential data into tasks, decisions, mail or Git.
