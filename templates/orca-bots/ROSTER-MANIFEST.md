# Orca Bot Roster & Routing Manifest Template

Use this guide once **Orca is installed** to create the complete 6-role Personal Software Factory roster with consistent lowercase bot names (`dispatcher`, `architect`, `ui-director`, `<project>-lead`, `helpdesk`, `sre`).

> Replace `<project>` (e.g., `acme-shop` -> `acme-lead`) and `<url|command>` with your own project and optional MCP server endpoint/command. Never commit private URLs, tokens, or real internal hostnames into public repos.

---

## 1. Roster Architecture (6 Roles, Strict Separation of Concerns)

| Bot Name (`--name` / `bot:<name>`) | Role | Pipeline Stages Owned | Default Runner Tier | Core Boundary |
|---|---|---|---|---|
| `dispatcher` (`bot:dispatcher`) | Chief Dispatcher | `dispatch` (`triage`, `assign`) | Fast / Standard | Intake, `f-task-sync`, `f-notify`, `f-decide`, routing. **NEVER edits source code or writes engineering subtasks.** |
| `architect` (`bot:architect`) | Chief Architect | Flow B discovery, `review` (C3 final gate) | High-reasoning | C3 final gate, cross-system contracts, template & Anti-Rot governance, SRE architecture. |
| `ui-director` (`bot:ui-director`) | UI Director | `review` (major UI only) | High-reasoning + Browser | Real-browser inspection (0 console errors), anti-slop craft on major new pages/redesigns only. |
| `<project>-lead` (`bot:acme-lead`) | Project Commander | `spec -> dev -> test -> review -> done` | High-reasoning | Autonomous `grill-me`, frozen contract, vertical PR slicing, `/ship` review, same-SHA squash merge & `f-gc`. |
| `helpdesk` (`bot:helpdesk`) | Ad-hoc / Sandbox Engineer | Ad-hoc spikes & utilities | Fast / Standard | Works in `$HOME/.cache/factory-tmp/`; **NEVER merges, deploys, or packages without Owner approval.** |
| `sre` (`bot:sre`) | Deployment & Ops SRE | `deploy` (`sre`, `ship`) | Event-woken (0-token idle) | Read-only checks auto-complete; high-risk mutations MUST run read-only Preflight -> `block` -> Owner approval -> execute. |

---

## 2. Step 1 — Create the 6 Bots in Orca (UI or `--offer` Card)

Choose **either** method:

- **Option A — Orca UI (Recommended for first-time setup)**: Open Orca → **Bots → New Bot** and create `dispatcher`, `architect`, `ui-director`, `acme-lead`, `helpdesk`, and `sre`.
- **Option B — Orca CLI (`--offer` from a bot chat)**: `orca bot create` has NO positional name argument and NO `--description` flag. Instead, `--offer` posts an interactive **Create Bot** card in Orca that the Owner clicks to accept:

```bash
orca bot create --offer --name 'dispatcher'  --purpose 'Chief Dispatcher: intake, triage, routing, backlog and alert hub'
orca bot create --offer --name 'architect'   --purpose 'Chief Architect: Flow B discovery, C3 final gate and governance'
orca bot create --offer --name 'ui-director' --purpose 'UI Director: major UI and visual redesign real-browser gate'
orca bot create --offer --name 'acme-lead'   --purpose 'Project Commander for acme-shop (spec -> dev -> test -> review -> done)'
orca bot create --offer --name 'helpdesk'    --purpose 'Ad-hoc sandbox utility engineer (no premature merge, deploy, or package)'
orca bot create --offer --name 'sre'         --purpose 'Event-woken Deployment and Ops SRE (preflight -> block -> execute)'
```

> **Wait until the Owner has clicked Accept on every Create Bot card** before installing `SOUL.md` files in Step 2.

---

## 3. Step 2 — Install `SOUL.md` Templates Safely (Never Clobber Existing Files)

