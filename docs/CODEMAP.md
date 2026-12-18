# F-Team — Architecture & Helper Map (CODEMAP)

> **Purpose**: Read this map before editing to locate modules and reusable helpers in one pass.
> **Refresh**: `f-codemap . --write` (run only when adding/moving modules or helpers; strict <=160 lines).

## 1. Manual Architecture Notes
<!-- MANUAL_NOTES_START -->
| Layer / Area | Path | Responsibility & Boundaries |
|---|---|---|
| **Bootstrap & Verify** | `install.sh`, `bin/f-bootstrap`, `bin/f-verify`, `config/f-team.env.example` | Idempotent installer & workstation bootstrapper + 100% read-only verifier (`--json`, `0 FAIL`) |
| **L1 Safety Hook** | `bin/f-guard-safety.py`, `hooks/` | Cross-runner PreToolUse guard (Claude/Codex/AGY/Grok) + declarative policy templates |
| **L2 Auto-Lint** | `bin/f-pre-commit`, `bin/f-check`, `.github/workflows/ci.yml` | 3-stage 0-token lint/syntax/secret gates (commit -> pre-PR -> CI) |
| **L3 Skills & Craft** | `skills/`, `bin/f-codemap`, `templates/pattern-b/`, `templates/orca-bots/` | Portable `task-loop`/`grill-me`/`product-discovery`/`pipeline-builder`, CODEMAP, 6-role Orca Bot SOULs |
| **L4 Merge & GC** | `bin/f-verify-merge`, `bin/f-gc` | Offline first-parent merge verification + squash-aware safe branch/worktree GC |
| **L5 Backlog, Brain & Ops** | `bin/f-task-sync`, `bin/f-decide`, `bin/f-notify`, `bin/f-new-project`, `templates/sre-webhook/`, `templates/workstation/` | 7-stage SQLite backlog, 0-token Decision Brain, 30m cooldown alerts, SRE webhook & zero-secret rebuild templates |
| **Docs & Verification** | `docs/QUICKSTART-ORCA.md`, `docs/PAIRING-WITH-TRACKING-TASK.md`, `docs/WALKTHROUGH-E2E.md`, `docs/01..05-*.md`, `tests/` | Turnkey Orca Quickstart, `tracking-task` pairing guide, E2E walkthrough, unit/integration tests + `test_oss_sanitization.py` |

- **Dependency invariant**: Pure Python 3 stdlib + POSIX/Bash only (zero third-party runtime dependencies).
<!-- MANUAL_NOTES_END -->

## 2. Entrypoints
- `install.sh`

## 3. Shared Modules & Reusable Helpers (Check Before Writing New Helpers)
| Module | Exported Symbols |
|---|---|
| `bin/f-guard-safety.py` | `load_protected_roots, detect_runtime, emit, expand_path, is_secret_path, check_protected_root_write` |

## 4. Module Index (Directory -> Representative Files & Symbols)
| Area | Files | Key Files & Symbols |
|---|---:|---|
| `bin` | 12 | `f-task-sync` (normalize_stage, default_db_path, parse_repo_map, connect); `f-decide` (default_db_path, connect, format_decision_card, evaluate_match); `f-guard-safety.py` (load_protected_roots, detect_runtime, emit, expand_path); `f-codemap` (git_tracked_files, detect_script_kind, extract_py_symbols, extract_go_symbols) |
| `(root)` | 1 | `install.sh` (usage, run_step, link_item) |
