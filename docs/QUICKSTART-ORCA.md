# Turnkey Quickstart: Replicate the Entire Personal Software Factory in Orca

> **前提假設**：你已經安裝好 **Orca**（以及 `git`、`python3` 3.10+、`bash`；建議一併安裝 `gh`、`ruff`、`gitleaks`）。
> 照著這份手冊從頭到尾操作，即可 100% 複製整套個人軟體工廠，並以 100% 唯讀的 `f-verify` 驗證達到 **`0 FAIL`**。
>
> **想要升級成 8-bit 實況看板 + 0-Token 背景感知 + 自架跨機 Hub？** 完成本手冊後可無縫配對 **`tracking-task` (`tt`)**，請見 [`docs/PAIRING-WITH-TRACKING-TASK.md`](PAIRING-WITH-TRACKING-TASK.md)。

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
git clone https://github.com/chemistrywow31/F-Team.git "$HOME/workspaces/F-Team"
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
chmod 0600 "$HOME/.config/f-team/config.env"
```

```bash
# ~/.config/f-team/config.env 核心欄位範例
FTEAM_WORKSPACE_ROOT="$HOME/workspaces"
FTEAM_PROTECTED_ROOTS="$HOME/repos"
FTEAM_TMP_DIR="$HOME/.cache/factory-tmp"
FTEAM_REPO_MAP="acme-shop=your-org/acme-shop"
# 選填：串接 Orca Bot 告警轉發（留空則使用本機持久化收件匣 f-notify unread）
# FTEAM_NOTIFY_CMD="orca orchestration send --to bot:dispatcher --type handoff --subject {subject} --body {body}"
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
cp -n "$HOME/workspaces/F-Team/templates/pattern-b/LOCAL-FACTORY-POINTER.md.example" \
      "$HOME/.config/f-team/LOCAL-FACTORY-POINTER.md"

