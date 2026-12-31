# F-Team — Personal AI Software Factory (Open-Source Edition)

[繁體中文](README.md) · **English**

Quick Jump: [30s Start](#30-second-start) · [3 Modes](#3-ways-to-run-it) · [Platforms](#supported-platforms) · [Why It Works](#why-it-works) · [Architecture](#architecture) · [Skills](#the-7-skills) · [Docs](#docs)

**v0.5.0** · [Upgrade Checklist](UPGRADE.md) · [Changelog](CHANGELOG.md) · [Getting Started](docs/GETTING-STARTED.md)

After pulling updates into your existing checkout, run `./bin/f-verify` to check your installed version, or ask `factory-setup-doctor` to run Upgrade Mode to catch missing pieces and re-verify your setup.

> Put safety guardrails, backlog tracking, decision memory, and risk-tiered code review directly into your coding agent. Zero third-party Python dependencies, zero personal data in Git. Works natively with Claude Code, Codex, Antigravity, and Grok CLI — standalone or paired with `tracking-task` (`tt`).

> **This README is for humans. Hand [`AGENT-README.md`](AGENT-README.md) to your coding agent for setup steps and exact CLI specs.**

---

## 30-Second Start

Clone the repo (`git clone https://github.com/chemistrywow31/F-Team.git`), open your coding agent in that folder, and paste these 3 lines:

```text
Read AGENT-README.md in this repo root, then follow Step 1 -> 2 -> 3 in skills/factory-setup-doctor/SKILL.md to install and verify F-Team (and tracking-task if detected).
Back up before any automatic fix; if a change touches my own config files, show me the minimal diff and wait for my go-ahead.
Once everything is green, run the 30-second smoke test and report PASS / WARN / FAIL per check plus anything I still need to do manually.
```

Because the prompt points straight to files in this checkout, it works **before any global skill is installed**. Once installed, invoke the same skill by name (`factory-setup-doctor`).

## 3 Ways to Run It

No single-vendor subscription and no Orca required up front.

| Mode | What you need | How it runs |
|---|---|---|
| **Mode A · Single Agent** | Any 1 runner (Claude Code, Codex, Antigravity, or Grok CLI) | Local hooks, skills, and `f-task-sync` run the full 7-stage loop; open a separate read-only session for `ship-review`. |
| **Mode B · Multi-Runner Mix** | Any 2+ runners (no Orca, no Claude or Antigravity subscription needed) | Build in one runner, then have another high-tier runner run `f-ship-preflight` and `ship-review` for cross-model review. |
| **Mode C · Orca Multi-Bot Factory** | Orca (start small with `dispatcher` + `<project>-lead`) | Split intake from execution with the [Four-Pillar Bot Template](templates/orca-bots/BOT-SOUL-TEMPLATE.md); add `architect`, `ui-director`, or `sre` only when needed. |

Workflows, skills, L1 safety hooks, and independent review have **100% feature parity** across all 4 runners (managed guardrail blocks cover runners without native lifecycle hooks). See [**`docs/GETTING-STARTED.md`**](docs/GETTING-STARTED.md) for project onboarding, the 7-stage model-tier matrix, and per-runner launch commands.

## Supported Platforms

- **macOS & Linux**: Supported natively.
- **Windows**: Supported via **WSL2 (Ubuntu / Linux)** only. Keep repos and config/state directories (`~/.config/f-team`, `~/.local/...`) inside the **WSL2 Linux filesystem (ext4, e.g. `~/workspaces/...`)** — **never under `/mnt/c/...`** (DrvFs `0777` permissions break `0600` checks, trigger false `f-verify` failures, and crawl on I/O). Install coding agent CLIs and dev tools (`git`, `python3`, `gh`, `ruff`, `gitleaks`) inside WSL2 (LF line endings are enforced by `.gitattributes`).
- **Native Windows (PowerShell / CMD) & Git Bash**: Not supported for the full toolchain (depends on POSIX `fcntl` locks, `0600`/`os.fchmod` checks, Bash, extensionless executables, symlinks, and POSIX shell guards). Full setup notes: [`docs/02-setup-0-to-1.md`](docs/02-setup-0-to-1.md).

## Why It Works

- **Don't burn tokens on deterministic checks**: syntax linting, secret scanning, merge verification, and worktree cleanup belong to local 0-token tools; save model budget for judgment calls.
- **Discipline lives in hooks, not agent memory**: hooks block dangerous commands before they run. The agent gets a reminder to check the backlog and look up prior decisions.
- **Look up before acting or asking**: check the backlog before touching code and query decision memory before interrupting you — no duplicate tasks, no repeat questions.
- **Rigor scales with blast radius**: changes are tiered C0–C3 to set test depth and review scrutiny; once a pinned SHA clears review and CI, squash-merge and clean up.
- **Safe to open-source, easy to rebuild**: zero personal paths or secrets in Git; bootstrap a new machine with one command and verify read-only with `f-verify`.

## Architecture

```mermaid
flowchart LR
    You["You (Owner)"] --> Agent["Coding Agent<br/>Claude Code · Codex · Antigravity · Grok CLI"]
    Agent --> Hooks["Harness Hooks (Automatic)<br/>Safety redlines · Backlog nudge · 40% handoff"]
    Hooks --> Rules["Pattern B Rules<br/>Portable AGENTS.md in Git | Local pointer outside Git"]
    Rules --> Flow["Custom 3–8 Stage Pipeline<br/>Default software preset: dispatch → spec → dev → test → review → deploy → done"]
    Flow --> Gates["0-Token Gates<br/>Pre-commit → CI → Merge verify → Cleanup"]
    Flow -. Optional .-> TT["tracking-task (tt)<br/>Live board · Passive sensing · Cross-machine Hub"]
```

> **Custom 3–8 stage pipelines ([`pipeline-builder`](skills/pipeline-builder/SKILL.md))**: the 7-stage software flow is just the **Default Preset**. Adapt it for software variants or non-software work (content/video, research, ops) via a 5-question interview: ask your agent `"Use the pipeline-builder skill to design a custom pipeline for <project>"`. Standalone blueprints live in `~/.config/f-team/pipelines/<id>.json`; paired `tt` setups write `~/.config/tt/pipelines.json` (Schema v1 hot-reload). Four starter templates live in [`templates/pipelines/`](templates/pipelines/).

| Core Piece | What it is | Why it matters |
|---|---|---|
| **Harness** | The layer that wires rules, hooks, skills, and `f-*` CLIs into each coding agent. One idempotent install command, one read-only doctor (`f-verify`). | Same discipline across all 4 runners; uninstalled runners cleanly `SKIP`. |
| **Pattern B** | Two-layer rules: portable, leak-free `AGENTS.md` inside Git; local paths and private routing in a pointer file outside Git. | Open-source or share any repo safely while keeping local automation intact. |
| **Multi-Runner Safety Hooks** | Pre-execution guardrails (blocks force-push, direct push to `main`, reading secret files, destructive Git cleanup) plus lifecycle nudges (session start reminders, 40% context handoff). Append-only, backed up first, never overwrites your config. | Enforced mechanically at zero token cost instead of hoping the model remembers. |
| **Split with `tracking-task`** | `F-Team` owns rules, safety, and workflow and runs fine alone; [`tracking-task`](https://github.com/chemistrywow31/tracking-task) adds a live board, passive sensing, and a cross-machine Hub. | Start standalone, add `tt` later — no overlapping tools to reconcile. |

Full design (5 defense layers, 6-role roster, component map, C0–C3 matrix): [`docs/01-architecture.md`](docs/01-architecture.md).

## The 7 Skills

Trigger any skill in plain English (`"Use <skill-name> to ..."`), or with `/<skill-name>` in Claude Code once skills are linked.

| Skill | When to use it | What you do |
|---|---|---|
| [`factory-setup-doctor`](skills/factory-setup-doctor/SKILL.md) | First-time install, post-upgrade checks, or troubleshooting. Runs install, strict doctor, safe repairs, and a 30-second smoke test in one loop. | Paste the 3-line prompt above; approve the minimal diff if a user-owned config needs an edit. |
| [`task-loop`](skills/task-loop/SKILL.md) | Day-to-day feature work, bug fixes, and shipping. | State the goal; the agent only pings you on redlines or genuine trade-offs. |
| [`ship-review`](skills/ship-review/SKILL.md) | Reviewing a PR or local branch before merge. Identical flow across all 4 runners (no Claude subscription needed), starting with 0-token `f-ship-preflight` to pin the HEAD SHA. | Open a fresh read-only session and say `"Use ship-review to review PR 12"`. Pass `--local-only` for private/no-push repos (keeps the preflight tool offline without calling `gh`; not an OS sandbox for repo scripts — keep external read-only and network isolation for sensitive repos). |
| [`memory-distill`](skills/memory-distill/SKILL.md) | End-of-session memory capture, handoffs, or curating standing decisions. | Stage 1 runs a 0-token pre-filter (`Stop`/`SessionEnd`); only when candidates exist does Stage 2 run in an empty `0700` temp directory via the first detected CLI (`claude` `--tools ""`, `codex` `read-only`, `gemini` `plan`; egress/quota depends on that backend; Grok-only users must set `FTEAM_DISTILL_LLM_CMD` and restrict tools themselves). Set `FTEAM_BG_DISTILL=0` for zero background calls or confidential work. Conflicts and redlines park for review (`f-memory-distill-bg conflicts`). |
| [`product-discovery`](skills/product-discovery/SKILL.md) | Turning a raw idea into a concrete 0-to-1 plan. | Give a topic, review the 1-page opportunity brief, and make the go/no-go call. |
| [`grill-me`](skills/grill-me/SKILL.md) | Stress-testing a fuzzy spec before anyone writes code. | Answer one sharp question at a time (each comes with a recommended default). |
| [`pipeline-builder`](skills/pipeline-builder/SKILL.md) | Custom 3–8 stage workflows for software variants or non-software work (content/video, research, ops; 4 starter templates in [`templates/pipelines/`](templates/pipelines/)). | Run the 5-question interview to write `~/.config/f-team/pipelines/<id>.json` or paired `~/.config/tt/pipelines.json`. |

## What Still Needs You

Honest boundaries — F-Team refuses to automate these silently:

- **Trust new hooks**: approve hooks when Codex first starts; run `/hooks-trust` in Grok.
- **Auth & runner diagnostics**: run `gh auth login`, or `claude doctor` if Claude Code misbehaves.
- **Approve config edits**: the agent won't rewrite your own config files; it shows a minimal diff and waits.
- **Approve high-risk actions**: production changes, irreversible operations, force-pushes, and direct pushes to `main` always wait for your explicit approval.

## Docs

| Looking for | Read |
|---|---|
| Post-install guide (Modes A/B/C, onboarding, 7-stage matrix, 4-runner parity) | [`docs/GETTING-STARTED.md`](docs/GETTING-STARTED.md) |
| Prerequisites, 0-to-1 install, and Windows WSL2 guide | [`docs/02-setup-0-to-1.md`](docs/02-setup-0-to-1.md) |
| Full agent build & operations entry | [`AGENT-README.md`](AGENT-README.md) |
| Architecture & design rationale | [`docs/01-architecture.md`](docs/01-architecture.md) |
| Workflows (7 stages, Decision Brain, C0–C3, merge) & Code Map spec | [`docs/03-workflows.md`](docs/03-workflows.md), [`docs/CODEMAP-SPEC.md`](docs/CODEMAP-SPEC.md) |
| Pairing with `tracking-task` | [`docs/PAIRING-WITH-TRACKING-TASK.md`](docs/PAIRING-WITH-TRACKING-TASK.md) |
| End-to-end walkthrough on a sample project | [`docs/WALKTHROUGH-E2E.md`](docs/WALKTHROUGH-E2E.md) |
| Private overlay & multi-machine SRE setup | [`docs/04-private-overlay.md`](docs/04-private-overlay.md), [`docs/05-sre-deployment-and-workstation.md`](docs/05-sre-deployment-and-workstation.md) |
| Contributing, security policy & license | [`CONTRIBUTING.md`](CONTRIBUTING.md), [`SECURITY.md`](SECURITY.md), [`LICENSE`](LICENSE) (MIT) |
