# 03 — End-to-End Workflows（雙情境實戰工作流）

本文件詳解 `F-Team` 在日常開發中的兩條主幹流程（Flow A、Flow B）、C0–C3 判級方式、40% Context 交接協議與 Squash-Safe 清理機制。

---

## 1. Flow A：既有專案功能與多模組推進

### Step 1 — Anti-Drop 建檔與讀地圖
動手前先做兩件 0-Token 小事：
```bash
f-task-sync board <project>
cat docs/CODEMAP.md
```
若一次收到多項任務，立刻逐筆登記防掉球：
```bash
f-task-sync add <project> "實作 OAuth callback 錯誤處理" --complexity C2 --runner claude
```

### Step 2 — 讀碼、精準釐清與凍結契約（≤60 行）
1. 先讀實際受影響模組，能從程式碼查到的事實絕不問人。
2. 若真有產品取捨或架構邊界歧義，套用 `skills/grill-me/SKILL.md` 做 1–2 輪精準對齊。
3. 依 `templates/active-contract.template.md` 寫出 ≤60 行的契約檔，存放在 `${FTEAM_ACTIVE_DIR:-~/.local/share/f-team/active}/<project>/<slug>.md`：
   - **Goal**：2–3 行講清目標。
   - **In Scope / Out of Scope**：防做歪、防過度設計。
   - **Invariants & Red Lines**：不可破壞的底線。
   - **Ordered PR Slices**：垂直切片順序（PR-1 → PR-N）。
   - **File Ownership Matrix**：僅在多模組並行時填寫，確保每個 Worker 寫入路徑完全互斥。

### Step 3 — 執行切片與三段自動 Lint
- **預設循序垂直推進**（C0 / C1 / 檔案重疊 C2）：PR-1 合併清理後，立刻從最新 `origin/main` 開 PR-2，徹底消除重綁風暴。
- **條件式並行**（檔案邊界完全互斥的多模組 C2/C3）：鎖定 `File Ownership Matrix` 後在獨立 Worktree 並行，完工後派駐唯讀 Verifier 做整合實測。
- **三段自動 Lint（0 Token）**：
  1. `git commit` 瞬間自動執行 `f-pre-commit`（檢查 staged 檔語法、Lint 與機密外洩）。
  2. 開 PR 前手動／由 Agent 執行 `f-check .`（完整專案堆疊檢查）。
  3. 推送後由 `.github/workflows/ci.yml` 在乾淨雲端環境做最終 L2 守門。

### Step 4 — C0–C3 實測、審查與合併閉環
1. 依 C0–C3 級別跑對應深度測試（主流程 + 高危異常 + Bug 回歸測試；未跑項目誠實標註 `NOT_RUN`）。
2. C1–C3 進行獨立 Review，產出統一裁決 `VERDICT: SHIP | NEEDS_WORK | BLOCKED`（僅 `HIGH` 阻擋合併）。
3. Squash 合併後**立即執行三連閉環**：
```bash
gh pr merge <N> --squash --delete-branch
f-verify-merge . <merge-sha> --require-clean
f-gc . --pr <N>
f-task-sync update <task-id> done --sha <merge-sha>
```
4. 更新契約檔中的 PR checklist 與 `Handoff State`，無阻塞則直接進入下一顆 PR。

---

## 2. Flow B：從零到一主題開案（Product Discovery -> Bootstrap）

1. **精簡市場調研（`skills/product-discovery/SKILL.md`）**：
   - 限定 3–5 個最接近競品或現有解法，聚焦痛點、MVP 切入點（wedge）與技術可行性。
   - 產出 ≤100 行 `active/<slug>/opportunity-brief.md`，內含 3–5 顆 MVP 垂直 PR 路線與明確結論（`GO | PIVOT | KILL`）。
2. **單一決策閘門**：請 Owner 拍板一次 GO 與 MVP 邊界（**拍板前不寫正式碼**）。
3. **一鍵開案**：
   ```bash
   f-new-project <slug> --stack python --gh-repo <owner>/<slug>
   ```
   自動放齊 `.git/hooks/pre-commit`、`AGENTS.md`、`CLAUDE.md`（`@AGENTS.md`）、`.github/workflows/ci.yml`、`docs/CODEMAP.md` 與 `active/<slug>/mvp.md`。
4. **切入 Flow A**：用 `f-task-sync add` 登記 PR-1 ~ PR-N 後循序推進至上線。

---

## 3. 40% Context 交接協議（跨 Runner 無縫切換）

當單一對話上下文接近 **40%**、準備切換執行器（例如 Claude Code 換到 Antigravity 或 Grok Build CLI），或因阻塞暫停時：

1. 確認工作樹狀態乾淨或已提交至 feature branch。
2. 更新 `active/<project>/<slug>.md` 底部的 `Handoff State` 區塊：
   - `Last Runner`
   - `Branch / Head SHA`
   - `Checks Run` 與 `NOT_RUN`
   - `Next Exact Step`（下一棒一打開就知道立刻要跑什麼指令或改哪個檔）
   - `Blocker`
3. 用 `f-task-sync update <id> <state> --next "<下一步>"` 同步看板。
4. 下一棒在新對話僅需讀取 `AGENTS.md` + `docs/CODEMAP.md` + `active/<project>/<slug>.md` + `git log -n 5` 即可 100% 接續（若文件與 Git 狀態衝突，以 Git 為準）。

---

## 4. 為什麼需要 Squash-Safe `f-gc`？

使用 GitHub Squash Merge 時，本地 feature branch 的 commit SHA 與 `main` 上的 squash commit 不同，傳統 `git branch --merged` 常漏刪分支；另一方面，在平行 Worktree 環境下誤跑 `git worktree prune` 或 `git gc --prune` 會破壞其他活躍 Worktree 共用的 `.git` 物件！

`f-gc` 的四條安全不變量：
1. **永不執行** `git worktree prune`、`git gc --prune`、`git reflog expire`。
2. **永不動**主工作目錄、有任何未提交變更（dirty）的 Worktree、或仍有 Open PR 的分支。
3. 透過 `gh pr view` / `gh pr list` 精準識別 Squash-merged 與 Closed PR 分支，先安全 `git worktree remove` 解鎖再刪本地分支。
4. 支援 `--dry-run` 先看清單再清理。
