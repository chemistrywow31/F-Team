# 02 — Zero-to-One Setup Guide（從零到一完整安裝手冊）

> **如果你已經安裝 Orca**，建議直接閱讀一步到位的複製手冊：[`docs/QUICKSTART-ORCA.md`](QUICKSTART-ORCA.md)（包含 6 角色 Bot 建立、Pattern B 規則軟連結、多執行器優雅降級與 `f-verify` `0 FAIL` 清單）。
> 本手冊補充系統依賴、CLI 選項與背景排程細節。給 AI Agent 照做的完整入口是 [`AGENT-README.md`](../AGENT-README.md)，整合安裝健檢 Skill 是 [`factory-setup-doctor`](../skills/factory-setup-doctor/SKILL.md)。

---

## 1. 系統需求

- **作業系統**：macOS、Linux（支援 POSIX/Bash），或 **Windows 上的 WSL2（Ubuntu / Linux）**（官方推薦且唯一支援完整工廠體驗的 Windows 環境）
- **必備工具**：`git`、`python3`（3.10+，僅用標準函式庫，**不需要 `pip install` 任何執行期套件**）、`bash`
- **推薦工具（L2 自動偵測與安全閘門使用）**：
  - Python：`ruff`（未裝時 `f-pre-commit` 自動降級至 `uvx ruff` 或 `python3 -m py_compile`）
  - Go：`go`、`gofmt`｜Node / TS：`node`、`npm`
  - GitHub 整合：`gh`（用於 `f-task-sync reconcile`、`f-gc --pr`、`f-new-project --gh-repo`）
  - 機密掃描：`gitleaks`（推薦於公開專案與零機密備份前執行）

### 1.1 Windows 使用者：WSL2（Ubuntu / Linux）指南

Windows 環境下，**WSL2（建議 Ubuntu / Linux）** 是官方推薦且唯一支援完整 F-Team 工廠體驗的執行環境。啟用 WSL2 後，後續安裝、驗證與日常開發流程與原生 Linux 完全一致。

- **檔案系統位置（必放 WSL2 原生 ext4，嚴禁 `/mnt/c/...`）**：
  - 所有 Git repo（例如 `~/workspaces/F-Team`）與本機設定／狀態目錄（`~/.config/f-team`、`~/.local/bin`、`~/.local/share/f-team`、`~/.cache/factory-tmp`）**必須位於 WSL2 原生 Linux ext4 檔案系統**（`$HOME` 下）。
  - **嚴禁放在 `/mnt/c/...`（Windows DrvFs 掛載路徑）**：DrvFs 預設以 `0777` 呈現檔案權限，會破壞 `0600` 敏感檔案權限檢查並造成 `f-verify` 誤報，同時大幅降低 Git、SQLite 與大量小檔 I/O 效能。
- **Coding CLI Runners、工具鏈與換行設定（全數安裝於 WSL2 內）**：
  - Coding Agent CLI（Claude Code、Codex、Antigravity / Gemini CLI、Grok CLI）與必備／推薦工具（`git`、`python3`、`bash`、`gh`、`ruff`、`gitleaks`）應**直接安裝並執行於 WSL2 內**，使用 WSL2 內獨立的家目錄與認證狀態（例如於 WSL2 內完成 `gh auth login`），避免混用 Windows 端執行檔與 WSL2 端 Hook。
  - **換行符保護**：本 repo 已透過 `.gitattributes` 將 `bin/*`、`*.sh` 與 `*.sh.example` 鎖定為 `text eol=lf`，防止 Windows 編輯器存成 CRLF 破壞 shebang；建議於 WSL2 內額外設定 `git config --global core.autocrlf input`。

```bash
# 於 WSL2 終端確認：工作目錄位於 Linux ext4（不可為 /mnt/c/...）
pwd
# 建議設定 LF 提交換行，並確認工具鏈皆指向 WSL2 原生路徑
git config --global core.autocrlf input
command -v git python3 bash gh ruff gitleaks
```

- **為何原生 Windows（PowerShell / CMD）與 Git Bash 暫不支援完整工廠流程**：
  - **POSIX 檔案鎖**：背景記憶萃取與狀態寫入（例如 `f-memory-distill-bg`）依賴 POSIX `fcntl` 鎖定機制，原生 Windows 未提供相容 API。
  - **POSIX 權限檢查**：設定檔、webhook 憑證與狀態檔依賴 `0600` 權限與 `os.fchmod` 鎖定，與 NTFS / DrvFs 權限語意不相容。
  - **Bash 腳本與無副檔名執行檔**：`bin/f-*` 與 `install.sh` 依賴 POSIX shebang 與無副檔名可執行檔，無法直接在 PowerShell / CMD 作為原生指令運作。
  - **Symlink 限制**：`f-bootstrap`、`install.sh` 與 Pattern B 規則掛載大量使用符號連結，原生 Windows 預設受限於系統管理員或開發人員模式權限。
  - **安全守門語法邊界**：`f-guard-safety.py` 的命令剖析與攔截規則係針對 POSIX shell 語法設計，未涵蓋 PowerShell / CMD 專屬語法與繞過變體。

