# F-Team — Personal AI Software Factory (0-to-1 Open-Source Edition)

> **讓單人開發者在單一帳號預算（~$200/月）下，用確定性工程護欄取代 Token 官僚，把 AI 寫碼做成「高信任、零掉球、跨工具無縫交接」的個人軟體工廠。**

`F-Team` 是一套 **零第三方 Python 依賴**（純 Python 3 標準函式庫 + POSIX/Bash）、**100% 開源無私有耦合** 的 AI 軟體工廠工具與規範組，原生支援 **Claude Code、Antigravity、Grok Build CLI、Codex 與 Orca** 共用同一套標準、安全 Hook、架構地圖與任務看板。

它不追求「開十幾個 Agent 互相開會寫簡報」的華麗表演，而是落實 **Lauren Tan (Poteto) 的倒金字塔原則（Inverted Pyramid）**：

1. **Quality First（品質優先，0 Token 下沉）**：能用 Pre-Tool 安全 Hook、Pre-Commit Auto-Lint、架構地圖與 GitHub CI 擋掉的錯，絕不花長篇 Prompt 或多輪人工審查補救。
2. **High-Trust Loop（高信任閉環）**：先讓「單顆垂直 PR：實作 → Lint/CI → 精準實測 → 審查 → Squash 合併 → 驗真 → 清分支與 Worktree」做到 100% 可靠，不靠盲目併發製造 `main` 衝突風暴。
3. **Automation Trigger（防掉球自動化）**：用極簡 SQLite 任務看板（`f-task-sync`）與去重告警收件匣（`f-notify`）接住每項交代，跨執行器換手與 40% Context 重開皆不掉球。

---

## 整體架構（Inverted Pyramid L1–L5）

```mermaid
flowchart TD
    Owner["Owner / 單一入口（Assistant）"] --> Cmd["自主指揮層（Project-Lead / Architect）"]

    Cmd --> FlowA["Flow A：既有專案功能閉環<br/>grill-me -> 凍結契約 -> 垂直 PR"]
    Cmd --> FlowB["Flow B：0-to-1 主題開案<br/>product-discovery -> 1 頁簡報 -> f-new-project"]
    FlowB --> FlowA

    FlowA --> L1["L1 執行前安全紅線（0 Token）<br/>f-guard-safety.py（Claude / AGY / Grok / Codex）"]
    L1 --> L2["L2 三段自動 Lint 閘門（0 Token）<br/>f-pre-commit -> f-check -> GitHub Actions CI"]
    L2 --> L3["L3 複雜度分級實測與審查（C0–C3）<br/>精準主流程測試 + HIGH-only Verdict"]
    L3 --> L4["L4 合併驗真與安全清理（0 Token）<br/>Squash Merge -> f-verify-merge -> f-gc"]
    L4 --> L5["L5 防掉球看板與異常中樞<br/>f-task-sync（SQLite）+ f-notify（30m 冷卻去重）"]
    L5 -. "跨執行器無縫交接（AGENTS.md + CODEMAP + active 契約）" .-> Cmd
```

---

## 從零到一 5 分鐘快速開始（5-Minute Quickstart）

### Step 1：Clone 專案並預覽安裝
```bash
git clone https://github.com/chemistrywow31/F-Team.git
cd F-Team

# 先做乾跑檢查（不修改任何本機檔案）
./install.sh --dry-run
```

### Step 2：一鍵安裝 CLI 與可攜式 Skills
```bash
# 安裝 bin/* 到 ~/.local/bin、建立 ~/.config/f-team/config.env，並連結 Skills 到 ~/.agents/skills/
./install.sh --with-skills

# 若同時使用 Claude Code 或 Grok Build CLI，可加上對應旗標連結 Skills：
./install.sh --with-skills --with-claude --with-grok
```
> 若 `~/.local/bin` 尚未在 `PATH` 中，請將 `export PATH="$HOME/.local/bin:$PATH"` 加入 `~/.zshrc` 或 `~/.bashrc`。

