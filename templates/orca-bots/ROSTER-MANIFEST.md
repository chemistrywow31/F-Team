# Orca Bot Roster & Routing Manifest Template

Copy-paste this setup directly once **Orca is installed** to spin up the complete 6-role Personal Software Factory roster.

> Replace `<PROJECT>` (e.g., `acme-shop`) and `<YOUR_MCP_NAME>` with your own project and optional MCP server names. Never commit private URLs, tokens, or real internal hostnames into public repos.

---

## 1. Roster Architecture (6 Roles, Strict Separation of Concerns)

| Bot Handle | Role | Pipeline Stages Owned | Default Runner Tier | Core Boundary |
|---|---|---|---|---|
| `Dispatcher` | Chief Dispatcher | `dispatch` (`triage`, `assign`) | Fast / Standard | Intake, `f-task-sync`, `f-notify`, `f-decide`, routing. **NEVER edits source code or writes engineering subtasks.** |
| `Architect` | Chief Architect | Flow B discovery, `review` (C3 final gate) | High-reasoning | C3 final gate, cross-system contracts, template & Anti-Rot governance, SRE architecture. |
| `UI-Director` | UI Director | `review` (major UI only) | High-reasoning + Browser | Real-browser inspection (0 console errors), anti-slop craft on major new pages/redesigns only. |
| `<PROJECT>-Lead` | Project Commander | `spec -> dev -> test -> review -> done` | High-reasoning | Autonomous `grill-me`, frozen contract, vertical PR slicing, `/ship` review, same-SHA squash merge & `f-gc`. |
| `Helpdesk` | Ad-hoc / Sandbox Engineer | Ad-hoc spikes & utilities | Fast / Standard | Works in `$HOME/.cache/factory-tmp/`; **NEVER merges, deploys, or packages without Owner approval.** |
| `SRE` | Deployment & Ops SRE | `deploy` (`sre`, `ship`) | Event-woken (0-token idle) | Read-only checks auto-complete; high-risk mutations MUST run read-only Preflight -> `block` -> Owner approval -> execute. |

---

## 2. Copy-Pasteable Bot Creation Commands

Run from the root of your cloned `F-Team` repository:

```bash
# 1. Create the 6 bots in Orca (adjust model/agent flags to match your installed runners)
orca bot create dispatcher   --description "Chief Dispatcher: intake, routing, backlog & alert hub"
orca bot create architect    --description "Chief Architect: Flow B discovery, C3 final gate & governance"
orca bot create ui-director  --description "UI Director: major UI & visual redesign real-browser gate"
orca bot create acme-lead    --description "Project Commander for acme-shop (spec -> dev -> test -> review -> done)"
orca bot create helpdesk     --description "Sandbox utility engineer (no premature merge/deploy/package)"
orca bot create sre          --description "Event-woken Deployment & Ops SRE (preflight -> block -> execute)"

# 2. Install each SOUL.md directly into ~/.orca/bots/<role>/SOUL.md
for role in dispatcher architect ui-director helpdesk sre; do
  mkdir -p "$HOME/.orca/bots/${role}"
  cp "templates/orca-bots/${role}/SOUL.md" "$HOME/.orca/bots/${role}/SOUL.md"
done

# Instantiate a Project-Lead SOUL for each repository you own (example: acme-shop)
mkdir -p "$HOME/.orca/bots/acme-lead"
sed 's/<PROJECT>/acme-shop/g' templates/orca-bots/project-lead/SOUL.md \
  > "$HOME/.orca/bots/acme-lead/SOUL.md"
```

---

## 3. Optional: Mount Shared MCP Tools on Bots

If you run a shared local MCP server (e.g., for unified task board, Decision Brain, or durable mailbox), attach it cleanly per bot:

```bash
# Attach read/write factory MCP tools to orchestration roles
for role in dispatcher architect acme-lead sre; do
  orca bot tools add "$role" --mcp factory-hub
done

# Give UI-Director browser inspection capability
orca bot tools add ui-director --mcp browser
```

> **Graceful Fallback (No MCP Server Required)**: Every bot works 100% out of the box with zero MCP servers by calling `F-Team`'s zero-dependency local CLIs (`f-task-sync`, `f-decide`, `f-notify`, `f-verify-merge`, `f-gc`, `f-verify`).

---

## 4. Cross-Project Routing Table (Reference for `Dispatcher`)

Keep your real routing table in your machine-local Pattern B pointer file (`~/.config/f-team/LOCAL-FACTORY-POINTER.md`) outside Git:

| Request Type / Trigger | Route To | Starting Stage | Escalation / Final Gate |
|---|---|---|---|
| New feature, bug fix, or refactor in `acme-shop` | `bot:acme-lead` | `spec` (or `dev` for C0/C1) | `C3` -> `bot:architect`; major UI -> `bot:ui-director` |
| Brand-new 0-to-1 product idea (Flow B) | `bot:architect` | `spec` (`product-discovery`) | Owner GO gate -> `f-new-project` -> `<project>-lead` |
| Security hook, CI, workstation SSOT, or cross-repo contract | `bot:architect` | `spec` | C3 final gate + Anti-Rot verification (`f-verify`) |
| One-off script, spike, or temp diagnostic | `bot:helpdesk` | `dev` (sandbox) | Owner approval required before merge/deploy/package |
| Production deploy, restart, healthcheck, or alert triage | `bot:sre` | `deploy` | High-risk mutation: read-only Preflight -> `block` -> Owner approval |
| Unclear priority, cross-project conflict, or `f-notify` alert | `bot:dispatcher` | `dispatch` | `f-decide match` -> 4-line Decision Card if `MUST_ASK`/conflict |