# 編輯你的本機路徑與專案對照後，軟連結至本機「已安裝」的各執行器（未安裝者自動跳過）
# 安全預設：若目的地已有你既有的規則檔或指向別處的軟連結，f-bootstrap 會印出原目標並跳過（需加 --force 才會取代）
f-bootstrap --link-rules "$HOME/.config/f-team/LOCAL-FACTORY-POINTER.md"
```

每個專案倉庫本身只需複製可攜式範本（零個人路徑、零機密）：
- [`templates/pattern-b/AGENTS.md`](../templates/pattern-b/AGENTS.md) → `<repo>/AGENTS.md`（≤120 行）
- [`templates/pattern-b/CLAUDE.md`](../templates/pattern-b/CLAUDE.md) → `<repo>/CLAUDE.md`（僅一行 `@AGENTS.md`）

### 3.2 各執行器 Hook、全域規則與選配 MCP 對照

> `install.sh` 與 `f-bootstrap` **絕不自動覆寫你既有的 Hook JSON 或個人軟連結**；請依你實際安裝的執行器手動合併：

| 執行器 | Pattern B 全域規則軟連結 | PreToolUse 安全 Hook（合併進設定） | 宣告式規則／權限 | 選配共用 MCP 設定檔 |
|---|---|---|---|---|
| **Claude Code** | `~/.claude/CLAUDE.md` | [`hooks/claude-settings.example.json`](../hooks/claude-settings.example.json) → `~/.claude/settings.json` | 同 `settings.json` | `~/.claude.json`（或 `claude mcp add`） |
| **Codex** | `~/.codex/AGENTS.md` | [`hooks/codex-hooks.example.json`](../hooks/codex-hooks.example.json) → `~/.codex/hooks.json` | [`hooks/codex-safety.example.rules`](../hooks/codex-safety.example.rules) → `~/.codex/rules/f-team-safety.rules` | `~/.codex/config.toml` |
| **Antigravity / Gemini** | `~/.gemini/GEMINI.md` | [`hooks/antigravity-hooks.example.json`](../hooks/antigravity-hooks.example.json) → `~/.gemini/config/hooks.json` | Hook 群組內宣告 | `~/.gemini/config/mcp.json` |
| **Grok CLI** | `~/.grok/GROK.md` | [`hooks/grok-hook.example.json`](../hooks/grok-hook.example.json) → `~/.grok/hooks.json` | [`hooks/grok-config.example.toml`](../hooks/grok-config.example.toml) → `~/.grok/config.toml` | `~/.grok/config.toml` |

**選配心跳 Hook & 共用 MCP**：若配對 [`tracking-task` (`tt`)](PAIRING-WITH-TRACKING-TASK.md)，可把 `tt-hook-ping.sh` 與 9 工具 `tt-mcp` 掛進同一批設定檔；**不裝任何 MCP 也能 100% 獨立運作**。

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

完整細節見 [`templates/orca-bots/ROSTER-MANIFEST.md`](../templates/orca-bots/ROSTER-MANIFEST.md)。所有 Bot 統一採用小寫名稱（`dispatcher`、`architect`、`ui-director`、`acme-lead`、`helpdesk`、`sre`），對應路由語法為 `bot:dispatcher`、`bot:acme-lead` 等。

### 4.1 先建立並核准 6 個 Bot（Orca UI 或 `--offer` 互動卡）
- **方法 A（推薦，Orca UI）**：在 Orca 左側 **Bots → New Bot** 依序建立 `dispatcher`、`architect`、`ui-director`、`acme-lead`、`helpdesk`、`sre`。
- **方法 B（Orca CLI `--offer`）**：`orca bot create` **沒有**位置參數名稱、也**沒有** `--description` 旗標；從 Bot 對話執行 `--offer` 會在 Orca 畫面跳出「Create Bot」確認卡，由 Owner 點擊核准後建立：

```bash
orca bot create --offer --name 'dispatcher'  --purpose 'Chief Dispatcher: intake, triage, routing, backlog and alert hub'
orca bot create --offer --name 'architect'   --purpose 'Chief Architect: Flow B discovery, C3 final gate and governance'
orca bot create --offer --name 'ui-director' --purpose 'UI Director: major UI and visual redesign real-browser gate'
orca bot create --offer --name 'acme-lead'   --purpose 'Project Commander for acme-shop (spec -> dev -> test -> review -> done)'
orca bot create --offer --name 'helpdesk'    --purpose 'Ad-hoc sandbox utility engineer (no premature merge, deploy, or package)'
orca bot create --offer --name 'sre'         --purpose 'Event-woken Deployment and Ops SRE (preflight -> block -> execute)'
```

### 4.2 Bot 建立完成後，再安全複製 `SOUL.md`（絕不覆蓋既有客製檔）
```bash
cd "$HOME/workspaces/F-Team"

for role in dispatcher architect ui-director helpdesk sre; do
  dst="$HOME/.orca/bots/${role}/SOUL.md"
  if [ ! -d "$HOME/.orca/bots/${role}" ]; then
    echo "[skip] bot '${role}' 尚未建立（請先在 Orca 建立並核准）"
  elif [ -f "$dst" ]; then
    echo "[keep] ${dst} 已存在（拒絕覆蓋）"
  else
    cp -n "templates/orca-bots/${role}/SOUL.md" "$dst"
    echo "[installed] ${dst}"
  fi
done

# 為每個專案建立專屬 Project-Lead（以 acme-shop -> acme-lead 為例）
lead_dst="$HOME/.orca/bots/acme-lead/SOUL.md"
if [ ! -d "$HOME/.orca/bots/acme-lead" ]; then
  echo "[skip] bot 'acme-lead' 尚未建立（請先在 Orca 建立並核准）"
elif [ -f "$lead_dst" ]; then
  echo "[keep] ${lead_dst} 已存在（拒絕覆蓋）"
else
  sed 's/<PROJECT>/acme-shop/g' templates/orca-bots/project-lead/SOUL.md > "$lead_dst"
  echo "[installed] ${lead_dst}"
