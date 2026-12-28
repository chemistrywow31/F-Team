# F-Team changelog

[Upgrade instructions](UPGRADE.md) give the command that applies the automatic column. Check [VERSION](VERSION) for the current release.

## v0.4.1 → v0.4.2

This patch release enforces paired `tracking-task` (`tt`) three-state sync (`decision` / `waiting` / `running`) so tasks awaiting Owner approval or review never stay stuck in `running` or trigger false `project_busy` blocks (Addresses #16), upgrades the Decision Card standard to a conversational 5-block full-context format with read-time normalization in `f-decide` (#13), adds the blocking R1–R5 anti-overengineering & query/ops efficiency gate to `ship-review` and `task-loop` (#12), adds the 8-stage AI video production Schema v1 blueprint and `pipeline-builder` onboarding highlights (#10, #15), documents the Windows WSL2 support policy with LF line-ending enforcement via `.gitattributes` (#14), and ignores local runner/harness overrides in `.gitignore` (#11).

| Upgrade checklist | Auto-applied idempotently | Manual / opt-in |
|---|---|---|
| New CLIs | None (17 CLIs unchanged). `f-decide` updates its Decision Card scaffold to 5 self-contained conversational blocks and normalizes unmodified legacy built-in redline wording on read without mutating existing databases (#13). | Run `f-verify --strict` after upgrading to confirm all 17 CLIs and receipts stay green. |
| New Skills | Refresh `task-loop` (paired `tt` three-state sync addressing #16, conversational 5-block Decision Card standard #13, C2/C3 pre-dev R1–R5 pragmatism gate #12), `ship-review` (blocking `HIGH` R1–R5 efficiency/simplicity check #12), `pipeline-builder` (8-stage AI video blueprint #10), `grill-me`, and `product-discovery` (#13) (7 skills unchanged). | Re-run `./bin/f-bootstrap --with-skills --verify` (keeping prior `--with-claude` / `--with-codex` / `--with-grok` flags) to refresh links and the version receipt. |
| New Hooks | None | None |
| New Rules | Enforce paired `tt` three-state sync (`decision` / `waiting` / `running` and automatic retirement of unanswered `open` decision cards when leaving `decision`, addressing #16); enforce conversational 5-block Decision Cards across rules, bot SOULs, and SRE payload templates (#13); enforce blocking R1–R5 anti-overengineering checks (#12); add `.gitattributes` LF enforcement + Windows WSL2 ext4 policy (#14), local runner `.gitignore` entries (#11), and `templates/pipelines/video-factory-8stage.json` (#10, #15). | Re-run `f-hooks install` to refresh runner guardrail blocks if you copy `RUNNER-GUARDRAILS.md` into custom overlays; Windows users should clone and store state inside WSL2 ext4 (`~/`), not `/mnt/c`. |
| New DB Migrations | None (existing `decisions.sqlite3` and `tasks.sqlite3` work without schema migration; legacy built-in redline wording is normalized on read). | None |
| New Config Keys | Update `installed-version` (`0600`) to `0.4.2`. Existing `config.env` stays intact. | Optionally copy or adapt `templates/pipelines/video-factory-8stage.json` via `pipeline-builder` into `~/.config/tt/pipelines.json` (paired) or `~/.config/f-team/pipelines/<id>.json` (standalone). |

## v0.4.0 → v0.4.1

This patch release adds the zero-barrier post-install onboarding system (Mode A/B/C, Flow A/B playbook, vendor-neutral model-tier matrix, 4-runner parity fallbacks, Dr. Egg Four-Pillar Orca Bot SOUL template, and `factory-setup-doctor` Next-Step handoff) and upgrades `pipeline-builder` to a cross-domain 3–8 stage dynamic pipeline interviewer with bidirectional `tt` Schema v1 parity and non-software starter templates.

| Upgrade checklist | Auto-applied idempotently | Manual / opt-in |
|---|---|---|
| New CLIs | None (17 CLIs unchanged). | Run `f-hooks install --repo <repo>` on each existing repository to attach `f-pre-commit`. |
| New Skills | Refresh `factory-setup-doctor` (`Next Step: Ready to Build` mode-detection + onboarding handoff) and upgrade `pipeline-builder` (cross-domain 3–8 stage dynamic blueprints, bidirectional `tt` Schema v1 parity, non-software sensing defaults) (7 skills unchanged). | Re-run `./bin/f-bootstrap --with-skills --verify` (with prior `--with-claude` / `--with-codex` / `--with-grok` flags) to refresh links and version receipt. |
| New Hooks | None | None |
| New Rules | Clarify that the 7-stage software pipeline is only the Default Preset (not a hardcoded limit); add cross-runner skill parity, Dr. Egg Four-Pillar + minimal MCP bot surface guidance, and generic non-software blueprints (`templates/pipelines/content-studio-5stage.json`, `templates/pipelines/research-analysis-4stage.json`). | Read `docs/GETTING-STARTED.md` to pick Mode A / B / C, or run `pipeline-builder` for non-software / custom 3–8 stage workflows. |
| New DB Migrations | None | None |
| New Config Keys | Update `installed-version` (`0600`) to `0.4.1`. Existing `config.env` stays intact. | Register paired projects under `[projects.<slug>]` in `~/.config/tt/factory.toml` and custom blueprints in `~/.config/tt/pipelines.json` (or standalone `~/.config/f-team/pipelines/<id>.json`). |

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
