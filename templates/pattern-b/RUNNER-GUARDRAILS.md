<!-- F-TEAM:GUARDRAILS:BEGIN v1 (managed by `f-hooks install`; edit outside this block) -->
## F-Team Factory Guardrails (apply in every session, with or without lifecycle hooks)

These rules are the hook-equivalent guardrails for every runner. Runners with native lifecycle hooks
also get them enforced or re-injected automatically; rule-only runners MUST follow them from this file.

1. **Backlog first (anti-drop)**: before starting, run `f-task-sync board <project>` (paired: `tt-sync board <project>`). Register every new request immediately with `add`; chain serial PR slices with `--after <parent_id>`.
2. **Update in place, never duplicate**: when more requirements arrive for the same topic and the task has not started (`waiting` / `ready` / `todo`), edit that task with `f-task-sync update <id> --append-note "<added requirement>"` (or `--title "<new title>"`; paired: `tt-sync update`). Omitting the state keeps the current state. Do not create a second task with `add`.
3. **Decision-Before-Ask**: run `f-decide match --project <project> --topic "<question>"` (paired: `tt-mem match`) before asking the Owner. `AUTO_DECIDE` -> act and cite in 1 line; `DECIDE_AND_NOTIFY` -> act and notify in 1 line; `MUST_ASK` / no match -> one 4-line plain-language Decision Card, then write the answer back with `f-decide put` (or `supersede`).
4. **40% context handoff**: at about 40% context usage (or when switching runners) commit work to the feature branch, flush `Handoff State` into the active contract `${FTEAM_ACTIVE_DIR:-~/.local/share/f-team/active}/<project>/<slug>.md` (<=60 lines), update the task `--next "<next exact step>"`, and continue in a fresh session.
5. **Complexity and model routing**: classify C0–C3 before editing. Use a fast/standard tier at `low/medium` effort for C0–C1, a high-reasoning tier at `medium/high` for C2, and the highest tier at `high` for C3 and all reviews. Never review with a weaker tier than the builder; on quota limits switch to another high-tier runner in an isolated read-only session instead of downgrading.
6. **Independent review and same-SHA merge**: C1+ needs a non-author review (`SHIP | NEEDS_WORK | BLOCKED`, `HIGH`-only block); C3 adds the Architect final gate; major new UI adds the UI-Director gate. Merge only when review, gates and CI are green on the same head SHA, then `f-verify-merge` -> `f-gc` -> close the task.
7. **Protected roots and scratch**: never create stray files, scratch dirs or manual worktrees at the top level of `FTEAM_PROTECTED_ROOTS`; work in isolated worktrees under `FTEAM_WORKTREE_ROOT` and keep scratch in `FTEAM_TMP_DIR`.
8. **Safety red lines (need explicit Owner approval)**: reading `.env` / `webhook.env` / `*.pem` / `*.key` / `secrets/`, force-push, direct push to `main` / `master`, `git worktree prune`, `git gc --prune`, `git reflog expire`, `curl | sh`. Never bypass a safety guard through environment variables.
9. **Public-repo hygiene**: never commit personal paths, private project/bot names, hostnames, tokens or keys; run the repo sanitization test and `gitleaks` before pushing.
<!-- F-TEAM:GUARDRAILS:END -->