fi
```

### 4.3 選配：掛載共用 MCP 工具（真實 `orca bot tools add` 語法）
位置參數是 MCP 的 `<url|command>`（不是 Bot 名稱），並透過 `--name` 與 `--bot` 指定（無 `--mcp` 旗標）：
```bash
# 例：將 tracking-task 的本地 stdio MCP (tt-mcp) 掛給指揮與維運 Bot
# for role in dispatcher architect acme-lead sre; do
#   orca bot tools add "$HOME/.local/bin/tt-mcp" --name 'factory-hub' --bot "$role"
# done
```

**職責邊界速記**：
- **`bot:dispatcher`**：只負責 `dispatch`（`triage` / `assign`）接單、入帳、異常分流與路由——**絕不寫程式碼、絕不拆工程子任務**。
- **`bot:<project>-lead`**：全權負責 `spec -> dev -> test -> review -> done`。
- **`bot:architect`**：負責 Flow B 開案、**C3 高危終審**、跨系統契約與 Anti-Rot 治理。
- **`bot:ui-director`**：僅對**新大頁／重大改版**把關真實瀏覽器（0 console errors）與抗 AI 感品質。
- **`bot:helpdesk`**：沙盒臨時工具，在 `$HOME/.cache/factory-tmp/` 執行，**未經業主明確核准禁合併／部署／打包**。
- **`bot:sre`**：平時 0-Token 休眠、事件喚醒；唯讀健檢自動完成，高危正式機變更必先跑唯讀 Preflight → `block` 等業主拍板 → 執行驗真。

---

## Step 5：可重現 Bootstrap 與 100% 唯讀驗證（達到 `0 FAIL`）

```bash
# 1. 任何時候都可以先乾跑再套用（完全冪等，絕不覆蓋既有 config.env、Hook JSON 或外部軟連結）
f-bootstrap --dry-run --with-skills --link-rules "$HOME/.config/f-team/LOCAL-FACTORY-POINTER.md"
f-bootstrap --with-skills --init-decisions --link-rules "$HOME/.config/f-team/LOCAL-FACTORY-POINTER.md" --verify

# 2. 獨立執行 100% 唯讀驗證（絕不寫檔、絕不建目錄、SQLite 嚴格使用 ?mode=ro）
f-verify
f-verify --json
```

### 你的個人工廠就緒檢查表（How to Verify Your Factory Is Ready — `0 FAIL`）

- [ ] **`f-verify` 回傳退出碼 `0` 且 `summary.fail == 0`**。
- [ ] **`cli_tools` = `PASS`**：全部 12 支 `f-*` 工具已連結至 `~/.local/bin/` 且具可執行權限。
- [ ] **`config_env` = `PASS`**：`~/.config/f-team/config.env` 存在且已設定 `FTEAM_PROTECTED_ROOTS`。
- [ ] **`portable_skills` = `PASS`**：`task-loop`、`grill-me`、`product-discovery`、`pipeline-builder` 皆已連結至 `~/.agents/skills/`。
- [ ] **`safety_guard_smoke` = `PASS`**：`f-guard-safety.py` 實測成功攔截 `git push --force` 且放行合法 feature branch push。
- [ ] **已安裝執行器（`runner_*`）= `PASS`**（未安裝者顯示 `SKIP` 屬正常優雅降級；壞掉的斷裂軟連結會直接報 `FAIL`）。
- [ ] **`orca_bots` = `PASS`**：6 角色（或你的子集合）`~/.orca/bots/*/SOUL.md` 已就位。
- [ ] **`protected_roots_hygiene` = `PASS`**：受保護母目錄頂層無任何散檔或 `tmp-*` 暫存夾。
- [ ] **`webhook_env_perms` = `PASS`（或 `SKIP`）**：若啟用跨機 SRE Webhook，`~/.config/f-team/webhook.env` 權限為 `0600`。
- [ ] **Decision Brain 就緒**：`f-decide match --project acme-shop --topic "deploy to prod"` 回傳 `OUTCOME: MUST_ASK (security_redline)`。

下一步：
- 想加裝 8-bit 實況看板、0-Token 背景感知與自架跨機 Hub：[`docs/PAIRING-WITH-TRACKING-TASK.md`](PAIRING-WITH-TRACKING-TASK.md)
- 完整單一專案實戰演練（`acme-shop`）：[`docs/WALKTHROUGH-E2E.md`](WALKTHROUGH-E2E.md)
- 跨機 SRE 喚醒與防腐化工作站藍圖：[`docs/05-sre-deployment-and-workstation.md`](05-sre-deployment-and-workstation.md)
