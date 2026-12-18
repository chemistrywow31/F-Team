# F-Team — Turnkey Orca Personal AI Software Factory (Open-Source Edition)

> **只要你的機器已經裝好 Orca，讀完這個倉庫就能 100% 從零複製整套「個人 AI 軟體工廠」——零第三方 Python 依賴、零私有耦合、零機密外洩，原生跨 Claude Code、Codex、Antigravity 與 Grok CLI。**

👉 **已經裝好 Orca？直接從這裡開始**：
- **一步到位安裝與 6 角色複製手冊**：[`docs/QUICKSTART-ORCA.md`](docs/QUICKSTART-ORCA.md)（含目錄衛生、多執行器優雅降級、`f-bootstrap` 與 `f-verify` `0 FAIL` 清單）
- **雙倉升級配對（`F-Team` ↔ `tracking-task`）**：[`docs/PAIRING-WITH-TRACKING-TASK.md`](docs/PAIRING-WITH-TRACKING-TASK.md)（8-bit 實況看板、0-Token `tt-sense`、即時心跳、`tt-sre` 與 9 工具 MCP）
- **單一專案完整實戰演練（`acme-shop`）**：[`docs/WALKTHROUGH-E2E.md`](docs/WALKTHROUGH-E2E.md)（從 Owner 下單 → 7 階段流水線 → C3 雙審同 SHA 合併 → Webhook 喚醒 SRE 驗真上線）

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

## 5 分鐘快速體驗（完整 Orca 複製請見 [`docs/QUICKSTART-ORCA.md`](docs/QUICKSTART-ORCA.md)）

```bash
# 1. Clone 並預覽（完全不改動本機任何檔案）
git clone https://github.com/chemistrywow31/F-Team.git "$HOME/workspaces/F-Team"
cd "$HOME/workspaces/F-Team"
./bin/f-bootstrap --dry-run --with-skills --init-decisions

# 2. 冪等安裝全套 12 支 CLI、4 份跨執行器 Skills、標準目錄與 Decision Brain 紅線
./bin/f-bootstrap --with-skills --init-decisions

# 3. 複製 Pattern B 本機規則指標（嚴格在 Git 之外）並連結至所有已安裝執行器（未安裝者自動優雅降級）
cp templates/pattern-b/LOCAL-FACTORY-POINTER.md.example "$HOME/.config/f-team/LOCAL-FACTORY-POINTER.md"
f-bootstrap --link-rules "$HOME/.config/f-team/LOCAL-FACTORY-POINTER.md"

# 4. 執行 100% 唯讀驗證，確認 0 FAIL
f-verify
f-verify --json
```

> 依你本機安裝的執行器，將 `hooks/` 對應範例手動合併進 Hook JSON（安裝器**絕不自動覆蓋既有 Hook**），並依 [`templates/orca-bots/ROSTER-MANIFEST.md`](templates/orca-bots/ROSTER-MANIFEST.md) 一鍵建立 6 角色 Orca Bot。

---

## 六大工作流支柱一覽（6 Core Pillars）

