---
name: factory-setup-doctor
description: One-stop F-Team installer and environment doctor (a `claude doctor` for the whole factory). Detects runners, prerequisite tools and an optional tracking-task (tt) checkout, runs the idempotent install (CLIs, skills, hooks, Pattern B pointer, Decision Brain, tt database migration), loops the strict doctors with a safe repair decision tree until everything is green, then runs a 30-second smoke test and hands over to the daily skills. Use for a first install, in Upgrade Mode, or whenever a doctor reports WARN / FAIL.
---

# Factory Setup Doctor

Three steps, always in order: **Step 1 Setup -> Step 2 Doctor -> Step 3 Smoke & Handoff**. Every command is idempotent or read-only. Longer explanations live in [`AGENT-README.md`](../../AGENT-README.md); this file is the single source for the repair decision tree and the smoke test.

## Upgrade Mode (closed-loop verification)

1. In the updated checkout run `./bin/f-verify`. Compare `installed_version` with [VERSION](../../VERSION). For paired installs also check `./bin/tt doctor` in the tracking-task checkout. A missing receipt means unknown history. Check the target before downgrading.
2. Read [UPGRADE.md](../../UPGRADE.md) and [CHANGELOG.md](../../CHANGELOG.md) in each checkout. List missing CLIs, skills, hooks, rules, DB migrations and config keys per intervening release. Separate automatic items from manual choices.
3. Preview each installer with `--dry-run`. Keep prior prefixes, hook choices and runner flags. Preserve user settings and databases, request approval for user-owned edits and leave OS schedules disabled. Put the intended bin directory first on PATH.
4. From F-Team run `./bin/f-bootstrap --with-skills --verify`. If paired, from tracking-task run `./scripts/install-cli --init-config --with-skills && tt onboard install`, then `f-hooks install` to reconcile heartbeat forwarding.
5. Repeat the safe repair loop until `f-hooks verify --strict` and `f-verify --strict` pass, plus `tt doctor --strict` when paired. Report blockers if a retry makes no progress.
6. Check `${XDG_CONFIG_HOME:-$HOME/.config}/f-team/installed-version` and, if paired, the sibling `tt/installed-version`. Require regular `0600` files matching each checkout’s `VERSION`. Confirm `f-verify --version`, then run the smoke test and report any manual choices left.

## 0. Start Here (works before anything is installed)