Run from the root of your cloned `F-Team` repository **only after each bot exists in `~/.orca/bots/<name>/`**. The loop below checks existence first and skips any existing `SOUL.md` so customized instructions are never overwritten:

```bash
for role in dispatcher architect ui-director helpdesk sre; do
  dst="$HOME/.orca/bots/${role}/SOUL.md"
  if [ ! -d "$HOME/.orca/bots/${role}" ]; then
    echo "[skip] bot '${role}' not created yet (create & accept in Orca first)"
  elif [ -f "$dst" ]; then
    echo "[keep] ${dst} already exists (refusing to overwrite)"
  else
    cp -n "templates/orca-bots/${role}/SOUL.md" "$dst"
    echo "[installed] ${dst}"
  fi
done

# Instantiate a Project-Lead SOUL for each repository you own (example: acme-shop -> acme-lead)
lead_dst="$HOME/.orca/bots/acme-lead/SOUL.md"
if [ ! -d "$HOME/.orca/bots/acme-lead" ]; then
  echo "[skip] bot 'acme-lead' not created yet (create & accept in Orca first)"
elif [ -f "$lead_dst" ]; then
  echo "[keep] ${lead_dst} already exists (refusing to overwrite)"
else
  sed 's/<PROJECT>/acme-shop/g' templates/orca-bots/project-lead/SOUL.md > "$lead_dst"
  echo "[installed] ${lead_dst}"
fi
```

---

## 4. Optional — Attach Shared MCP Tools (`orca bot tools add`)

The real syntax takes the MCP server `<url|command>` as the **positional argument** with `--name` and `--bot` (there is NO `--mcp` flag):

```bash
# Example: attach a local stdio MCP server (such as tracking-task's tt-mcp) to orchestration bots
for role in dispatcher architect acme-lead sre; do
  orca bot tools add "$HOME/.local/bin/tt-mcp" --name 'factory-hub' --bot "$role"
done

# Example: attach an HTTP/SSE MCP endpoint to ui-director
# orca bot tools add 'http://127.0.0.1:8765/mcp' --name 'browser' --bot 'ui-director'
```

> **Graceful Fallback (No MCP Server Required)**: Every bot works 100% standalone with zero MCP servers by calling `F-Team`'s zero-dependency local CLIs (`f-task-sync`, `f-decide`, `f-notify`, `f-verify-merge`, `f-gc`, `f-verify`). To upgrade to a shared 9-tool MCP + live 8-bit Kanban UI, see [`docs/PAIRING-WITH-TRACKING-TASK.md`](../../docs/PAIRING-WITH-TRACKING-TASK.md).

---

## 5. Cross-Project Routing Table (Reference for `bot:dispatcher`)

Keep your real routing table in your machine-local Pattern B pointer file (`~/.config/f-team/LOCAL-FACTORY-POINTER.md`) outside Git:

| Request Type / Trigger | Route To | Starting Stage | Escalation / Final Gate |
|---|---|---|---|
| New feature, bug fix, or refactor in `acme-shop` | `bot:acme-lead` | `spec` (or `dev` for C0/C1) | `C3` -> `bot:architect`; major UI -> `bot:ui-director` |
| Brand-new 0-to-1 product idea (Flow B) | `bot:architect` | `spec` (`product-discovery`) | Owner GO gate -> `f-new-project` -> `bot:<project>-lead` |
| Security hook, CI, workstation SSOT, or cross-repo contract | `bot:architect` | `spec` | C3 final gate + Anti-Rot verification (`f-verify`) |
| One-off script, spike, or temp diagnostic | `bot:helpdesk` | `dev` (sandbox) | Owner approval required before merge/deploy/package |
| Production deploy, restart, healthcheck, or alert triage | `bot:sre` | `deploy` | High-risk mutation: read-only Preflight -> `block` -> Owner approval |
| Unclear priority, cross-project conflict, or `f-notify` alert | `bot:dispatcher` | `dispatch` | `f-decide match` -> conversational, full-context Decision Card (`skills/task-loop/SKILL.md` §2) if `MUST_ASK`/conflict |
