# F-Team — Architecture & Helper Map (CODEMAP)

> **Purpose**: Read this map before editing to locate modules and reusable helpers in one pass.
> **Refresh**: `f-codemap . --write` (verify with `f-codemap . --check`; strict <=160 lines).
> **Coverage**: 19 source(s) (19 parsed, 0 fallback, 96 excluded [ignored_dirs=49, docs_and_config=23, tests=20, dotfiles=2, ...], 0 uncovered) · langs: py,sh

## 1. Manual Architecture Notes
<!-- MANUAL_NOTES_START -->
| Layer / Area | Path | Responsibility & Boundaries |
|---|---|---|
| **Bootstrap & Verify** | `VERSION`, `UPGRADE.md`, `CHANGELOG.md`, `install.sh`, `bin/f-bootstrap`, `bin/f-verify`, `config/f-team.env.example` | Idempotent installer & workstation bootstrapper + 100% read-only verifier (`--json`, `0 FAIL`) |
| **L1 Safety Hook** | `bin/f-guard-safety.py`, `hooks/` | Cross-runner PreToolUse guard (Claude/Codex/AGY/Grok) + declarative policy templates |
| **Harness Hooks** | `bin/f-hooks`, `bin/f-hook-lifecycle`, `templates/pattern-b/RUNNER-GUARDRAILS.md` | Append-only idempotent hook/rules installer (`install`/`verify`/`status`/`uninstall`; `collect_checks` is reused by `f-verify`) + lifecycle hook (backlog & decision reminder, 40% context handoff, `tt` heartbeat forward; always exits 0) |
| **L2 Auto-Lint** | `bin/f-pre-commit`, `bin/f-check`, `.github/workflows/ci.yml` | 3-stage 0-token lint/syntax/secret gates (commit -> pre-PR -> CI) |
| **L3 Skills & Craft** | `skills/`, `bin/f-codemap`, `templates/pattern-b/`, `templates/orca-bots/` | Portable `factory-setup-doctor` (install + doctor + smoke test + next-step handoff)/`memory-distill`/`task-loop`/`ship-review`/`grill-me`/`product-discovery`/`pipeline-builder`, CODEMAP, 6-role Orca Bot SOULs + generic Four-Pillar `BOT-SOUL-TEMPLATE.md` |
| **L3 Review Preflight** | `bin/f-ship-preflight`, `skills/ship-review/SKILL.md` | 0-token read-only review preflight (pinned HEAD SHA, diff stat, secret / personal-path scan, L2, PR + CI via `gh`; `--local-only` keeps the preflight tool itself offline without OS-sandboxing repo scripts) feeding the cross-runner review + same-SHA ship skill |
| **L4 Merge & GC** | `bin/f-verify-merge`, `bin/f-gc` | Git merge verification (`verified` checks ancestor reachability, `on_first_parent` separately inspects recent 500 first-parent commits; `--no-fetch` for offline) + squash-aware safe branch/worktree GC |
| **L5 Backlog, Brain & Ops** | `lib/distill_core.py`, `bin/f-memory-distill` (read-only review, optional checkpoint), `bin/f-memory-distill-bg` (Stage 2 locked background distiller & safe merge), `bin/f-task-sync`, `bin/f-decide`, `bin/f-notify`, `bin/f-new-project`, `templates/sre-webhook/`, `templates/workstation/` | 7-stage SQLite backlog (`--after` relay chains, in-place `update`), 0-token Decision Brain, two-stage background memory distillation, 30m cooldown alerts, SRE webhook & zero-secret rebuild templates |
| **Docs & Verification** | `README.md` (humans), `AGENT-README.md` (agents: full build & operations entry), `docs/GETTING-STARTED.md` (Mode A/B/C, Flow A/B onboarding, 7-stage matrix, 4-runner parity), `docs/QUICKSTART-ORCA.md`, `docs/LLM-OPERATIONS.md`, `docs/PAIRING-WITH-TRACKING-TASK.md`, `docs/WALKTHROUGH-E2E.md`, `docs/01..06-*.md`, `tests/` | Human/agent entry split, zero-barrier onboarding guide, turnkey Orca Quickstart, LLM runbook, `tracking-task` pairing guide, E2E walkthrough, hook inventory; `tests/helpers.py` (`clean_env`, `load_script`, `snapshot_tree`), blank-HOME E2E, `test_docs_alignment.py`, `test_oss_sanitization.py` |

- **Dependency invariant**: Pure Python 3 stdlib + POSIX/Bash only (zero third-party runtime dependencies).
<!-- MANUAL_NOTES_END -->

## 2. Entrypoints
- `install.sh`

## 3. Shared Modules & Reusable Helpers (Check Before Writing New Helpers)
| Module | Exported Symbols |
|---|---|
| `bin/f-guard-safety.py` | `load_protected_roots, detect_runtime, emit, expand_path, is_secret_path, check_protected_root_write` |
| `lib/distill_core.py` | `repo_root, read_version, home_dir, config_root, default_state_file, bg_state_file` |

## 4. Module Index (Directory -> Representative Files & Symbols)
| Area | Files | Key Files & Symbols |
|---|---:|---|
| `bin` | 17 (12 .py, 5 .sh) | `f-hooks` (repo_root, config_home, state_home, default_pointer); `f-codemap` (ConfigError, GuardError, GitEnumError, CodemapConfig); `f-hook-lifecycle` (config_path, read_config_env, get_setting, readonly_mode); `f-ship-preflight` (PreflightError, OfflineViolation, Shell, first_line) |
| `(root)` | 1 (.sh) | `install.sh` (record_version, usage, run_step, link_item) |
| `lib` | 1 (.py) | `distill_core.py` (repo_root, read_version, home_dir, config_root) |

<!-- CODEMAP_META schema=2 source_count=19 parsed_count=19 fallback_count=0 excluded_count=96 uncovered_count=0 tree_sha256=c38b09e4ad5612a4 auto_sha256=3c8463edbc0ba9be langs=py,sh -->