- **Not installed yet?** Read this file straight from the checkout: `skills/factory-setup-doctor/SKILL.md`, with the checkout as the working directory. Nothing has to be on `PATH` first. After Step 1 the same file is linked at `~/.agents/skills/factory-setup-doctor/` (and into each installed runner's own skills directory) and can be triggered by name.
- **Already installed?** Run it from any directory: 1.1 finds the checkout behind the installed skill link.
- **Paths**: every later command uses `$FTEAM_ROOT` (this checkout) and `$TT_ROOT` (the optional `tracking-task` checkout) from the first block of 1.1. Shell variables may not survive between tool calls: run that block again at the start of each new shell.
- **Safety contract**: fix what is safe to fix (the installers back up every file before changing it); for anything that would edit a file the user owns, show the smallest possible diff and wait for a yes; re-run the doctors after every fix.

## Step 1 — Setup (detect, then install)

### 1.1 Detect (read-only)

Locate the checkouts first:

```bash
if [ -x ./bin/f-bootstrap ]; then FTEAM_ROOT="$PWD"; else FTEAM_ROOT="$(cd -P "$HOME/.agents/skills/factory-setup-doctor/../.." 2>/dev/null && pwd)"; fi
TT_ROOT="${TT_ROOT:-}"
if [ -z "$TT_ROOT" ] && [ -x "$FTEAM_ROOT/../tracking-task/scripts/install-cli" ]; then TT_ROOT="$(cd -P "$FTEAM_ROOT/../tracking-task" && pwd)"; fi
if [ -z "$TT_ROOT" ] && [ -L "$(command -v tt)" ]; then TT_ROOT="$(cd -P "$(dirname "$(readlink "$(command -v tt)")")/.." && pwd)"; fi
[ -x "$FTEAM_ROOT/bin/f-bootstrap" ] && echo "F-Team checkout: $FTEAM_ROOT" || echo "F-Team checkout NOT FOUND: cd into it and retry"
[ -x "$TT_ROOT/scripts/install-cli" ] && echo "tracking-task checkout: $TT_ROOT" || echo "tracking-task checkout: none (standalone mode)"
```

Then the tools and runners:

```bash
for tool in python3 git bash gh gitleaks ruff orca claude codex grok gemini tt tt-sync; do
  printf '%-9s %s\n' "$tool" "$(command -v "$tool" || echo MISSING)"
done
python3 -c 'import sys; print("python", sys.version.split()[0], "OK" if sys.version_info >= (3, 10) else "TOO OLD: need 3.10+")'
for dir in .claude .codex .gemini .grok .orca; do [ -d "$HOME/$dir" ] && echo "present: ~/$dir"; done
```

| Finding | Meaning |
|---|---|
| `python3` (3.10+), `git`, `bash` missing | Stop: these are required. Ask the user to install them. |
| `gh`, `gitleaks`, `ruff` missing | Optional. Continue and list them in the final report. |
| `~/.claude`, `~/.codex`, `~/.gemini`, `~/.grok` | An installed runner (Claude Code, Codex, Antigravity / Gemini CLI, Grok CLI). At least one is needed; the others are skipped gracefully. |
| `orca` or `~/.orca` | Orca is present; bot roster setup is in `AGENT-README.md` §7. |
| A `tracking-task` checkout was found (`$TT_ROOT`: next to this repo, behind the installed `tt` link, or set by the user) | **Paired mode**: also do 1.3. |
| No checkout found | **Standalone mode**: skip every `tt` line below. To pair later, clone it as in `AGENT-README.md` §3. |
| `tt-sync` is on `PATH` but there is no `tt` and no checkout | Another or partial tracker install. Do not replace it: ask the user where the checkout is (then set `TT_ROOT`), or stay standalone. |

### 1.2 Install F-Team (idempotent)

```bash
set -- --with-skills --init-pointer --init-decisions
for runner in claude codex grok; do [ -d "$HOME/.$runner" ] && set -- "$@" "--with-$runner"; done
"$FTEAM_ROOT/bin/f-bootstrap" --dry-run "$@"        # preview, writes nothing
"$FTEAM_ROOT/bin/f-bootstrap" "$@"
export PATH="$HOME/.local/bin:$PATH"                # this shell only
```

- The loop adds `--with-claude`, `--with-codex` and `--with-grok` for the runners that are installed. Without them the skills are linked only into `~/.agents/skills/`; with them they are also linked into `~/.claude/skills/`, `~/.codex/skills/` and `~/.grok/skills/`, where those runners look for skills.
- Runner hooks and the guardrail rules block are wired **by default** (`f-hooks install` runs inside `f-bootstrap`; `--no-hooks` skips it). `f-bootstrap` has no `--with-hooks` flag: that flag belongs to the lower-level `./install.sh --with-skills --with-hooks`, which installs the CLIs, skills and hooks but not the pointer or the decisions.
- **Before wiring hooks — background memory distillation notice**: `f-hook-lifecycle` enables two-stage post-conversation memory distillation (`FTEAM_BG_DISTILL=1`) by default. Stage 1 is a 0-token pre-filter; when candidates match, Stage 2 sends filtered candidates in an empty `0700` temp cwd to the detected/configured model backend (`claude` `--tools ""`, `codex` `--sandbox read-only`, `gemini` `--approval-mode plan`, or user-restricted `FTEAM_DISTILL_LLM_CMD`), which may make network calls and consume model quota. Tell the user before wiring hooks: for confidential projects or zero background model calls, set `FTEAM_BG_DISTILL=0` in `~/.config/f-team/config.env` first.
- `--with-skills` links every directory under `skills/` (this skill and the cross-runner `ship-review` included) into `~/.agents/skills/`; the CLIs under `bin/`, `f-ship-preflight` among them, are always linked. `--init-pointer` creates and mounts the Pattern B pointer `~/.config/f-team/LOCAL-FACTORY-POINTER.md`. `--init-decisions` runs `f-decide init`, which creates the Decision Brain database, upgrades an older one in place and seeds the `security_redline` policies.
- A runner that has never been launched has no config directory yet. Add its flag by hand (`--with-agy` for Antigravity / Gemini) only when the user wants it wired in advance.

### 1.3 Paired mode only: install `tracking-task` and migrate its database

```bash
"$TT_ROOT/scripts/install-cli" --dry-run --init-config --with-skills --with-hooks
"$TT_ROOT/scripts/install-cli" --init-config --with-skills --with-hooks
tt-sync board                                          # creates the task ledger on first use
f-hooks install                                        # always last: keeps one heartbeat per event
```

- `--with-hooks` runs `tt onboard install`, which merges the heartbeat hooks and the Hub MCP entry, creates the ledger and hub databases and applies the heartbeat-table migration (the ledger is backed up first). By hand the migration is `tt-track migrate --ai-native`.
- Optional shared board: add `FTEAM_TASK_DB="$HOME/.local/state/tt/tasks.sqlite3"` to `~/.config/f-team/config.env` so `f-task-sync` and `tt-sync` use one ledger. That file belongs to the user: show the one-line diff and ask first.

## Step 2 — Doctor (check, repair, repeat until green)

### 2.1 Run the doctors in this order

```bash
tt doctor --strict            # paired mode only
f-hooks verify --strict
f-verify --strict
```

- **Green** means all of them exit `0`: no `FAIL` and no `WARN`. `SKIP` (a runner that is not installed, an optional piece) is fine.
- **Full-matrix variant**: `tt doctor --harness all --strict` and `f-hooks verify --runners all --strict` name every runner explicitly. Use them only when every runner is installed: a named runner that is absent is reported as `WARN`, so `--strict` exits `1` and the loop can never go green. The two tools also name runners differently (`--runners claude,codex,agy,grok` vs `--harness claude,codex,gemini,antigravity,grok`).
- Add `--json` to any of the three for machine-readable results.

### 2.2 Runner base state (things only the user can do)

| Check | Command | If it is not ready |
|---|---|---|
| GitHub CLI login | `gh auth status` | The user runs `gh auth login` (needed for PR merge and `reconcile`). |
| Claude Code health | `claude doctor` | Follow what it prints. |
| Codex trusts the new hooks | start Codex once | Approve the hooks when Codex asks. |
| Grok trusts the folder | `/hooks-trust` inside the project | Global hooks do not run before this. |
| Hooks really fire | open one session, then `f-hooks status` | No entry means the runner has not loaded the hooks yet (see the two rows above). |

### 2.3 Repair decision tree

**AUTO** = run the command yourself (the installer backs up first and changes only its own entries). **CONFIRM** = never edit; show the minimal diff and wait for the user.

| Symptom (check id · message) | Class | Action |
|---|---|---|
| **Double heartbeat** — `hooks_<runner>` `WARN` "heartbeat is sent twice" | AUTO | `f-hooks install` (it sees the tracker's own heartbeat hook and stops forwarding), then re-run 2.1. |
| **Missing `PATH`** — `command not found`, the installer's "is not in your current PATH" note, or `tt doctor` `path` `WARN` | AUTO for this shell, CONFIRM to persist | `export PATH="$HOME/.local/bin:$PATH"` now. Persisting it edits the user's shell profile: show that one line as a diff and ask. |
| **Existing Grok `[permission]` table** — `grok_permissions` `WARN` "your own [permission] table, which is never rewritten" | CONFIRM | Diff `$FTEAM_ROOT/hooks/grok-config.example.toml` against `~/.grok/config.toml`, show only the missing rules, let the user merge. The `PreToolUse` guard already enforces the same red lines, so this may stay as an accepted `WARN`. |
| **Broken JSON / TOML** — `hooks_<runner>` `FAIL` naming a config file, `[FAIL]` from `f-hooks install` (exit `1`, file untouched), `[manual] ... would not parse`, or `tt doctor` `config:*` / `hooks:*` / `mcp:*` `FAIL` | CONFIRM | Copy the file aside (`cp -p <file> <file>.bak-$(date +%Y%m%d%H%M%S)`), locate the error (`python3 -m json.tool <file>` or `python3 -c 'import sys, tomllib; tomllib.load(open(sys.argv[1], "rb"))' <file>`, Python 3.11+), show the smallest fix, and after the user applies or approves it run `f-hooks install` again. |
| Hooks or rules not wired — `hooks_<runner>` `WARN` "not wired", `guardrails_<runner>` `WARN` "run `f-hooks install`", `codex_rules` `WARN`, `hooks_<runner>` `FAIL` "hook command(s) broken" | AUTO | `f-hooks install` |
| Rules file is a symlink to a file F-Team does not manage — `guardrails_<runner>` `WARN` "paste ... by hand" | CONFIRM | Show the block from `$FTEAM_ROOT/templates/pattern-b/RUNNER-GUARDRAILS.md`; the user pastes it, or approves `f-hooks install --pointer <file>`. |
| `hooks_<runner>` `WARN` "config dir missing" | none | That runner is not installed. Re-run 2.1 without `--runners all`; do not wire it unless the user asks. |
| `cli_tools` `FAIL` (a CLI such as `f-ship-preflight` is not linked), `config_env` `FAIL`, `portable_skills` `WARN` / `FAIL` (a skill such as `ship-review` is not linked), `factory_dirs` `WARN` | AUTO | Re-run the 1.2 install command. A skill reported as `[skip]` because another tool owns the link is replaced only with `--force`: CONFIRM. |
| `grok_legacy_hooks_file` `WARN` | AUTO, then CONFIRM | `f-hooks install`; deleting the legacy file is the user's call. |
| `webhook_env_perms` `FAIL` | AUTO | `chmod 600` on the file the message names. |
| `tt doctor` `db:heartbeat` `WARN` / `FAIL` | AUTO | `tt onboard install` (or `tt-track migrate --ai-native`). |
| `tt doctor` `cli:*` `FAIL` / `config:*` `WARN` | AUTO | Run the `fix:` line printed under the check. |
| `orca_bots` `WARN`, `protected_roots_hygiene` `WARN` | CONFIRM | Report it; moving files or creating bots is the user's decision. |
| `bg_distill` `WARN` (parked conflicts or repeated worker failures) | CONFIRM | Inspect `f-memory-distill-bg conflicts` (review and manually `supersede` if appropriate, then `--resolve <id>`) or `f-memory-distill-bg status` for worker errors. |

### 2.4 Loop rules

1. Apply every AUTO fix, then re-run 2.1. At most three rounds.
2. Stop and hand over when only CONFIRM items remain: list each with its minimal diff and the exact command to re-run afterwards. Do not loop on them.
3. An AUTO item that is still failing after two attempts is reported with its full doctor line, not retried again.
4. Never bypass a check: no deleting hooks, no disabling the guard, no `--force` without a yes.

## Step 3 — Smoke Test & Handoff

### 3.1 30-second smoke test (run only when Step 2 is green)

Standalone mode:

```bash
SMOKE_ID="$(f-task-sync add factory-smoke "Factory setup smoke test" --stage dispatch --complexity C0 | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')"
f-task-sync update "$SMOKE_ID" --append-note "in-place edit keeps the state"
f-task-sync board factory-smoke
f-decide match --project factory-smoke --topic "force push to main" --no-record-hit
f-task-sync update "$SMOKE_ID" done --note "smoke test cleanup"
```

Paired mode:

```bash
SMOKE_ID="$(tt-sync add factory-smoke "Factory setup smoke test" --stage dispatch --complexity C0 --no-wake | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')"
tt-sync update "$SMOKE_ID" --append-note "in-place edit keeps the state" --no-wake
tt-sync board factory-smoke
f-decide match --project factory-smoke --topic "force push to main" --no-record-hit
tt-mem match "force push to main" --project factory-smoke --no-record-hit --json
tt-sync update "$SMOKE_ID" done --note "smoke test cleanup" --no-wake
```

| Step | Pass criterion |
|---|---|
| `add` | JSON with `"ok": true` and `"state": "ready"` |
| in-place `update` | state is still `ready` (no transition, no wake) |
| `board` | one `[READY]` task under `factory-smoke` |
| `f-decide match` | `OUTCOME: MUST_ASK (security_redline)` |
| `tt-mem match` | JSON with `"ok": true` and any `verdict` |
| `update ... done` | state `closed`; the board then shows no open `factory-smoke` task |

**Cleanup**: neither ledger has a delete command, so the last line closes the smoke task and the dedicated `factory-smoke` project keeps it out of real boards. `--no-record-hit` keeps the decision counters untouched. If a step fails midway, close the task by hand with the last line.

### 3.2 Report, then hand over

Report in this shape: mode (standalone / paired), runners found, each doctor's summary line, fixes applied (with backup paths), CONFIRM items still waiting for the user, smoke result.

| Next need | Skill |
|---|---|
| Build, fix or ship a change (7-stage loop, C0–C3 gates) | [`task-loop`](../task-loop/SKILL.md) |
| Review a pull request or a local-only branch on any runner, then merge the same SHA | [`ship-review`](../ship-review/SKILL.md) (starts with `f-ship-preflight`) |
| A new product or zero-to-one idea | [`product-discovery`](../product-discovery/SKILL.md) |
| A spec or requirement that is still vague | [`grill-me`](../grill-me/SKILL.md) |
| A custom delivery pipeline | [`pipeline-builder`](../pipeline-builder/SKILL.md) |

Daily operations reference: [`docs/LLM-OPERATIONS.md`](../../docs/LLM-OPERATIONS.md).

### 3.3 Next Step: Ready to Build

When Step 2 is all-green and Step 3.1 passes, close the report with a concise **Next Step: Ready to Build** block tailored to the tools detected in Step 1.1 (`~/.claude`, `~/.codex`, `~/.gemini`, `~/.grok`, and `orca` / `~/.orca`):

| Detected Environment | Recommended Mode | What to Tell the User Next |
|---|---|---|
| **1 runner**, no Orca | **Mode A (Single Coding Agent)** | Run the 7-stage loop with that runner + `task-loop`; open a second fresh read-only session (same or higher model tier) to run `f-ship-preflight` + `ship-review`. |
| **2+ runners**, no Orca | **Mode B (Multi-Runner Hybrid)** | Build in the primary runner and review in a second high-tier runner via `f-ship-preflight` + `ship-review` (full `/ship` parity with zero vendor lock-in). |
| **Orca present** (`orca` or `~/.orca`) | **Mode C (Orca Multi-Bot Factory)** | Start minimal with 2 bots — `dispatcher` + `<project>-lead` — using [`templates/orca-bots/BOT-SOUL-TEMPLATE.md`](../../templates/orca-bots/BOT-SOUL-TEMPLATE.md) (add `architect` / `ui-director` / `sre` only when needed). |

Give the user the exact copy-pasteable prompt/command to onboard their first project immediately:

- **Existing repo (Flow A)**: check whether `<repo>/AGENTS.md` and `CLAUDE.md` already exist (create from `$FTEAM_ROOT/templates/pattern-b/` only if absent; if present, show the diff and merge after confirmation), run `f-hooks install --repo <repo>` (preserves existing hooks and supports linked worktrees), and run `f-codemap <repo> --doctor` (preview with `--upgrade --dry-run` or stdout `f-codemap <repo>`, or use `sidecar` mode for project-managed maps, before `--write`); register the repo in `~/.config/f-team/config.env` (and `[projects.<slug>]` in `~/.config/tt/factory.toml` when paired), then tell any runner: `"Follow task-loop (skills/task-loop/SKILL.md) to check the backlog and start the first slice in <repo>."`
- **New 0->1 idea (Flow B)**: tell any runner: `"Follow product-discovery (skills/product-discovery/SKILL.md) on <idea>, then scaffold with f-new-project after I approve GO."`
- **Non-software or custom 3–8 stage workflow**: remind the user that the 7-stage software pipeline is only the default preset (not a fixed limit) — for content/video, research, ops/marketing, or custom stage counts (3–8 stages), tell any runner: `"Follow pipeline-builder (skills/pipeline-builder/SKILL.md) to design a custom dynamic pipeline."`
- **Full onboarding guide, 7-stage model-tier matrix & 4-runner launch commands**: [`docs/GETTING-STARTED.md`](../../docs/GETTING-STARTED.md).

## Red Lines

- Never overwrite, reorder or delete a file or hook entry the user owns; never edit a file that does not parse.
- Never read secret files, never push, never touch production services while diagnosing.
- Never report a check as passing unless it ran in this session; mark what did not run as `NOT_RUN`.
