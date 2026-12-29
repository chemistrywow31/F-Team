# Turnkey Quickstart: Replicate the Entire Personal Software Factory in Orca

> **前提假設**：你已經安裝好 **Orca**（以及 `git`、`python3` 3.10+、`bash`；建議一併安裝 `gh`、`ruff`、`gitleaks`）。
> 照著這份手冊從頭到尾操作，即可 100% 複製整套個人軟體工廠，並以 100% 唯讀的 `f-verify` 驗證達到 **`0 FAIL`**。
>
> **想交給 Coding Agent 一次裝好並健檢？** 讓它讀 [`AGENT-README.md`](../AGENT-README.md)，並照 [`factory-setup-doctor`](../skills/factory-setup-doctor/SKILL.md) Skill 執行（安裝 → 健檢與安全修復 → 30 秒煙測）。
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
| `$HOME/.agents/skills/` | 跨執行器共用技能（`factory-setup-doctor`、`memory-distill`、`task-loop`、`ship-review`、`grill-me`、`product-discovery`、`pipeline-builder`） | 單一正本軟連結 |
| `$HOME/.cache/factory-tmp/` | 暫存檔、腳本實驗、編譯產物 | 排程自動清除 >7 天檔案 |

---

## Step 2：安裝共用安全 Hook、L2 品質閘門、Decision Brain 與全域 Skills

```bash
# 1. Clone F-Team 到工作區
git clone https://github.com/chemistrywow31/F-Team.git "$HOME/workspaces/F-Team"
cd "$HOME/workspaces/F-Team"

# 2. 先做乾跑預覽（不寫入任何檔案）
./bin/f-bootstrap --dry-run --with-skills --init-pointer --init-decisions

# 3. 實際執行冪等安裝：建立目錄、連結 bin/* 到 ~/.local/bin、連結 skills、初始化 config.env（0600）與
#    Pattern B 指標檔、把安全 Hook + 生命週期 Hook + 護欄規則合併進「已安裝」的執行器、初始化 Decision Brain 紅線
./bin/f-bootstrap --with-skills --init-pointer --init-decisions

# 執行器尚未啟動過（設定目錄還不存在）也想先接好，或要一併連結其專屬 skills 目錄時，加上對應旗標：
# ./bin/f-bootstrap --with-skills --with-claude --with-codex --with-agy --with-grok --init-pointer --init-decisions
```

> Hook 合併是「附加式」的：既有的 `settings.json` / `hooks.json` 內容、既有 Hook 與規則檔文字全部保留，改動前先備份，重跑不產生任何差異。細節見 [`docs/06-harness-hooks.md`](06-harness-hooks.md)。

編輯 `~/.config/f-team/config.env`（首次自動建立、後續永不覆蓋），填入你的受保護母目錄與 Repo 對照：

```bash
chmod 0600 "$HOME/.config/f-team/config.env"
```

```bash
# ~/.config/f-team/config.env 核心欄位範例（FTEAM_PROTECTED_ROOTS 預設即為 $HOME/repos）
FTEAM_WORKSPACE_ROOT="$HOME/workspaces"
FTEAM_PROTECTED_ROOTS="$HOME/repos"
FTEAM_TMP_DIR="$HOME/.cache/factory-tmp"
FTEAM_REPO_MAP="acme-shop=your-org/acme-shop"
# 選填：串接 Orca Bot 告警轉發（留空則使用本機持久化收件匣 f-notify unread）
# FTEAM_NOTIFY_CMD="orca orchestration send --to bot:dispatcher --type handoff --subject {subject} --body {body}"
```

為每一個既有的本機 Git 專案掛上 0-Token **L2 `pre-commit`** 並安全診斷／生成架構地圖：

```bash
cd "$HOME/repos/acme-shop"
f-hooks install --repo .                                       # 保留既有 pre-commit 並支援 linked git worktree（勿用 ln -sf 覆蓋）
f-hooks verify --repo .
f-codemap . --doctor                                           # 先唯讀診斷：無地圖先 `f-codemap .` 預覽再 `--write`；v1 先 `--upgrade --dry-run`；自管地圖設 sidecar 後先 `f-codemap .` 預覽 JSON 再 `--write`
# 完成上述架構地圖建立／升級／sidecar 暫存後，再執行本地 L2 檢查：
# f-check .
```

---

## Step 3：多執行器掛載（Pattern B 全域規則 + Hook 自動安裝 + 選配 MCP）與優雅降級

### 3.1 Pattern B 本機規則指標（永遠在 Git 之外）