### Step 3：填入本機設定與掛載執行器安全 Hook
1. 編輯 `~/.config/f-team/config.env`（由 `install.sh` 首次自動建立，後續執行絕不覆蓋）：
   - 設定 `FTEAM_PROTECTED_ROOTS="$HOME/workspace"`，防止 Agent 在專案母目錄頂層亂建暫存夾或散檔。
   - 選填 `FTEAM_NOTIFY_CMD` 串接你的通知管道（Orca Bot、Webhook 等；留空則使用本機持久化收件匣）。
2. 依你使用的 AI 執行器，將 `hooks/` 中對應範例手動合併進設定檔（**`install.sh` 永遠不會自動覆蓋你的 Hook JSON**）：
   - Claude Code：`hooks/claude-settings.example.json` → `~/.claude/settings.json`
   - Antigravity：`hooks/antigravity-hooks.example.json` → `~/.gemini/config/hooks.json`
   - Grok Build CLI：`hooks/grok-hook.example.json` + `hooks/grok-config.example.toml`
   - Codex：`hooks/codex-hooks.example.json` + `hooks/codex-safety.example.rules`

### Step 4：立即驗證環境
```bash
# 1. 對目前專案跑一次 L2 全套本地檢查
f-check .

# 2. 驗證防掉球任務看板（會自動初始化 SQLite DB）
f-task-sync board

# 3. 驗證異常通知收件匣
f-notify status
```

---

## 完整元件地圖（Component Map）

| 類別 | 路徑 | 一句話用途 |
|---|---|---|
| **Installer** | [`install.sh`](install.sh) | 冪等安裝器：連結 `bin/*`、可選安裝 Skills、初始化 `config.env`，絕不覆寫既有 Hook |
| **Config** | [`config/f-team.env.example`](config/f-team.env.example) | 所有 `FTEAM_*` 個人化參數範例（工作區根目錄、受保護目錄、SQLite DB、通知指令） |
| **L1 Safety** | [`bin/f-guard-safety.py`](bin/f-guard-safety.py) | 單檔跨四執行器（Claude/AGY/Grok/Codex）PreToolUse 安全閘門：攔機密檔、強制推送、Worktree 破壞與母目錄污染 |
| **L2 Pre-Commit** | [`bin/f-pre-commit`](bin/f-pre-commit) | Git staged 檔案 0-Token 自動檢查（<2s）：`ruff`、`gofmt`/`go vet`、`node --check`、JSON/YAML 與私鑰外洩攔截 |
| **L2 Pre-PR** | [`bin/f-check`](bin/f-check) | 一鍵偵測 Go / Python / Node / Shell 專案堆疊，執行開 PR 前完整本地 Lint 與 Typecheck |
| **Craft Map** | [`bin/f-codemap`](bin/f-codemap) | 0-Token 產生 ≤160 行 `docs/CODEMAP.md`（支援 Go/Python/TS/JS/Shell，保留 `MANUAL_NOTES`） |
| **L4 Verify** | [`bin/f-verify-merge`](bin/f-verify-merge) | 離線 `git` 第一父系（first-parent）合併驗真與工作樹乾淨度檢查，杜絕模型幻覺「已合併」 |
| **L4 Safe GC** | [`bin/f-gc`](bin/f-gc) | Squash-Merge 感知的安全分支／Worktree／孤兒 Ref 清理器（永不執行 `worktree prune` 或 `gc --prune`） |
| **L5 Backlog** | [`bin/f-task-sync`](bin/f-task-sync) | 零依賴自初始化 SQLite 防掉球任務表（`add` / `board` / `update` / `reconcile` / `archive-stale`） |
| **L5 Alerts** | [`bin/f-notify`](bin/f-notify) | 統一異常收件匣 + 30 分鐘冷卻去重 + Critical 升級穿透 + `FTEAM_NOTIFY_CMD` 可插拔投遞 |
| **Flow B CLI** | [`bin/f-new-project`](bin/f-new-project) | 一鍵新專案腳手架：初始化 Git、`pre-commit`、`AGENTS.md`、`@AGENTS.md`、CI、`CODEMAP.md` 與契約檔 |
| **Skills** | [`skills/`](skills/) | 跨執行器標準技能：`task-loop`（Flow A 閉環）、`product-discovery`（Flow B 調研）、`grill-me`（決策樹釐清） |
| **Hooks** | [`hooks/`](hooks/) | Claude Code、Antigravity、Grok Build、Codex 的安全 Hook 與宣告式權限範例 |
| **Templates** | [`templates/`](templates/) | 專案 `AGENTS.md`、`CLAUDE.md`、60 行契約、Python/Node/Go CI、通用角色 SOUL、排程（`launchd`/`cron`） |
| **Docs** | [`docs/`](docs/) | 架構深潛、0-to-1 安裝手冊、雙情境實戰工作流、私有 Overlay 分離指南與本倉 `CODEMAP.md` |

