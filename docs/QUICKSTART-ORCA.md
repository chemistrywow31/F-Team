# Turnkey Quickstart: Replicate the Entire Personal Software Factory in Orca

> **前提假設**：你已經安裝好 **Orca**（以及 `git`、`python3` 3.10+、`bash`；建議一併安裝 `gh`、`ruff`、`gitleaks`）。
> 照著這份手冊從頭到尾複製貼上執行，即可在 10 分鐘內 100% 複製整套個人軟體工廠，並以 100% 唯讀的 `f-verify` 驗證達到 **`0 FAIL`**。

---

## Step 1：目錄結構與專案母目錄衛生（Directory & Root Hygiene）

先把「正式 Repo 根目錄」、「隔離 Worktree」、「可攜式 Skills」與「暫存快取」明確分層，徹底杜絕 Agent 在專案母目錄頂層亂塞散檔或手動 worktree：

```bash
# 1. 建立標準工廠目錄
mkdir -p \
  "$HOME/repos" \
  "$HOME/workspaces" \
  "$HOME/.local/bin" \
  "$HOME/.agents/skills" \
  "$HOME/.cache/factory-tmp" \
  "$HOME/.cache/f-team-logs" \
  "$HOME/.config/f-team"

# 2. 確認 ~/.local/bin 在 PATH 內（若尚未加入，寫入 ~/.zshrc 或 ~/.bashrc）
export PATH="$HOME/.local/bin:$PATH"
```

| 目錄 | 職責 | 衛生紅線 |
|---|---|---|
| `$HOME/repos/` | 受保護的正式 Repo 主檢出母目錄（寫入 `FTEAM_PROTECTED_ROOTS`） | **零散檔、零 `tmp-*` / `rv-*`、零手動 worktree**（由 `f-guard-safety.py` 強制攔截） |
| `$HOME/workspaces/<repo>/` | Orca 與 Git 隔離子工作樹（child worktrees） | 合併後立即由 `f-gc` 清理 |
| `$HOME/.local/bin/` | `F-Team` 全套零依賴 CLI（`f-*`）軟連結 | 由 `install.sh` / `f-bootstrap` 冪等管理 |
| `$HOME/.agents/skills/` | 跨執行器共用技能（`task-loop`、`grill-me`、`product-discovery`、`pipeline-builder`） | 單一正本軟連結 |
| `$HOME/.cache/factory-tmp/` | 暫存檔、腳本實驗、編譯產物 | 排程自動清除 >7 天檔案 |

---

## Step 2：安裝共用安全 Hook、L2 品質閘門、Decision Brain 與全域 Skills

```bash
# 1. Clone F-Team 到工作區
git clone <F-Team-repo-url> "$HOME/workspaces/F-Team"
cd "$HOME/workspaces/F-Team"

# 2. 先做乾跑預覽（不寫入任何檔案）
./bin/f-bootstrap --dry-run --with-skills --init-decisions

# 3. 實際執行冪等安裝（建立目錄、連結 bin/* 到 ~/.local/bin、連結 skills 到 ~/.agents/skills、初始化 config.env 與 Decision Brain 紅線）
./bin/f-bootstrap --with-skills --init-decisions

# 若同時使用 Claude Code 或 Grok CLI，可加上對應旗標一併連結其專屬 skills 目錄：
# ./bin/f-bootstrap --with-skills --with-claude --with-grok --init-decisions
```

編輯 `~/.config/f-team/config.env`（首次自動建立、後續永不覆蓋），填入你的受保護母目錄與 Repo 對照：

```bash
# 建議設為 chmod 0600
chmod 0600 "$HOME/.config/f-team/config.env"
```

