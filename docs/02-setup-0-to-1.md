# 02 — Zero-to-One Setup Guide（從零到一完整安裝手冊）

> **如果你已經安裝 Orca**，建議直接閱讀一步到位的複製手冊：[`docs/QUICKSTART-ORCA.md`](QUICKSTART-ORCA.md)（包含 6 角色 Bot 建立、Pattern B 規則軟連結、多執行器優雅降級與 `f-verify` `0 FAIL` 清單）。
> 本手冊補充系統依賴、CLI 選項與背景排程細節。

---

## 1. 系統需求

- **作業系統**：macOS 或 Linux（支援 POSIX/Bash）
- **必備工具**：`git`、`python3`（3.10+，僅用標準函式庫，**不需要 `pip install` 任何執行期套件**）、`bash`
- **推薦工具（L2 自動偵測與安全閘門使用）**：
  - Python：`ruff`（未裝時 `f-pre-commit` 自動降級至 `uvx ruff` 或 `python3 -m py_compile`）
  - Go：`go`、`gofmt`｜Node / TS：`node`、`npm`
  - GitHub 整合：`gh`（用於 `f-task-sync reconcile`、`f-gc --pr`、`f-new-project --gh-repo`）
  - 機密掃描：`gitleaks`（推薦於公開專案與零機密備份前執行）

---

## 2. 一鍵冪等安裝（`f-bootstrap` 或 `install.sh`）

```bash
git clone <F-Team-repo-url> "$HOME/workspaces/F-Team"
cd "$HOME/workspaces/F-Team"

# 1. 先乾跑確認要建立的目錄與軟連結（不修改任何檔案）
./bin/f-bootstrap --dry-run --with-skills --init-decisions

# 2. 實際安裝（連結全部 12 支 f-* CLI、4 份可攜式 Skills、建立 factory-tmp、初始化 config.env 與 Decision Brain）
./bin/f-bootstrap --with-skills --init-decisions

# 3. 選配：軟連結你的 Pattern B 本機規則指標到所有已安裝執行器，並跑 100% 唯讀驗證
# cp templates/pattern-b/LOCAL-FACTORY-POINTER.md.example ~/.config/f-team/LOCAL-FACTORY-POINTER.md
# f-bootstrap --link-rules "$HOME/.config/f-team/LOCAL-FACTORY-POINTER.md" --verify
```

> 亦可直接呼叫 `./install.sh --dry-run` 或 `./install.sh --with-skills --with-claude --with-grok --prefix /custom/dir`。

確認 `~/.local/bin` 已在 `PATH` 內，並執行唯讀驗證：
```bash
f-verify
f-verify --json
```

---

## 3. 編輯本機設定檔（`~/.config/f-team/config.env`）

`install.sh` 首次執行時複製 `config/f-team.env.example` 至 `~/.config/f-team/config.env`（已存在則絕不覆蓋），建議鎖定權限 `chmod 0600`：

```bash
# 預設新專案與隔離 Worktree 根目錄
FTEAM_WORKSPACE_ROOT="$HOME/workspaces"
FTEAM_WORKTREE_ROOT="$HOME/workspaces"

# 受保護的母目錄（以冒號分隔）：防止 Agent 在專案根目錄頂層亂建暫存夾、散檔或手動 worktree
FTEAM_PROTECTED_ROOTS="$HOME/repos"

# 暫存與沙盒快取目錄
FTEAM_TMP_DIR="$HOME/.cache/factory-tmp"

# SQLite 防掉球看板與 0-Token Decision Brain
FTEAM_TASK_DB="$HOME/.local/share/f-team/tasks.sqlite3"
FTEAM_DECISION_DB="$HOME/.local/share/f-team/decisions.sqlite3"

# 各專案與 GitHub repo 對照（供 f-task-sync reconcile 自動結案已合併 PR）
FTEAM_REPO_MAP="acme-shop=your-org/acme-shop"

# 選填：異常告警投遞指令（shell=False 安全執行，支援 {subject} / {body} 佔位符）
# FTEAM_NOTIFY_CMD="orca orchestration send --to bot:Dispatcher --type handoff --subject {subject} --body {body}"
```

---

## 4. 串接各執行器安全 Hook（L1 防線）與優雅降級

`install.sh` / `f-bootstrap` **絕不自動覆寫**你的編輯器或 CLI Hook JSON，請依實際安裝的執行器手動合併（未安裝者自動跳過，見 [`docs/QUICKSTART-ORCA.md`](QUICKSTART-ORCA.md) 優雅降級表）：

- **Claude Code**：[`hooks/claude-settings.example.json`](../hooks/claude-settings.example.json) → `~/.claude/settings.json`
- **Antigravity / Gemini**：[`hooks/antigravity-hooks.example.json`](../hooks/antigravity-hooks.example.json) → `~/.gemini/config/hooks.json`
- **Codex**：[`hooks/codex-hooks.example.json`](../hooks/codex-hooks.example.json) → `~/.codex/hooks.json`，並複製 [`hooks/codex-safety.example.rules`](../hooks/codex-safety.example.rules) → `~/.codex/rules/f-team-safety.rules`
- **Grok CLI**：[`hooks/grok-hook.example.json`](../hooks/grok-hook.example.json) → `~/.grok/hooks.json`，並合併 [`hooks/grok-config.example.toml`](../hooks/grok-config.example.toml) → `~/.grok/config.toml`

### 驗證 Hook 與 Decision Brain 運作正常
```bash
# 1. 安全 Hook 應該回傳 deny
echo '{"tool_name":"Bash","tool_input":{"command":"git push --force origin feat/x"}}' \
  | f-guard-safety.py --runtime claude

# 2. 合法 feature branch 推送應無輸出（放行）
echo '{"tool_name":"Bash","tool_input":{"command":"git push -u origin feat/x"}}' \
  | f-guard-safety.py --runtime claude

# 3. Decision Brain 應命中內建 security_redline 回傳 MUST_ASK
f-decide match --project acme-shop --topic "deploy migration to production"
```

---

## 5. 為既有專案掛上 `f-pre-commit`、Pattern B `AGENTS.md` 與 GitHub 最佳化

```bash
cd "$HOME/repos/<your-project>"
ln -sf "$HOME/.local/bin/f-pre-commit" .git/hooks/pre-commit   # 自動涵蓋所有 git worktree
f-codemap . --write                                            # 產生 <=160 行 docs/CODEMAP.md
gh repo edit <owner>/<repo> --delete-branch-on-merge=true      # 合併後自動刪除遠端分支
```

---

## 6. 選配：自動化背景排程（macOS `launchd` / Linux `cron`）

[`templates/schedules/`](../templates/schedules/) 提供即用範例：
- **macOS `launchd`**：
  - [`reconcile.launchd.plist.example`](../templates/schedules/reconcile.launchd.plist.example)：每 30 分鐘執行 `f-task-sync reconcile`。
  - [`tmp-clean.launchd.plist.example`](../templates/schedules/tmp-clean.launchd.plist.example)：每日 04:15 清理超過 7 天的暫存檔。
  - 安裝前將 `<HOME_DIR>` 替換成 `echo "$HOME"` 的值，複製至 `~/Library/LaunchAgents/` 並執行 `launchctl bootstrap`。
- **Linux / macOS `cron`**：參考 [`crontab.example`](../templates/schedules/crontab.example)，用 `crontab -e` 加入排程。
- **Anti-Rot 提醒**：新增或修改任何排程後，務必同步更新你的私有 `WORKSTATION-SSOT.md` 並重跑 `f-verify`。
