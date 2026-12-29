# Pairing `F-Team` with `tracking-task` (`tt`) — Two-Repo Turnkey Guide

`F-Team` 本身就能 100% 獨立運作（零第三方依賴 CLI + 流程規範 + 安全護欄 + 6 角色 Bot 範本）。當你想要把「純 CLI 追蹤與告警」升級為 **7 階段 8-bit 實況辦公室／RPG 看板、0-Token 背景感知、多執行器即時心跳與自架跨機 Hub** 時，將 **`F-Team`** 與 **`tracking-task` (`tt`)** 雙倉無縫配對即可一次到位、零重複造輪子。

> **想交給 Coding Agent 一次完成雙倉安裝、`tt` 資料庫 migration 與健檢？** 讓它讀 [`AGENT-README.md`](../AGENT-README.md) §3，並照 [`factory-setup-doctor`](../skills/factory-setup-doctor/SKILL.md) Skill 執行。這份 Skill 的單一正本只放在 `F-Team`，`tracking-task` 的文件只指向它、不另外複製；只裝 `tt` 時仍可獨立使用 `tt onboard install` + `tt doctor`。

---

## 1. 獨立使用 vs. 雙倉配對邊界（Standalone vs. Paired）

| 能力面 | `F-Team` 獨立使用（Standalone） | `F-Team` + `tracking-task` (`tt`) 雙倉配對（Paired） |
|---|---|---|
| **流程規範與角色系統** | C0–C3 矩陣、7 份可攜式 Skills、6 角色 Orca Bot `SOUL.md`、Pattern B 雙層規則 | **沿用 `F-Team` 全部規範與角色**（單一正本，不重複定義） |
| **L1/L2 確定性品質閘門** | `f-guard-safety.py` + `f-pre-commit` + `f-check` + `f-codemap` + `f-new-project` | **沿用 `F-Team` L1/L2 全部工具** |
| **工作站重建與驗真** | `f-bootstrap` + 100% 唯讀 `f-verify` + `templates/workstation/` | **沿用 `F-Team` 重建與唯讀驗真** |
| **7 階段任務看板** | 純 CLI SQLite 看板（`f-task-sync`） | **升級**：`tt-sync` + **8-bit Office / RPG 實況 Web UI (`http://127.0.0.1:8764`)** + 熱更新自訂流水線（`tt-sync pipelines` + `skills/pipeline-builder`） |
| **背景感知與卡關偵測** | 定期 `f-task-sync reconcile` | **升級**：0-Token `tt-sense`（自動感知進行中工作樹、依賴阻塞與停滯超時）+ 跨執行器即時心跳（`tt-hook-ping` / `tt-hook-ping.sh`） |
| **Decision Brain & Mailbox** | 獨立 `f-decide` + `f-notify` + 範本 `sre-mailbox-enqueue.py.example` | **升級**：統一 `tt-mem`（決策庫）+ `tt-mail`（持久信箱）+ **9 工具 `tt-mcp` / `tt-hub-mcp`** 共享層 |
| **跨機 SRE 部署與回寫** | 範本 `sre-mailbox-enqueue.py.example` + `sre-webhook-pusher.py.example` | **升級**：開箱即用 `tt-sre` + 自架 `tt-hubd` / `tt-hub-sync` + `tt-hub-webhook-pusher`（免手接 SQLite 寫入器） |

---

## 2. 零「Command Not Found」五步並肩快速安裝（Side-by-Side Quickstart）

> **主路徑對齊**：與 [`README.md`](../README.md) 及 [`AGENT-README.md`](../AGENT-README.md) §3 完全一致——**先裝 `F-Team` → 再裝 `tracking-task`（`tt`）並帶 `--with-hooks` → 最後跑 `f-hooks install` 收斂心跳**，不需要手動移除任何軟連結（`tt` 的 `--with-skills` 會自動接管 `F-Team` 建立的 `pipeline-builder` 軟連結，輸出 `[upgrade]`）。

### 前置：並肩 Clone 兩個倉庫
```bash
mkdir -p "$HOME/workspaces"
[ -d "$HOME/workspaces/F-Team/.git" ] || git clone https://github.com/chemistrywow31/F-Team.git "$HOME/workspaces/F-Team"
[ -d "$HOME/workspaces/tracking-task/.git" ] || git clone https://github.com/chemistrywow31/tracking-task.git "$HOME/workspaces/tracking-task"
```

### Step 1：先安裝 `F-Team`（安全護欄、L2 閘門、Skills 與 Pattern B 規則）
```bash
cd "$HOME/workspaces/F-Team"
./bin/f-bootstrap --dry-run --with-skills --init-pointer --init-decisions
./bin/f-bootstrap --with-skills --init-pointer --init-decisions --verify
```

