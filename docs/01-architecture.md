# 01 — F-Team Architecture: Inverted Pyramid, 7-Stage Pipeline & Engineering Craft

本文件說明 `F-Team` 的設計哲學、五層倒金字塔防線、7 階段職責分離、Decision Brain、單帳號 Token 經濟學，以及對抗程式碼腐化的工程基本功。

---

## 1. 為什麼需要「倒金字塔」個人軟體工廠？

多數開源多代理框架假設無限 Token 預算：需求一來就啟動五個長對話互相傳話，結果還沒寫出一行可合併的程式，就先燒掉半個月配額，還因為併發改動同一批檔案引發無止境的 rebase 衝突。

`F-Team` 對齊 **Lauren Tan (Poteto) 的倒金字塔原則**，把確定性檢查往最便宜、最快的上層推進：

| 層級 | 名稱 | Token 成本 | 核心工具 | 解決的真實痛點 |
|---|---|---:|---|---|
| **L1** | Pre-Tool 安全紅線 | **0** | `f-guard-safety.py` + Runner Rules | 防止 Agent 誤讀 `.env`/私鑰、直推 `main`、`--force`、執行 `worktree prune` 毀掉平行工作區，或在母目錄亂塞暫存檔 |
| **L2** | 三段自動品質閘門 | **0** | `f-pre-commit` → `f-check` → GitHub CI | Commit 瞬間快速擋掉語法錯、未格式化、私鑰外洩；開 PR 前一鍵檢查；雲端 CI 乾淨環境終審 |
| **L3** | 複雜度分級實測與審查 | **按 C0–C3 精準配置** | `AGENTS.md` + `skills/task-loop` + `skills/ship-review`（`f-ship-preflight`；Claude `/ship` 為選配） | 測試聚焦主流程 + 高危異常 + Bug 最小回歸；審查只擋 `HIGH`（`SHIP \| NEEDS_WORK \| BLOCKED`），絕不降級模型 |
| **L4** | 合併驗真與安全清理 | **0** | `f-verify-merge` + `f-gc` | 同 SHA 通過即直接 Squash 合併；用 `f-verify-merge` 驗祖先可達並另報最近 500 筆第一父系欄位（對 `origin/*` 預設嘗試 `fetch`，純離線加 `--no-fetch`）；立刻安全清除分支與 Worktree |
| **L5** | 任務看板、決策大腦與異常中樞 | **0 / 極低** | `f-task-sync` + `f-decide` + `f-notify` | SQLite 防掉球看板；0-Token Decision-Before-Ask 減少打擾業主；30 分鐘冷卻去重告警收件匣 |

---

## 2. 7 階段流水線與 6 角色職責分離

標準 7 階段流水線（定義於 [`templates/pipelines/default-7stage.json`](../templates/pipelines/default-7stage.json)，向後相容直接由 `spec` 或 `dev` 進入的任務）：

```text
dispatch (aliases: triage, assign) -> spec -> dev -> test -> review -> deploy (aliases: sre, ship) -> done
```

7 階段流水線 × 倒金字塔 L1–L5 × 6 角色的完整流向：

```mermaid
flowchart TD
    Owner["Owner / 業主"] --> Disp["Stage 1: dispatch (triage/assign)<br/>bot:dispatcher（接單、路由、f-notify、不寫碼）"]
    Disp --> PL["Stage 2–5: spec -> dev -> test -> review<br/>bot:project-lead（契約、切片、測試、審查協調）"]
    Disp -. "Flow B 0-to-1" .-> Arch["bot:architect<br/>product-discovery -> f-new-project"]
    Arch -.-> PL

    PL --> Dec["0-Token Decision Brain (f-decide)<br/>必查 security_redline｜口語完整上下文決策卡"]
    PL --> L1["L1 安全紅線 (0-Token)<br/>f-guard-safety.py（Claude / Codex / AGY / Grok）"]
    L1 --> L2["L2 三段品質閘門 (0-Token)<br/>f-pre-commit -> f-check -> GitHub CI"]
    L2 --> L3["L3 分級實測與審查 (C0–C3)<br/>ship-review (f-ship-preflight) + C3 Architect / 重大 UI-Director"]
    L3 --> L4["L4 Same-SHA Squash 合併與清理 (0-Token)<br/>gh pr merge -> f-verify-merge -> f-gc"]
    L4 --> Deploy["Stage 6: deploy (sre/ship)<br/>Webhook (?mode=ro + 3層紅線) -> 0-Token bot:sre<br/>唯讀 Preflight -> block -> Owner 核准 -> 執行驗真"]
    Deploy --> Done["Stage 7: done<br/>f-task-sync 結案 + 立即推進下一顆切片"]
```

