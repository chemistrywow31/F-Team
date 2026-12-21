# Workstation Architecture & Rebuild SSOT (Template — Store in Private Backup Repo Only)

> **ZERO-SECRET RULE**: NEVER store API keys, tokens, passwords, private keys, real webhook URLs, or `.env` values in this document. Keep this file in your **private** workstation backup repository (never in a public repo like `F-Team`).

## 1. Host Topology
| Host Role | Placeholder | OS / Arch | Responsibility |
|---|---|---|---|
| Control Workstation | `<CONTROL_HOST>` | macOS / Linux | Orca IDE, multi-runner dev sessions, `f-task-sync`, `f-decide`, `f-notify`, outbound SRE webhook pusher |
| Deployment Host (Optional) | `<DEPLOY_HOST>` | Linux / macOS | Production services, event-woken 0-token idle `SRE` agent, live healthchecks & backups |

## 2. Canonical Directory Layout & Root Hygiene
| Path | Purpose | Hygiene Rule |
|---|---|---|
| `$HOME/repos/` (or `$HOME/projects/`) | Primary Git checkouts (protected parent root) | **Zero stray files, zero temp dirs, zero ad-hoc worktrees** (`FTEAM_PROTECTED_ROOTS`) |
| `$HOME/workspaces/<repo>/` | Isolated Orca / Git child worktrees | Cleaned immediately post-merge via `f-gc` |
| `$HOME/.local/bin/` | Symlinked F-Team CLIs (`f-*`) | Managed idempotently by `install.sh` / `f-bootstrap` |
| `$HOME/.agents/skills/` | Global portable skills (`factory-setup-doctor`, `memory-distill`, `task-loop`, `ship-review`, `grill-me`, `product-discovery`, `pipeline-builder`) | Symlinked by `f-bootstrap --with-skills` |
| `$HOME/.cache/factory-tmp/` | Ephemeral scratch files, spikes, build artifacts | Auto-cleaned >7 days via launchd/cron |
| `$HOME/.config/f-team/` | Machine-local `config.env`, `LOCAL-FACTORY-POINTER.md`, `webhook.env` (`0600`) | Strictly outside Git (`webhook.env` NEVER backed up in plaintext) |
| `$HOME/.local/share/f-team/` | SQLite state (`tasks.sqlite3`, `decisions.sqlite3`), `active/`, `alerts/` | Local durable state |

## 3. Installed AI Runners & Pattern B Mounts
List only the runners installed on this machine (graceful fallback handles missing runners):

| Runner | Global Rule Symlink (Pattern B) | Hook Config (`f-hooks install`) | Optional MCP Mount |
|---|---|---|---|
| Claude Code | `~/.claude/CLAUDE.md` -> `~/.config/f-team/LOCAL-FACTORY-POINTER.md` | `~/.claude/settings.json` | `~/.claude.json` / Orca |
| Codex | `~/.codex/AGENTS.md` -> `~/.config/f-team/LOCAL-FACTORY-POINTER.md` | `~/.codex/hooks.json` + `~/.codex/rules/f-team-safety.rules` | `~/.codex/config.toml` |
| Antigravity / Gemini | `~/.gemini/config/GEMINI.md` + `~/.gemini/GEMINI.md` -> `~/.config/f-team/LOCAL-FACTORY-POINTER.md` | `~/.gemini/config/hooks.json` | `<your runner's MCP config file>` |
| Grok CLI | `~/.grok/AGENTS.md` -> `~/.config/f-team/LOCAL-FACTORY-POINTER.md` | `~/.grok/hooks/f-team-*.json` + `~/.grok/config.toml` | `~/.grok/config.toml` |

## 4. Background Services (`launchd` / `cron`)
| Service Label | Schedule | Command | Log Path |
|---|---|---|---|
| `io.f-team.reconcile` | Every 30m | `f-task-sync reconcile` | `~/.cache/f-team-logs/reconcile.out.log` |
| `io.f-team.tmp-clean` | Daily 04:15 | Clean `~/.cache/factory-tmp` >7d | `~/.cache/f-team-logs/tmp-clean.out.log` |
| `io.f-team.sre-pusher` (optional) | Every 60s / on-event | `sre-webhook-pusher.py` | `~/.cache/f-team-logs/sre-pusher.out.log` |

## 5. Orca Bot Roster & Routing Summary
- `Dispatcher` (`~/.orca/bots/dispatcher/SOUL.md`): `dispatch` intake, routing, `f-task-sync`, `f-notify`, `f-decide`
- `Architect` (`~/.orca/bots/architect/SOUL.md`): Flow B discovery, C3 final gate, template & Anti-Rot governance
- `UI-Director` (`~/.orca/bots/ui-director/SOUL.md`): C2/C3 major UI browser gate
- `<PROJECT>-Lead` (`~/.orca/bots/<project>-lead/SOUL.md`): `spec -> dev -> test -> review -> done`
- `Helpdesk` (`~/.orca/bots/helpdesk/SOUL.md`): sandbox spikes & temp scripts
- `SRE` (`~/.orca/bots/sre/SOUL.md`): `deploy` on `<DEPLOY_HOST>` (preflight -> `block` -> Owner approval -> execute)

## 6. Bare-Metal Rebuild Procedure
1. Install base toolchain (`git`, `python3`, `gh`, `ruff`, `gitleaks`, Orca, and your chosen AI runner(s)).
2. Clone `F-Team` and your private workstation backup repo.
3. Restore non-secret templates & `LOCAL-FACTORY-POINTER.md`, then run:
   ```bash
   f-bootstrap --dry-run
   f-bootstrap --with-skills --init-decisions --link-rules "$HOME/.config/f-team/LOCAL-FACTORY-POINTER.md" --verify   # also re-wires runner hooks (f-hooks install)
   ```
4. Complete every item in `MANUAL-SECRETS-CHECKLIST.md` (`chmod 0600` files and CLI logins).
5. Run `f-verify --json` and confirm **`0 FAIL`**.

## 7. Anti-Rot Discipline (MANDATORY)
Any change to ANY of the following MUST update this SSOT + bootstrap + read-only verify + zero-secret backup **in the same task** and pass `f-verify` (`0 FAIL`):
1. Background services (`launchd` plists / `cron` / `systemd` timers)
2. Shared hooks or `f-*` CLIs
3. Runner MCP servers or global rule symlinks
4. Non-secret factory configs (`config.env` schema, pipeline blueprints)
5. Protected root locks (`FTEAM_PROTECTED_ROOTS`)
6. Orca bot roster or routing table