### Step 2：再安裝 `tracking-task` (`tt`) 並接線 Hook / MCP，最後跑 `f-hooks install`
```bash
cd "$HOME/workspaces/tracking-task"

# 主路徑：安裝 tt-* CLI、初始化 chmod 600 ~/.config/tt/*、接管 skills/pipeline-builder，並透過 --with-hooks 執行 tt onboard install（心跳 Hook、tt-hub MCP 與資料庫遷移）
./scripts/install-cli --dry-run --init-config --with-skills --with-hooks
./scripts/install-cli --init-config --with-skills --with-hooks
chmod 600 "$HOME/.config/tt/local.json" "$HOME/.config/tt/pipelines.json" "$HOME/.config/tt/factory.toml"

# 最後一定要補跑一次 f-hooks install：偵測 tt 心跳 Hook 後自動關閉重複轉送，確保單次事件只送一次心跳
f-hooks install
```

> **與精簡版（不帶 `--with-hooks`）的差異**：
> - **主路徑（上方，含 `--with-hooks`）**：一次完成 `tt` 心跳 Hook、`tt-hub` MCP 註冊與資料庫遷移，最後跑 `f-hooks install` 收斂重複心跳，與 `AGENT-README.md` §3 及 `factory-setup-doctor` 完全一致。
> - **精簡版（只裝 CLI 與 Skills，省略 `--with-hooks`）**：執行 `./scripts/install-cli --init-config --with-skills`（不寫入 `tt` 端 Hook 與 MCP）；此時由 `F-Team` 的 `f-hook-lifecycle` 自動偵測 `tt-hook-ping.sh` 轉送心跳，若後續需要資料庫心跳表或 MCP 再補跑 `tt onboard install && f-hooks install`。
> - 若同時使用 Claude Code / Codex / Grok，可在兩端安裝命令加上對應 `--with-claude` / `--with-codex` / `--with-grok` 旗標，將 Skills 同步連結至各執行器私有 Skills 目錄；或改用 `python3 -m pip install -e .` 開發 `tt` 原始碼。
> - 確認 `~/.local/bin` 在 `PATH` 中，執行 `which f-guard-safety.py f-check tt-sync tt-sense tt-sre tt-serve` 皆應有輸出。

### Step 3：對齊設定檔與共用 SQLite 資料庫
Step 2 的 `--init-config` 已自動以 `chmod 600` 建立 `~/.config/tt/{factory.toml,local.json,pipelines.json}`（若先前略過 `--init-config`，可手動從 `examples/*.example` 複製並 `chmod 600`）：
```bash
# 1. 編輯 ~/.config/tt/{local.json,pipelines.json,factory.toml} 填入你的專案路徑與流水線
# 2. 初始化 tt 任務庫：
tt-sync board
```

**選配（強烈推薦）：共用同一顆實況看板 SQLite DB**
在 `~/.config/f-team/config.env` 加入一行，讓 `f-task-sync` 與 `tt-sync` 讀寫完全同一份任務表：
```bash
FTEAM_TASK_DB="$HOME/.local/state/tt/tasks.sqlite3"
```

### Step 4：多執行器 Hook（已自動接線）與選配 9 工具 MCP（含 1–2 執行器優雅降級）

Step 1–2 已把 `F-Team` 的 **PreToolUse 安全閘門**（`f-guard-safety.py`）與**生命週期 Hook**（`f-hook-lifecycle`）合併進你**實際有安裝**的執行器，並完成與 `tt` 心跳的去重收斂。若改採精簡版（未加 `--with-hooks`），生命週期 Hook 偵測到 `tt-hook-ping.sh` 在 `PATH`（或同一個 `bin/`）時會自動把 `session_start` / `tool_use` / `stop` 心跳轉送給 `tt`；只要日後曾執行 `tt onboard install` 或手動掛上 `tt` 心跳 Hook，補跑一次 `f-hooks install` 即可自動關閉重複轉送（未重跑前 `f-hooks verify` 會以 `WARN` `heartbeat is sent twice` 提醒）。

```bash
f-hooks install && f-hooks verify     # 任何時候都可重跑；未安裝的執行器標示 SKIP 而維持 0 FAIL
```