| 角色（`templates/orca-bots/`） | 負責階段 | 核心職責 | 不可越界紅線 |
|---|---|---|---|
| **Chief Dispatcher (`Dispatcher`)** | `dispatch` | 接單防掉球（`f-task-sync add`；同主題未開工任務改用 `update` 原地更新）、跨專案路由、`f-notify` 異常匯流、Decision-Before-Ask | **絕不寫程式碼、絕不拆解工程子任務** |
| **Project Commander (`<PROJECT>-Lead`)** | `spec -> dev -> test -> review -> done` | 自主 `grill-me`、凍結契約、垂直切片、實測、審查協調、Same-SHA Squash 合併與清理 | 必須遵守 `AGENTS.md` 與 C0–C3 閘門 |
| **Chief Architect (`Architect`)** | Flow B / `review` (C3) | 0-to-1 產品探索、C3 高危終審、跨系統契約、範本與 Anti-Rot 治理、SRE 架構 | 審核必查同 SHA 實測證據 |
| **UI Director (`UI-Director`)** | `review` (重大 UI) | 僅把關**新大頁／大改版**真實瀏覽器（0 console errors）與抗 AI 感工藝 | C0/C1 小修與後端 PR 跳過，不造瓶頸 |
| **Helpdesk (`Helpdesk`)** | 沙盒臨時工具 | 一次性腳本、診斷、原型實驗（限 `$HOME/.cache/factory-tmp/`） | **未經 Owner 明確核准禁合併／部署／打包** |
| **Deployment & Ops SRE (`SRE`)** | `deploy` | 平時 0-Token 休眠、事件喚醒；唯讀健檢自動結案；高危變更必跑 Preflight → `block` 等核准 | 嚴守 3 層機密／保密紅線 |

---

## 3. Pattern B 雙層規則去個人化

為確保專案倉庫可自由開源或團隊協作，同時保留本機自動化路徑：
- **Git 內（可攜層）**：每個 Repo 只放 ≤120 行 `AGENTS.md` + 單行 `@AGENTS.md` 的 `CLAUDE.md`（範本見 [`templates/pattern-b/`](../templates/pattern-b/)），**零個人路徑、零內部名稱、零機密**。
- **Git 外（本機指標層）**：本機路徑、受保護母目錄與 Bot 路由表寫在 `~/.config/f-team/LOCAL-FACTORY-POINTER.md`，以軟連結掛進各已安裝執行器的全域規則檔（由 `f-bootstrap --init-pointer` / `--link-rules` 管理；各執行器的 Hook 與護欄區塊由 `f-hooks install` 管理，見 [`06-harness-hooks.md`](06-harness-hooks.md)）。

---

## 4. Token 經濟學（不綁單一訂閱的配額紀律）

