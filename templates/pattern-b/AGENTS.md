# AGENTS.md — <PROJECT> Development & Verification Standard (Pattern B)

> Portable repository SSOT for all AI agents and human contributors (Claude Code, Codex, Antigravity, Grok CLI, Orca workers). `CLAUDE.md` imports this file via `@AGENTS.md`.
> Keep this file <=120 lines and 100% free of personal paths, private bot names, tokens, or internal hostnames.

## 1. Stack & Local Commands
- **Stack**: `<auto | python | node | go | godot | mixed>`
- **Architecture Map (Read First)**: `docs/CODEMAP.md` (refresh via `f-codemap . --write`, verify via `f-codemap . --check` on module add/delete/rename; keep <=160 lines)
- **Pre-PR L2 Quality Gate (0-token)**: `f-check .`
- **Core Test Suite**: `<replace with project unit/smoke test command>`

## 2. Engineering Craft & Workspace Hygiene
- **Codemap First & Reuse First**: Read `docs/CODEMAP.md` before scanning the repo; reuse or extend existing helpers before writing new ones (Rule of Three; zero speculative abstractions).
- **Clean Modularity**: Separate pure business logic from I/O (HTTP/DB/FS); explicit error handling (never empty `except: pass`); single source of truth for schemas/enums; Boy Scout dead-code cleanup.
- **Root Hygiene**: Work in isolated child worktrees (`$HOME/workspaces/<PROJECT>/`); put scratch files in `$HOME/.cache/factory-tmp/<task>/`; never pollute protected parent roots.
- **Backlog First, Update In Place**: Run `f-task-sync board <PROJECT>` before starting. When appending requirements to an unstarted/queued task (`waiting`/`ready`/`todo`) on the same topic, prefer `f-task-sync update <id> --append-note "..."` in place (paired: `tt-sync update`) rather than creating a duplicate task via `add`; chain dependent slices with `--after <id>`.
- **Decision-Before-Ask**: Run `f-decide match --project <PROJECT> --topic "<question>"` before asking the human Owner. Cite `AUTO_DECIDE` in 1 line; escalate `MUST_ASK`/conflicts with 1 conversational, full-context Decision Card (5 self-contained blocks, zero bare internal IDs/SHAs/jargon; see `skills/task-loop/SKILL.md` §2).

## 3. Complexity Index (C0–C3) & PR Review Gate
Classify every change before editing (any matching criterion upgrades tier):

| Tier | Objective Criteria | Testing (L2 + L3) | Review Gate (L5) & Effort |
|---|---|---|---|
| **C0 Trivial** | Docs/copy/tiny CSS, <=30 LOC & <=2 files, no logic/config change | L2 CI green + author self-check | None required; CI green -> squash merge (`low/medium`) |
| **C1 Small** | Scoped fix/tweak, <=200 LOC & <=5 files, no schema/auth/security | L2 CI + happy path + bug regression test (browser check if UI) | 1 lightweight independent review (`HIGH`-only block; `/ship` `low/medium`) |
| **C2 Medium** | Multi-file feature (>200 LOC or >5 files), new page/API | L2 CI + happy + failure paths (+ real browser 0 console errors if UI) | Independent review (`HIGH`-only block; `/ship` `medium/high`); add `UI-Director` ONLY for major new page/redesign |
| **C3 High-Risk** | DB schema/migration, auth/PII/payments, security hooks, CI/deploy/packaging | L2 CI + full core + security/idempotency tests + honest `NOT_RUN` | Independent review (`/ship` `high`) + **`Architect` final gate** (+ Owner gate for prod/irreversible ops) |

- **Verdict**: Strictly `SHIP | NEEDS_WORK | BLOCKED`. Block ONLY on `HIGH` defects, failed checks, or leak violations; report `MED`/`LOW` as `ADVISORY`.
- **Reviewer Policy**: Never downgrade reviewer model below builder tier. Routine GitHub PRs use the cross-runner `ship-review` skill (0-token `f-ship-preflight` first) or Claude Code `/ship`; **no-push / local-only / confidential repos MUST use `ship-review --local-only`, local read-only `/code-review` or an isolated read-only session (NEVER remote push/PR)**; on quota limits, fall back to another high-tier runner (Codex / Antigravity / Grok) in an isolated read-only session.
- **Model Selection**: Match model tier and effort to complexity × task type; on quota limits switch runner at the same tier, lower effort only for C0/C1 implementation, otherwise park the task as `waiting`. Never downgrade silently.
- **Honest Verification**: Never claim a check passed without running it in this session; mark skipped checks explicitly as `NOT_RUN`.

## 4. Same-SHA Direct Squash Merge & Closure Loop
When the **same `head SHA`** has Independent Review `SHIP` + applicable C3/UI gate + CI green:
1. `gh pr merge <N> --squash --delete-branch`
2. `f-verify-merge . <merge_sha> --require-clean`
3. `f-gc . --pr <N>`
4. `f-task-sync update <id> done --sha <merge_sha>` (or `deploy` if handing off to `SRE`)
5. Update `${FTEAM_ACTIVE_DIR:-~/.local/share/f-team/active}/<PROJECT>/<slug>.md` (also flush at **40% context**) and immediately start the next PR slice.

## 5. Safety Red Lines (Hard-Blocked Without Explicit Owner Approval)
- Reading/logging `.env`, `webhook.env`, `*.pem`, `*.key`, `credentials.json`, or `secrets/`
- `git push --force` / `-f` / `--force-with-lease`, direct push to `main`/`master`
- `git worktree prune`, `git gc --prune`, `git reflog expire`, `curl|sh`
- Bypassing safety checks via environment variables
