# 01 — F-Team Architecture: Inverted Pyramid, 7-Stage Pipeline & Engineering Craft

本文件說明 `F-Team` 的設計哲學、五層倒金字塔防線、7 階段職責分離、Decision Brain、單帳號 Token 經濟學，以及對抗程式碼腐化的工程基本功。

---

## 1. 為什麼需要「倒金字塔」個人軟體工廠？

多數開源多代理框架假設無限 Token 預算：需求一來就啟動五個長對話互相傳話，結果還沒寫出一行可合併的程式，就先燒掉半個月配額，還因為併發改動同一批檔案引發無止境的 rebase 衝突。

`F-Team` 對齊 **Lauren Tan (Poteto) 的倒金字塔原則**，把確定性檢查往最便宜、最快的上層推進：

| 層級 | 名稱 | Token 成本 | 核心工具 | 解決的真實痛點 |
|---|---|---:|---|---|
| **L1** | Pre-Tool 安全紅線 | **0** | `f-guard-safety.py` + Runner Rules | 防止 Agent 誤讀 `.env`/私鑰、直推 `main`、`--force`、執行 `worktree prune` 毀掉平行工作區，或在母目錄亂塞暫存檔 |
| **L2** | 三段自動品質閘門 | **0** | `f-pre-commit` → `f-check` → GitHub CI | Commit 瞬間 <2 秒擋掉語法錯、未格式化、私鑰外洩；開 PR 前一鍵檢查；雲端 CI 乾淨環境終審 |
| **L3** | 複雜度分級實測與審查 | **按 C0–C3 精準配置** | `AGENTS.md` + `skills/task-loop` + `/ship` | 測試聚焦主流程 + 高危異常 + Bug 最小回歸；審查只擋 `HIGH`（`SHIP \| NEEDS_WORK \| BLOCKED`），絕不降級模型 |
| **L4** | 合併驗真與安全清理 | **0** | `f-verify-merge` + `f-gc` | 同 SHA 通過即直接 Squash 合併；用離線 `git` 第一父系證明已進 `main`；立刻安全清除分支與 Worktree |
| **L5** | 任務看板、決策大腦與異常中樞 | **0 / 極低** | `f-task-sync` + `f-decide` + `f-notify` | SQLite 防掉球看板；0-Token Decision-Before-Ask 減少打擾業主；30 分鐘冷卻去重告警收件匣 |

---

## 2. 7 階段流水線與 6 角色職責分離

標準 7 階段流水線（定義於 [`templates/pipelines/default-7stage.json`](../templates/pipelines/default-7stage.json)，向後相容直接由 `spec` 或 `dev` 進入的任務）：

```text
dispatch (aliases: triage, assign) -> spec -> dev -> test -> review -> deploy (aliases: sre, ship) -> done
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

## 4. Token 經濟學（$200/月單帳號紀律）

- **0-Token Decision-Before-Ask**：發問前先跑 `f-decide match`（必查 `security_redline`），命中常駐政策直接執行並 1 行引用；真正需拍板才送 1 張 4 行白話決策卡。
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
