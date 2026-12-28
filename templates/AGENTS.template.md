# {{PROJECT_NAME}} — Development & Verification Standard (F-Team / Pattern B)

> Portable single source of truth for all AI agents and contributors (`CLAUDE.md` imports this file via `@AGENTS.md`).
> Keep <=120 lines and 100% free of personal paths, internal bot names, or secrets.

## 1. Stack & Local Commands
- Stack: `{{STACK}}`
- Architecture map (read first; refresh on module add/delete/rename): `docs/CODEMAP.md` (`f-codemap . --write` & `f-codemap . --check`, <=160 lines)
- Pre-PR L2 lint / typecheck: `f-check .`
- Core smoke test (happy path + high-risk failures): `<replace with project test command>`

## 2. Engineering Craft & Decision-Before-Ask
- **Codemap First & Reuse First**: Read `docs/CODEMAP.md` before scanning the repo; reuse existing modules/helpers before writing new ones (Rule of Three; zero speculative abstractions).
- **Maintainability**: Keep functions focused with typed boundaries, separate pure business logic from I/O, never swallow errors silently, keep schemas/enums SSOT, and delete dead code on refactor.
- **Decision-Before-Ask**: Run `f-decide match --project {{PROJECT_NAME}} --topic "<question>"` before asking the Owner. Cite `AUTO_DECIDE` in 1 line; escalate `MUST_ASK`/conflicts via a conversational, full-context Decision Card (5 self-contained blocks, zero bare internal IDs/SHAs/jargon; see `skills/task-loop/SKILL.md` §2).
- **Honest Verification**: Never claim a check passed without running it in this session; report skipped checks explicitly as `NOT_RUN`.

## 3. Complexity Index (C0–C3) & PR Review Policy
- **C0 Trivial** (<=30 LOC, <=2 files, docs/copy/CSS): L2 CI green -> squash merge (`low/medium`).
- **C1 Small** (<=200 LOC, <=5 files, scoped fix/tweak): L2 CI + affected smoke (+ regression test for bug fix) + lightweight independent review (`/ship` `low/medium`) -> merge.
- **C2 Medium** (multi-file feature, new UI page/API): L2 CI + main & failure paths (+ real browser 0 console errors if UI) + independent review (`/ship` `medium/high`; add `UI-Director` only for major new page/redesign).
- **C3 High-Risk** (schema/migration, auth/PII/security/payments, core refactor, CI/deploy): L2 CI + full core & security/idempotency tests + independent review (`/ship` `high`) + `Architect` final gate (+ Owner approval on prod/irreversible ops).
- **Verdict**: Strictly `SHIP | NEEDS_WORK | BLOCKED` (`HIGH`-only blocking; `MED`/`LOW` are `ADVISORY`). Never downgrade reviewer below builder tier; match model tier and effort to complexity × task type, and on quota limits switch runner at the same tier instead of silently downgrading. Review entry on any runner: the `ship-review` skill (0-token `f-ship-preflight` first; `/ship` optional on Claude Code). Local-only/confidential repos MUST use `ship-review --local-only` or local read-only `/code-review` (NEVER remote push/PR); quota limits fall back to another high-tier runner in an isolated read-only session.

## 4. Same-SHA Squash Merge, Safety & Workspace Hygiene
- Check remaining tasks with `f-task-sync board {{PROJECT_NAME}}` before starting; update stages (`dispatch -> spec -> dev -> test -> review -> deploy -> done`) via `f-task-sync update`.
- **Update in place, never duplicate**: when appending requirements to an unstarted/queued task (`waiting`/`ready`/`todo`) on the same topic, prefer `f-task-sync update <id> --append-note "..."` in place (paired: `tt-sync update`) rather than creating a duplicate task via `add`; chain dependent slices with `--after <id>`.
- Flush handoff state to `${FTEAM_ACTIVE_DIR:-~/.local/share/f-team/active}/{{PROJECT_NAME}}/<slug>.md` when switching runners or reaching **40% context**.
- Never write scratch files or ad-hoc worktrees into protected parent roots; keep temp artifacts in `$HOME/.cache/factory-tmp/<task>/`.
- Hard-blocked without explicit Owner approval: reading `.env`/`webhook.env`/`*.pem`/`*.key`/`secrets/`, `git push --force`, direct push to `main`/`master`, `git worktree prune`, `git gc --prune`, `git reflog expire`, `curl|sh`.
- Same-SHA merge loop: once the **same `head SHA`** has Review `SHIP` + applicable final gate + CI green -> `gh pr merge --squash --delete-branch` -> `f-verify-merge` -> `f-gc` -> `f-task-sync update <id> done --sha <merge_sha>`.