---

## 2. 一鍵冪等安裝（`f-bootstrap` 或 `install.sh`）

```bash
[ -d "$HOME/workspaces/F-Team/.git" ] || git clone https://github.com/chemistrywow31/F-Team.git "$HOME/workspaces/F-Team"
cd "$HOME/workspaces/F-Team"

# 1. 先乾跑確認要建立的目錄與軟連結（不修改任何檔案）
./bin/f-bootstrap --dry-run --with-skills --init-pointer --init-decisions

# 2. 實際安裝（連結全部 17 支 f-* CLI、7 份可攜式 Skills、建立 factory-tmp、初始化 config.env、Pattern B 指標檔、
#    各已安裝執行器的 Hook 與護欄規則、Decision Brain），並跑 100% 唯讀驗證
./bin/f-bootstrap --with-skills --init-pointer --init-decisions --verify
```

| `f-bootstrap` 旗標 | 作用 |
|---|---|
| `--init-pointer` | 指標檔不存在時由範本建立 `~/.config/f-team/LOCAL-FACTORY-POINTER.md` 並軟連結到各執行器 |
| `--link-rules FILE` | 改用放在別處的指標檔 |
| `--with-claude` / `--with-codex` / `--with-agy` / `--with-grok` | 即使該執行器設定目錄尚不存在也強制接線，並連結其專屬 skills 目錄 |
| `--no-hooks` | 略過 `f-hooks install`（預設會接線） |
| `--force` | 允許取代指向別處的既有軟連結（會印出原目標） |
| `--prefix DIR` | CLI 安裝到 `DIR/bin`；Hook 指令也會寫成該路徑 |

> 亦可直接呼叫 `./install.sh --dry-run` 或 `./install.sh --with-skills --with-hooks --with-claude --with-grok --prefix /custom/dir`（`install.sh` 需加 `--with-hooks` 才會接線 Hook）。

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
# FTEAM_NOTIFY_CMD="orca orchestration send --to bot:dispatcher --type handoff --subject {subject} --body {body}"
```

---

## 4. 各執行器 Hook（L1 防線 + 生命週期）自動安裝與優雅降級

`f-bootstrap` 預設會執行 `f-hooks install`，把安全閘門與生命週期 Hook **附加式合併**進已安裝執行器的設定（既有內容全部保留、先備份、可重跑），並把護欄規則區塊寫進各自的全域規則檔。未安裝的執行器自動跳過。完整盤點、合併保證與需手動處理的項目見 [`docs/06-harness-hooks.md`](06-harness-hooks.md)。

```bash
f-hooks install --dry-run     # 預覽
f-hooks install               # 套用（冪等）
f-hooks verify                # 唯讀體檢
f-hooks uninstall             # 只移除 F-Team 自己裝的項目
```

| 執行器 | Hook 設定 | 規則檔 | 宣告式政策 |
|---|---|---|---|
| **Claude Code** | `~/.claude/settings.json` | `~/.claude/CLAUDE.md` | — |
| **Codex** | `~/.codex/hooks.json` | `~/.codex/AGENTS.md` | `~/.codex/rules/f-team-safety.rules` |
| **Antigravity / Gemini** | `~/.gemini/config/hooks.json` | `~/.gemini/config/GEMINI.md`、`~/.gemini/GEMINI.md` | — |
| **Grok CLI** | `~/.grok/hooks/f-team-*.json` | `~/.grok/AGENTS.md` | `~/.grok/config.toml` `[permission]` |

[`hooks/`](../hooks/) 內的 `*.example.*` 保留作為參考格式（[Claude](../hooks/claude-settings.example.json)、[Codex](../hooks/codex-hooks.example.json) + [規則](../hooks/codex-safety.example.rules)、[Antigravity](../hooks/antigravity-hooks.example.json)、[Grok](../hooks/grok-hook.example.json) + [權限](../hooks/grok-config.example.toml)）。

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

# 4. 生命週期 Hook 應回傳含工廠護欄提醒的 JSON
echo '{"cwd":"'"$PWD"'"}' | f-hook-lifecycle --runtime claude --event session-start
```

---

## 5. 為既有專案掛上 `f-pre-commit`、Pattern B `AGENTS.md` 與架構地圖

```bash
cd "$HOME/repos/<your-project>"                                 # 換成你的本機專案路徑
# 1. 缺檔才建立 AGENTS.md / CLAUDE.md；已有檔案請先看差異並經確認後合併，勿裸 cp 覆蓋
[ -e ./AGENTS.md ] || cp "$HOME/workspaces/F-Team/templates/pattern-b/AGENTS.md" ./AGENTS.md
[ -e ./CLAUDE.md ] || cp "$HOME/workspaces/F-Team/templates/pattern-b/CLAUDE.md" ./CLAUDE.md

# 2. 掛上 f-pre-commit（保留既有 hook 並支援 linked git worktree）
f-hooks install --repo .
f-hooks verify --repo .

# 3. 先唯讀診斷架構地圖，再依狀態建立（先 `f-codemap .` 預覽再 `--write`）、升級（`--upgrade --dry-run` -> `--upgrade`）或改用 sidecar 並存
f-codemap . --doctor
```

