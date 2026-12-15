# 01 — F-Team Architecture: Inverted Pyramid & Engineering Craft

本文件說明 `F-Team` 的設計哲學、五層倒金字塔防線、單帳號 Token 經濟學，以及避免程式碼長期腐化的工程基本功。

---

## 1. 為什麼需要「倒金字塔」個人軟體工廠？

多數開源多代理框架假設無限 Token 預算：需求一來就啟動產品經理、架構師、開發、測試、審查五個長對話互相傳話，結果還沒寫出一行可合併的程式，就先燒掉半個月配額，還因為併發改動同一批檔案引發無止境的 rebase 衝突。

`F-Team` 對齊 **Lauren Tan (Poteto) 的倒金字塔原則**，把確定性檢查往最便宜、最快的上層推進：

| 層級 | 名稱 | Token 成本 | 核心工具 | 解決的真實痛點 |
|---|---|---:|---|---|
| **L1** | Pre-Tool 安全紅線 | **0** | `f-guard-safety.py` + Runner Rules | 防止 Agent 誤讀 `.env`/私鑰、直推 `main`、`--force`、執行 `worktree prune` 毀掉平行工作區，或在母目錄亂塞暫存檔 |
| **L2** | 三段自動品質閘門 | **0** | `f-pre-commit` → `f-check` → GitHub CI | Commit 瞬間 <2 秒擋掉語法錯、未格式化、私鑰外洩；開 PR 前一鍵檢查；雲端 CI 乾淨環境終審 |
| **L3** | 複雜度分級實測與審查 | **按 C0–C3 精準配置** | `AGENTS.md` + `skills/task-loop` | 測試聚焦主流程 + 高危異常 + Bug 最小回歸；審查只擋 `HIGH` 嚴重問題（`SHIP \| NEEDS_WORK \| BLOCKED`） |
| **L4** | 合併驗真與安全清理 | **0** | `f-verify-merge` + `f-gc` | 用離線 `git` 第一父系證明 PR 真的進了 `main`；立刻安全刪除 Squash-merged 分支與 Worktree |
| **L5** | 防掉球看板與異常中樞 | **極低** | `f-task-sync` + `f-notify` | SQLite 持久化剩餘任務防止對話長了就忘；異常透過 30 分鐘冷卻去重與單一收件匣匯流，不轟炸業主 |

---

## 2. 職責分離（Separation of Concerns）

為了避免單一萬能 Bot 什麼都管、Context 迅速膨脹，`F-Team` 將角色清楚拆成三層：

1. **單一入口與分流（Assistant）**：
   - 接住 Owner 一次丟出的多項任務，立刻寫入 `f-task-sync add` 防止掉球。
   - 彙整 `f-notify unread` 系統異常，過濾雜訊後指派給對應負責人。
   - **不做**細部程式碼實作與規格微管理。
2. **無狀態自主指揮官（Project-Lead / Architect）**：
   - **Project-Lead** 負責 Flow A（既有專案從 `grill-me` → 契約 → 切片 → Review → 合併 → 清理一條龍）。
   - **Architect** 負責 Flow B（0-to-1 產品探索與開案）及跨專案 **C3** 高危終審。
   - 狀態不靠「記在對話裡」，而是持久化於 `active/<project>/<slug>.md` 與 SQLite。
3. **精薄專案殼（Thin Project Shell）**：
   - 每個專案只需一份 `AGENTS.md`（≤120 行）與指向它的 `CLAUDE.md`（`@AGENTS.md`），搭配自動生成的 `docs/CODEMAP.md`（≤160 行）。
   - 不在每個 repo 複製貼上數千行組織規章。

---

## 3. Token 經濟學（$200/月單帳號紀律）

- **預設循序垂直切片，拒絕 O(N²) 衝突風暴**：C0、C1 與檔案重疊的 C2 一律採「PR-1 合併清理 → 從最新 `origin/main` 開 PR-2」；僅在多模組 C2/C3 且檔案邊界完全互斥時，鎖定 `File Ownership Matrix` 後再開 2–3 條隔離 Worktree 平行。
- **異構配額分配**：核心架構、C3 審查與關鍵邏輯用高推理模型；重複性腳手架、文件整理與唯讀驗證用輕量快速模型。
- **40% Context 主動換手**：對話一過 40% 上下文就開始出現遺忘與漂移；主動把狀態寫回 ≤60 行契約檔並開新對話續跑，品質遠高於硬撐到 90%。

---

## 4. 軟體工程基本功（對抗 AI 程式碼腐化）

AI 寫碼最常見的長期債不是「跑不動」，而是「重複造輪子、到處貼上相似 Helper、靜默吞錯、越改越難維護」。所有 Runner 共守五條底線：

1. **Codemap First（先看地圖，禁暴力全倉 Grep）**：
   - 每個專案維護 ≤160 行的 `docs/CODEMAP.md`（用 `f-codemap . --write` 0-Token 生成，並保留手寫 `MANUAL_NOTES` 區）。
   - 開工先讀地圖定位入口與既有共用模組，只在新增／搬移模組時順手更新。
2. **Reuse First & Rule of Three（先查複用，三次法則）**：
   - 寫任何新 Helper 或 Service 前先查 `docs/CODEMAP.md` 與相鄰模組；能複用或小幅擴充就絕不寫雷同的第二份。
   - 相同邏輯出現 1–2 次保持直白不提前抽象；出現第 3 次或屬關鍵安全／資料不變量時，立刻抽成單一共用函式。
3. **I/O 與核心邏輯分離**：
   - 把規則計算、狀態轉換與驗證邏輯從 HTTP / DB / Filesystem 抽離，讓高危邏輯不必起整套環境就能毫秒級單元測試。
4. **錯誤透明與單一事實來源（Explicit Errors & SSOT）**：
   - 禁止空 `except: pass` 或忽略錯誤回傳值；設定鍵、狀態列舉、資料 Schema 只定義在一處。
5. **Boy Scout Cleanup（改完清死碼）**：
   - 重構或替換舊路徑時同步移除孤兒函式、過期開關與未用 import，由 `f-pre-commit` 與 CI 自動把關。