---

## 複雜度分級指標（C0–C3 Complexity Index）

所有變更動手前先依客觀條件定級（**符合任一高階條件即升級**），用分級同時決定測試深度、審查關卡與推論配額——拒絕小改動走重型流程、也拒絕高危改動裸奔上線。

| 級別 | 客觀判定準則（符合任一即升級） | 必跑測試（L2 + L3） | 審查關卡（L5） | 合併規則 |
|---|---|---|---|---|
| **C0 微小** | 文件／註解／文案／微調樣式，≤30 行且 ≤2 檔，無邏輯與介面改動 | L2 CI 綠燈 + 作者自驗 | **免獨立審、免架構師、免 UI 總監** | CI 綠直接 Squash 合併 + 清理 |
| **C1 小型** | 既有模組修 Bug 或小調整，≤200 行且 ≤5 檔，無 Schema／權限／跨服務 | L2 CI + 受影響主流程 smoke + 修 Bug 必補 1 條回歸測試（改 UI 單次瀏覽器確認） | **1 次輕量獨立審**（對照契約、只擋 `HIGH`） | Verdict 為 `SHIP` 即合併 + 清理 |
| **C2 中型** | 跨多檔新功能（>200 行或 >5 檔）、新 UI 頁面／新 API，無底層高危 | L2 CI + 主流程 + 高危異常路徑 + 新 UI 真瀏覽器實測（Console 0 錯） | **標準獨立審**（只擋 `HIGH`）；僅**新大頁／大改版**加過 `UI-Director` | Verdict 為 `SHIP` 即合併 + 清理 |
| **C3 大型／高危** | DB Schema/Migration、認證授權／PII／金流、安全 Hook、核心重構、CI／部署打包 | L2 CI + 完整核心主流程 + 安全／冪等測試 + 誠實標註 `NOT_RUN` | **獨立審 + `Architect` 終審**（觸及上線／不可逆紅線需 Owner 拍板） | 雙綠燈 + 紅線核准後方可合併 |

> **統一審查裁決（Verdict）**：僅限 **`SHIP | NEEDS_WORK | BLOCKED`**。**只對 `HIGH` 嚴重缺陷阻擋合併**（主流程壞掉、資料損毀、安全／機密外洩、破壞 `main`、測試造假）；`MED`/`LOW` 僅以非阻擋 `ADVISORY` 列出。

---

## 日常實戰速查表（Daily Usage Cheat Sheet）

### 情境 A：既有專案開發與多模組推進（Flow A）
```bash
# 1. 開工前先看未完成任務 & 讀架構地圖（省去盲目全倉 grep）
f-task-sync board myapp
cat docs/CODEMAP.md

# 2. 一次接到多項任務先入帳防掉球
f-task-sync add myapp "新增匯出 CSV 端點" --complexity C2 --runner claude

# 3. 需求有歧義 -> 用 grill-me 收斂 1–2 輪，凍結 <=60 行契約到 active/myapp/<slug>.md
#    小改動／檔案重疊走循序垂直切片；檔案互斥的多模組 C2/C3 鎖定 File Ownership Matrix 後並行

# 4. 開發中每次 git commit 自動觸發 f-pre-commit；開 PR 前跑一次完整檢查
f-check .
f-task-sync update <task-id> review --pr 42 --sha $(git rev-parse --short HEAD)

# 5. Review 給出 SHIP 且 CI 綠燈 -> Squash 合併後立即驗真、清理與回寫
gh pr merge 42 --squash --delete-branch
f-verify-merge . <merge-sha> --require-clean
f-gc . --pr 42
f-task-sync update <task-id> done --sha <merge-sha>
```

