# 03 — End-to-End Workflows（7 階段流水線、決策循環與 Same-SHA 合併閉環）

本文件詳解 `F-Team` 的 7 階段流水線、Decision-Before-Ask 決策循環、C0–C3 複雜度與 PR 審查路由、動態模型選擇、`--after` 自動接力、Same-SHA 直接 Squash 合併閉環、Flow B 0-to-1 開案與 40% Context 交接協議。

> 給 LLM 逐條照做的精簡版在 [`docs/LLM-OPERATIONS.md`](LLM-OPERATIONS.md)。

> 想看完整單一專案（`acme-shop`）的逐條指令與產物演練？請見 [`docs/WALKTHROUGH-E2E.md`](WALKTHROUGH-E2E.md)。

> **客製流程提示**：下述 7 站軟體工廠僅為開箱 **Default Preset**，並非寫死限制；軟體變體或非軟體領域請改用 [`skills/pipeline-builder/SKILL.md`](../skills/pipeline-builder/SKILL.md)（5 題訪談產出 3–8 站自訂流水線，支援獨立 `~/.config/f-team/pipelines/<id>.json` 或配對 `~/.config/tt/pipelines.json`，範本見 [`templates/pipelines/`](../templates/pipelines/)）。

---

## 1. 7 階段流水線與職責邊界

```text
dispatch (aliases: triage, assign) -> spec -> dev -> test -> review -> deploy (aliases: sre, ship) -> done
```

- **向後相容**：任務可由 `dispatch` 進入，也可直接由 `spec` 或 `dev` 進入；純函式庫或無需部署的變更可由 `review` 直達 `done`。
- **角色分離**：`Dispatcher` 只管 `dispatch`（入帳、查詢政策、路由、異常匯流），**絕不寫碼或拆工程子任務**；`Project-Lead` 全權負責 `spec -> dev -> test -> review -> done`；`SRE` 負責 `deploy`。

---

## 2. Decision-Before-Ask 決策循環（0-Token Decision Brain）

凡是遇到規格取捨、風險權衡或政策問題，**發問前必先跑 0-Token 查詢**（一律優先評估 `security_redline`）：

```bash
f-decide match --project <project> --topic "<question>"
# 測試／乾跑或唯讀檢視（不累計 hit_count）：
f-decide match --project <project> --topic "<question>" --no-record-hit
```

> 命中明確主政策時預設自動累計 `hit_count` 與 `last_hit_at`（含 30 秒同查詢指紋防灌水去重）；測試／乾跑請加 `--no-record-hit`（`--record-hit` 保留向後相容）。

| 查詢結果 | 處理動作 |
|---|---|
| **`AUTO_DECIDE`** | 直接執行，在契約／回覆中用 **1 行**引用既定政策，不打擾業主 |
| **`DECIDE_AND_NOTIFY`** | 繼續推進，送業主 1 行簡短知會 |
| **`MUST_ASK`** 或 **`NO_MATCH_OR_CONFLICT`** | 停下並送出 **1 張口語化、完整上下文的決策卡**（像真人同事 15 秒匯報，零裸內部代號、零 Commit SHA、零未解釋縮寫或裸路徑） |

**人類決策卡撰寫標準（必含 5 塊自包含完整上下文）**：
1. **這是哪件事（專案＋最初目標）**：一句口語喚起記憶——哪個專案、當初原本要達成什麼目標。
2. **目前做到哪、發生什麼事、對真實使用有什麼影響**：交代進度、實際卡點或發現，以及對真實使用者、線上資料、速度或成本的具體影響。
3. **現在要拍板什麼（一句直白問句）**：把核心選擇講到非開發者也 15 秒聽得懂。
4. **每個選項的真實後果（白話利弊對照＋推薦）**：寫清楚「選這個會做什麼、好處是什麼、代價或風險是什麼」，並標明推薦選項與理由。
5. **這次決定的生效範圍**：說明只適用這次任務、本專案，還是要沉澱成往後自動照辦的常駐原則（`f-decide put` / `supersede`）。

