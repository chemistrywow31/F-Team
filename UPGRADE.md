# Upgrade F-Team

Update your original checkout to the intended release. Put its install prefix’s `bin` directory first on PATH.
Run `./bin/f-verify` and compare the `installed_version` check with [VERSION](VERSION).
If the receipt is newer, confirm the checkout before downgrading. Read the [change history](CHANGELOG.md) and review the checklist below.

Preview the bootstrapper with `--dry-run`. Keep any custom prefix and runner choices. Use `--no-hooks` if you previously skipped hooks. From the checkout, run

```bash
./bin/f-bootstrap --with-skills --verify
```

Run `f-verify --strict` until green, following [the repair guide](AGENT-README.md). Confirm `${XDG_CONFIG_HOME:-$HOME/.config}/f-team/installed-version` matches `VERSION` with mode `0600`.
The marker records the last successful installer step. Check all components even if it matches. Keep existing user settings and databases. No schedule is activated.

## Universal Dynamic Code Map v2 (Existing Project Upgrade)

Projects using legacy v1 `docs/CODEMAP.md` (without `CODEMAP_META schema=2`) or no code map yet can upgrade safely and reversibly without touching existing `MANUAL_NOTES` or `docs/codemap/**` sub-maps (full specification: [`docs/CODEMAP-SPEC.md`](docs/CODEMAP-SPEC.md)):

```bash
f-codemap . --doctor                   # read-only diagnosis (map state, 4-bucket coverage, AGENTS.md, pre-commit)
f-codemap . --upgrade --dry-run        # unified diff preview; writes nothing
f-codemap . --upgrade                  # out-of-tree backup (<gitdir>/codemap-backups/<ts>/) + schema=2 upgrade
f-codemap . --upgrade --with-agents    # opt-in: also append 2-line CODEMAP rule to AGENTS.md if absent (never overwrites)
f-codemap . --check                    # verify exit 0 (0 diff, 0 uncovered)
```

- **Zero unauthorized mutations**: `f-codemap --upgrade` runs only when invoked per repository and prints the exact restore command. Over-budget `MANUAL_NOTES`, broken/missing/reversed/duplicated markers, or custom outside-marker prose / project-managed maps fail closed (exit `1`) with the original file preserved byte-for-byte.
- **Explicit non-silent opt-out**: If a repo is not ready for the default CODEMAP gate in `f-pre-commit`, `f-check`, or `f-ship-preflight`, set `FTEAM_SKIP_CODEMAP=1` (prints a visible `SKIPPED` notice).
- **Read-only workstation + repo check**: `f-verify --repo <path>` adds a read-only `repo_codemap` doctor check without altering `f-verify --strict` defaults.

## v0.4.1 → v0.4.2

