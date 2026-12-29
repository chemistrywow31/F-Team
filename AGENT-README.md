# AGENT-README — F-Team Build & Operations Entry for AI Agents

> **Audience**: coding agents and LLMs (Claude Code, Codex, Antigravity, Gemini CLI, Grok CLI, Orca workers). Humans: read [`README.md`](README.md) instead.
> **Contract**: run the sections top to bottom on a fresh machine. Concrete install and smoke blocks are copy-pasteable (replace `<placeholder>` values where shown); commands are idempotent or read-only, need no third-party Python package, and never overwrite user settings, hooks, rules files or foreign symlinks (hooks are merged append-only, with a backup).
> **Fastest path**: follow [`skills/factory-setup-doctor/SKILL.md`](skills/factory-setup-doctor/SKILL.md) (Step 1 Setup -> Step 2 Doctor -> Step 3 Smoke). It can be read from this checkout before anything is installed. This file is the reference behind it.

| Section | What it covers |
|---|---|
| [1](#1-prerequisites--directory-layout) | Prerequisites and directory layout |
| [2](#2-install-path-a--f-team-only) · [3](#3-install-path-b--f-team--tracking-task-tt) | Install: `F-Team` alone, or `F-Team` + `tracking-task` (`tt`) |
| [4](#4-hooks-idempotent-install--verification) | Hook install and verification |
| [5](#5-databases-migration--decision-brain) | Database migration and Decision Brain init |
| [6](#6-pattern-b-rule-mounting) | Pattern B rule mounting |
| [7](#7-optional-orca-bot-roster--live-board) | Optional: Orca bot roster and live board |
| [8](#8-warn--fail-handling-summary) | `WARN` / `FAIL` handling summary |
| [9](#9-30-second-acceptance-smoke-test) | 30-second acceptance smoke test |
| [10](#10-mandatory-guardrails--optional-components) · [11](#11-deep-specs-single-sources) | Guardrails, optional components, deep specs |

---

## Upgrade Mode (closed-loop verification)

1. In the updated checkout run `./bin/f-verify`. Compare `installed_version` with [VERSION](VERSION). For paired installs also check `./bin/tt doctor` in the tracking-task checkout. A missing receipt means unknown history. Check the target before downgrading.
2. Read [UPGRADE.md](UPGRADE.md) and [CHANGELOG.md](CHANGELOG.md) in each checkout. List missing CLIs, skills, hooks, rules, DB migrations and config keys per intervening release. Separate automatic items from manual choices.
3. Preview each installer with `--dry-run`. Keep prior prefixes, hook choices and runner flags. Preserve user settings and databases, request approval for user-owned edits and leave OS schedules disabled. Put the intended bin directory first on PATH.
4. From F-Team run `./bin/f-bootstrap --with-skills --verify`. If paired, from tracking-task run `./scripts/install-cli --init-config --with-skills && tt onboard install`, then `f-hooks install` to reconcile heartbeat forwarding.
5. Repeat the safe repair loop until `f-hooks verify --strict` and `f-verify --strict` pass, plus `tt doctor --strict` when paired. Report blockers if a retry makes no progress.
6. Check `${XDG_CONFIG_HOME:-$HOME/.config}/f-team/installed-version` and, if paired, the sibling `tt/installed-version`. Require regular `0600` files matching each checkout’s `VERSION`. Confirm `f-verify --version`, then run the smoke test and report any manual choices left.

## 1. Prerequisites & Directory Layout

- **Required**: `git`, `python3` (3.10+), `bash`, and at least one supported runner (Claude Code / Codex / Antigravity or Gemini CLI / Grok CLI). A runner counts as installed when its config directory exists (`~/.claude`, `~/.codex`, `~/.gemini`, `~/.grok`); the others report `SKIP` and the doctors still pass.
- **Recommended**: Orca, `gh`, `ruff`, `gitleaks`.
- **Detection commands**: `skills/factory-setup-doctor/SKILL.md` §1.1.

```bash
mkdir -p "$HOME/repos" "$HOME/workspaces" "$HOME/.local/bin" "$HOME/.agents/skills"
export PATH="$HOME/.local/bin:$PATH"   # persist this line in the user's shell profile (ask first)
[ -d "$HOME/workspaces/F-Team/.git" ] || git clone https://github.com/chemistrywow31/F-Team.git "$HOME/workspaces/F-Team"
```

| Path | Purpose | Boundary |
|---|---|---|
| `$HOME/workspaces/F-Team` | Workflow rules, C0–C3 gates, `f-*` CLIs, skills, bot `SOUL.md` templates | Public repo, zero private state |
| `$HOME/workspaces/tracking-task` | Optional live control plane: `tt-*` CLIs, web board (`127.0.0.1:8764`), Hub MCP | Public repo, zero private state |
| `$HOME/repos/` | Primary repo checkouts (`FTEAM_PROTECTED_ROOTS`) | No stray files, no manual worktrees |
| `$HOME/.config/{f-team,tt}/` | Machine-local configs and the Pattern B pointer | `chmod 600`, never in Git |
| `$HOME/.local/{bin,state/tt,share/f-team}/` | CLI symlinks and local SQLite databases | Machine-local runtime state |

## 2. Install Path A — `F-Team` Only

```bash
cd "$HOME/workspaces/F-Team"
./bin/f-bootstrap --dry-run --with-skills --init-pointer --init-decisions   # preview, writes nothing
./bin/f-bootstrap --with-skills --init-pointer --init-decisions --verify
```

That one command:

- links all 17 `f-*` CLIs into `~/.local/bin/` and every skill under `skills/` (`factory-setup-doctor`, `memory-distill`, `task-loop`, `ship-review`, `grill-me`, `product-discovery`, `pipeline-builder`) into `~/.agents/skills/`;
- creates `~/.config/f-team/config.env` (`0600`, `FTEAM_PROTECTED_ROOTS="$HOME/repos"`) and `~/.config/f-team/LOCAL-FACTORY-POINTER.md` when absent;
- mounts the pointer into each installed runner's global rules file (§6);
- runs `f-hooks install` (§4), seeds the Decision Brain (`f-decide init`, §5) and runs the read-only doctor `f-verify`.

Flags: add `--with-claude` / `--with-codex` / `--with-grok` for each of those runners that is installed, because only then are the skills also linked into `~/.claude/skills/`, `~/.codex/skills/` and `~/.grok/skills/`, where those runners look for them (the skill's §1.2 adds the flags for every detected runner); the same flags, and `--with-agy`, also wire a runner before its first launch; `--no-hooks` skips hook wiring (there is no `--with-hooks` on `f-bootstrap`: hooks are on by default); `--link-rules <file>` mounts a pointer kept elsewhere; `--force` replaces a foreign symlink (never without the user's yes); `--prefix <dir>` changes the install prefix. The lower-level `./install.sh --with-skills --with-hooks` installs CLIs, skills and hooks only. Detail: [`docs/02-setup-0-to-1.md`](docs/02-setup-0-to-1.md), [`docs/QUICKSTART-ORCA.md`](docs/QUICKSTART-ORCA.md).

Standalone, `f-task-sync` / `f-decide` / `f-notify` cover backlog, decisions and alerts. Continue at §4.

## 3. Install Path B — `F-Team` + `tracking-task` (`tt`)

Do §2 first, then:

```bash
git clone https://github.com/chemistrywow31/tracking-task.git "$HOME/workspaces/tracking-task"
cd "$HOME/workspaces/tracking-task"
./scripts/install-cli --dry-run --init-config --with-skills --with-hooks
./scripts/install-cli --init-config --with-skills --with-hooks
chmod 600 "$HOME/.config/tt/local.json" "$HOME/.config/tt/pipelines.json" "$HOME/.config/tt/factory.toml"
tt-sync board          # creates the task ledger on first use
f-hooks install        # always last: keeps one heartbeat per event
```

- `--with-skills` moves an `F-Team`-owned `~/.agents/skills/pipeline-builder` link to `tt`'s canonical copy (printed as `[upgrade]`, no `--force`); later `f-bootstrap` runs keep it. `factory-setup-doctor` stays owned by `F-Team`.
- `--with-hooks` runs `tt onboard install`: heartbeat hooks, the `tt-hub` MCP entry and both databases (§5). Limit it with `--harness claude,codex,gemini,antigravity,grok`.
- Either install order is safe. When both sides are present, the last `f-hooks install` makes sure a tool call is recorded once.
- Recommended: one shared ledger. Add `FTEAM_TASK_DB="$HOME/.local/state/tt/tasks.sqlite3"` to `~/.config/f-team/config.env` (a user file: show the line and ask), and register projects under `[projects.<slug>]` in `~/.config/tt/factory.toml`.
- A `tt`-only machine keeps its own flow: `./scripts/install-cli --init-config --with-skills --with-hooks --doctor`, then `tt onboard install` and `tt doctor`.

Ownership of every command and the standalone/paired boundary: [`docs/PAIRING-WITH-TRACKING-TASK.md`](docs/PAIRING-WITH-TRACKING-TASK.md).

## 4. Hooks: Idempotent Install & Verification

```bash
f-hooks install            # append-only merge with backup; a second run changes nothing
f-hooks verify --strict    # hook-only doctor: PASS / WARN / SKIP / FAIL per runner
f-verify --strict          # whole workstation (includes every f-hooks check); --json for machines
f-hooks status             # when each runner last fired a lifecycle hook
```

| Runner | Hook config | Rules file | Declarative policy |
|---|---|---|---|
| Claude Code | `~/.claude/settings.json` | `~/.claude/CLAUDE.md` | — |
| Codex | `~/.codex/hooks.json` | `~/.codex/AGENTS.md` | `~/.codex/rules/f-team-safety.rules` |
| Antigravity / Gemini | `~/.gemini/config/hooks.json` | `~/.gemini/config/GEMINI.md`, `~/.gemini/GEMINI.md` | — |
| Grok CLI | `~/.grok/hooks/f-team-safety-guard.json`, `~/.grok/hooks/f-team-lifecycle.json` | `~/.grok/AGENTS.md` | `~/.grok/config.toml` `[permission]` |

- Installed: the `PreToolUse` safety guard (`f-guard-safety.py`) and the lifecycle hook (`f-hook-lifecycle`: backlog and decision reminders, 40% context handoff, `tt` heartbeat forward, and two-stage post-conversation background memory distillation on `SessionEnd` / debounced `Stop` via `f-memory-distill-bg`: Stage 1 is a 0-token pre-filter that triggers Stage 2 only on candidates, and Stage 2 runs in an empty `0700` temp cwd using the first detected CLI in `claude` (`--tools ""`), `codex` (`--sandbox read-only`), `gemini` (`--approval-mode plan`) — egress/quota depends on that backend; Grok-only users must set `FTEAM_DISTILL_LLM_CMD` and restrict tools in their own command, and `FTEAM_BG_DISTILL=0` disables it completely for zero background model calls or confidential work). Runners without a matching native hook follow the managed guardrail block in their rules file.
- Runner selection: default `--runners auto` (config directory exists). `--runners all` or a list (`claude,codex,agy,grok`) names runners explicitly; a named runner that is not installed is a `WARN`, so use `all` with `--strict` only when every runner is installed. `tt doctor --harness all` behaves the same way with its own names (`claude,codex,gemini,antigravity,grok`).
- Per-repo L2 hook: `f-hooks install --repo <repo>` attaches `f-pre-commit`; check with `f-hooks verify --repo <repo>`.
- Remove only F-Team's entries: `f-hooks uninstall` (`--dry-run` to preview).
- Only the user can do these: approve the new hooks on Codex's first launch, run `/hooks-trust` in Grok, `gh auth login`, `claude doctor`.

Merge guarantees, the full mechanism × runner inventory and every check id: [`docs/06-harness-hooks.md`](docs/06-harness-hooks.md).

## 5. Databases: Migration & Decision Brain

| Store | Created / migrated by | Notes |
|---|---|---|
| Decision Brain (`f-decide`) | `f-decide init` (also run by `f-bootstrap --init-decisions`) | Idempotent: creates the database, upgrades an older one in place, seeds `security_redline`. Doctor check: `decision_db_ro`. |
| Task backlog (`f-task-sync`) | first write, e.g. `f-task-sync add` | No migration step: the schema is created on the first write. Doctor check: `task_db_ro` (`SKIP` until then). |
| `tt` task ledger + heartbeat tables | `tt onboard install` (run by `./scripts/install-cli --with-hooks`) | Backs up the ledger, then applies the additive heartbeat migration. By hand: `tt-track migrate --ai-native`. Doctor check: `tt doctor` `db:heartbeat`. |
| `tt` hub database (decisions, mailbox) | `tt onboard install` | Used by `tt-mem`, `tt-mail`, `tt-mcp`. |

```bash
f-decide init                                                              # safe to repeat
f-decide match --project <project> --topic "<question>" --no-record-hit    # read-only lookup
tt-sync board                                                              # paired: confirms the ledger opens
```

Paired, `F-Team` and `tt` keep separate decision stores (`f-decide` and `tt-mem`); use the `tt` one for day-to-day work and never write either SQLite file directly.

## 6. Pattern B Rule Mounting

| Layer | File | Lives in | Holds |
|---|---|---|---|
| Portable project rules | `<repo>/AGENTS.md` (+ `CLAUDE.md` containing `@AGENTS.md`) | Git | Generic rules only: no personal paths, names, hosts or secrets |
| Machine-local pointer | `~/.config/f-team/LOCAL-FACTORY-POINTER.md` | Outside Git | Local paths, bot routing, private workflow references |
| Managed guardrail block | inside each runner's global rules file | Outside Git | The `F-TEAM:GUARDRAILS` block maintained by `f-hooks install` |

```bash
f-bootstrap --init-pointer                    # create the pointer from the template and mount it
f-bootstrap --link-rules <pointer-file>       # mount a pointer kept somewhere else
f-new-project <slug> --stack <python|node|go> # new repo with portable AGENTS.md, CLAUDE.md, CODEMAP (CI template for python|node|go only; auto|godot|mixed omit language CI)
```

- Mount targets: `~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md`, `~/.gemini/config/GEMINI.md`, `~/.gemini/GEMINI.md`, `~/.grok/AGENTS.md`. An existing regular file is kept and only receives the managed block at its end; a symlink that points elsewhere is never replaced without `--force`.
- Existing repos: check whether `AGENTS.md` / `CLAUDE.md` already exist before creating from [`templates/pattern-b/AGENTS.md`](templates/pattern-b/AGENTS.md) and [`templates/pattern-b/CLAUDE.md`](templates/pattern-b/CLAUDE.md) (if present, diff and merge after confirmation); attach pre-commit via `f-hooks install --repo <repo>`; run `f-codemap . --doctor` (and `f-codemap . --upgrade --dry-run` for v1 maps, stdout `f-codemap .` before first `--write`, or `{"mode":"sidecar"}` in `.codemap.json` for project-managed maps).

Detail: [`docs/04-private-overlay.md`](docs/04-private-overlay.md), [`docs/01-architecture.md`](docs/01-architecture.md) §3.

## 7. Optional: Orca Bot Roster & Live Board

Create the six bots in the Orca UI (**Bots -> New Bot**), or offer them from an existing bot chat; the Owner must accept each card before `SOUL.md` is mounted:

```bash
orca bot create --offer --name 'dispatcher'  --purpose 'Chief Dispatcher: intake, triage, routing, backlog and alert hub'
orca bot create --offer --name 'architect'   --purpose 'Chief Architect: Flow B discovery, C3 final gate and governance'
orca bot create --offer --name 'ui-director' --purpose 'UI Director: major UI and visual redesign real-browser gate'
orca bot create --offer --name 'acme-lead'   --purpose 'Project Commander for acme-shop (spec -> dev -> test -> review -> done)'
orca bot create --offer --name 'helpdesk'    --purpose 'Ad-hoc sandbox utility engineer (no premature merge, deploy, or package)'
orca bot create --offer --name 'sre'         --purpose 'Event-woken Deployment and Ops SRE (preflight -> block -> execute)'
```

Mount the `SOUL.md` templates without overwriting any existing file or symlink (if `SOUL.md` already exists — including a short custom file or an Orca starter — inspect the diff and merge only after user confirmation):

```bash
cd "$HOME/workspaces/F-Team"
mount_soul() {   # mount_soul <bot-name> <template-role> [project-slug]
  dir="$HOME/.orca/bots/$1"; soul="$dir/SOUL.md"; tpl="templates/orca-bots/$2/SOUL.md"
  [ -d "$dir" ] || { echo "[skip] bot '$1' not created yet"; return 0; }
  if [ -e "$soul" ] || [ -L "$soul" ]; then
    echo "[keep] $soul already exists (review diff against $tpl and merge after confirmation)"; return 0
  fi
  if [ -n "${3:-}" ]; then sed "s/<PROJECT>/$3/g" "$tpl" > "$soul"; else cp -n "$tpl" "$soul"; fi
  echo "[installed] $soul"
}
for role in dispatcher architect ui-director helpdesk sre; do mount_soul "$role" "$role"; done
mount_soul acme-lead project-lead acme-shop      # one project lead per owned repo

# Paired, optional: give the orchestration bots the tt Hub MCP
for role in dispatcher architect acme-lead sre; do
  orca bot tools add "$HOME/.local/bin/tt-mcp" --name 'tt-hub' --bot "$role"
done
```

Paired live board (loopback only):

```bash
tt-serve --port 8764                                   # foreground
# persistent macOS service: cd "$HOME/workspaces/tracking-task" && ./scripts/install-ui --python "$(which python3)" --port 8764
curl -sf -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8764/     # expect 200
```

Optional Hub MCP for runners (the CLIs give full parity without it): `claude mcp add tt-hub -- tt mcp`, `codex mcp add tt-hub -- tt mcp`; `tt onboard install` registers it for every detected runner. Roster and routing rules: [`templates/orca-bots/ROSTER-MANIFEST.md`](templates/orca-bots/ROSTER-MANIFEST.md).

## 8. `WARN` / `FAIL` Handling Summary

Rule: **fix automatically only what the installers own (they back up first); for a file the user owns, show the minimal diff and wait; re-run the doctors until green.** The full decision tree and loop rules are in `skills/factory-setup-doctor/SKILL.md` §2.3–2.4; this table is the summary.

| Symptom | Fix | Who |
|---|---|---|
| `hooks_<runner>` `WARN` "heartbeat is sent twice" | `f-hooks install` | Agent |
| `command not found`, or `tt doctor` `path` `WARN` | `export PATH="$HOME/.local/bin:$PATH"` now; persist in the shell profile | Agent now, user confirms the profile edit |
| `grok_permissions` `WARN` (the user's own `[permission]` table) | Merge the missing rules from `hooks/grok-config.example.toml` | User, from a minimal diff |
| Broken JSON / TOML (`hooks_<runner>` `FAIL`, `[FAIL]` from `f-hooks install`, `tt doctor` `config:*` / `hooks:*` / `mcp:*` `FAIL`) | Back up, locate the parse error, propose the smallest fix, then `f-hooks install` | User confirms |
| `hooks_<runner>` / `guardrails_<runner>` / `codex_rules` `WARN` "run `f-hooks install`" | `f-hooks install` | Agent |
| `guardrails_<runner>` `WARN` (rules file symlinks to an unmanaged file) | Paste `templates/pattern-b/RUNNER-GUARDRAILS.md`, or `f-hooks install --pointer <file>` | User confirms |
| `hooks_<runner>` `WARN` "config dir missing" | Runner not installed: re-check without `--runners all` | — |
| `cli_tools` / `config_env` `FAIL`, `portable_skills` `WARN` | Re-run `./bin/f-bootstrap --with-skills --init-pointer --init-decisions` | Agent |
| `bg_distill` `WARN` (parked conflicts or repeated worker failures) | Inspect `f-memory-distill-bg conflicts` or `f-memory-distill-bg status` | User confirms conflict writes |
| `tt doctor` `db:heartbeat` | `tt onboard install` (or `tt-track migrate --ai-native`) | Agent |

`SKIP` is never a problem. `--strict` turns `WARN` into a non-zero exit on `f-verify`, `f-hooks verify` and `tt doctor`.

## 9. 30-Second Acceptance Smoke Test

Run it only after `f-verify --strict` and `f-hooks verify --strict` (paired: also `tt doctor --strict`) exit `0`. It uses a dedicated `factory-smoke` project and closes its own task; the commands and pass criteria are owned by `skills/factory-setup-doctor/SKILL.md` §3.1 and repeated here unchanged.

Standalone:

```bash
SMOKE_ID="$(f-task-sync add factory-smoke "Factory setup smoke test" --stage dispatch --complexity C0 | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')"
f-task-sync update "$SMOKE_ID" --append-note "in-place edit keeps the state"
f-task-sync board factory-smoke
f-decide match --project factory-smoke --topic "force push to main" --no-record-hit
f-task-sync update "$SMOKE_ID" done --note "smoke test cleanup"
```

Paired:

```bash
SMOKE_ID="$(tt-sync add factory-smoke "Factory setup smoke test" --stage dispatch --complexity C0 --no-wake | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')"
tt-sync update "$SMOKE_ID" --append-note "in-place edit keeps the state" --no-wake
tt-sync board factory-smoke
f-decide match --project factory-smoke --topic "force push to main" --no-record-hit
tt-mem match "force push to main" --project factory-smoke --no-record-hit --json
tt-sync update "$SMOKE_ID" done --note "smoke test cleanup" --no-wake
```

Pass: `add` returns `"state": "ready"`; the in-place `update` keeps `ready`; `board` lists one `[READY]` task; `f-decide match` prints `OUTCOME: MUST_ASK (security_redline)`; `tt-mem match` returns `"ok": true`; the last line closes the task.

Wider machine-checkable checks, when needed:

| Check | Command | Pass criterion |
|---|---|---|
| CLIs resolve | `command -v f-guard-safety.py f-check f-verify f-ship-preflight` (paired: also `tt`, `tt-sync`, `tt-sense`, `tt-serve`) | Exit `0`, every name printed |
| Workstation doctor | `f-verify --json` | `"ok": true`, `summary.fail == 0`; installed runners have `hooks_<runner>`, `hook_exec_<runner>`, `guardrails_<runner>` = `PASS` |
| Background sensing (paired) | `tt-sense --dry-run` | Exit `0` |
| Live board (paired) | `curl -sf http://127.0.0.1:8764/api/tasks` | Exit `0` while `tt-serve` runs |
| Skill ownership (paired) | `readlink "$HOME/.agents/skills/pipeline-builder"` | Ends with `tracking-task/skills/pipeline-builder` |

### Post-Smoke First-Project Onboarding Handoff

Once the smoke test passes, guide the user straight into building (full matrices & cross-runner launch commands: [`docs/GETTING-STARTED.md`](docs/GETTING-STARTED.md)):

1. **Recommend a starter mode from Step 1 detection**: 1 runner + no Orca -> **Mode A** (single agent, separate read-only session for `ship-review`); 2+ runners + no Orca -> **Mode B** (cross-runner hybrid, no Claude/Antigravity subscription required); `orca` / `~/.orca` present -> **Mode C** (start minimal with `dispatcher` + `<project>-lead` using [`templates/orca-bots/BOT-SOUL-TEMPLATE.md`](templates/orca-bots/BOT-SOUL-TEMPLATE.md)).
2. **Onboard the first project**: Flow A (existing repo) -> check if `AGENTS.md` / `CLAUDE.md` exist (create from `templates/pattern-b/` only if absent; otherwise diff and merge after confirmation), run `f-hooks install --repo <repo>`, and run `f-codemap <repo> --doctor` (preview with `--upgrade --dry-run` or `f-codemap <repo>`, or use `sidecar` mode for project-managed maps, before `--write`); Flow B (0->1) -> `product-discovery` then `f-new-project <slug> --stack <python|node|go|auto|godot|mixed>` (language CI templates are generated for `python`/`node`/`go` only). Register local routing in `~/.config/f-team/config.env`, the Pattern B pointer, and (when paired) `[projects.<slug>]` in `~/.config/tt/factory.toml` (`0600`, outside Git).
3. **Kick off the first vertical slice (or custom 3–8 stage pipeline)**: run `f-task-sync board <slug>` (paired: `tt-sync board`), register the task (edit queued `waiting`/`ready`/`todo` tasks in place with `--append-note`), chain slices with `--after <id>` (paired: `tt` slicing in [`docs/GETTING-STARTED.md`](docs/GETTING-STARTED.md) §2.3), and invoke universal skills (`grill-me`, `task-loop`, `ship-review` + `f-ship-preflight`). The 7-stage software pipeline is only the default preset: for non-software or custom 3–8 stage workflows (content/video, research, ops/marketing), run [`pipeline-builder`](skills/pipeline-builder/SKILL.md) (Schema v1 parity with `tt`, `sensing.worktree_roles=false`, `sensing.pr_ci=false`).

## 10. Mandatory Guardrails & Optional Components

- **Backlog first, update in place**: run `f-task-sync board` (paired: `tt-sync board`) before starting anything. More requirements for an unstarted task (`waiting` / `ready` / `todo`) on the same topic go into that task with `f-task-sync update <id> --append-note "<requirement>"` (paired: `tt-sync update <id> --append-note "<requirement>"`), never into a duplicate `add`. Chain dependent slices with `--after <id>`.
- **Decision before ask**: `f-decide match --project <project> --topic "<question>"` (paired: `tt-mem match`) before any question to the Owner; on `MUST_ASK` or no match, send a conversational, full-context Decision Card (5 self-contained blocks, zero bare internal IDs/SHAs/jargon — see [`skills/task-loop/SKILL.md`](skills/task-loop/SKILL.md#2-decision-before-ask-loop-0-token-decision-brain)).
- **Independent review on any runner**: C1+ changes get the [`ship-review`](skills/ship-review/SKILL.md) skill in a non-author, read-only session at the author's model tier or above. It starts with the 0-token `f-ship-preflight` (`f-ship-preflight --local-only` for no-push repos: disables Git network protocols, sets offline env vars and blocks direct `gh` calls inside the preflight tool itself, though repo check/test scripts are not OS-sandboxed — keep external read-only/network isolation for confidential or untrusted repos) and ends with `VERDICT: SHIP | NEEDS_WORK | BLOCKED` pinned to the 40-char head SHA. Claude Code `/ship` remains an option where it is available.
- **Pattern B**: the pointer, `~/.config/f-team/config.env`, `~/.config/tt/*` and `~/.orca/bots/*` never enter Git.
- **Zero secrets in Git**: tokens and keys live in external `chmod 600` files; run `gitleaks detect --no-git --source . --redact` before pushing.
- **Hard blocks without explicit human approval**: push to `main`, force-push, `git worktree prune`, `git gc --prune`, `git reflog expire`, piping `curl` into a shell, reading secret files.

| Optional component | Default | Where |
|---|---|---|
| `tracking-task` (`tt`) | Off: `F-Team` works alone | §3 |
| Hub MCP (`tt mcp`) | Off: CLIs give full parity | §7 |
| Runners beyond the first | Uninstalled ones `SKIP` | §4 |
| Orca bot roster | Off | §7 |
| Second always-on SRE host (webhook pusher, `tt-hubd`) | Off (`WEBHOOK_ENABLED=0`) | [`docs/05-sre-deployment-and-workstation.md`](docs/05-sre-deployment-and-workstation.md) |
| Background schedules | Off: needs the user's explicit consent | [`docs/02-setup-0-to-1.md`](docs/02-setup-0-to-1.md) §6 |

## 11. Deep Specs (single sources)

| Need | Read |
|---|---|
| Post-install onboarding: Mode A/B/C, Flow A/B playbook, 7-stage matrix, cross-runner parity | [`docs/GETTING-STARTED.md`](docs/GETTING-STARTED.md), [`templates/orca-bots/BOT-SOUL-TEMPLATE.md`](templates/orca-bots/BOT-SOUL-TEMPLATE.md) |
| Daily operations: decisions, backlog, `tt-*` map, model choice, 40% handoff, slicing, review | [`docs/LLM-OPERATIONS.md`](docs/LLM-OPERATIONS.md) |
| Hook inventory, merge guarantees, check ids | [`docs/06-harness-hooks.md`](docs/06-harness-hooks.md) |
| Standalone vs paired, command ownership | [`docs/PAIRING-WITH-TRACKING-TASK.md`](docs/PAIRING-WITH-TRACKING-TASK.md) |
| Step-by-step Orca quickstart and readiness checklist | [`docs/QUICKSTART-ORCA.md`](docs/QUICKSTART-ORCA.md) |
| Workflows: 7 stages, Decision Brain, C0–C3, same-SHA merge | [`docs/03-workflows.md`](docs/03-workflows.md) |
| End-to-end walkthrough | [`docs/WALKTHROUGH-E2E.md`](docs/WALKTHROUGH-E2E.md) |
| Repository rules for contributors and agents | [`AGENTS.md`](AGENTS.md) |
| Module map | [`docs/CODEMAP.md`](docs/CODEMAP.md) |
| Skills | [`skills/memory-distill/SKILL.md`](skills/memory-distill/SKILL.md), [`skills/factory-setup-doctor/SKILL.md`](skills/factory-setup-doctor/SKILL.md), [`skills/task-loop/SKILL.md`](skills/task-loop/SKILL.md), [`skills/ship-review/SKILL.md`](skills/ship-review/SKILL.md), [`skills/product-discovery/SKILL.md`](skills/product-discovery/SKILL.md), [`skills/grill-me/SKILL.md`](skills/grill-me/SKILL.md), [`skills/pipeline-builder/SKILL.md`](skills/pipeline-builder/SKILL.md) |