```bash
# ~/.config/f-team/config.env 核心欄位範例
FTEAM_WORKSPACE_ROOT="$HOME/workspaces"
FTEAM_PROTECTED_ROOTS="$HOME/repos"
FTEAM_TMP_DIR="$HOME/.cache/factory-tmp"
FTEAM_REPO_MAP="acme-shop=your-org/acme-shop"
# 選填：串接 Orca Bot 告警轉發（留空則使用本機持久化收件匣 f-notify unread）
# FTEAM_NOTIFY_CMD="orca orchestration send --to bot:Dispatcher --type handoff --subject {subject} --body {body}"
```

為每一個既有的本機 Git 專案掛上 0-Token **L2 `pre-commit`** 並生成架構地圖：

```bash
cd "$HOME/repos/acme-shop"
ln -sf "$HOME/.local/bin/f-pre-commit" .git/hooks/pre-commit   # 所有 git worktree 自動共用
f-codemap . --write                                            # 0-Token 生成 <=160 行 docs/CODEMAP.md
f-check .                                                      # 開 PR 前完整本地 L2 檢查
```

---

## Step 3：多執行器掛載（Pattern B 全域規則 + 安全 Hook + 選配 MCP）與優雅降級

### 3.1 建立 Pattern B 本機規則指標（永遠在 Git 之外）

```bash
# 複製 Pattern B 範本至本機設定目錄（絕不提交至公開或專案 Git）
cp "$HOME/workspaces/F-Team/templates/pattern-b/LOCAL-FACTORY-POINTER.md.example" \
   "$HOME/.config/f-team/LOCAL-FACTORY-POINTER.md"

# 編輯你的本機路徑與專案對照後，一鍵軟連結至本機「已安裝」的各執行器（未安裝者自動跳過）
f-bootstrap --link-rules "$HOME/.config/f-team/LOCAL-FACTORY-POINTER.md"
```

每個專案倉庫本身只需複製可攜式範本（零個人路徑、零機密）：
- [`templates/pattern-b/AGENTS.md`](../templates/pattern-b/AGENTS.md) → `<repo>/AGENTS.md`（≤120 行）
- [`templates/pattern-b/CLAUDE.md`](../templates/pattern-b/CLAUDE.md) → `<repo>/CLAUDE.md`（僅一行 `@AGENTS.md`）

### 3.2 各執行器 Hook、全域規則與選配 MCP 對照

> `install.sh` 與 `f-bootstrap` **絕不自動覆寫你既有的 Hook JSON**；請依你實際安裝的執行器手動合併：

| 執行器 | Pattern B 全域規則軟連結 | PreToolUse 安全 Hook（合併進設定） | 宣告式規則／權限 | 選配共用 MCP 設定檔 |
|---|---|---|---|---|
| **Claude Code** | `~/.claude/CLAUDE.md` | [`hooks/claude-settings.example.json`](../hooks/claude-settings.example.json) → `~/.claude/settings.json` | 同 `settings.json` | `~/.claude.json`（或 `claude mcp add`） |
| **Codex** | `~/.codex/AGENTS.md` | [`hooks/codex-hooks.example.json`](../hooks/codex-hooks.example.json) → `~/.codex/hooks.json` | [`hooks/codex-safety.example.rules`](../hooks/codex-safety.example.rules) → `~/.codex/rules/f-team-safety.rules` | `~/.codex/config.toml` |
| **Antigravity / Gemini** | `~/.gemini/GEMINI.md` | [`hooks/antigravity-hooks.example.json`](../hooks/antigravity-hooks.example.json) → `~/.gemini/config/hooks.json` | Hook 群組內宣告 | `~/.gemini/config/mcp.json` |
| **Grok CLI** | `~/.grok/GROK.md` | [`hooks/grok-hook.example.json`](../hooks/grok-hook.example.json) → `~/.grok/hooks.json` | [`hooks/grok-config.example.toml`](../hooks/grok-config.example.toml) → `~/.grok/config.toml` | `~/.grok/config.toml` |

**選配心跳 Hook（Heartbeat）**：若希望長任務自動回寫狀態，可在同一組 Hook 的 `PostToolUse` / `Stop` 掛入輕量腳本呼叫 `f-task-sync update <id> running --note "heartbeat"`（0-Token SQLite 寫入）。