| 執行器 | Hook 設定（`F-Team` 自動合併） | 心跳 | 選配 9 工具 MCP（`tt mcp`） |
|---|---|---|---|
| **Claude Code** | `~/.claude/settings.json` | 由生命週期 Hook 轉送 `tt-hook-ping.sh` | `claude mcp add tt-hub -- tt mcp`（或 `~/.claude.json`） |
| **Codex** | `~/.codex/hooks.json` + `~/.codex/rules/f-team-safety.rules` | 同上 | `codex mcp add tt-hub -- tt mcp`（或 `~/.codex/config.toml`） |
| **Antigravity / Gemini** | `~/.gemini/config/hooks.json` | 同上（`PreInvocation` / `PostToolUse` / `Stop`） | 依 `tracking-task/examples/hub-mcp-client-configs.json` 的 `antigravity` 或 `gemini-cli` 區塊合併 |
| **Grok CLI** | `~/.grok/hooks/f-team-safety-guard.json`、`~/.grok/hooks/f-team-lifecycle.json` + `~/.grok/config.toml` | 同上 | 依同一份檔案的 `grok` 區塊合併至 `~/.grok/config.toml` |

若使用 Orca Bots，用真實語法掛載本地 stdio MCP：
```bash
for role in dispatcher architect acme-lead sre; do
  orca bot tools add "$HOME/.local/bin/tt-mcp" --name 'tt-hub' --bot "$role"
done
```

### Step 5：啟動 8-bit 實況看板並跑 3 指令即時驗收

```bash
# 啟動本地實況看板（前景測試用 tt-serve；常駐服務可用 ./scripts/install-ui）
tt-serve --port 8764
# 或安裝為背景常駐服務：
# cd "$HOME/workspaces/tracking-task" && ./scripts/install-ui --python "$(which python3)" --port 8764
```

在瀏覽器打開 **`http://127.0.0.1:8764`**，然後在終端執行這 3 條實測指令確認看板即時亮燈：
```bash
# 1. 新增任務（看板出現 dispatch / ready 卡片）
TASK_ID="$(tt-sync add acme-shop "Verify live paired board" --stage dispatch --complexity C1 | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')"

# 2. 切換至 dev（dev 自動設定 state=running 與 stage=dev）
tt-sync update "$TASK_ID" dev --runner claude --next "Running live smoke"

# 3. 結案並乾跑一次 0-Token 背景感知（done 自動設定 state=closed 與 stage=done）
tt-sync update "$TASK_ID" done --sha "smoke000"
tt-sense --dry-run
```

最後執行 `F-Team` 唯讀檢查確認全環境健康：
```bash
f-verify --json   # 確認 summary.fail == 0
```

---

## 3. 完整 CLI 歸屬與互通對照表（Exact CLI Ownership & Interop）

讓每位開發者與 AI 代理一眼查清每條指令來自哪個倉庫、彼此如何銜接：