This patch release enforces paired `tracking-task` (`tt`) three-state sync (`decision` / `waiting` / `running`) for Owner approval and waiting handoffs (Addresses #16), upgrades the Decision Card standard to a conversational 5-block format with read-time normalization in `f-decide` (#13), adds the blocking R1–R5 anti-overengineering & query/ops efficiency gate to `ship-review` and `task-loop` (#12), adds `templates/pipelines/video-factory-8stage.json` and `pipeline-builder` usage highlights (#10, #15), documents the Windows WSL2 policy with `.gitattributes` LF enforcement (#14), and ignores local runner overrides in `.gitignore` (#11).

| Upgrade checklist | Auto-applied idempotently | Manual / opt-in |
|---|---|---|
| New CLIs | None (17 CLIs unchanged). `f-decide` emits the 5-block conversational Decision Card scaffold and normalizes unmodified legacy built-in redline wording on read without mutating existing DBs (#13). | Run `f-verify --strict` after upgrading to confirm all 17 CLIs and `installed-version` (`0600` = `0.4.2`) pass. |
| New Skills | Refresh `task-loop` (paired `tt` three-state sync addressing #16, 5-block Decision Card standard #13, C2/C3 pre-dev R1–R5 gate #12), `ship-review` (blocking `HIGH` R1–R5 gate #12), `pipeline-builder` (#10), `grill-me`, and `product-discovery` (#13) (7 skills unchanged). | Keep prior `--with-claude` / `--with-codex` / `--with-grok` flags when running `./bin/f-bootstrap --with-skills --verify`. |
| New Hooks | None | None |
| New Rules | Enforce paired `tt` three-state sync (`decision` / `waiting` / `running`, with automatic retirement of unanswered `open` decision cards on leaving `decision`, addressing #16), 5-block conversational Decision Cards (#13), blocking R1–R5 efficiency/simplicity checks (#12), `.gitattributes` LF enforcement + Windows WSL2 policy (#14), local runner `.gitignore` entries (#11), and `video-factory-8stage.json` (#10, #15). | Run `f-hooks install` (and `f-hooks verify --strict`) so runner guardrail blocks pick up the updated paired `tt` three-state sync and Decision Card wording; Windows users should keep repos and config inside WSL2 ext4 (`~/`). |
| New DB Migrations | None (existing SQLite DBs remain compatible with zero schema changes). | None |
| New Config Keys | Update `installed-version` (`0600`) to `0.4.2`. Existing `config.env` stays intact. | Optionally register `templates/pipelines/video-factory-8stage.json` via `pipeline-builder` in `~/.config/tt/pipelines.json` or `~/.config/f-team/pipelines/<id>.json`. |

## v0.4.0 → v0.4.1

This patch release adds the zero-barrier post-install onboarding system (`docs/GETTING-STARTED.md`, `templates/orca-bots/BOT-SOUL-TEMPLATE.md`, synced `README.md` / `AGENT-README.md`, and `factory-setup-doctor` Next-Step handoff) and upgrades `pipeline-builder` to cross-domain 3–8 stage dynamic pipelines with `tt` Schema v1 parity and non-software templates (`templates/pipelines/content-studio-5stage.json`, `templates/pipelines/research-analysis-4stage.json`).

| Upgrade checklist | Auto-applied idempotently | Manual / opt-in |
|---|---|---|
| New CLIs | None (17 CLIs unchanged). | Run `f-hooks install --repo <repo>` on existing repos to attach `f-pre-commit`. |
| New Skills | Refresh `factory-setup-doctor` (Mode A/B/C + onboarding handoff) and `pipeline-builder` (cross-domain 3–8 stage Schema v1 interviewer) (7 skills unchanged). | Keep prior `--with-claude` / `--with-codex` / `--with-grok` flags when running `./bin/f-bootstrap --with-skills --verify`. |
| New Hooks | None | None |
| New Rules | Clarify 7-stage software pipeline as Default Preset (not a fixed limit); add vendor-neutral model-tier matrix, 4-runner parity launch commands, Dr. Egg Four-Pillar Orca Bot template, and non-software dynamic pipeline templates. | Follow `docs/GETTING-STARTED.md` to onboard a project (Flow A/B), author minimal Orca bots (Mode C), or run `pipeline-builder` for custom 3–8 stage workflows. |
| New DB Migrations | None | None |
| New Config Keys | Update `installed-version` (`0600`) to `0.4.1`. Existing `config.env` stays intact. | Optionally register `[projects.<slug>]` in `~/.config/tt/factory.toml` and custom blueprints in `~/.config/tt/pipelines.json` (or `~/.config/f-team/pipelines/<id>.json`). |

## v0.3.0 → v0.4.0

This minor release adds the cross-runner `ship-review` skill and its 0-token `f-ship-preflight` CLI: a pull request, or a branch of a repository that must never be pushed, gets the same pinned-SHA review, `HIGH`-only verdict and same-SHA merge commands on Claude Code, Codex, Antigravity and Grok CLI.

| Upgrade checklist | Auto-applied idempotently | Manual / opt-in |
|---|---|---|
| New CLIs | Link `f-ship-preflight` (`--pr`, `--base`, `--repo`, `--local-only`, `--json`, `--skip-checks`, `--check-timeout`, `--version`). The `cli_tools` check of `f-verify` now expects 17 CLIs. | Try `f-ship-preflight --local-only` in any repository. Remote PR mode needs `gh auth login`; optional scanners (`gitleaks`, a repo-local `audit-public`) are reported as `NOT_INSTALLED` when absent. |
| New Skills | Link `ship-review` and refresh `task-loop` (review routing, `--match-head-commit` merge) and `factory-setup-doctor` (handoff table). The `portable_skills` check now expects 7 skills. | Repeat previous runner-specific flags (`--with-claude` / `--with-codex` / `--with-grok`) so the skill also reaches those runners' own skill directories. |
| New Hooks | None | None |
| New Rules | Review routing: `ship-review` is the standard review entry on every runner and Claude Code `/ship` stays optional where available. A `--local-only` review uses zero network, zero `gh` and zero push. | Update project `AGENTS.md` files that still name `/ship` as the only review entry. |
| New DB Migrations | None | None |
| New Config Keys | Update `installed-version` (`0600`) to `0.4.0`. Existing `config.env` stays intact. | None |

## v0.2.0 → v0.3.0

This minor release adds a two-stage post-conversation background memory distillation and safe auto-merge pipeline (`SessionEnd` / debounced `Stop` pre-filter → daemonless locked Stage 2 worker) with conflict parking and health reporting.

| Upgrade checklist | Auto-applied idempotently | Manual / opt-in |
|---|---|---|
| New CLIs | Link `f-memory-distill-bg` (`drain`, `status`, `conflicts`, `--version`). Shared core extracted to `lib/distill_core.py`. | Use `f-memory-distill-bg status` and `f-memory-distill-bg conflicts` to inspect worker health or parked conflicts. |
| New Skills | Refresh `memory-distill` and `factory-setup-doctor` guides for background distillation and `bg_distill` doctor triage. | Repeat previous runner-specific flags (`--with-claude` / `--with-codex` / `--with-grok`) if needed. |
| New Hooks | `f-hooks install` wires native `SessionEnd` on Claude Code and enables debounced `Stop` pre-filtering across all runners; `SessionStart` surfaces parked conflicts or repeated worker failures. | Set `FTEAM_BG_DISTILL=0` to disable background distillation; tune `FTEAM_DISTILL_STOP_COOLDOWN_SEC`. |
| New Rules | Stage 2 never auto-`supersede`s or overwrites conflicting decisions or `security_redline` rules; all writes pass a post-LLM safety gate and `0600` audit log. | Review parked entries via `f-memory-distill-bg conflicts`, apply any `supersede` by hand, then mark `--resolve <id>`. |
| New DB Migrations | None | None |
| New Config Keys | Update `installed-version` (`0600`) to `0.3.0` and add `bg_distill` check to `f-verify` / `f-hooks status`. Existing `config.env` stays intact. | Optional `FTEAM_BG_DISTILL`, `FTEAM_DISTILL_STOP_COOLDOWN_SEC`, `FTEAM_DISTILL_LLM_CMD`, `FTEAM_DISTILL_CLI_ORDER` (`claude,codex,gemini`), `FTEAM_DISTILL_MODEL`, `FTEAM_DISTILL_LLM_TIMEOUT_SEC`, `FTEAM_DISTILL_BACKOFF_BASE_SEC`, `FTEAM_DECIDE_BIN`, `FTEAM_DECIDE_FLAVOR` (`auto|f-decide|tt-mem`), `FTEAM_MEMORY_FILE`, `FTEAM_MEMORY_DIR`. |

## v0.1.0 → v0.2.0

This minor release adds a local transcript review workflow and a version check.

| Upgrade checklist | Auto-applied idempotently | Manual / opt-in |
|---|---|---|
| New CLIs | Link `f-memory-distill`. Add `--version` to the scanner, `f-bootstrap` and `f-verify`. | Review candidates before saving anything. |
| New Skills | Link `memory-distill` and refresh the setup and task-loop guides. | Repeat previous runner-specific flags for private skill directories. |
| New Hooks | Existing lifecycle hook adds one handoff reminder. No new event. | Set `FTEAM_MEMORY_DISTILL_NUDGE=0` to opt out. |
| New Rules | Task close and handoff include a retention review. | Check `match` before `put` or `supersede`. Approve each durable write. |
| New DB Migrations | None | None |
| New Config Keys | Write the `installed-version` receipt. Existing config.env stays intact. | Optional `FTEAM_TRANSCRIPT_DIRS` and `FTEAM_MEMORY_DISTILL_NUDGE`. Enable [schedules](templates/schedules/) separately. |

## Baseline v0.1.0

The previously unnumbered checkout already shipped the bootstrapper, hook installer, strict doctor and five portable skills. We label that baseline v0.1.0 for comparison. Older installations have no receipt. Treat them as `unknown (pre-versioning)` and review the full checklist above.