> **紅線**：禁止壓縮工程公文體；禁止以裸 task/event 編號、分級代號、PR 編號、Commit SHA、內部欄位代碼或裸檔案路徑作為唯一指稱。完整撰寫標準與 Bad vs. Good 對照範例見 [`skills/task-loop/SKILL.md`](../skills/task-loop/SKILL.md#2-decision-before-ask-loop-0-token-decision-brain)。

**配對 `tracking-task` (`tt`) 時的三狀態同步義務**（詳見 [`docs/PAIRING-WITH-TRACKING-TASK.md`](PAIRING-WITH-TRACKING-TASK.md)）：
- **需要業主拍板才能繼續**（`MUST_ASK`／決策卡提問）：除了在對話送出完整決策卡，同步執行 `tt-sync update <id> decision --question "<白話問題>" --option "方案 A::<利弊>" --option "方案 B::<利弊>"`，讓任務出現在看板「待批准」而非卡在開發中。
- **做完等業主試用／審查或外部回覆／排程**：同步更新為 `waiting`（`tt-sync update <id> waiting --wait-for "<等待原因>" --note "<摘要>"`），釋放同專案執行位，避免誤判 `project_busy` 擋住後續就緒任務。
- **真的有 Agent／Worker 主動執行中**：才標為 `running`。
- **業主於對話回覆後離開 `decision`**：更新為 `running`／`waiting`／`done`（切離 `decision` 時 `tt` 會自動收斂未回答的 `open` 決策卡，避免待批准殘留）。

**決策後沉澱與定期體檢**：
```bash
# 將業主拍板沉澱為常駐政策
f-decide put --scope <project|*> --category <architecture|workflow|ui|ops|product|security_redline> \
  --action <AUTO_DECIDE|DECIDE_AND_NOTIFY|MUST_ASK> --title "<title>" --rule "<rule>" --keywords "<csv>"

# 規則變更時原子取代舊規則
f-decide supersede <old_id> --rule "<new rule>"

# 每季做一次過期政策稽核（預設 90 天未檢視）
f-decide stale --days 90
```

---

## 3. Flow A：既有專案功能與多模組推進

### Step 1 (`dispatch` -> `spec`) — Anti-Drop 建檔、讀地圖、凍結契約（≤60 行）
```bash
f-task-sync board <project>
f-task-sync add <project> "Implement OAuth callback validation" --stage dispatch --complexity C2 --runner claude
cat docs/CODEMAP.md
```
> **原地更新，不重複開單**：看板上已有同主題且尚未開始（`waiting` / `ready` / `todo`）的任務時，追加需求一律用 `f-task-sync update <id> --append-note "<追加需求>"`（必要時加 `--title`）原地更新，**不要**再 `add` 一張重複任務。省略 state 即保留目前狀態，不產生多餘的狀態轉換。配對 `tt` 時同理：優先 `tt-sync update` 原地更新，而非 `tt-sync add`。

1. 先讀實際受影響模組並查 `f-decide match`，能自己查到的絕不問人。
2. 仍有歧義則套用 [`skills/grill-me/SKILL.md`](../skills/grill-me/SKILL.md) 做 1–2 輪精準收斂。
3. 依 [`templates/pattern-b/active/CONTRACT-TEMPLATE.md`](../templates/pattern-b/active/CONTRACT-TEMPLATE.md) 凍結 ≤60 行契約於 `${FTEAM_ACTIVE_DIR:-~/.local/share/f-team/active}/<project>/<slug>.md`。

### Step 2 (`dev` -> `test`) — 隔離工作樹、三段 0-Token L2 與分級實測
- **預設循序垂直切片**（C0 / C1 / 檔案重疊 C2）：PR-1 合併清理後才從最新 `origin/main` 開 PR-2。
- **`--after` 自動接力**：把後續切片先掛在前一顆之後，前一顆結案時（`update <id> done`、`reconcile` 偵測到 PR 已合併，或 `archive-stale` 封存）自動由 `waiting` 轉為可開工，不需要人工記得接續：
  ```bash
  PR1="$(f-task-sync add <project> "PR-1: schema" --stage spec --complexity C2 | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')"
  f-task-sync add <project> "PR-2: API" --stage spec --complexity C2 --after "$PR1"   # state=waiting, wait_for=after:<PR1>
  f-task-sync update "$PR1" done --sha <merge_sha>                                    # 輸出含 "relayed": ["<PR2>"]
  ```
- **條件式並行**（檔案完全互斥的多模組 C2/C3）：先在契約鎖定 `File Ownership Matrix`，於 `$HOME/workspaces/<project>/` 開 2–3 條隔離 Worktree，完工後派駐唯讀 Verifier 做整合實測（最多 2 輪自動修補 `HIGH` 缺陷）。
- **三段 0-Token L2 自動閘門**（含通用動態 Code Map 覆蓋與過期檢查，詳見 [`docs/CODEMAP-SPEC.md`](CODEMAP-SPEC.md)）：
  1. `f-pre-commit`（`git commit` 瞬間快速檢查 staged lint、語法、機密檔，並於源碼增／刪／改名時以 `f-codemap . --check` 驗證且擋下未 stage 的 `docs/CODEMAP.md`）
  2. `f-check .`（開 PR 前全倉堆疊 Lint、Typecheck 與 `f-codemap . --check`；跨語言倉絕不假綠）
  3. `.github/workflows/ci.yml`（遠端乾淨環境最終 L2 守門）
- **誠實測試**：依 C0–C3 跑必測範圍（主流程 + 高危異常 + Bug 回歸 + 新 UI 真瀏覽器 0 console errors），未執行項目明確標註 `NOT_RUN`。

### Step 3 (`review`) — PR Code Review 路由政策與統一裁決
- **統一裁決**：僅限 **`SHIP | NEEDS_WORK | BLOCKED`**。**只對 `HIGH` 嚴重缺陷、失敗檢查或外洩違規阻擋合併**；`MED`/`LOW` 列為非阻擋 `ADVISORY`。
- **模型等級不降級紅線**：審查者模型絕不可低於實作者等級。
- **審查執行器選擇**：跨執行器的標準入口是 [`skills/ship-review/SKILL.md`](../skills/ship-review/SKILL.md)——先跑 0-Token `f-ship-preflight` 釘住 40 碼 `HEAD SHA`、差異統計、機密／個資掃描、L2 與 PR／CI 狀態，再依 C1／C2／C3 審查並輸出 `VERDICT`；一律在非作者的獨立唯讀工作階段執行。
  - **標準 GitHub PR**：標準跨執行器入口為 `ship-review`（`f-ship-preflight`），有 Claude 訂閱時亦可選用 Claude Code 內建 `/ship`；模型等級不降級。推論深度對齊複雜度（`C1: low/medium`、`C2: medium/high`、`C3: high`）。
  - **保密／本地限定／不可推送專案**：**強制使用 `ship-review --local-only`（`f-ship-preflight --local-only` 限制預檢工具本身不連網與不呼叫 `gh`，不對目標倉任意腳本施加 OS 沙盒；機密或不受信任專案仍需外部唯讀與網路隔離），嚴禁 `git push` 或開遠端 PR**。
  - **額度受限降級**：切換至另一個高階執行器（Codex / Antigravity / Grok）的獨立唯讀工作階段跑 `ship-review` 完成審查。
- **高階終審門檻**：`C3` 必過 **`Architect` 終審**；**僅重大新頁或視覺大改版**加過 **`UI-Director`**。

### 動態模型選擇（複雜度 × 任務類型 × 額度）
依任務決定模型等級與推論深度，不靠習慣；等級為通用代稱，請對應到你各執行器實際提供的模型：

| 任務類型 | C0 | C1 | C2 | C3 |
|---|---|---|---|---|
| 接單、路由、狀態註記 | 快速 · `low` | 快速 · `low` | 標準 · `low` | 標準 · `medium` |
| 規格、契約、切片 | — | 標準 · `medium` | 高階 · `medium` | 最高階 · `high` |
| 實作與測試 | 快速 · `low` | 標準 · `medium` | 高階 · `medium/high` | 最高階 · `high` |
| 獨立審查 | 免審 | 不低於實作者 · `low/medium` | 高階 · `medium/high` | 最高階 · `high` + `Architect` 終審 |
| 確定性檢查（lint、合併驗證、巡檢） | 0-Token CLI | 0-Token CLI | 0-Token CLI | 0-Token CLI |

**額度不足時的降級順序**：(1) 同等級、換另一個執行器的獨立唯讀工作階段（審查與 C3 一律走這條）→ (2) 同模型降低推論深度（僅限 C0/C1 實作，審查與 C3 不適用）→ (3) 停車：`f-task-sync update <id> waiting --wait-for "quota reset <time>" --next "<接續步驟>"`，改做下一張可開工任務。絕不默默降級，`xhigh` 只在一般深度卡關後才用。

### Step 4 (`review` -> `deploy` / `done`) — Same-SHA 直接 Squash 合併與安全清理
只要**同一顆 `head SHA`** 同時具備：獨立 Review `SHIP` + 適用終審（C3 `Architect`／重大 UI `UI-Director`）+ CI 綠燈 → **立即執行合併與清理四連閉環**：
```bash
gh pr merge <N> --squash --match-head-commit <head_sha> --delete-branch   # 分支在審查後若有變動，合併會被拒絕
f-verify-merge <repo> <merge_sha> --require-clean                          # 對 origin/* 預設嘗試 fetch（純離線加 --no-fetch）；verified 驗祖先可達，on_first_parent 另查最近 500 筆第一父系並獨立回報
f-gc <repo> --pr <N>
f-task-sync update <task-id> done --sha <merge_sha>   # 若需正式機上線則先 update deploy --sha <merge_sha>
```
更新契約 checklist 與 `Handoff State` 後，無紅線阻塞即**立刻推進下一顆垂直 PR 切片**。

---

## 4. Flow B：從零到一主題開案（Product Discovery -> Bootstrap）
1. 套用 [`skills/product-discovery/SKILL.md`](../skills/product-discovery/SKILL.md) 掃描 3–5 競品，寫出 ≤100 行 `opportunity-brief.md`（含 3–5 顆 MVP 垂直切片與 `GO | PIVOT | KILL`）。
2. Owner 單次拍板 GO 與 MVP 邊界（**拍板前不寫正式碼**）。
3. 一鍵開案並進入 7 階段 Flow A：
   ```bash
   f-new-project <slug> --stack python    # --stack 支援 python|node|go|auto|godot|mixed；僅 python/node/go 會產生對應語言 CI 範本（auto/godot/mixed 不會產生語言專用 CI 範本）
   f-task-sync add <slug> "PR-1: Walking skeleton + CI" --stage spec --complexity C1 --repo <owner>/<slug>
   ```
   > **選配遠端設定**：若遠端 GitHub 倉庫已建立且已登入 `gh`，可於開案時另加 `--gh-repo <owner>/<slug>` 自動開啟合併後刪分支設定（僅修改既有遠端倉庫，不負責建立遠端倉庫）。

---

## 5. 40% Context 交接協議（跨 Runner 無縫切換）
當單一對話接近 **40% 上下文**、切換執行器或因阻塞暫停時（已安裝的生命週期 Hook 會在可取得用量的執行器上於達到門檻時自動提醒，門檻可用 `FTEAM_HANDOFF_PCT` 調整；其餘執行器依規則檔護欄區塊執行，見 [`docs/06-harness-hooks.md`](06-harness-hooks.md)）：
1. 在交接或結案前，用 [`memory-distill`](../skills/memory-distill/SKILL.md) 確認值得保留的決策與教訓，工作進度仍放在契約與看板。確保工作樹乾淨或已 commit 至 feature branch。
2. 更新契約檔底部 `Handoff State`（`Last Runner`、`Branch / Head SHA`、`Checks Run`、`NOT_RUN`、`Next Exact Step`、`Blocker`）。
3. 執行 `f-task-sync update <id> --next "<下一步>"`（省略 state 即保留目前狀態）。
4. 下一棒新對話只需讀 `AGENTS.md` + `docs/CODEMAP.md` + 契約檔 + `git log -n 5` 即可無縫接續（文件與 Git 衝突時以 Git 為準）。

---

## 6. 為什麼需要 Squash-Safe `f-gc`？
GitHub Squash Merge 會產生新 SHA，傳統 `git branch --merged` 常漏刪分支；而在平行 Worktree 環境誤跑 `git worktree prune` 或 `git gc --prune` 會破壞共用 `.git` 物件！
`f-gc` 嚴守四條不變量：
1. **永不執行** `git worktree prune`、`git gc --prune`、`git reflog expire`。
2. **永不動**主工作目錄、有任何未提交變更（dirty）的 Worktree、或仍有 Open PR 的分支。
3. 透過 `gh pr view` / `gh pr list` 精準識別 Squash-merged 與 Closed PR 分支，先 `git worktree remove` 解鎖再刪本地分支。
4. 支援 `--dry-run` 先預覽再清理。