| 支柱 | 核心能力 | 對應工具／範本／文件 |
|---|---|---|
| **1. 7 階段流水線與職責分離** | `dispatch (triage, assign) -> spec -> dev -> test -> review -> deploy (sre, ship) -> done`；向後相容直接由 `spec`/`dev` 進場；`Dispatcher` 嚴禁寫碼或拆工程子任務 | `bin/f-task-sync`, `templates/pipelines/default-7stage.json`, `templates/orca-bots/`, `skills/pipeline-builder` |
| **2. Decision-Before-Ask 決策大腦** | 發問前必跑 0-Token `f-decide match`（強制優先評 `security_redline`）；`AUTO_DECIDE` 1 行引用、`DECIDE_AND_NOTIFY` 簡短知會、`MUST_ASK`/衝突給 **4 行白話決策卡**；支援 `put`、`supersede`、`stale --days 90` | `bin/f-decide`, `skills/task-loop`, `skills/grill-me`, `docs/03-workflows.md` |
| **3. C0–C3 分級審查 + 同 SHA 直接合併** | 客觀 C0–C3 矩陣；`SHIP \| NEEDS_WORK \| BLOCKED` 只擋 `HIGH`；絕不降級審查模型；標準 PR 用 CC `/ship`、保密倉強制本機唯讀 `/code-review`、額度上限切他牌高階唯讀；**同 `head SHA` 審查 + CI 全綠即 Squash 合併 → 驗真 → `f-gc` → 下一切片** | `bin/f-verify-merge`, `bin/f-gc`, `skills/task-loop`, `docs/03-workflows.md` |
| **4. 跨執行器護欄、工程基本功與 3 段 L2** | 0-Token 三段 L2（`f-pre-commit` → `f-check` → CI）；Codemap First、Reuse First + Rule of Three、I/O 與純邏輯分離、錯誤透明、Boy Scout 清死碼；專案母目錄衛生 + Pattern B 去個人化 | `bin/f-guard-safety.py`, `bin/f-pre-commit`, `bin/f-check`, `bin/f-codemap`, `hooks/`, `templates/pattern-b/` |
| **5. 跨機事件驅動 SRE 部署與喚醒** | Control Host 唯讀（`?mode=ro`）讀 Mailbox → 去重合併窗 → `chmod 0600` HMAC HTTPS Webhook → **3 層機密／保密紅線** → 0-Token 休眠 SRE 喚醒（唯讀自動結案；高危必跑 Preflight → `block` 等業主核准 → 執行驗真與回寫） | `templates/sre-webhook/`, `templates/orca-bots/sre/SOUL.md`, `docs/05-sre-deployment-and-workstation.md` |
| **6. 可重現工作站藍圖與 Anti-Rot 紀律** | 零機密 `WORKSTATION-SSOT.md`、零機密手動還原清單、白名單＋機密黑名單＋強制 `gitleaks` 私有備份、冪等 `f-bootstrap` + 100% 唯讀 `f-verify`；凡改排程／Hook／路由必同步更新並過 `0 FAIL` | `bin/f-bootstrap`, `bin/f-verify`, `templates/workstation/`, `docs/05-sre-deployment-and-workstation.md` |

---

## 完整元件地圖（Component Map）

| 類別 | 路徑 | 一句話用途 |
|---|---|---|
| **Bootstrap / Verify** | [`bin/f-bootstrap`](bin/f-bootstrap), [`bin/f-verify`](bin/f-verify), [`install.sh`](install.sh) | 冪等工作站初始化（支援 `--dry-run` / `--link-rules` / `--verify`）與 100% 唯讀就緒驗證（`--json`） |
| **Config** | [`config/f-team.env.example`](config/f-team.env.example) | `FTEAM_*` 本機環境設定範本（受保護母目錄、工作樹、SQLite DB、告警與暫存目錄） |
| **L1 Safety** | [`bin/f-guard-safety.py`](bin/f-guard-safety.py), [`hooks/`](hooks/) | 跨四執行器（Claude / Codex / AGY / Grok）PreToolUse 安全閘門與宣告式權限範本 |
| **L2 Auto-Lint** | [`bin/f-pre-commit`](bin/f-pre-commit), [`bin/f-check`](bin/f-check) | 0-Token 提交前（<2s）與開 PR 前完整堆疊 Lint／語法／機密檔攔截 |
| **Craft & Flow B** | [`bin/f-codemap`](bin/f-codemap), [`bin/f-new-project`](bin/f-new-project) | 0-Token 產生 ≤160 行 `docs/CODEMAP.md`；一鍵開案（Pattern B `AGENTS.md` + CI + 契約） |
| **L4 Merge & GC** | [`bin/f-verify-merge`](bin/f-verify-merge), [`bin/f-gc`](bin/f-gc) | 離線 `git` 第一父系合併驗真；Squash-Merge 感知安全 Worktree／分支清理器 |
| **L5 Backlog & Brain** | [`bin/f-task-sync`](bin/f-task-sync), [`bin/f-decide`](bin/f-decide), [`bin/f-notify`](bin/f-notify) | 7 階段 SQLite 防掉球看板、0-Token Decision Brain 政策庫、30 分鐘去重告警收件匣 |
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
- **工作流詳解（7 階段、Decision Brain、C0–C3、Same-SHA 合併與 40% 交接）**：[`docs/03-workflows.md`](docs/03-workflows.md)
- **私有設定 Overlay 與 Pattern B 分離架構**：[`docs/04-private-overlay.md`](docs/04-private-overlay.md)
- **跨機事件驅動 SRE 部署與可重現工作站 Anti-Rot 指南**：[`docs/05-sre-deployment-and-workstation.md`](docs/05-sre-deployment-and-workstation.md)
- **本倉庫架構地圖**：[`docs/CODEMAP.md`](docs/CODEMAP.md)
- **授權與治理**：[`LICENSE`](LICENSE)（MIT）｜[`CONTRIBUTING.md`](CONTRIBUTING.md)｜[`SECURITY.md`](SECURITY.md)