### 情境 B：從一個想法 0-to-1 開新專案（Flow B）
```bash
# 1. 套用 skills/product-discovery/SKILL.md 掃描 3–5 競品與痛點，產出 <=100 行 opportunity-brief.md
# 2. Owner 單次拍板 GO 與 MVP 邊界（只鎖範圍，不先寫正式碼）
# 3. 一鍵開案（自動裝齊 pre-commit、AGENTS.md、@AGENTS.md、CI、CODEMAP.md、active 契約）
f-new-project my-new-tool --stack python --gh-repo your-org/my-new-tool

# 4. 登記 MVP 垂直 PR 切片，無縫進入 Flow A 跑完開發到上線
f-task-sync add my-new-tool "PR-1: Walking skeleton + CI" --complexity C1 --repo your-org/my-new-tool
```

### 跨執行器無縫交接（Claude Code ↔ Antigravity ↔ Grok ↔ Codex ↔ Orca）
所有執行器共讀同一組檔案，**沒有任何工具鎖定**：
1. **專案規範唯一正本**：`AGENTS.md`（`CLAUDE.md` 僅含一行 `@AGENTS.md`）。
2. **模組定位地圖**：`docs/CODEMAP.md`（開工讀一次，不浪費 Token 暴力搜尋）。
3. **進行中狀態與 40% Context 交接**：`${FTEAM_ACTIVE_DIR}/<project>/<slug>.md`（任何執行器在換工具或 Context 接近 **40%** 時更新 `Handoff State`，下一棒新開對話即無縫續跑）。
4. **統一任務與告警**：`f-task-sync board` + `f-notify unread`。

---

## 私有設定與個人 Overlay 分離指南

`F-Team` 本身是**完全公開、通用的基礎設施層**。你的個人機器路徑、Bot 角色名單、Webhook 金鑰、內部專案別名與正式機健康檢查，應放在獨立的**私有 Overlay 倉庫**（或本機 `~/.config/f-team/config.env`）中，永遠不混入 `F-Team`：

- **設定層**：`~/.config/f-team/config.env` 負責注入 `FTEAM_PROTECTED_ROOTS`、`FTEAM_REPO_MAP`、`FTEAM_NOTIFY_CMD`。
- **私有角色與腳本層**：參考 [`docs/04-private-overlay.md`](docs/04-private-overlay.md)，將個人 Bot SOUL、正式環境巡檢腳本與私有 Skills 獨立成 private repo 疊加在 `F-Team` 之上。
- **自動防外洩防線**：本專案內建 [`tests/test_oss_sanitization.py`](tests/test_oss_sanitization.py) 與 `bin/f-pre-commit`，在本地提交與 CI 雙重把關。

---

## 深入文件與社群

- **架構總覽（倒金字塔 L1–L5 & 工程基本功）**：[`docs/01-architecture.md`](docs/01-architecture.md)
- **從零安裝與多執行器 Hook 串接手冊**：[`docs/02-setup-0-to-1.md`](docs/02-setup-0-to-1.md)
- **雙情境實戰工作流與 40% Context 交接協議**：[`docs/03-workflows.md`](docs/03-workflows.md)
- **私有設定 Overlay 架構指南**：[`docs/04-private-overlay.md`](docs/04-private-overlay.md)
- **本倉庫架構地圖**：[`docs/CODEMAP.md`](docs/CODEMAP.md)
- **授權與治理**：[`LICENSE`](LICENSE)（MIT）｜[`CONTRIBUTING.md`](CONTRIBUTING.md)｜[`SECURITY.md`](SECURITY.md)