- **0-Token Decision-Before-Ask**：發問前先跑 `f-decide match`（必查 `security_redline`），命中常駐政策直接執行並 1 行引用；真正需拍板才送 1 張口語化、完整上下文的決策卡（5 要素，見 [`skills/task-loop/SKILL.md`](../skills/task-loop/SKILL.md#2-decision-before-ask-loop-0-token-decision-brain)）。
- **預設循序垂直切片，拒絕 O(N²) 衝突風暴**：C0、C1 與檔案重疊的 C2 一律循序切片（合併清理後才開下一顆）；僅檔案邊界完全互斥的多模組 C2/C3 鎖定 `File Ownership Matrix` 後再開 2–3 條隔離 Worktree 平行。
- **40% Context 主動換手**：對話接近 40% 上下文時將 `Handoff State` 寫回 ≤60 行契約檔並開新對話續跑，維持高專注度。
- **0-Token 休眠 SRE**：維運不輪詢 LLM，完全由事件 Webhook 喚醒。

---

## 5. 軟體工程基本功（對抗 AI 程式碼腐化）

1. **Codemap First（先看地圖，禁暴力全倉 Grep）**：每個專案維護 ≤160 行 `docs/CODEMAP.md`（`f-codemap . --write` 生成並保留 `MANUAL_NOTES`）。
2. **Reuse First & Rule of Three**：先查地圖與既有共用模組再動手；1–2 次保持直白，第 3 次或關鍵不變量抽成單一共用函式。
3. **I/O 與純邏輯分離**：規則計算、狀態轉換與驗證抽離 HTTP / DB / FS，確保毫秒級確定性單元測試。
4. **錯誤透明與單一事實來源（Explicit Errors & SSOT）**：禁空 `except: pass`，設定鍵與 Schema 僅定義於單一正本。
5. **Boy Scout Cleanup**：重構時同步清掉孤兒函式、過期旗標與未用 import。

---

## 6. 六大工作流支柱一覽（6 Core Pillars）

| 支柱 | 核心能力 | 對應工具／範本／文件 |
|---|---|---|
| **1. 7 階段流水線與職責分離** | `dispatch (triage, assign) -> spec -> dev -> test -> review -> deploy (sre, ship) -> done`；向後相容直接由 `spec`/`dev` 進場；`Dispatcher` 嚴禁寫碼或拆工程子任務 | `bin/f-task-sync`, `templates/pipelines/default-7stage.json`, `templates/orca-bots/`, `skills/pipeline-builder` |
| **2. Decision-Before-Ask 決策大腦** | 發問前必跑 0-Token `f-decide match`（強制優先評 `security_redline`，命中主政策預設自動計次並附 30s 防灌水去重，乾跑加 `--no-record-hit`）；`AUTO_DECIDE` 1 行引用、`DECIDE_AND_NOTIFY` 簡短知會、`MUST_ASK`/衝突給 **口語化完整上下文決策卡（5 要素）**；支援 `put`、`supersede`、`stale --days 90` | `bin/f-decide`, `skills/task-loop`, `skills/grill-me`, `docs/03-workflows.md` |
| **3. C0–C3 分級審查 + 同 SHA 直接合併** | 客觀 C0–C3 矩陣；`SHIP \| NEEDS_WORK \| BLOCKED` 只擋 `HIGH`；絕不降級審查模型；標準 PR 用跨執行器 `ship-review`（先跑 0-Token `f-ship-preflight`，Claude `/ship` 選配）、保密倉強制 `--local-only`（工具層禁連網與 `gh`）或本機唯讀審查、額度上限切他牌高階唯讀；**同 `head SHA` 審查 + CI 全綠即 Squash 合併 → 驗真 → `f-gc` → 下一切片** | `bin/f-ship-preflight`, `bin/f-verify-merge`, `bin/f-gc`, `skills/ship-review`, `skills/task-loop`, `docs/03-workflows.md` |
| **4. 跨執行器護欄、工程基本功與 3 段 L2** | 0-Token 三段 L2（`f-pre-commit` → `f-check` → CI）；Codemap First、Reuse First + Rule of Three、I/O 與純邏輯分離、錯誤透明、Boy Scout 清死碼；專案母目錄衛生 + Pattern B 去個人化 | `bin/f-guard-safety.py`, `bin/f-pre-commit`, `bin/f-check`, `bin/f-codemap`, `hooks/`, `templates/pattern-b/` |
| **5. 跨機事件驅動 SRE 部署與喚醒** | Control Host 唯讀（`?mode=ro`）讀 Mailbox → 去重合併窗 → `chmod 0600` HMAC HTTPS Webhook → **3 層機密／保密紅線** → 0-Token 休眠 SRE 喚醒（唯讀自動結案；高危必跑 Preflight → `block` 等業主核准 → 執行驗真與回寫） | `templates/sre-webhook/`, `templates/orca-bots/sre/SOUL.md`, `docs/05-sre-deployment-and-workstation.md` |
| **6. 可重現工作站藍圖與 Anti-Rot 紀律** | 零機密 `WORKSTATION-SSOT.md`、零機密手動還原清單、白名單＋機密黑名單＋強制 `gitleaks` 私有備份、冪等 `f-bootstrap` + 100% 唯讀 `f-verify`；凡改排程／Hook／路由必同步更新並過 `0 FAIL` | `bin/f-bootstrap`, `bin/f-verify`, `templates/workstation/`, `docs/05-sre-deployment-and-workstation.md` |

---

## 7. 完整元件地圖（Component Map）

| 類別 | 路徑 | 一句話用途 |
|---|---|---|
| **Bootstrap / Verify** | [`bin/f-bootstrap`](../bin/f-bootstrap), [`bin/f-verify`](../bin/f-verify), [`install.sh`](../install.sh) | 冪等工作站初始化（支援 `--dry-run` / `--init-pointer` / `--link-rules` / `--no-hooks` / `--verify`）與 100% 唯讀就緒驗證（`--json` / `--strict`） |
| **Harness Hooks** | [`bin/f-hooks`](../bin/f-hooks), [`bin/f-hook-lifecycle`](../bin/f-hook-lifecycle), [`templates/pattern-b/RUNNER-GUARDRAILS.md`](../templates/pattern-b/RUNNER-GUARDRAILS.md) | 四執行器 Hook／規則護欄的冪等附加式合併（`install`）、唯讀體檢（`verify`）、觸發紀錄（`status`）；生命週期 Hook 注入防掉球與決策記憶提醒、40% Context 交接提醒並轉送 `tt` 心跳 |
| **Config** | [`config/f-team.env.example`](../config/f-team.env.example) | `FTEAM_*` 本機環境設定範本（受保護母目錄、工作樹、SQLite DB、告警與暫存目錄） |
| **L1 Safety** | [`bin/f-guard-safety.py`](../bin/f-guard-safety.py), [`hooks/`](../hooks/) | 跨四執行器（Claude / Codex / AGY / Grok）PreToolUse 安全閘門與宣告式權限範本 |
| **L2 Auto-Lint** | [`bin/f-pre-commit`](../bin/f-pre-commit), [`bin/f-check`](../bin/f-check) | 0-Token 提交前快速檢查與開 PR 前完整堆疊 Lint／語法／機密檔攔截 |
| **Craft & Flow B** | [`bin/f-codemap`](../bin/f-codemap), [`bin/f-new-project`](../bin/f-new-project) | 0-Token 產生 ≤160 行 `docs/CODEMAP.md`；一鍵開案（Pattern B `AGENTS.md` + 契約；`--stack` 僅 `python`/`node`/`go` 產生語言專用 CI 範本） |
| **L3 Review Preflight** | [`bin/f-ship-preflight`](../bin/f-ship-preflight), [`skills/ship-review/`](../skills/ship-review/SKILL.md) | 0-Token 審查前置檢查（釘住 `HEAD SHA`、差異統計、機密／個資掃描、L2、PR 與 CI；`--local-only` 限制預檢工具本身不連網與不呼叫 `gh`，不對目標倉任意腳本施加 OS 沙盒）與跨四執行器的審查＋安全合併 Skill |
| **L4 Merge & GC** | [`bin/f-verify-merge`](../bin/f-verify-merge), [`bin/f-gc`](../bin/f-gc) | `git` 合併驗真（`verified` 驗祖先可達、`on_first_parent` 另查最近 500 筆第一父系並獨立回報；對 `origin/*` 預設嘗試 `fetch`，純離線加 `--no-fetch`）；Squash-Merge 感知安全 Worktree／分支清理器 |
| **L5 Backlog & Brain** | [`bin/f-task-sync`](../bin/f-task-sync), [`bin/f-decide`](../bin/f-decide), [`bin/f-memory-distill`](../bin/f-memory-distill), [`bin/f-memory-distill-bg`](../bin/f-memory-distill-bg), [`bin/f-notify`](../bin/f-notify) | 7 階段 SQLite 防掉球看板（`--after` 依賴串接自動接力、`update` 原地更新）、0-Token Decision Brain 政策庫、兩段式背景記憶萃取與安全合併、30 分鐘去重告警收件匣 |
| **Skills** | [`skills/`](../skills/) | 跨執行器標準技能：`factory-setup-doctor`、`memory-distill`、`task-loop`、`ship-review`、`grill-me`、`product-discovery`、`pipeline-builder` |
| **Bot Roster** | [`templates/orca-bots/`](../templates/orca-bots/) | 6 份即貼即用 Orca Bot `SOUL.md`（Dispatcher / Architect / UI-Director / Project-Lead / Helpdesk / SRE）與路由清單 |
| **Pattern B & Ops** | [`templates/pattern-b/`](../templates/pattern-b/), [`templates/pipelines/`](../templates/pipelines/), [`templates/sre-webhook/`](../templates/sre-webhook/), [`templates/workstation/`](../templates/workstation/) | Pattern B 雙層規則、7 階段與非軟體 3–8 站 Pipeline Blueprint JSON（含 `content-studio-5stage`、`video-factory-8stage`、`research-analysis-4stage`）、SRE Mailbox 寫入器與 Webhook 推送器、零機密重建與備份範本 |

---

## 8. 複雜度分級指標（C0–C3 Complexity Index）

所有變更動手前先依客觀條件定級（**符合任一高階條件即升級**）：

| 級別 | 客觀判定準則 | 必跑測試（L2 + L3） | 審查關卡（L5） | 推論深度 / 合併規則 |
|---|---|---|---|---|
| **C0 微小** | 文件／註解／文案／微調樣式，≤30 行且 ≤2 檔，無邏輯與介面改動 | L2 CI 綠燈 + 作者自驗 | 免獨立審、免 Architect、免 UI-Director | `low/medium`｜CI 綠直接 Squash 合併 + 清理 |
| **C1 小型** | 既有模組修 Bug 或小調整，≤200 行且 ≤5 檔，無 Schema／權限／跨服務 | L2 CI + 受影響主流程 smoke + 修 Bug 必補回歸測試（UI 單次瀏覽器確認） | 1 次輕量獨立審（`ship-review` / `f-ship-preflight` `low/medium`，只擋 `HIGH`） | `low/medium`｜同 SHA `SHIP` + CI 綠直接合併 |
| **C2 中型** | 跨多檔新功能（>200 行或 >5 檔）、新 UI 頁面／新 API，無底層高危 | L2 CI + 主流程 + 高危異常路徑 + 新 UI 真瀏覽器實測（0 console errors） | 標準獨立審（`ship-review` / `f-ship-preflight` `medium/high`，只擋 `HIGH`）；僅**新大頁／大改版**加過 `UI-Director` | `medium/high`｜同 SHA `SHIP` + CI 綠直接合併 |
| **C3 大型／高危** | DB Schema/Migration、認證授權／PII／金流、安全 Hook、核心重構、CI／部署打包 | L2 CI + 完整核心主流程 + 安全／冪等測試 + 誠實標註 `NOT_RUN` | 獨立審（`ship-review` / `f-ship-preflight` `high`）+ **`Architect` 終審**（正式機／不可逆紅線必等 Owner 拍板） | `high`（卡關才 `xhigh`）｜同 SHA 雙綠燈 + CI 綠合併 |

> **保密／不可推送專案鐵律**：強制使用本機唯讀 `/code-review` 或獨立唯讀會話，**絕不推送遠端或開 PR**；審查模型絕不降級至實作者以下；額度上限時降級至另一高階執行器（Codex / Antigravity / Grok）獨立唯讀審核。
