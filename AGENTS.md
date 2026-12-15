# AGENTS.md — F-Team Open-Source Software Factory (SSOT)

Single source of truth for all AI agents and human contributors working in `F-Team` (Claude Code, Antigravity, Grok Build CLI, Codex, and Orca workers). `CLAUDE.md` imports this file via `@AGENTS.md`.

## 1. Repository Invariants (Public Open-Source Zero-Leak Red Line)
- **Zero-leak rule**: NEVER commit personal paths, usernames, private project names, tokens, keys, emails, or internal hostnames. Parameterize user-specific settings via `FTEAM_*` env vars or `~/.config/f-team/config.env`.
- **Zero third-party Python dependencies**: All Python tools under `bin/` MUST use Python 3 standard library only; all shell scripts MUST be portable POSIX/Bash (`bash -n` clean).
- **Codemap First & Reuse First**: Read `docs/CODEMAP.md` before scanning the repo; refresh with `bin/f-codemap . --write` when adding or moving modules (keep <=160 lines). Follow Rule of Three; avoid speculative abstractions.

## 2. Complexity Index (C0–C3)
Classify every change before editing (any matching criterion upgrades tier):

| Tier | Criteria | Testing (L2 + L3) | Review (L5) |
|---|---|---|---|
| **C0 Trivial** | Docs/copy/tiny tweak, <=30 LOC & <=2 files, no logic/config change | CI green + author self-check | None required |
| **C1 Small** | Scoped fix/enhancement, <=200 LOC & <=5 files, no hook/schema/security boundary | CI + targeted unittest + bug regression test | 1 lightweight independent review (`HIGH`-only block) |
| **C2 Medium** | Multi-file feature (>200 LOC or >5 files) or new CLI subcommand | CI + main flow + failure path tests | Standard independent review (`HIGH`-only block) |
| **C3 High-Risk** | `f-guard-safety.py`, `f-pre-commit`, `f-gc`, `install.sh`, CI, or leak-guard rules | Full unittest + `ruff` + `bash -n` + `gitleaks` + `test_oss_sanitization.py` | Independent review + Architect final gate |

- Verdict is strictly `SHIP | NEEDS_WORK | BLOCKED`. Block ONLY on `HIGH` findings, failing checks, or leak violations; report `MED`/`LOW` as `ADVISORY`.
- Never claim a check passed without executing it in this session; explicitly mark unexecuted checks as `NOT_RUN`.

## 3. Verification Commands
```bash
python3 -m unittest discover -s tests -p 'test_*.py' -v
ruff check bin tests
bash -n install.sh bin/f-pre-commit bin/f-check bin/f-verify-merge bin/f-new-project
./install.sh --dry-run
```

## 4. Safety & Git Hygiene
- Hard-blocked without explicit human approval: direct push to `main`/`master`, force-push (`-f`/`--force`/`--force-with-lease`), `git worktree prune`, `git gc --prune`, `git reflog expire`, `curl|sh`, and reading secret files (`.env`, `*.pem`, `*.key`, `secrets/`).
- Never grant or bypass safety permissions via environment variables.
- Prefer sequential vertical PR slices; after squash merge, run `f-verify-merge` and `f-gc` immediately.
