# AGENTS.md — F-Team Open-Source Software Factory (SSOT)

Portable single source of truth for all AI agents and human contributors working in `F-Team` (Claude Code, Codex, Antigravity, Grok CLI, and Orca workers). `CLAUDE.md` imports this file via `@AGENTS.md`.

## 1. Repository Invariants (Public Open-Source Zero-Leak Red Line)
- **Pattern B zero-leak rule**: NEVER commit personal paths, usernames, private project/org/bot names, tokens, keys, emails, real webhook URLs, or internal hostnames. Parameterize local settings via `FTEAM_*` env vars, `~/.config/f-team/config.env`, or an external `LOCAL-FACTORY-POINTER.md`.
- **Zero third-party Python dependencies**: All Python tools under `bin/` MUST use Python 3 standard library only; all shell scripts MUST be portable POSIX/Bash (`bash -n` clean).
- **Codemap First & Reuse First**: Read `docs/CODEMAP.md` before scanning the repo; refresh with `bin/f-codemap . --write` and verify with `bin/f-codemap . --check` when adding/deleting/renaming modules (keep <=160 lines). Follow Rule of Three; separate pure logic from I/O; remove dead code.
- **Decision-Before-Ask**: Run `f-decide match --project F-Team --topic "<question>"` before escalating ambiguous choices to the Owner; escalate `MUST_ASK`/conflicts via a conversational, full-context Decision Card (5 self-contained blocks, zero bare internal IDs/SHAs/jargon — see [`skills/task-loop/SKILL.md`](skills/task-loop/SKILL.md#2-decision-before-ask-loop-0-token-decision-brain)).
- **Backlog First, Update In Place**: Check `f-task-sync board F-Team` before starting. When appending requirements to an unstarted/queued task (`waiting`/`ready`/`todo`) on the same topic, prefer `f-task-sync update <id> --append-note "..."` in place (paired: `tt-sync update`) rather than creating a duplicate task via `add`.
- **Docs stay aligned**: Any CLI flag, hook target or path change MUST update the docs in the same change; `tests/test_docs_alignment.py` enforces links, documented commands/flags and stale paths.

## 2. Complexity Index (C0–C3) & PR Review Policy
Classify every change before editing (any matching criterion upgrades tier):

| Tier | Criteria | Testing (L2 + L3) | Review Gate (L5) & Effort |
|---|---|---|---|
| **C0 Trivial** | Docs/copy/tiny tweak, <=30 LOC & <=2 files, no logic/config change | CI green + author self-check | None required (`low/medium`) |
| **C1 Small** | Scoped fix/enhancement, <=200 LOC & <=5 files, no hook/schema/security boundary | CI + targeted unittest + bug regression test | 1 lightweight independent review (`/ship` `low/medium`, `HIGH`-only block) |
| **C2 Medium** | Multi-file feature (>200 LOC or >5 files) or new CLI subcommand | CI + main flow + failure path tests | Standard independent review (`/ship` `medium/high`, `HIGH`-only block) |
| **C3 High-Risk** | `f-guard-safety.py`, `f-hooks`, `f-hook-lifecycle`, `f-pre-commit`, `f-gc`, `install.sh`, `f-bootstrap`, `f-verify`, CI, or leak-guard rules | Full unittest + `ruff` + `bash -n` + `gitleaks` + `test_oss_sanitization.py` | Independent review (`/ship` `high`) + `Architect` final gate |

- Verdict is strictly `SHIP | NEEDS_WORK | BLOCKED`. Block ONLY on `HIGH` findings, failing checks, or leak violations; report `MED`/`LOW` as `ADVISORY`. Never downgrade reviewer model below builder tier; on quota limits fall back to another high-tier runner in an isolated read-only session.
- Review entry on every runner: the `ship-review` skill (0-token `f-ship-preflight` first; `f-ship-preflight --local-only` for no-push repos). Claude Code `/ship` is optional where available.
- Never claim a check passed without executing it in this session; explicitly mark unexecuted checks as `NOT_RUN`.

## 3. Verification Commands
```bash
python3 -m unittest discover -s tests -p 'test_*.py' -v
ruff check lib/distill_core.py bin/f-guard-safety.py bin/f-codemap bin/f-gc bin/f-notify bin/f-task-sync bin/f-decide bin/f-memory-distill bin/f-memory-distill-bg bin/f-verify bin/f-hooks bin/f-hook-lifecycle bin/f-ship-preflight templates/sre-webhook/sre-webhook-pusher.py.example templates/sre-webhook/sre-mailbox-enqueue.py.example tests
for f in install.sh bin/f-bootstrap bin/f-pre-commit bin/f-check bin/f-verify-merge bin/f-new-project templates/workstation/backup-workstation.sh.example; do bash -n "$f"; done
./install.sh --dry-run --with-hooks
./bin/f-bootstrap --dry-run --with-skills --init-pointer --init-decisions
gitleaks detect --no-git --source . --redact
```

## 4. Safety, Same-SHA Merge & Git Hygiene
- Hard-blocked without explicit human approval: direct push to `main`/`master`, force-push (`-f`/`--force`/`--force-with-lease`), `git worktree prune`, `git gc --prune`, `git reflog expire`, `curl|sh`, and reading secret files (`.env`, `webhook.env`, `*.pem`, `*.key`, `secrets/`).
- Never grant or bypass safety permissions via environment variables.
- Prefer sequential vertical PR slices; when the **same `head SHA`** has Review `SHIP` + applicable final gate + CI green -> squash merge (`--delete-branch`) -> `f-verify-merge` -> `f-gc` -> `f-task-sync update <id> done --sha <merge_sha>`.