| 指令 | 來源倉庫 | 職責 | 雙倉配對時的建議用法 |
|---|---|---|---|
| `f-bootstrap` / `f-verify` | `F-Team` | 冪等工作站初始化與 100% 唯讀就緒檢查 | 永遠由 `F-Team` 負責全機健康檢查（`0 FAIL`） |
| `f-guard-safety.py` | `F-Team` | 跨 4 執行器 PreToolUse 安全與母目錄衛生紅線 | 永遠由 `F-Team` 擔任 L1 安全閘門 |
| `f-pre-commit` / `f-check` / `f-codemap` / `f-new-project` | `F-Team` | 3 段 0-Token L2 自動品質閘門、架構地圖與 Flow B 開案 | 永遠由 `F-Team` 負責專案程式碼品質 |
| `f-verify-merge` / `f-gc` | `F-Team` | `git` 合併驗真（`verified` 驗祖先可達、`on_first_parent` 另查最近 500 筆第一父系並獨立回報；對 `origin/*` 預設嘗試 `fetch`，純離線加 `--no-fetch`）與 Squash-Safe Worktree 清理 | 兩倉皆提供相容能力（`tt-verify-merge` / `tt-gc`）；擇一或沿用 `f-*` 皆可 |
| `f-task-sync` | `F-Team` | 獨立零依賴 7 階段 SQLite 任務表（`--after` 串接自動接力、`update` 原地更新、`show`） | 獨立用 `f-task-sync`；配對時優先用 `tt-sync`（或共用 `FTEAM_TASK_DB`；共用時依賴串接請統一用 `tt-sync add --after`） |
| `f-hooks` / `f-hook-lifecycle` | `F-Team` | 四執行器 Hook 冪等合併、唯讀體檢與生命週期 Hook | 永遠由 `F-Team` 負責；生命週期 Hook 自動轉送 `tt-hook-ping` 心跳 |
| `f-decide` | `F-Team` | 獨立零依賴 0-Token Decision Brain | 獨立用 `f-decide`；配對時可升級為 `tt-mem`（含 MCP 介面） |
| `f-notify` | `F-Team` | 30 分鐘冷卻去重告警收件匣與可插拔投遞 | 可將 `FTEAM_NOTIFY_CMD` 指向 `bot:dispatcher` 或 `tt-mail send` |
| `tt-sync` | `tracking-task` | 7 階段實況任務表（`add` / `update` / `board` / `reconcile` / `archive-stale` / `sense` / `pipelines`）、`--after` 依賴串接、`update` 原地更新 | 配對時作為實況看板與流水線狀態主控 CLI |
| `tt-sense` | `tracking-task` | 0-Token 背景感知（工作樹狀態、依賴檢查、停滯偵測） | 配對時由背景排程定期執行 |
| `tt-hook-ping` / `tt-hook-ping.sh` | `tracking-task` | 多執行器工具呼叫與回合心跳回報 | 與 `f-guard-safety.py` 並掛進各 Runner Hook |
| `tt-sre` | `tracking-task` | 跨機 SRE 任務派發與 `start`/`update`/`block`/`done` 回寫 | 配對時取代手動呼叫 `sre-mailbox-enqueue.py.example` |
| `tt-mem` / `tt-mail` | `tracking-task` | 共享 Decision Brain 與 Durable Mailbox CLI | 配對時供跨 Bot 決策查詢與跨機郵件交換 |
| `tt-mcp` / `tt-hub-mcp` | `tracking-task` | 9 工具本地 / 跨機共享 MCP Server（`mem_match`、`mem_search`、`mem_put`、`mem_list`、`mail_send`、`mail_inbox`、`mail_claim`、`mail_ack`、`sense_status`） | 掛進各 Runner 與 Orca Bot（見 Step 4） |
| `tt` / `tt-track` | `tracking-task` | 統一入口（`tt <subcommand>`）與核心任務登錄器（模型計畫 `model`、額度 `quota`、`next` 等） | 配對時用於模型選擇與額度降級紀錄 |
| `tt-hubd` / `tt-hub-sync` / `tt-hub-webhook-pusher` | `tracking-task` | 自架多機同步 Hub 與事件驅動 Webhook 推送器 | 配對時取代自訂 `sre-webhook-pusher.py.example` |
| `tt-serve` | `tracking-task` | 8-bit 實況辦公室／RPG Web 看板伺服器（`127.0.0.1:8764`） | 配對時作為即時可視化總控台 |
| `tt-verify-merge` / `tt-gc` | `tracking-task` | `tt` 內建合併驗真與安全清理指令 | 與 `f-verify-merge` / `f-gc` 職責等價，可與 `tt-sync` 一體化使用 |

---

## 4. 同主題追加需求：原地更新，不重複開單（Update In Place）

> **規則**：對**尚未開始**（`waiting` / `ready` / `todo`）的任務追加同主題需求時，優先用 `tt-sync update` 原地更新，**不要**再用 `tt-sync add` 開一張重複的任務。

升級後的 `tt-sync update` 提供三項能力：

| 能力 | 用法 | 效果 |
|---|---|---|
| 省略 state | `tt-sync update <id> --append-note "<追加需求>"` | 保留目前狀態，不產生多餘的狀態轉換或喚醒 |
| `--append-note` | 同上 | 需求附加在既有備註之後，不覆蓋 |
| `--title` | `tt-sync update <id> --title "<新標題>"` | 原地改標題 |

```bash
# 確認已安裝的 tt 版本是否支援原地更新
tt-sync update --help | grep -q -- '--append-note' && echo "in-place update supported"

# 舊版 tt 的等效做法：明確帶入目前狀態並關閉喚醒
tt-sync update <id> <current_state> --note "<追加需求>" --no-wake
```

獨立使用 `F-Team` 時，`f-task-sync update <id> --append-note ... [--title ...]` 行為相同，並可用 `f-task-sync show <id>` 檢視累積的備註。完整操作流程見 [`docs/LLM-OPERATIONS.md`](LLM-OPERATIONS.md)。

---

## 5. 任務狀態同步對照：`decision` / `waiting` / `running`（防卡開發中與誤擋 `project_busy`）

