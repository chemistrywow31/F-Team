# F-Team — Turnkey Orca Personal AI Software Factory (Open-Source Edition)

> **只要你的機器已經裝好 Orca，讀完這個倉庫就能 100% 從零複製整套「個人 AI 軟體工廠」——零第三方 Python 依賴、零私有耦合、零機密外洩，原生跨 Claude Code、Codex、Antigravity 與 Grok CLI。**

👉 **已經裝好 Orca？直接照下方指南從頭執行到底（免翻子文件）**：
- **端到端雙倉建置主手冊（下方直接內嵌）**：[`#llm-executable-two-repo-setup-guideline-f-team--tracking-task`](#llm-executable-two-repo-setup-guideline-f-team--tracking-task)（給任何 LLM 或開發者照順序複製貼上即可完成整套個人 AI 軟體工廠）
- **LLM／代理人日常操作手冊（8 大機制怎麼用）**：[`docs/LLM-OPERATIONS.md`](docs/LLM-OPERATIONS.md)｜**各執行器 Hook 盤點、自動安裝與體檢**：[`docs/06-harness-hooks.md`](docs/06-harness-hooks.md)
- **進階與專題子手冊**：[`docs/QUICKSTART-ORCA.md`](docs/QUICKSTART-ORCA.md)（獨立 `F-Team` 詳解）｜[`docs/PAIRING-WITH-TRACKING-TASK.md`](docs/PAIRING-WITH-TRACKING-TASK.md)（雙倉進階與完整 CLI 對照）｜[`docs/WALKTHROUGH-E2E.md`](docs/WALKTHROUGH-E2E.md)（`acme-shop` 7 階段＋SRE 實戰演練）

---

## LLM-Executable Two-Repo Setup Guideline (`F-Team` + `tracking-task`)

> **Execution Contract for LLMs & Humans**: Execute **Prerequisites -> Steps 1–5 -> Verification** top-to-bottom on a fresh machine. Every command is copy-pasteable, idempotent, zero third-party Python dependencies, and never clobbers existing user settings, hooks, rules files or foreign symlinks (hooks are merged append-only with a backup).

### 0. Prerequisites & Side-by-Side Directory Layout

- **Required tools**: `git`, `python3` (`>=3.10`), `bash`, **Orca** installed, plus **at least 1 supported AI runner** (`Claude Code` / `Codex` / `Antigravity` / `Grok CLI` — graceful fallback when only 1–2 runners are installed; uninstalled runners report `SKIP` in `f-verify` and keep `0 FAIL`).
- **Recommended optional tools**: `gh`, `ruff`, `gitleaks`.

Clone both repositories side-by-side into `$HOME/workspaces/` and put `$HOME/.local/bin` on `PATH`:

```bash
mkdir -p "$HOME/repos" "$HOME/workspaces" "$HOME/.local/bin" "$HOME/.agents/skills"
export PATH="$HOME/.local/bin:$PATH"   # persist this line in ~/.zshrc or ~/.bashrc

git clone https://github.com/chemistrywow31/F-Team.git "$HOME/workspaces/F-Team"
git clone https://github.com/chemistrywow31/tracking-task.git "$HOME/workspaces/tracking-task"
```

| Path | Ownership & Purpose | Boundary |
|---|---|---|
| `$HOME/workspaces/F-Team` | Workflow OS, Pattern B rules, C0–C3 gates, `f-*` CLIs, 6-role Bot `SOUL.md` templates | Public OSS repo (zero private state) |
| `$HOME/workspaces/tracking-task` | Live control plane, `tt-*` CLIs, 8-bit Web UI (`127.0.0.1:8764`), 9-tool MCP, canonical `pipeline-builder` | Public OSS repo (zero private state) |
| `$HOME/repos/` | Primary repo checkouts (`FTEAM_PROTECTED_ROOTS`) | Zero stray files / zero manual worktrees |
| `$HOME/.config/{f-team,tt}/` | Machine-local configs (`config.env`, `LOCAL-FACTORY-POINTER.md`, `local.json`, `pipelines.json`, `factory.toml`) | `chmod 600`, strictly **outside Git** |
| `$HOME/.local/{bin,state/tt,share/f-team}/` | Exposed `f-*` & `tt-*` CLI symlinks + local SQLite databases | Machine-local runtime state |

---

### Step 1 — Bootstrap `F-Team` (CLIs, Skills, Pattern B Pointer, Hooks, Doctor)

```bash
cd "$HOME/workspaces/F-Team"

# Optional dry-run preview (modifies nothing):
# ./bin/f-bootstrap --dry-run --with-skills --init-pointer --init-decisions

./bin/f-bootstrap --with-skills --init-pointer --init-decisions --verify
```

That single command is idempotent and does all of the following:

- Links all 14 `f-*` CLIs into `~/.local/bin/` and the portable skills (`task-loop`, `grill-me`, `product-discovery`, `pipeline-builder`) into `~/.agents/skills/`.
- Creates `~/.config/f-team/config.env` (`0600`, `FTEAM_PROTECTED_ROOTS="$HOME/repos"`) and `~/.config/f-team/LOCAL-FACTORY-POINTER.md` if absent — both live strictly outside Git; edit them with your own paths and bot routing.
- Symlinks the pointer into each **installed** runner's global rules file (`~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md`, `~/.gemini/config/GEMINI.md`, `~/.gemini/GEMINI.md`, `~/.grok/AGENTS.md`). Existing user files and foreign symlinks are never replaced (pass `--force` only to replace a foreign symlink).
- Runs `f-hooks install`: merges the safety guard and lifecycle hooks into each installed runner and upserts the managed guardrail block into its rules file (see Step 3).
- Seeds the `security_redline` policies (`f-decide init`) and runs the read-only doctor (`f-verify`).

A runner counts as installed when its config directory exists (`~/.claude`, `~/.codex`, `~/.gemini`, `~/.grok`). Add `--with-claude` / `--with-codex` / `--with-agy` / `--with-grok` to wire a runner before its first launch and to link runner-specific skill directories. Use `--no-hooks` to skip hook wiring, or `--link-rules <file>` to mount a pointer file kept elsewhere.

---

### Step 2 — Install `tracking-task` (`tt`) CLI, Skills & `0600` Configs

```bash
cd "$HOME/workspaces/tracking-task"

# Optional dry-run preview:
# ./scripts/install-cli --dry-run --init-config --with-skills

./scripts/install-cli --init-config --with-skills
# Optional runner-specific skill dirs: append --with-claude --with-codex --with-grok

# Enforce strict owner-only 0600 permissions (tt.paths requires 0600 on local.json) & initialize tasks.sqlite3
chmod 600 "$HOME/.config/tt/local.json" \
          "$HOME/.config/tt/pipelines.json" \
          "$HOME/.config/tt/factory.toml"
tt-sync board
```

- **Safe automatic skill handoff**: `./scripts/install-cli --with-skills` automatically upgrades an `F-Team`-owned `~/.agents/skills/pipeline-builder` symlink (`*/F-Team/skills/pipeline-builder`) to `tracking-task/skills/pipeline-builder` (printing `[upgrade]`, **no blanket `--force` needed**), while continuing to protect all other foreign symlinks/regular files. Re-running `F-Team`'s `f-bootstrap` later preserves `tt`'s canonical copy.
- **CLIs exposed in `~/.local/bin/`**: `tt`, `tt-sync`, `tt-sense`, `tt-hook-ping`, `tt-hook-ping.sh`, `tt-sre`, `tt-verify-merge`, `tt-gc`, `tt-mem`, `tt-mail`, `tt-mcp`, `tt-hub-mcp`, `tt-hubd`, `tt-hub-sync`, `tt-serve`, `tt-track`, `tt-hub-webhook-pusher`.
- **Optional (recommended) shared SQLite DB alignment**: set `FTEAM_TASK_DB="$HOME/.local/state/tt/tasks.sqlite3"` in `~/.config/f-team/config.env` so `f-task-sync`, `f-verify`, and `tt-sync` share the exact same task database; register your projects under `[projects.<slug>]` in `~/.config/tt/factory.toml`.

---

### Step 3 — Runner Hooks (Automatic), Heartbeat & Optional 9-Tool Hub MCP

Hooks were already wired by Step 1. Re-run and check them any time (both commands are idempotent / read-only):

```bash
f-hooks install     # append-only merge with backup; a second run changes nothing
f-hooks verify      # PASS / WARN / SKIP / FAIL per runner, executes the installed commands read-only
```

| Runner | Hook config written | Rules file | Declarative policy | What fires |
|---|---|---|---|---|
| **Claude Code** | `~/.claude/settings.json` | `~/.claude/CLAUDE.md` | — | `PreToolUse` guard · `SessionStart` reminder · `UserPromptSubmit` + `PostToolUse` 40% context check · `Stop` |
| **Codex CLI** | `~/.codex/hooks.json` | `~/.codex/AGENTS.md` | `~/.codex/rules/f-team-safety.rules` | same events (approve the new hooks when Codex asks on first launch) |
| **Antigravity / Gemini** | `~/.gemini/config/hooks.json` (named groups) | `~/.gemini/config/GEMINI.md`, `~/.gemini/GEMINI.md` | — | `PreToolUse` guard · `PreInvocation` / `PostToolUse` / `Stop` heartbeat; reminders come from the rules block |
| **Grok CLI** | `~/.grok/hooks/f-team-safety-guard.json`, `~/.grok/hooks/f-team-lifecycle.json` | `~/.grok/AGENTS.md` | `~/.grok/config.toml` `[permission]` | same events as Claude Code (global hooks run after `/hooks-trust`) |

- **Heartbeat to the live board**: once Step 2 has put `tt-hook-ping.sh` on `PATH`, the lifecycle hook forwards `session_start` / `tool_use` / `stop` to it automatically — no separate heartbeat hook to merge. If `tracking-task`'s own heartbeat hooks are wired too (its hook examples, or `tt onboard install` on upgraded versions), re-run `f-hooks install` afterwards: it detects them and stops forwarding, and `f-hooks verify` warns ("heartbeat is sent twice") until you do.
- **Runners without a matching native hook** follow the same rules from the managed guardrail block in their rules file; the doctor reports `WARN` whenever that block is missing, so nothing drops silently. Full inventory: [`docs/06-harness-hooks.md`](docs/06-harness-hooks.md).
- **Optional 9-tool Hub MCP** (`tt mcp`; the CLIs give full parity without it): `claude mcp add tt-hub -- tt mcp` · `codex mcp add tt-hub -- tt mcp` · for Antigravity, Gemini CLI and Grok merge the matching block from `tracking-task/examples/hub-mcp-client-configs.json`.
- **Per-repo L2 pre-commit hook**: `f-hooks install --repo <repo>` (new projects created by `f-new-project` already have it).

---

### Step 4 — Create the 6-Role Orca Bot Roster & Mount `SOUL.md`

Run `orca bot create --offer` **from an existing Orca bot chat** (or create all 6 bots directly in Orca UI **Bots → New Bot**). When using `--offer`, the **Owner must click Accept (Create bot)** on each card in Orca UI before mounting `SOUL.md`:

```bash
orca bot create --offer --name 'dispatcher'  --purpose 'Chief Dispatcher: intake, triage, routing, backlog and alert hub'
orca bot create --offer --name 'architect'   --purpose 'Chief Architect: Flow B discovery, C3 final gate and governance'
orca bot create --offer --name 'ui-director' --purpose 'UI Director: major UI and visual redesign real-browser gate'
orca bot create --offer --name 'acme-lead'   --purpose 'Project Commander for acme-shop (spec -> dev -> test -> review -> done)'
orca bot create --offer --name 'helpdesk'    --purpose 'Ad-hoc sandbox utility engineer (no premature merge, deploy, or package)'
orca bot create --offer --name 'sre'         --purpose 'Event-woken Deployment and Ops SRE (preflight -> block -> execute)'
```

After every bot exists under `$HOME/.orca/bots/<role>/`, mount each `F-Team` `SOUL.md` template safely (backing up Orca's 1-line `--purpose` starter file on brand-new bots while protecting any already-customized `SOUL.md`) and optionally attach the 9-tool `tt-mcp` Hub server:

```bash
cd "$HOME/workspaces/F-Team"
for role in dispatcher architect ui-director helpdesk sre; do
  dir="$HOME/.orca/bots/${role}"
  soul="${dir}/SOUL.md"
  [ -d "$dir" ] || continue
  if [ ! -e "$soul" ]; then
    cp -n "templates/orca-bots/${role}/SOUL.md" "$soul"
  elif [ "$(wc -l < "$soul")" -le 2 ] && [ ! -e "${soul}.bak" ]; then
    # Brand-new bot seeded by Orca with a 1-line starter SOUL.md: back up before replacing
    cp -n "$soul" "${soul}.bak"
    cp "templates/orca-bots/${role}/SOUL.md" "$soul"
  else
    echo "[keep] ${soul} already customized (inspect & merge templates/orca-bots/${role}/SOUL.md manually)"
  fi
done

# Instantiate a Project-Lead SOUL per owned repo (replace acme-shop / acme-lead with your project)
lead_dir="$HOME/.orca/bots/acme-lead"
lead_soul="${lead_dir}/SOUL.md"
if [ -d "$lead_dir" ]; then
  if [ ! -e "$lead_soul" ]; then
    sed 's/<PROJECT>/acme-shop/g' templates/orca-bots/project-lead/SOUL.md > "$lead_soul"
  elif [ "$(wc -l < "$lead_soul")" -le 2 ] && [ ! -e "${lead_soul}.bak" ]; then
    cp -n "$lead_soul" "${lead_soul}.bak"
    sed 's/<PROJECT>/acme-shop/g' templates/orca-bots/project-lead/SOUL.md > "$lead_soul"
  else
    echo "[keep] ${lead_soul} already customized (inspect & merge templates/orca-bots/project-lead/SOUL.md manually)"
  fi
fi

# Optional: mount 9-tool tt-mcp Hub into orchestration bots
for role in dispatcher architect acme-lead sre; do
  orca bot tools add "$HOME/.local/bin/tt-mcp" --name 'tt-hub' --bot "$role"
done
```

> **Starter vs. customized `SOUL.md`**: Because Orca seeds brand-new bots with a 1-line starter `SOUL.md` derived from `--purpose`, simply skipping any existing file would leave new bots without the full `F-Team` playbook. The snippet above backs up the starter file (`cp "$soul" "$soul.bak"`) before replacing it on new bots, while preserving any already-customized `SOUL.md` (inspect before replacing manually if unsure). Full routing rules: [`templates/orca-bots/ROSTER-MANIFEST.md`](templates/orca-bots/ROSTER-MANIFEST.md).

---

### Step 5 — Start Local Live Factory Board (`127.0.0.1:8764`)

```bash
# Option A — Foreground / dev test (loopback only: http://127.0.0.1:8764/)
tt-serve --port 8764

# Option B — Persistent macOS LaunchAgent
cd "$HOME/workspaces/tracking-task"
./scripts/install-ui --python "$(which python3)" --port 8764
```

---

### Verification Commands & Pass Criteria (Machine-Checkable)

Run all 5 checks with `tt-serve --port 8764` active:

```bash
# 1. Zero "command not found" across both repos
command -v f-guard-safety.py f-check f-verify tt tt-sync tt-sense tt-hook-ping.sh tt-sre tt-mem tt-mail tt-mcp tt-serve

# 2. 100% read-only F-Team workstation readiness (includes every hook-like config)
f-verify
f-verify --json
f-hooks verify

# 3. Live 7-stage task lifecycle + 0-token background sensing
TASK_ID="$(tt-sync add demo "Verify two-repo factory" --stage dispatch --no-wake | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')"
tt-sync update "$TASK_ID" dev --no-wake
tt-sync update "$TASK_ID" done --no-wake
tt-sense --dry-run

# 4. Local Live Factory Board loopback probe (127.0.0.1:8764)
curl -sf -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8764/
curl -sf http://127.0.0.1:8764/api/tasks >/dev/null
curl -sfI http://127.0.0.1:8764/api/events

# 5. Canonical pipeline-builder skill symlink ownership
readlink "$HOME/.agents/skills/pipeline-builder"
```

| Check | Exact Pass Criterion |
|---|---|
| **CLIs on `PATH`** | `command -v ...` resolves every `f-*` and `tt-*` binary and exits `0` |
| **`f-verify`** | Exits `0` with **`0 FAIL`** (`f-verify --json` reports `"ok": true` and `summary.fail == 0`; uninstalled runners `SKIP` is expected). For each installed runner `hooks_<runner>`, `hook_exec_<runner>` and `guardrails_<runner>` are `PASS`; `f-verify --strict` also fails on `WARN` |
| **`tt-sync` + `tt-sense`** | `add` (`stage=dispatch`, `state=ready`) -> `update <id> dev` (`state=running`) -> `update <id> done` (`state=closed`) + `tt-sense --dry-run` all exit `0` |
| **Live Board (`127.0.0.1:8764`)** | `GET /` prints **`200`**, `GET /api/tasks` exits `0` (**HTTP 200** JSON), `HEAD /api/events` returns **HTTP 200** (note: `tt-serve` does not serve `/api/health` or `HEAD /`; `GET /health` belongs to optional `tt-hubd`) |
| **`pipeline-builder` symlink** | `readlink "$HOME/.agents/skills/pipeline-builder"` ends with `tracking-task/skills/pipeline-builder` |

---

### Mandatory Guardrails & Optional Components Boundary

- **Backlog First, Update In Place (Never Duplicate)**: run `tt-sync board` (standalone: `f-task-sync board`) before starting anything. When appending requirements to an unstarted/queued task (`waiting` / `ready` / `todo`) on the same topic, prefer `tt-sync update` in-place rather than creating duplicate tasks via `tt-sync add` — `tt-sync update <id> --append-note "<requirement>" [--title "<title>"]` with the state omitted keeps the current state and triggers no transition or wake (standalone: `f-task-sync update <id> --append-note ...`; version probe and older-`tt` fallback in [`docs/LLM-OPERATIONS.md`](docs/LLM-OPERATIONS.md)). Queue dependent slices with `--after <id>` so they relay automatically.
- **Pattern B (Never Commit Private State)**: `LOCAL-FACTORY-POINTER.md`, `~/.config/f-team/config.env`, `~/.config/tt/{local.json,pipelines.json,factory.toml}`, and `~/.orca/bots/*` (`SOUL.md` & bot memories) stay **strictly outside Git**. Public/project repos only keep portable `AGENTS.md` (≤120 lines) + `CLAUDE.md` (`@AGENTS.md`).
- **Zero Secrets in Git**: Store all tokens, API keys, and HMAC secrets only in external `chmod 600` `.env`/token files (`f-guard-safety.py` blocks secret reads/writes). Run `gitleaks detect --no-git --source . --redact` before pushing.
- **Optional Components Boundary**:
  - **Standalone `F-Team` (No `tracking-task`)**: Works 100% standalone via Step 1 (hooks included) + Step 4 (without `tt-mcp`) + `f-verify` (`f-task-sync`, `f-decide`, `f-notify` replace `tt-*`).
  - **1–2 AI Runners & Zero MCP**: Uninstalled runners degrade gracefully (`SKIP` in `f-verify`, `0 FAIL`); `tt mcp` is optional (full feature parity via CLIs).
  - **Second Always-On SRE Host (`tt-hubd` + Outbound Webhook Pusher + `tt-sre dispatch --remote`)**: Strictly opt-in and **disabled by default (`WEBHOOK_ENABLED=0`)** in both `templates/sre-webhook/webhook.env.example` and `tracking-task/deploy/selfhost-hub/webhook-pusher-env.example` (see [`docs/05-sre-deployment-and-workstation.md`](docs/05-sre-deployment-and-workstation.md)).

---

## 核心架構：7 階段流水線 × 倒金字塔 L1–L5 × 6 角色分離

`F-Team` 落實 **Lauren Tan (Poteto) 倒金字塔原則**，把確定性安全與品質檢查下沉為 0-Token 本地工具，再以清楚的角色職責與 Decision Brain 把單人帳號預算（~$200/月）的產出拉到最高：

```mermaid
flowchart TD
    Owner["Owner / 業主"] --> Disp["Stage 1: dispatch (triage/assign)<br/>bot:dispatcher（接單、路由、f-notify、不寫碼）"]
    Disp --> PL["Stage 2–5: spec -> dev -> test -> review<br/>bot:project-lead（契約、切片、測試、審查協調）"]
    Disp -. "Flow B 0-to-1" .-> Arch["bot:architect<br/>product-discovery -> f-new-project"]
    Arch -.-> PL

    PL --> Dec["0-Token Decision Brain (f-decide)<br/>必查 security_redline｜4 行白話決策卡"]
    PL --> L1["L1 安全紅線 (0-Token)<br/>f-guard-safety.py（Claude / Codex / AGY / Grok）"]
    L1 --> L2["L2 三段品質閘門 (0-Token)<br/>f-pre-commit -> f-check -> GitHub CI"]
    L2 --> L3["L3 分級實測與審查 (C0–C3)<br/>CC /ship 或本機唯讀 /code-review + C3 Architect / 重大 UI-Director"]
    L3 --> L4["L4 Same-SHA Squash 合併與清理 (0-Token)<br/>gh pr merge -> f-verify-merge -> f-gc"]
    L4 --> Deploy["Stage 6: deploy (sre/ship)<br/>Webhook (?mode=ro + 3層紅線) -> 0-Token bot:sre<br/>唯讀 Preflight -> block -> Owner 核准 -> 執行驗真"]
    Deploy --> Done["Stage 7: done<br/>f-task-sync 結案 + 立即推進下一顆切片"]
```

---

## 六大工作流支柱一覽（6 Core Pillars）

| 支柱 | 核心能力 | 對應工具／範本／文件 |
|---|---|---|
| **1. 7 階段流水線與職責分離** | `dispatch (triage, assign) -> spec -> dev -> test -> review -> deploy (sre, ship) -> done`；向後相容直接由 `spec`/`dev` 進場；`Dispatcher` 嚴禁寫碼或拆工程子任務 | `bin/f-task-sync`, `templates/pipelines/default-7stage.json`, `templates/orca-bots/`, `skills/pipeline-builder` |
| **2. Decision-Before-Ask 決策大腦** | 發問前必跑 0-Token `f-decide match`（強制優先評 `security_redline`，命中主政策預設自動計次並附 30s 防灌水去重，乾跑加 `--no-record-hit`）；`AUTO_DECIDE` 1 行引用、`DECIDE_AND_NOTIFY` 簡短知會、`MUST_ASK`/衝突給 **4 行白話決策卡**；支援 `put`、`supersede`、`stale --days 90` | `bin/f-decide`, `skills/task-loop`, `skills/grill-me`, `docs/03-workflows.md` |
| **3. C0–C3 分級審查 + 同 SHA 直接合併** | 客觀 C0–C3 矩陣；`SHIP \| NEEDS_WORK \| BLOCKED` 只擋 `HIGH`；絕不降級審查模型；標準 PR 用 CC `/ship`、保密倉強制本機唯讀 `/code-review`、額度上限切他牌高階唯讀；**同 `head SHA` 審查 + CI 全綠即 Squash 合併 → 驗真 → `f-gc` → 下一切片** | `bin/f-verify-merge`, `bin/f-gc`, `skills/task-loop`, `docs/03-workflows.md` |
| **4. 跨執行器護欄、工程基本功與 3 段 L2** | 0-Token 三段 L2（`f-pre-commit` → `f-check` → CI）；Codemap First、Reuse First + Rule of Three、I/O 與純邏輯分離、錯誤透明、Boy Scout 清死碼；專案母目錄衛生 + Pattern B 去個人化 | `bin/f-guard-safety.py`, `bin/f-pre-commit`, `bin/f-check`, `bin/f-codemap`, `hooks/`, `templates/pattern-b/` |
| **5. 跨機事件驅動 SRE 部署與喚醒** | Control Host 唯讀（`?mode=ro`）讀 Mailbox → 去重合併窗 → `chmod 0600` HMAC HTTPS Webhook → **3 層機密／保密紅線** → 0-Token 休眠 SRE 喚醒（唯讀自動結案；高危必跑 Preflight → `block` 等業主核准 → 執行驗真與回寫） | `templates/sre-webhook/`, `templates/orca-bots/sre/SOUL.md`, `docs/05-sre-deployment-and-workstation.md` |
| **6. 可重現工作站藍圖與 Anti-Rot 紀律** | 零機密 `WORKSTATION-SSOT.md`、零機密手動還原清單、白名單＋機密黑名單＋強制 `gitleaks` 私有備份、冪等 `f-bootstrap` + 100% 唯讀 `f-verify`；凡改排程／Hook／路由必同步更新並過 `0 FAIL` | `bin/f-bootstrap`, `bin/f-verify`, `templates/workstation/`, `docs/05-sre-deployment-and-workstation.md` |

---

## 完整元件地圖（Component Map）

| 類別 | 路徑 | 一句話用途 |
|---|---|---|
| **Bootstrap / Verify** | [`bin/f-bootstrap`](bin/f-bootstrap), [`bin/f-verify`](bin/f-verify), [`install.sh`](install.sh) | 冪等工作站初始化（支援 `--dry-run` / `--init-pointer` / `--link-rules` / `--no-hooks` / `--verify`）與 100% 唯讀就緒驗證（`--json` / `--strict`） |
| **Harness Hooks** | [`bin/f-hooks`](bin/f-hooks), [`bin/f-hook-lifecycle`](bin/f-hook-lifecycle), [`templates/pattern-b/RUNNER-GUARDRAILS.md`](templates/pattern-b/RUNNER-GUARDRAILS.md) | 四執行器 Hook／規則護欄的冪等附加式合併（`install`）、唯讀體檢（`verify`）、觸發紀錄（`status`）；生命週期 Hook 注入防掉球與決策記憶提醒、40% Context 交接提醒並轉送 `tt` 心跳 |
| **Config** | [`config/f-team.env.example`](config/f-team.env.example) | `FTEAM_*` 本機環境設定範本（受保護母目錄、工作樹、SQLite DB、告警與暫存目錄） |
| **L1 Safety** | [`bin/f-guard-safety.py`](bin/f-guard-safety.py), [`hooks/`](hooks/) | 跨四執行器（Claude / Codex / AGY / Grok）PreToolUse 安全閘門與宣告式權限範本 |
| **L2 Auto-Lint** | [`bin/f-pre-commit`](bin/f-pre-commit), [`bin/f-check`](bin/f-check) | 0-Token 提交前（<2s）與開 PR 前完整堆疊 Lint／語法／機密檔攔截 |
| **Craft & Flow B** | [`bin/f-codemap`](bin/f-codemap), [`bin/f-new-project`](bin/f-new-project) | 0-Token 產生 ≤160 行 `docs/CODEMAP.md`；一鍵開案（Pattern B `AGENTS.md` + CI + 契約） |
| **L4 Merge & GC** | [`bin/f-verify-merge`](bin/f-verify-merge), [`bin/f-gc`](bin/f-gc) | 離線 `git` 第一父系合併驗真；Squash-Merge 感知安全 Worktree／分支清理器 |
| **L5 Backlog & Brain** | [`bin/f-task-sync`](bin/f-task-sync), [`bin/f-decide`](bin/f-decide), [`bin/f-notify`](bin/f-notify) | 7 階段 SQLite 防掉球看板（`--after` 依賴串接自動接力、`update` 原地更新）、0-Token Decision Brain 政策庫、30 分鐘去重告警收件匣 |
| **Skills** | [`skills/`](skills/) | 跨執行器標準技能：`task-loop`、`grill-me`、`product-discovery`、`pipeline-builder` |
| **Bot Roster** | [`templates/orca-bots/`](templates/orca-bots/) | 6 份即貼即用 Orca Bot `SOUL.md`（Dispatcher / Architect / UI-Director / Project-Lead / Helpdesk / SRE）與路由清單 |
| **Pattern B & Ops** | [`templates/pattern-b/`](templates/pattern-b/), [`templates/pipelines/`](templates/pipelines/), [`templates/sre-webhook/`](templates/sre-webhook/), [`templates/workstation/`](templates/workstation/) | Pattern B 雙層規則、7 階段 Pipeline Schema JSON、SRE Mailbox 寫入器與 Webhook 推送器、零機密重建與備份範本 |

---

## 複雜度分級指標（C0–C3 Complexity Index）

所有變更動手前先依客觀條件定級（**符合任一高階條件即升級**）：

| 級別 | 客觀判定準則 | 必跑測試（L2 + L3） | 審查關卡（L5） | 推論深度 / 合併規則 |
|---|---|---|---|---|
| **C0 微小** | 文件／註解／文案／微調樣式，≤30 行且 ≤2 檔，無邏輯與介面改動 | L2 CI 綠燈 + 作者自驗 | 免獨立審、免 Architect、免 UI-Director | `low/medium`｜CI 綠直接 Squash 合併 + 清理 |
| **C1 小型** | 既有模組修 Bug 或小調整，≤200 行且 ≤5 檔，無 Schema／權限／跨服務 | L2 CI + 受影響主流程 smoke + 修 Bug 必補回歸測試（UI 單次瀏覽器確認） | 1 次輕量獨立審（CC `/ship` `low/medium`，只擋 `HIGH`） | `low/medium`｜同 SHA `SHIP` + CI 綠直接合併 |
| **C2 中型** | 跨多檔新功能（>200 行或 >5 檔）、新 UI 頁面／新 API，無底層高危 | L2 CI + 主流程 + 高危異常路徑 + 新 UI 真瀏覽器實測（0 console errors） | 標準獨立審（CC `/ship` `medium/high`，只擋 `HIGH`）；僅**新大頁／大改版**加過 `UI-Director` | `medium/high`｜同 SHA `SHIP` + CI 綠直接合併 |
| **C3 大型／高危** | DB Schema/Migration、認證授權／PII／金流、安全 Hook、核心重構、CI／部署打包 | L2 CI + 完整核心主流程 + 安全／冪等測試 + 誠實標註 `NOT_RUN` | 獨立審（CC `/ship` `high`）+ **`Architect` 終審**（正式機／不可逆紅線必等 Owner 拍板） | `high`（卡關才 `xhigh`）｜同 SHA 雙綠燈 + CI 綠合併 |

> **保密／不可推送專案鐵律**：強制使用本機唯讀 `/code-review` 或獨立唯讀會話，**絕不推送遠端或開 PR**；審查模型絕不降級至實作者以下；額度上限時降級至另一高階執行器（Codex / Antigravity / Grok）獨立唯讀審核。

---

## 完整文件導覽

- **Turnkey Orca 複製指南（從已安裝 Orca 到 `0 FAIL`）**：[`docs/QUICKSTART-ORCA.md`](docs/QUICKSTART-ORCA.md)
- **雙倉無縫配對指南（`F-Team` ↔ `tracking-task`）**：[`docs/PAIRING-WITH-TRACKING-TASK.md`](docs/PAIRING-WITH-TRACKING-TASK.md)
- **端到端實戰演練（`acme-shop` 走完 7 階段與 SRE 部署）**：[`docs/WALKTHROUGH-E2E.md`](docs/WALKTHROUGH-E2E.md)
- **架構總覽（倒金字塔 L1–L5、6 角色分離與工程基本功）**：[`docs/01-architecture.md`](docs/01-architecture.md)
- **進階安裝、Hook 串接與背景排程**：[`docs/02-setup-0-to-1.md`](docs/02-setup-0-to-1.md)
- **各執行器 Hook 盤點、自動安裝與體檢**：[`docs/06-harness-hooks.md`](docs/06-harness-hooks.md)
- **LLM／代理人操作手冊（決策記憶、任務追蹤、`tt-*` 指令、模型選擇、40% 交接、切片接力、多代理協作、護欄）**：[`docs/LLM-OPERATIONS.md`](docs/LLM-OPERATIONS.md)
- **工作流詳解（7 階段、Decision Brain、C0–C3、Same-SHA 合併與 40% 交接）**：[`docs/03-workflows.md`](docs/03-workflows.md)
- **私有設定 Overlay 與 Pattern B 分離架構**：[`docs/04-private-overlay.md`](docs/04-private-overlay.md)
- **跨機事件驅動 SRE 部署與可重現工作站 Anti-Rot 指南**：[`docs/05-sre-deployment-and-workstation.md`](docs/05-sre-deployment-and-workstation.md)
- **本倉庫架構地圖**：[`docs/CODEMAP.md`](docs/CODEMAP.md)
- **授權與治理**：[`LICENSE`](LICENSE)（MIT）｜[`CONTRIBUTING.md`](CONTRIBUTING.md)｜[`SECURITY.md`](SECURITY.md)
