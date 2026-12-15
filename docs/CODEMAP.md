# F-Team — Architecture & Helper Map (CODEMAP)

> **Purpose**: Read this map before editing to locate modules and reusable helpers in one pass.
> **Refresh**: `f-codemap . --write` (run only when adding/moving modules or helpers; strict <=160 lines).

## 1. Manual Architecture Notes
<!-- MANUAL_NOTES_START -->
| Layer / Area | Path | Responsibility & Boundaries |
|---|---|---|
| **Installer & Config** | `install.sh`, `config/f-team.env.example` | Idempotent symlink installer + user `FTEAM_*` env config (never overwrites runner hooks) |
| **L1 Safety Hook** | `bin/f-guard-safety.py`, `hooks/` | Cross-runner PreToolUse guard (Claude/AGY/Grok/Codex) + declarative policy templates |
| **L2 Auto-Lint** | `bin/f-pre-commit`, `bin/f-check`, `.github/workflows/ci.yml` | 3-stage 0-token lint/syntax/secret gates (commit -> pre-PR -> CI) |
| **L3 Skills & Craft** | `skills/`, `bin/f-codemap`, `templates/` | Portable `task-loop` / `product-discovery` / `grill-me`, CODEMAP generator, project/SOUL templates |
| **L4 Merge & GC** | `bin/f-verify-merge`, `bin/f-gc` | Offline first-parent merge verification + squash-aware safe branch/worktree GC |
| **L5 Backlog & Alerts** | `bin/f-task-sync`, `bin/f-notify`, `bin/f-new-project` | Self-initializing SQLite backlog, 30m cooldown alert inbox, Flow B bootstrapper |
| **Verification Suite** | `tests/` | Unit/integration tests + `test_oss_sanitization.py` public zero-leak guard |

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
| `bin` | 9 | `f-task-sync` (default_db_path, parse_repo_map, connect, parse_meta); `f-guard-safety.py` (load_protected_roots, detect_runtime, emit, expand_path); `f-codemap` (git_tracked_files, detect_script_kind, extract_py_symbols, extract_go_symbols); `f-gc` (run, get_live_orca_worktrees, list_worktrees, is_worktree_clean) |
| `(root)` | 1 | `install.sh` (usage, run_step, link_item) |
