# 02 — Zero-to-One Setup Guide（從零到一完整安裝手冊）

本指南帶你在 5 分鐘內完成 `F-Team` 本機安裝、四種主流 AI 執行器 Hook 串接、GitHub 倉庫最佳化設定，以及選配的背景排程。

---

## 1. 系統需求

- **作業系統**：macOS 或 Linux（支援 POSIX/Bash）
- **必備工具**：`git`、`python3`（3.10+，僅用標準函式庫，**不需要 `pip install` 任何執行期套件**）、`bash`
- **推薦工具（L2 自動偵測使用）**：
  - Python 專案：`ruff`（若未安裝，`f-pre-commit` 自動降級至 `uvx ruff` 或 `python3 -m py_compile`）
  - Go 專案：`go`、`gofmt`
  - Node / TS 專案：`node`、`npm`
  - GitHub 整合：`gh`（用於 `f-task-sync reconcile`、`f-gc --pr`、`f-new-project --gh-repo`）
  - 安全掃描：`gitleaks`（推薦於公開專案發布前執行）

---

## 2. 安裝 CLI 與可攜式 Skills

```bash
git clone <F-Team-repo-url> F-Team
cd F-Team

# 1. 先乾跑確認要建立的軟連結與目錄
./install.sh --dry-run

# 2. 實際安裝（預設連結 CLI 至 ~/.local/bin）
./install.sh --with-skills

# 可選參數：
#   --prefix /custom/dir   改裝到自訂目錄下的 bin/
#   --with-claude          同時連結 Skills 到 ~/.claude/skills/
#   --with-grok            同時連結 Skills 到 ~/.grok/skills/
```

確認 `~/.local/bin` 已在 `PATH` 內：
```bash
which f-guard-safety.py f-pre-commit f-check f-codemap f-task-sync f-notify f-gc f-verify-merge f-new-project
```

---

## 3. 編輯本機設定檔（`~/.config/f-team/config.env`）

`install.sh` 首次執行時會將 `config/f-team.env.example` 複製到 `~/.config/f-team/config.env`（若已存在則絕不覆蓋）。

常見必填／選填項目：

```bash
# 預設新專案根目錄（供 f-new-project 使用）
FTEAM_WORKSPACE_ROOT="$HOME/workspace"

# 受保護的母目錄（以冒號分隔）：防止 Agent 在專案根目錄頂層亂建暫存夾、散檔或 ad-hoc worktree
FTEAM_PROTECTED_ROOTS="$HOME/workspace"

# 各專案與 GitHub repo 對照（供 f-task-sync reconcile 自動結案已合併 PR）
FTEAM_REPO_MAP="myapp=your-org/myapp,api=your-org/api"

# 選填：異常告警投遞指令（shell=False 安全執行，支援 {subject} / {body} 佔位符與 FTEAM_ALERT_* 環境變數）
# 留空代表純本機持久化收件匣（f-notify unread / ack）
# FTEAM_NOTIFY_CMD="orca orchestration send --to bot:Assistant --type handoff --subject {subject} --body {body}"
```

---

## 4. 串接各執行器安全 Hook（L1 防線）

`install.sh` **絕不自動修改**你的編輯器或 CLI 設定檔，請依需求將以下範例合併進對應檔案：

### A. Claude Code
將 [`hooks/claude-settings.example.json`](../hooks/claude-settings.example.json) 中的 `hooks.PreToolUse` 合併至 `~/.claude/settings.json`。

### B. Antigravity
將 [`hooks/antigravity-hooks.example.json`](../hooks/antigravity-hooks.example.json) 中的 `f-team-safety-guard` Hook 群組合併至 `~/.gemini/config/hooks.json`。

### C. Grok Build CLI
1. 將 [`hooks/grok-hook.example.json`](../hooks/grok-hook.example.json) 合併至 `~/.grok/hooks.json`（或專案 `.grok/hooks.json`）。
2. 將 [`hooks/grok-config.example.toml`](../hooks/grok-config.example.toml) 的 `[permission]` 規則複製或合併至專案 `.grok/config.toml`。

### D. Codex
1. 將 [`hooks/codex-hooks.example.json`](../hooks/codex-hooks.example.json) 合併至 `~/.codex/hooks.json`。
2. 將 [`hooks/codex-safety.example.rules`](../hooks/codex-safety.example.rules) 複製至 `~/.codex/rules/f-team-safety.rules`（或專案 `.codex/rules/`）。

### 驗證 Hook 運作正常
```bash
# 應該回傳 deny
echo '{"tool_name":"Bash","tool_input":{"command":"git push --force origin feat/x"}}' \
  | f-guard-safety.py --runtime claude

# 合法的 feature branch 推送應該無輸出（允許）
echo '{"tool_name":"Bash","tool_input":{"command":"git push -u origin feat/x"}}' \
  | f-guard-safety.py --runtime claude
```

---

## 5. 為既有專案掛上 `f-pre-commit` 與 GitHub 最佳化

```bash
# 在任一既有 Git 專案根目錄掛上 L2 pre-commit（自動涵蓋所有 git worktree）
ln -s "$HOME/.local/bin/f-pre-commit" .git/hooks/pre-commit

# 生成初始架構地圖
f-codemap . --write

# 建議開啟 GitHub 自動刪除已合併分支，減少遠端殘留
gh repo edit <owner>/<repo> --delete-branch-on-merge=true
```

---

## 6. 選配：自動化背景排程（macOS `launchd` / Linux `cron`）

`templates/schedules/` 提供即用範例：
- **macOS `launchd`**：
  - [`templates/schedules/reconcile.launchd.plist.example`](../templates/schedules/reconcile.launchd.plist.example)：每 30 分鐘執行 `f-task-sync reconcile`，自動結案已在 GitHub 合併的任務。
  - [`templates/schedules/tmp-clean.launchd.plist.example`](../templates/schedules/tmp-clean.launchd.plist.example)：每日 04:15 清理超過 7 天的 `~/.cache/f-team-tmp/` 暫存檔。
  - 安裝前請先將檔案內 `<HOME_DIR>` 替換成 `echo "$HOME"` 的實際值，再複製至 `~/Library/LaunchAgents/` 並以 `launchctl bootstrap` 載入。
- **Linux / macOS `cron`**：
  - 參考 [`templates/schedules/crontab.example`](../templates/schedules/crontab.example)，用 `crontab -e` 加入排程。