在一般對話視窗（沒有外層 Bot 包裝）或任何配對 `tt` 的工作階段中，只要交球給業主或外部等待，**絕不可把任務留在 `running`**；請依當下誰正在執行同步更新狀態（完整決策卡撰寫標準見 [`skills/task-loop/SKILL.md`](../skills/task-loop/SKILL.md#2-decision-before-ask-loop-0-token-decision-brain)）：

| 情境 | 目標狀態 | 配對 `tt` 同步指令 | 原因 |
|---|---|---|---|
| **需要業主拍板才能繼續**（`MUST_ASK` / 決策卡提問） | `decision` | `tt-sync update <id> decision --question "<白話核心問題>" --option "方案 A::<利弊>" --option "方案 B::<利弊>"`（選填 `--reason`、`--recommend`、`--fallback`） | 除了在對話送出完整決策卡外，讓任務出現在看板「待批准」而非卡在開發中 |
| **做完等業主試用／審查，或等外部回覆／排程** | `waiting` | `tt-sync update <id> waiting --wait-for "<等待原因>" --note "<進度摘要>"` | 釋放同專案執行位，避免 `tt` 誤判 `project_busy` 擋住後續就緒任務 |
| **真的有 Agent／Worker 正在主動執行** | `running` | `tt-sync update <id> running`（或主動階段如 `dev`） | 僅在實際執行中佔用專案執行位 |

- **業主於對話回覆後離開 `decision`**：將任務更新為 `running`、`waiting` 或 `done`（`tt-sync update <id> <running|waiting|done>`）；切離 `decision` 時，`tt` 會自動收斂未回答的 `open` 決策卡，避免「待批准」殘留。
- **獨立使用 `F-Team`（未裝 `tt`）**：以 `f-task-sync update <id> decision --note "<摘要>"`、`f-task-sync update <id> waiting --wait-for "<原因>" --note "<摘要>"` 或 `f-task-sync update <id> running` 維持相同三狀態紀律（`--question`／`--option` 為 `tt-sync` 旗標）。

---

## 6. 多專職團隊協作模式：單一主管寫帳＋專職協作員被動感測

非軟體產線（如影音工作室、研究團隊或其他自訂 3–8 站流水線）常採「一位主管統籌進度＋多位專職協作員分工交付」的運作模式。配對 `tt` 時無須讓每位專職角色學習帳本指令，可透過 `~/.config/tt/factory.toml` 的可選設定 `[projects.<slug>.collab_bots]` 達成 0-Token 被動感測：

- **單一主管負責寫帳（Ledger Owner）**：由專案主管（`owner_bot`，例如 `bot:studio-lead`）統一執行 `tt-sync add`、`tt-sync update <id> running --stage <stage>` 與結案交接，維持單一寫入源、避免多角色競寫任務帳本。
- **專職協作員零負擔（免指令、免額外 MCP）**：各站專職協作員（如 `bot:researcher`、`bot:lookdev-artist`、`bot:storyboard-director`、`bot:qc-reviewer`、`bot:audio-specialist`）**完全免學、免跑任何 `tt` 指令，也不必掛載額外 MCP**（呼應 [`BOT-SOUL-TEMPLATE.md`](../templates/orca-bots/BOT-SOUL-TEMPLATE.md) 的最小工具面原則），專心產出各站交付物並回報主管。
- **選配被動感測與優雅退化**：`tt` 看板讀取 `[projects.<slug>.collab_bots]`，被動感測各專職協作員的活躍對話並即時對應至指定專案與站點；**若省略 `[projects.<slug>.collab_bots]`，單一主管寫帳流程仍 100% 正常運作**（僅依任務帳本顯示站點進度，無須額外設定）。
- **跨專案雙重身份採單一歸屬原則**：若同一位協作員同時擔任專案 A 主管並兼任專案 B 專職協作員，感測器會以「顯式單號／專案訊號優先」將每次活躍對話歸屬至唯一專案，**絕不重複計數**。

```toml
# ~/.config/tt/factory.toml（chmod 600，絕不進 Git）
[projects.video-studio]
owner_bot = "bot:studio-lead"             # 唯一負責 tt-sync add / update --stage 寫帳的主管

# 選配：宣告各站專職協作員（支援純字串 "<stage>" 或 { stage = "...", label = "..." }）
[projects.video-studio.collab_bots]
"bot:researcher" = "brief"
"bot:lookdev-artist" = "lookdev"
"bot:storyboard-director" = { stage = "storyboard", label = "Script & Prompts" }
"bot:qc-reviewer" = { stage = "gate", label = "QC Gate" }
"bot:audio-specialist" = "audio"
```

> 搭配自訂 8 站範本 [`templates/pipelines/video-factory-8stage.json`](../templates/pipelines/video-factory-8stage.json) 時，維持 `sensing: { "worktree_roles": false, "pr_ci": false }` 即可在不啟用 Git/PR 感測的前提下，於 `tt` 實況看板同步呈現各專職站點的即時運作狀態。