Step 2 的 `--init-pointer` 已經建立 `~/.config/f-team/LOCAL-FACTORY-POINTER.md` 並軟連結到各已安裝執行器的全域規則檔。編輯它填入你的本機路徑與專案對照即可（檔尾的受管護欄區塊由 `f-hooks install` 維護，區塊外可自由修改）。

```bash
# 指標檔放在別處時改用 --link-rules；目的地若已有你自己的規則檔或指向別處的軟連結，一律不取代
# （軟連結需加 --force 才會換掉；既有一般檔案則改為在檔尾插入受管護欄區塊）
f-bootstrap --link-rules "$HOME/.config/f-team/LOCAL-FACTORY-POINTER.md"
```

每個專案倉庫本身缺檔時才從可攜式範本建立（零個人路徑、零機密；若檔案已存在請先比對差異、確認後再合併，避免覆蓋原有規則）：
- [`templates/pattern-b/AGENTS.md`](../templates/pattern-b/AGENTS.md) → `<repo>/AGENTS.md`（≤120 行）
- [`templates/pattern-b/CLAUDE.md`](../templates/pattern-b/CLAUDE.md) → `<repo>/CLAUDE.md`（僅一行 `@AGENTS.md`）

### 3.2 各執行器 Hook、全域規則與選配 MCP 對照

`f-bootstrap` 已自動完成下表的 Hook 與規則掛載；隨時可重跑 `f-hooks install`，並用 `f-hooks verify` 體檢：

| 執行器 | Pattern B 全域規則檔 | Hook 設定（自動合併） | 宣告式規則／權限（自動安裝） | 選配共用 MCP |
|---|---|---|---|---|
| **Claude Code** | `~/.claude/CLAUDE.md` | `~/.claude/settings.json` | — | `claude mcp add tt-hub -- tt mcp` |
| **Codex** | `~/.codex/AGENTS.md` | `~/.codex/hooks.json` | `~/.codex/rules/f-team-safety.rules` | `codex mcp add tt-hub -- tt mcp` |
| **Antigravity / Gemini** | `~/.gemini/config/GEMINI.md`、`~/.gemini/GEMINI.md` | `~/.gemini/config/hooks.json`（具名群組） | Hook 群組內宣告 | 依 `tracking-task/examples/hub-mcp-client-configs.json` 合併 |
| **Grok CLI** | `~/.grok/AGENTS.md` | `~/.grok/hooks/f-team-safety-guard.json`、`~/.grok/hooks/f-team-lifecycle.json` | `~/.grok/config.toml` `[permission]`（僅在你尚未自訂時附加） | 同上 |

- 安裝的 Hook：`PreToolUse` 安全閘門（含受保護母目錄攔截）＋ 生命週期 Hook（開場防掉球與決策記憶提醒、40% Context 交接提醒、`tt` 心跳轉送）。
- 沒有對應原生 Hook 的執行器，改由規則檔裡的受管護欄區塊提供等效規則；區塊缺漏時體檢會標 `WARN`。
- Codex 首次啟動會要求核准新 Hook；Grok 的全域 Hook 需在專案內 `/hooks-trust` 後才執行。
- [`hooks/`](../hooks/) 內的範例檔僅供參考與手動比對，不需要再手動合併。

**選配心跳 & 共用 MCP**：配對 [`tracking-task` (`tt`)](PAIRING-WITH-TRACKING-TASK.md) 後，生命週期 Hook 會自動把心跳轉送給 `tt-hook-ping.sh`；9 工具 `tt-mcp` 為選配，**不裝任何 MCP 也能 100% 獨立運作**。

### 3.3 只安裝 1–2 種執行器時的優雅降級指南（Graceful Fallback）

你**不需要**一次買齊四種執行器訂閱；`F-Team` 會自然適應你本機現有工具：