**選配共用 MCP（零依賴可省略）**：若你架設了本機共享 MCP Server（統一提供任務表／Decision Brain／Mailbox），將同一支 MCP 掛進上表對應設定檔即可；**即使完全不安裝任何 MCP**，所有執行器與 Orca Bot 仍可直接使用 `f-task-sync`、`f-decide`、`f-notify` 達成 100% 同等功能。

### 3.3 只安裝 1–2 種執行器時的優雅降級指南（Graceful Fallback）

你**不需要**一次買齊四種執行器訂閱；`F-Team` 會自然適應你本機現有工具：

| 你的本機組合 | 開發主力 | 獨立 PR Review 做法 | `f-verify` 行為 |
|---|---|---|---|
| **只有 Claude Code** | Claude Code（Orca worktree） | 公開／GitHub Repo 用內建 `/ship`（C1 `low/medium`、C2 `medium/high`、C3 `high`）；**保密／不推送 Repo** 改用本機唯讀 `/code-review` | 未安裝的 Codex/AGY/Grok 自動標記 `SKIP`（`0 FAIL`） |
| **Claude Code + Codex（或 Antigravity）** | 雙主力輪換（40% Context 交接） | 例行優先 CC `/ship`；**觸發額度上限時無縫降級到另一個高階執行器開唯讀隔離工作階段審核**（絕不降級到比實作者更弱的模型） | 雙執行器 `PASS`，其餘 `SKIP` |
| **只有 Codex / Antigravity / Grok** | 該執行器主力開發 | 在獨立唯讀對話／隔離 worktree 跑獨立 Review（對照契約 + `git diff` + `VERDICT: SHIP \| NEEDS_WORK \| BLOCKED`，只擋 `HIGH`） | 已裝執行器 `PASS`，未裝 `SKIP` |
| **本地保密／不可推送專案（任何組合）** | 任一高階執行器 | **硬紅線**：強制使用本機唯讀 `/code-review` 或獨立唯讀會話，**絕不 `git push` 或開遠端 PR** | 正常 `0 FAIL` |

---

## Step 4：建立 6 角色 Orca Bot 名單與路由表

使用 [`templates/orca-bots/`](../templates/orca-bots/) 內建的 6 份即用 `SOUL.md` 與 [`ROSTER-MANIFEST.md`](../templates/orca-bots/ROSTER-MANIFEST.md)：

```bash
cd "$HOME/workspaces/F-Team"

# 1. 建立 6 個標準角色 Bot
orca bot create dispatcher   --description "Chief Dispatcher: intake, triage, routing, backlog & alert hub"
orca bot create architect    --description "Chief Architect: Flow B discovery, C3 final gate & governance"
orca bot create ui-director  --description "UI Director: major UI & visual redesign real-browser gate"
orca bot create acme-lead    --description "Project Commander for acme-shop (spec -> dev -> test -> review -> done)"
orca bot create helpdesk     --description "Ad-hoc / sandbox utility engineer (no premature merge/deploy/package)"
orca bot create sre          --description "Event-woken Deployment & Ops SRE (preflight -> block -> execute)"

# 2. 複製各角色 SOUL.md 至 ~/.orca/bots/<role>/SOUL.md
for role in dispatcher architect ui-director helpdesk sre; do
  mkdir -p "$HOME/.orca/bots/${role}"
  cp "templates/orca-bots/${role}/SOUL.md" "$HOME/.orca/bots/${role}/SOUL.md"
done

# 為每個既有專案建立專屬 Project-Lead（以範例專案 acme-shop 為例）
mkdir -p "$HOME/.orca/bots/acme-lead"
sed 's/<PROJECT>/acme-shop/g' templates/orca-bots/project-lead/SOUL.md \
  > "$HOME/.orca/bots/acme-lead/SOUL.md"

# 3. 選配：掛載共用 MCP 工具給各 Bot（無 MCP 亦可跳過）
# for role in dispatcher architect acme-lead sre; do
#   orca bot tools add "$role" --mcp factory-hub
# done
# orca bot tools add ui-director --mcp browser
```