### 選配：遠端 GitHub 倉庫設定

上述步驟皆為純本機操作。若專案已在 GitHub 建立遠端倉庫且已執行 `gh auth login`，可依需求單獨開啟「合併後自動刪除遠端分支」：

```bash
gh repo edit <owner>/<repo> --delete-branch-on-merge=true      # 修改既有遠端倉庫設定（需授權，不負責建立遠端倉庫）
```

> 同理，開新專案時 `f-new-project <slug> --stack python` 預設僅在本機建立骨架；`--gh-repo <owner>/<repo>` 為選配遠端設定旗標，僅在遠端倉庫已存在時透過 `gh` 修改合併後刪分支選項，不負責建立遠端倉庫。

---

## 6. 選配：自動化背景排程（macOS `launchd` / Linux `cron`）

[`templates/schedules/`](../templates/schedules/) 提供即用範例：
- **macOS `launchd`**：
  - [`reconcile.launchd.plist.example`](../templates/schedules/reconcile.launchd.plist.example)：每 30 分鐘執行 `f-task-sync reconcile`。
  - [`tmp-clean.launchd.plist.example`](../templates/schedules/tmp-clean.launchd.plist.example)：每日 04:15 清理超過 7 天的暫存檔。
  - 安裝前將 `<HOME_DIR>` 替換成 `echo "$HOME"` 的值，複製至 `~/Library/LaunchAgents/` 並執行 `launchctl bootstrap`。
- **Linux / macOS `cron`**：參考 [`crontab.example`](../templates/schedules/crontab.example)，用 `crontab -e` 加入排程。
- **Anti-Rot 提醒**：新增或修改任何排程後，務必同步更新你的私有 `WORKSTATION-SSOT.md` 並重跑 `f-verify`。

## 長期記憶預覽（選配）

`f-memory-distill --since 7d` 依檔案修改時間選取最近的對話。可用 `--dir` 指定 JSON 或 JSONL 目錄，`--input` 指定單一檔案（也接受自己寫的純文字），或在 `config.env` 設 `FTEAM_TRANSCRIPT_DIRS`。預設不寫入。人工審閱後，`--commit-state` 只更新 `${XDG_CONFIG_HOME:-$HOME/.config}/f-team/memory-distill-state.json`（0600）。用 `--reset-state` 忽略進度重新預覽。請依 [memory-distill](../skills/memory-distill/SKILL.md) 逐項確認來源與保存位置。

對話結束後的兩段式背景萃取由 `f-hook-lifecycle`（`SessionEnd`／冷卻去抖 `Stop`）與 `f-memory-distill-bg` 負責，預設啟用：Stage 1 先做 0-Token 預篩，僅在命中候選時才啟動 Stage 2（於空白 `0700` 暫存工作目錄呼叫已安裝的模型 CLI，預設自動偵測順序與各後端實際限制為 `claude` `--tools ""`、`codex` `--sandbox read-only`、`gemini` `--approval-mode plan`，是否出網與耗用額度取決於該模型後端；**Grok-only 用戶需自行設定 `FTEAM_DISTILL_LLM_CMD` 並於自訂命令內自行限制工具權限**）。若希望完全零背景模型呼叫或處理機密專案，於 `~/.config/f-team/config.env` 設 `FTEAM_BG_DISTILL=0` 即可關閉；隨時可透過 `f-memory-distill-bg status` 與 `f-memory-distill-bg conflicts` 檢視健康狀態與暫存衝突。

[排程範本](../templates/schedules/) 只產生預覽，安裝程式不會啟用。取得同意後只選一種，先確認排程環境能找到 Python 3 和 CLI。每天 08:15 覆寫 `~/.cache/f-team-logs/memory-distill.md`。報告可能含私人內容，請限制讀取權限、留在本機並於審閱後刪除。

- macOS：將 `memory-distill.launchd.plist.example` 複製為 `~/Library/LaunchAgents/org.f-team.memory-distill.plist`，以 `launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/org.f-team.memory-distill.plist"` 載入。停用時改用 `bootout`。
- Linux：將兩份 `memory-distill.systemd.*.example` 複製到 `~/.config/systemd/user/`，分別命名為 `memory-distill.service` 與 `memory-distill.timer`。執行 `systemctl --user daemon-reload`，再用 `systemctl --user enable --now memory-distill.timer` 啟用。停用時改用 `disable --now`。
- cron：只將 `crontab.example` 最後一行去除註解後加入 `crontab -e`，移除該行即可停用。