| 你的本機組合 | 開發主力 | 獨立 PR Review 做法 | `f-verify` 行為 |
|---|---|---|---|
| **只有 Claude Code** | Claude Code（Orca worktree） | 公開／GitHub Repo 用內建 `/ship`（C1 `low/medium`、C2 `medium/high`、C3 `high`）；**保密／不推送 Repo** 改用本機唯讀 `/code-review` | 未安裝的 Codex/AGY/Grok 自動標記 `SKIP`（`0 FAIL`） |
| **Claude Code + Codex（或 Antigravity）** | 雙主力輪換（40% Context 交接） | 例行用 `ship-review`（`f-ship-preflight`；Claude Code 選配 `/ship`）；**觸發額度上限時無縫降級到另一個高階執行器開唯讀隔離工作階段審核**（絕不降級到比實作者更弱的模型） | 雙執行器 `PASS`，其餘 `SKIP` |
| **只有 Codex / Antigravity / Grok** | 該執行器主力開發 | 在獨立唯讀對話／隔離 worktree 跑獨立 Review（對照契約 + `git diff` + `VERDICT: SHIP \| NEEDS_WORK \| BLOCKED`，只擋 `HIGH`） | 已裝執行器 `PASS`，未裝 `SKIP` |
| **本地保密／不可推送專案（任何組合）** | 任一高階執行器 | **硬紅線**：流程規定零遠端推送與不開 PR，使用 `ship-review --local-only`（工具層限制 `f-ship-preflight` 本身不連網與不呼叫 `gh`，非目標倉腳本 OS 沙盒；機密專案仍需外部唯讀與網路隔離）或獨立唯讀會話 | 正常 `0 FAIL` |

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
# 1. 任何時候都可以先乾跑再套用（完全冪等：既有 config.env 不覆蓋、Hook 設定只做附加式合併、外部軟連結不取代）
f-bootstrap --dry-run --with-skills --init-pointer
f-bootstrap --with-skills --init-pointer --init-decisions --verify

# 2. 獨立執行 100% 唯讀驗證（絕不寫檔、絕不建目錄、SQLite 嚴格使用 ?mode=ro）
f-verify
f-verify --json
f-hooks verify          # 只看 Hook 類設定
f-hooks status          # 各執行器最後一次真的觸發 Hook 的時間
```

### 你的個人工廠就緒檢查表（How to Verify Your Factory Is Ready — `0 FAIL`）

- [ ] **`f-verify` 回傳退出碼 `0` 且 `summary.fail == 0`**。
- [ ] **`installed_version` = `PASS`**：安裝紀錄與 `VERSION` 相符。若不符，請讀 [UPGRADE.md](../UPGRADE.md)。
- [ ] **`cli_tools` = `PASS`**：全部 17 支 `f-*` 工具已連結至 `~/.local/bin/` 且具可執行權限。
- [ ] **`config_env` = `PASS`**：`~/.config/f-team/config.env` 存在且已設定 `FTEAM_PROTECTED_ROOTS`。
- [ ] **`portable_skills` = `PASS`**：`factory-setup-doctor`、`memory-distill`、`task-loop`、`ship-review`、`grill-me`、`product-discovery`、`pipeline-builder` 皆已連結至 `~/.agents/skills/`。
- [ ] **`safety_guard_smoke` = `PASS`**：`f-guard-safety.py` 實測成功攔截 `git push --force` 且放行合法 feature branch push。
- [ ] **已安裝執行器（`runner_*`）= `PASS`**，且其 `hooks_*`（Hook 已接線）、`hook_exec_*`（已安裝的指令實際執行正確）、`guardrails_*`（規則檔含護欄區塊）皆為 `PASS`（未安裝者顯示 `SKIP` 屬正常優雅降級；斷裂軟連結或壞掉的 JSON 會直接報 `FAIL`）。
- [ ] **開一個工作階段後 `f-hooks status` 顯示該執行器已觸發過 Hook**（Codex／Grok 需先核准或信任）。
- [ ] **`orca_bots` = `PASS`**：6 角色（或你的子集合）`~/.orca/bots/*/SOUL.md` 已就位。
- [ ] **`protected_roots_hygiene` = `PASS`**：受保護母目錄頂層無任何散檔或 `tmp-*` 暫存夾。
- [ ] **`webhook_env_perms` = `PASS`（或 `SKIP`）**：若啟用跨機 SRE Webhook，`~/.config/f-team/webhook.env` 權限為 `0600`。
- [ ] **Decision Brain 就緒**：`f-decide match --project acme-shop --topic "deploy to prod"` 回傳 `OUTCOME: MUST_ASK (security_redline)`。

下一步：
- 想加裝 8-bit 實況看板、0-Token 背景感知與自架跨機 Hub：[`docs/PAIRING-WITH-TRACKING-TASK.md`](PAIRING-WITH-TRACKING-TASK.md)
- 完整單一專案實戰演練（`acme-shop`）：[`docs/WALKTHROUGH-E2E.md`](WALKTHROUGH-E2E.md)
- 跨機 SRE 喚醒與防腐化工作站藍圖：[`docs/05-sre-deployment-and-workstation.md`](05-sre-deployment-and-workstation.md)