**職責邊界速記**：
- **`Dispatcher`**：只負責 `dispatch`（`triage` / `assign`）接單、入帳、異常分流與路由——**絕不寫程式碼、絕不拆工程子任務**。
- **`<PROJECT>-Lead`**：全權負責 `spec -> dev -> test -> review -> done`。
- **`Architect`**：負責 Flow B 開案、**C3 高危終審**、跨系統契約與 Anti-Rot 治理。
- **`UI-Director`**：僅對**新大頁／重大改版**把關真實瀏覽器（0 console errors）與抗 AI 感品質。
- **`Helpdesk`**：沙盒臨時工具，在 `$HOME/.cache/factory-tmp/` 執行，**未經業主明確核准禁合併／部署／打包**。
- **`SRE`**：平時 0-Token 休眠、事件喚醒；唯讀健檢自動完成，高危正式機變更必先跑唯讀 Preflight → `block` 等業主拍板 → 執行驗真。

---

## Step 5：可重現 Bootstrap 與 100% 唯讀驗證（達到 `0 FAIL`）

```bash
# 1. 任何時候都可以先乾跑再套用（完全冪等，絕不覆蓋你的 config.env 或 Hook JSON）
f-bootstrap --dry-run --with-skills --link-rules "$HOME/.config/f-team/LOCAL-FACTORY-POINTER.md"
f-bootstrap --with-skills --init-decisions --link-rules "$HOME/.config/f-team/LOCAL-FACTORY-POINTER.md" --verify

# 2. 獨立執行 100% 唯讀驗證（絕不寫檔、絕不建目錄、SQLite 嚴格使用 ?mode=ro）
f-verify
f-verify --json
```

### 你的個人工廠就緒檢查表（How to Verify Your Factory Is Ready — `0 FAIL`）

逐項確認以下輸出即可開工：

- [ ] **`f-verify` 回傳退出碼 `0` 且 `summary.fail == 0`**。
- [ ] **`cli_tools` = `PASS`**：全部 12 支 `f-*` 工具已連結至 `~/.local/bin/` 且具可執行權限。
- [ ] **`config_env` = `PASS`**：`~/.config/f-team/config.env` 存在且已設定 `FTEAM_PROTECTED_ROOTS`。
- [ ] **`portable_skills` = `PASS`**：`task-loop`、`grill-me`、`product-discovery`、`pipeline-builder` 皆已連結至 `~/.agents/skills/`。
- [ ] **`safety_guard_smoke` = `PASS`**：`f-guard-safety.py` 實測成功攔截 `git push --force` 且放行合法 feature branch push。
- [ ] **已安裝執行器（`runner_*`）= `PASS`**（未安裝者顯示 `SKIP` 屬正常優雅降級）。
- [ ] **`orca_bots` = `PASS`**：6 角色（或你的子集合）`~/.orca/bots/*/SOUL.md` 已就位。
- [ ] **`protected_roots_hygiene` = `PASS`**：受保護母目錄頂層無任何散檔或 `tmp-*` 暫存夾。
- [ ] **`webhook_env_perms` = `PASS`（或 `SKIP`）**：若啟用跨機 SRE Webhook，`~/.config/f-team/webhook.env` 權限為 `0600`。
- [ ] **Decision Brain 就緒**：`f-decide match --project acme-shop --topic "deploy to production"` 回傳 `OUTCOME: MUST_ASK (security_redline)`。

下一步：閱讀完整範例實戰演練 [`docs/WALKTHROUGH-E2E.md`](WALKTHROUGH-E2E.md)，或深入了解跨機 SRE 喚醒與防腐化工作站藍圖 [`docs/05-sre-deployment-and-workstation.md`](05-sre-deployment-and-workstation.md)。
