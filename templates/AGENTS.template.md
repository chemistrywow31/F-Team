# {{PROJECT_NAME}} — Development & Verification Standard (F-Team)

> Single source of truth for all AI agents and contributors (`CLAUDE.md` imports this file via `@AGENTS.md`).

## 1. Stack & Local Commands
- Stack: `{{STACK}}`
- Pre-PR lint / typecheck: `f-check .`
- Core smoke test (happy path + high-risk failures): `<replace with project test command>`
- Refresh architecture map (when adding/moving modules): `f-codemap . --write`

## 2. Engineering Craft & Complexity Index (C0–C3)
- **Codemap First & Reuse First**: Read `docs/CODEMAP.md` before scanning the repo; reuse existing modules/helpers before writing new ones (Rule of Three; zero speculative abstractions).
- **Maintainability**: Keep functions focused with typed boundaries, separate pure business logic from I/O, never swallow errors silently, and delete dead code on refactor.
- **Honest Verification**: Never claim a check passed without running it in this session; report skipped checks explicitly as `NOT_RUN`.
- **Complexity Tiers** (Verdict: `SHIP | NEEDS_WORK | BLOCKED`, `HIGH`-only blocking):
  - **C0 Trivial** (<=30 LOC, <=2 files, docs/copy/CSS): L2 CI green -> merge.
  - **C1 Small** (<=200 LOC, <=5 files, scoped fix/tweak): L2 CI + affected smoke (+ regression test for bug fix) + lightweight independent review -> merge.
  - **C2 Medium** (multi-file feature, new UI page/API): L2 CI + main & failure paths (+ real browser check if UI) + independent review (add `UI-Director` only for major new page/redesign).
  - **C3 High-Risk** (schema/migration, auth/PII/security/payments, core refactor, CI/deploy): L2 CI + full core & security/idempotency tests + independent review + `Architect` gate (+ Owner approval on prod/irreversible ops).

## 3. Collaboration, Safety & Workspace Hygiene
- Check remaining tasks with `f-task-sync board {{PROJECT_NAME}}` before starting; update progress via `f-task-sync update`.
- Flush handoff state to `${FTEAM_ACTIVE_DIR:-~/.local/share/f-team/active}/{{PROJECT_NAME}}/<slug>.md` when switching runners or reaching **40% context**.
- Never write scratch files or ad-hoc worktrees into protected parent roots; keep temp artifacts in `~/.cache/f-team-tmp/<task>/`.
- Hard-blocked without explicit Owner approval: reading `.env`/`*.pem`/`secrets/`, `git push --force`, direct push to `main`/`master`, `git worktree prune`, `git gc --prune`, `git reflog expire`.
- After squash merge, run `f-verify-merge` and `f-gc` immediately.
