# Getting Started — 跑完 3 行 Init Prompt 之後的零門檻實戰手冊

> **給人看的落地指南**：剛貼完 [`README.md`](../README.md) 的 3 行啟動提示詞、環境全綠燈之後，下一步到底要做什麼？要不要裝 Orca Bots？沒有 Antigravity 或 Claude 訂閱能不能完整使用？這份手冊一次回答。
> **給 AI Agent 自動執行的指令規格**：[`AGENT-README.md`](../AGENT-README.md) · **一站式安裝健檢 Skill**：[`skills/factory-setup-doctor/SKILL.md`](../skills/factory-setup-doctor/SKILL.md)。

| 章節 | 解決什麼問題 |
|---|---|
| [1. 三種起步模式（Mode A / B / C）](#1-三種起步模式跑完-3-行提示詞後需要裝-orca-bots-嗎) | 判斷自己該從單一 Agent、雙執行器混搭，還是 Orca 多 Bot 起步 |
| [2. 專案導入實戰（Flow A vs. Flow B）](#2-專案導入實戰手冊flow-a-既有專案-vs-flow-b-新專案) | Pattern B 規則、L2 `pre-commit`、本機設定、第一張任務與垂直切片閉環 |
| [3. 預設軟體 7 階段全景矩陣與跨領域自訂流水線](#3-預設軟體-7-階段流水線全景矩陣default-preset與跨廠商模型切換規則) | 預設 7 階段產物、去廠商化模型分級、對應 Skill、0-Token CLI，以及 3–8 站跨領域自訂流程 |
| [4. 跨執行器對等與零門檻降級](#4-跨執行器對等與零門檻降級手冊) | 沒有 `/grill-me` 或 `/ship` 時，四種執行器的對等觸發指令 |

---

## 1. 三種起步模式：跑完 3 行提示詞後，需要裝 Orca Bots 嗎？

**不需要從多 Bot 開始。** `F-Team` 是漸進式的——先用你手上現有的 1 個 Coding Agent 跑完第一個任務，等你真的需要跨執行器審查或常駐多專案調度時，再往下一級升級，原本的規則、Hook 與任務帳本**全部無痛沿用**。

```mermaid
flowchart TD
    START["已跑完 3 行 Init Prompt 且 f-verify 全綠"] --> Q1{"本機有安裝 Orca 且想讓多個常駐 Bot 自動接力？"}
    Q1 -- "否，先從終端開始" --> Q2{"手邊有 2 種以上執行器（或想跨廠商獨立審查）？"}
    Q2 -- "只有 1 種" --> A["Mode A｜單一 Coding Agent<br/>最輕量、零額外工具"]
    Q2 -- "有 2 種以上" --> B["Mode B｜多執行器混搭 Hybrid<br/>不需 Orca、免綁單一訂閱"]
    Q1 -- "是，要全自動工廠" --> C["Mode C｜Orca 多 Bot 工廠<br/>先建 2 個核心 Bot 起步"]
```

### Mode A｜Single Coding Agent（最輕量，不需要 Orca）

- **適合誰**：剛入門、只有單一訂閱（Claude Code、Codex、Antigravity 或 Grok CLI 任一），想馬上在自己的專案套用安全護欄與 7 階段紀律。
- **怎麼跑**：
  - 本機 Hook（`f-guard-safety.py` + `f-hook-lifecycle`）、7 份可攜式 Skills 與 `f-task-sync`（或配對後的 `tt-sync`）全部就位，直接照 `task-loop` 跑完整 `dispatch → spec → dev → test → review → deploy → done`。
  - 到 `review` 階段時，只要**另開一個全新、唯讀的終端工作階段**（同一家執行器、**同等級或更高模型**）執行 `f-ship-preflight` + `ship-review`，就能做到嚴格的非作者獨立審查。

### Mode B｜Multi-Runner Hybrid（不需 Orca，零單一廠商鎖定）

- **適合誰**：同時裝了 2 種以上執行器（例如 Codex + Antigravity、Grok + Codex、Claude Code + Codex），想要**零 Claude 訂閱**也能做到 `/ship` 等級的跨模型獨立審查，並在單一廠商觸及額度上限時無縫接力。
- **怎麼跑**：
  - 開發端用主力執行器（例如 Codex / Antigravity / Grok CLI）依 `task-loop` 實作並通過 `f-check .` 與測試。
  - 審查端在另一個高階執行器開獨立唯讀工作階段，先跑 0-Token `f-ship-preflight --pr <N>`（保密或不推送專案用 `--local-only`），再跑 `ship-review` 取得釘住 40 碼 `HEAD SHA` 的 `VERDICT: SHIP | NEEDS_WORK | BLOCKED`。
  - 單一對話快到 **40% Context** 時寫回契約檔並 `f-task-sync update <id> --next "..."`，換另一個執行器無縫接棒。

### Mode C｜Orca Multi-Bot Factory（全自動多 Bot 工廠）

- **適合誰**：同時維護多個專案，想把「接單調度」與「專注開發」分開，讓 Bot 之間依規則交棒。
- **最小啟動編制（先建 2 個 Bot 就夠了）**：
  1. **Coordinator（`bot:dispatcher`）**：單一接單口、維護看板、查詢決策、異常分流——**絕不寫程式碼**。
  2. **Project Lead（`bot:<project>-lead`）**：全權負責單一專案的 `spec → dev → test → review → done`。
- **按需擴編（不需要第一天全建）**：高風險變更變多時再加 **`bot:architect`**（C3 終審 + Flow B 開案），有大型新頁改版再加 **`bot:ui-director`**，有臨時工具需求再加 **`bot:helpdesk`**，有跨機正式部署再加 **`bot:sre`**。
- **Bot 設計範本（四柱 Bot 範本：單一職責／信任階梯／工作法／禁區）**：直接套用 [`templates/orca-bots/BOT-SOUL-TEMPLATE.md`](../templates/orca-bots/BOT-SOUL-TEMPLATE.md)（涵蓋 `One Job`、`Trust Ladder (L1–L3)`、`How I Work`、`Anti-Jobs (Never)` 與最小 MCP 工具面原則，內含 3 份可攜式起步範例）；完整 6 角色清單與安裝指令見 [`templates/orca-bots/ROSTER-MANIFEST.md`](../templates/orca-bots/ROSTER-MANIFEST.md) 與 [`docs/QUICKSTART-ORCA.md`](QUICKSTART-ORCA.md)。

| 比較面向 | Mode A（單一 Agent） | Mode B（多執行器混搭） | Mode C（Orca 多 Bot 工廠） |
|---|---|---|---|
| **前置需求** | 任 1 種 Coding Agent | 任 2 種以上 Coding Agent | Orca + 任 1–4 種 Coding Agent |
| **需要 Claude / Antigravity 訂閱？** | 不需要（任一家皆可） | 不需要（跨廠商互審） | 不需要（依各 Bot 綁定模型） |
| **獨立審查隔離** | 同執行器開第二個唯讀工作階段 | 跨執行器獨立唯讀工作階段 | 專職審查工作階段 / `bot:architect` 終審 |
| **看板與記憶** | `f-task-sync` + `f-decide`（選配 `tt`） | 同左 + 40% Context 跨執行器交接 | 同左 + 角色分離與 `tt-mail` / `tt-sense` |
| **往上一級升級** | 多裝 1 種執行器即升級 Mode B | 建立 `dispatcher` + `<project>-lead` 即升級 Mode C | 按需加入 `architect` / `ui-director` / `sre` |

---

## 2. 專案導入實戰手冊（Flow A 既有專案 vs. Flow B 新專案）

### Step 2.1：依專案狀態二選一（Flow A 或 Flow B）

#### Flow A：既有 Git 專案導入（5 分鐘無痛掛載）

```bash
export FTEAM_ROOT="$HOME/workspaces/F-Team"
export REPO_DIR="$HOME/repos/acme-shop"    # 換成你的本機專案路徑
cd "$REPO_DIR"

# 1. 安全放置可攜式 Pattern B 規則（缺檔才建立；既有檔案先比對差異、確認後再手動合併，絕不裸 cp 覆蓋）
[ -e ./AGENTS.md ] && echo "AGENTS.md 已存在：請先比對 $FTEAM_ROOT/templates/pattern-b/AGENTS.md 後合併" \
  || cp "$FTEAM_ROOT/templates/pattern-b/AGENTS.md" ./AGENTS.md
[ -e ./CLAUDE.md ] && echo "CLAUDE.md 已存在：請確認是否需加入 @AGENTS.md" \
  || cp "$FTEAM_ROOT/templates/pattern-b/CLAUDE.md" ./CLAUDE.md

# 2. 掛上 0-Token L2 pre-commit（保留既有 hook，且支援一般倉與 linked git worktree）
f-hooks install --repo .
f-hooks verify --repo .

# 3. 先唯讀診斷架構地圖，依現況預覽後再建立、升級或採 sidecar 並存
f-codemap . --doctor
# - 尚未有 docs/CODEMAP.md：先跑 `f-codemap .` 預覽 stdout，確認後再執行 `f-codemap . --write`
# - 舊版 v1 地圖：先跑 `f-codemap . --upgrade --dry-run` 預覽差異，確認後再執行 `f-codemap . --upgrade`
# - 專案自管地圖（state="project-managed"）：保留原檔，於 .codemap.json 設 {"mode":"sidecar"}，先跑 `f-codemap .` 預覽 JSON 輸出，確認後再執行 `f-codemap . --write`，暫存（`git add .codemap.json docs/codemap-state.json`）並以 `f-codemap . --check` 驗證後再提交

# 4. 完成上述架構地圖建立／升級／sidecar 寫入後，再執行全倉 L2 檢查
f-check .
```

> 編輯 `AGENTS.md` 時，只填入「技術堆疊、測試指令、專案不變量」等可公開資訊；任何本機絕對路徑、Bot 名稱或私有設定都留在 Git 之外的 Step 2.2。

#### Flow B：從 0→1 開一個全新專案

1. 先用 [`skills/product-discovery/SKILL.md`](../skills/product-discovery/SKILL.md) 掃描 3–5 個競品並產出一頁式 `opportunity-brief.md`（<=100 行），確認 `GO` 邊界後再寫第一行正式碼。
2. 用一條指令建好符合 Pattern B、含 `.git/hooks/pre-commit`、CI 範本（僅 `python`、`node`、`go` 會產生語言專用 CI；`auto`、`godot`、`mixed` 不會）與 `docs/CODEMAP.md` 的本機骨架：

```bash
f-new-project acme-shop --stack python
```

##### 選配：遠端 GitHub 倉庫設定

上述指令預設**純本機執行**、不碰遠端。若遠端 GitHub 倉庫**已先建立完成**且已登入 `gh`，想順手開啟「合併後自動刪除分支」，才另外加上 `--gh-repo`（此旗標只修改既有遠端倉庫設定，**不負責建立遠端倉庫**）：

```bash
f-new-project acme-shop --stack python --gh-repo your-org/acme-shop
```

### Step 2.2：設定本機外部組態（永遠在 Git 之外，`chmod 600`）

**1. `F-Team` 本機設定與 Pattern B 指標檔（Standalone 與 Paired 都需要）**：
- `~/.config/f-team/config.env`（權限 `0600`）：確認 `FTEAM_PROTECTED_ROOTS="$HOME/repos"` 與 `FTEAM_REPO_MAP="acme-shop=your-org/acme-shop"`。
- `~/.config/f-team/LOCAL-FACTORY-POINTER.md`：記錄你的本機路徑、私有工作流參考與路由備註（已由 `f-bootstrap --init-pointer` 掛進各執行器全域規則檔）。

**2. 配對 `tracking-task`（`tt`）時，註冊專案與擁有者路由（`~/.config/tt/factory.toml`）**：

```toml
# ~/.config/tt/factory.toml（chmod 600，絕不進 Git）
[defaults]
owner_bot = "bot:acme-lead"
architect_bot = "bot:architect"
escalation_bot = "bot:dispatcher"

[projects.acme-shop]
repo = "your-org/acme-shop"
owner_bot = "bot:acme-lead"
aliases = ["acme", "shop"]
confidential = false
# 若為保密／不可推送專案，改設 confidential = true 並一律走 ship-review --local-only
```

> 建議在 `~/.config/f-team/config.env` 加入一行 `FTEAM_TASK_DB="$HOME/.local/state/tt/tasks.sqlite3"`，讓 `f-task-sync` 與 `tt-sync` 共用同一份實況帳本（詳見 [`docs/PAIRING-WITH-TRACKING-TASK.md`](PAIRING-WITH-TRACKING-TASK.md)）。

### Step 2.3：建立第一張任務、垂直切片與第一個 `dev → review → merge` 閉環

#### 1. 建立任務與原地追加（Anti-Drop，不重複開單）

- **規則**：先看看板再建檔；如果同主題已有**尚未開始（`waiting` / `ready` / `todo`）**的任務，追加需求一律用 `--append-note` **原地更新（in place）**，不要再 `add` 一張重複的單。

```bash
# Standalone（F-Team 獨立模式）
f-task-sync board acme-shop
TASK_ID="$(f-task-sync add acme-shop "Add healthcheck endpoint" --stage spec --complexity C1 | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')"
# 追加同主題需求：省略 state 即保留原狀態，不重複開單
f-task-sync update "$TASK_ID" --append-note "Also expose version string in JSON payload"
```

#### 2. 垂直切片與回溯根需求（Vertical Slicing）

**Standalone（`f-task-sync` 用 `--after` 串接自動接力）**：

```bash
PR1="$(f-task-sync add acme-shop "PR-1: pure health payload builder + unit tests" --stage spec --complexity C1 | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')"
f-task-sync add acme-shop "PR-2: /health HTTP route + integration smoke" --stage spec --complexity C1 --after "$PR1"
# 當 PR-1 結案（update done）時，PR-2 會自動從 waiting 接力為可開工
```

**Paired（`tt` 用 `tt-sync split` 或 `tt-track add --parent` 回溯父需求）**：

```bash
# 1. 先建根需求（或先看 tt-sync board acme-shop；同主題未開工需求一樣用 tt-sync update --append-note 原地更新）
ROOT_ID="$(tt-sync add acme-shop "Healthcheck endpoint rollout" --stage spec --complexity C2 --no-wake | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')"

# 2. 用 split 一鍵切成循序垂直切片（預設 --chain 自動串 --after；父任務在子任務全數完成後自動結案）
tt-sync split "$ROOT_ID" \
  "PR-1: pure health payload builder + unit tests" \
  "PR-2: /health HTTP route + integration smoke" \
  --chain --no-wake

# （進階：若需在底層登錄器直接掛回根需求，可用 tt-track add --parent "$ROOT_ID"）
```

#### 3. 跑完第一個 `dev → test → review → merge` 閉環

```bash
# 1. 在隔離工作樹開發（絕不在受保護母目錄頂層塞散檔）
git -C "$HOME/repos/acme-shop" fetch origin main
git -C "$HOME/repos/acme-shop" worktree add "$HOME/workspaces/acme-shop/feat-health" -b feat/health origin/main
cd "$HOME/workspaces/acme-shop/feat-health"
f-task-sync update "$PR1" dev --runner codex --next "Implement health payload builder and tests"

# 2. 實作、提交（自動觸發 f-pre-commit）、本地全檢與測試
f-check .
# ... 執行專案單元測試 ...
git push -u origin feat/health
gh pr create --title "feat: pure health payload builder" --body "Implements PR-1."

# 3. 另開一個「非作者、唯讀」工作階段（同等級或更高模型）執行 0-Token 預檢 + ship-review
HEAD_SHA="$(git rev-parse HEAD)"
f-task-sync update "$PR1" review --pr 1 --sha "$HEAD_SHA" --next "Independent ship-review on $HEAD_SHA"
f-ship-preflight --pr 1
# -> 在獨立唯讀工作階段執行 ship-review，取得 VERDICT: SHIP @ <HEAD_SHA>
# （若為保密／不可推送專案，跳過 git push / gh pr create，直接跑 f-ship-preflight --local-only + ship-review --local-only）

# 4. 同一顆 HEAD_SHA 取得 SHIP 且 CI 全綠 -> Same-SHA Squash Merge + 驗真 + 安全清理 + 結案
gh pr merge 1 --squash --match-head-commit "$HEAD_SHA" --delete-branch
MERGE_SHA="$(gh pr view 1 --json mergeCommit --jq .mergeCommit.oid)"
f-verify-merge "$HOME/repos/acme-shop" "$MERGE_SHA" --ref origin/main --require-clean
f-gc "$HOME/repos/acme-shop" --pr 1
f-task-sync update "$PR1" done --sha "$MERGE_SHA" --note "Merged and verified; PR-2 relayed"
```

---

## 3. 預設軟體 7 階段流水線全景矩陣（Default Preset）與跨廠商模型切換規則

> **重要定位**：下方的 **7 階段軟體工程流水線只是開箱即用的預設範本（Default Preset），絕非寫死上限**。任務可直接從 `dispatch`、`spec` 或 `dev` 進入，純函式庫也可由 `review` 直達 `done`。

| 階段（別名） | 目的與具體產物 | 建議模型等級 × 推論深度（去廠商化） | 對應 Skill | 0-Token 確定性 CLI |
|---|---|---|---|---|
| **1. `dispatch`** (`triage`, `assign`) | 反掉球建檔、查重、原地補需求、標定 `C0–C3` 與路由；產物：帳本任務 ID | `0-Token CLI`（查表/入帳）＋ `Fast / Low`（分類路由） | [`task-loop`](../skills/task-loop/SKILL.md)、[`pipeline-builder`](../skills/pipeline-builder/SKILL.md) | `f-task-sync`、`f-decide`、`f-notify`（配對：`tt-sync`、`tt-mem`） |
| **2. `spec`** | 讀 `docs/CODEMAP.md`、查政策、拷問歧義、凍結 ≤60 行契約與垂直切片；產物：契約檔、Flow B `opportunity-brief.md` | C1：`Standard / Medium`；C2：`High / Medium`；C3 / Flow B：`High / Flagship`（`high`） | [`grill-me`](../skills/grill-me/SKILL.md)、[`product-discovery`](../skills/product-discovery/SKILL.md)、[`task-loop`](../skills/task-loop/SKILL.md) | `f-codemap`、`f-decide`、`f-new-project`、`f-task-sync` |
| **3. `dev`** | 在隔離 Worktree 實作單一切片、寫測試、維持 40% Context 交接；產物：乾淨 feature branch commit | C0：`Fast / Low`；C1：`Standard / Medium`；C2：`High / Medium-High`；C3：`High / Flagship`（`high`） | [`task-loop`](../skills/task-loop/SKILL.md) | `f-guard-safety.py`、`f-pre-commit`、`f-hook-lifecycle`、`f-codemap` |
| **4. `test`** | 本地全倉 L2 靜態檢查、分級實測（主流程 + 異常 + 回歸 + 真瀏覽器）、誠實標註 `NOT_RUN`；產物：實測證據與 PR | `0-Token CLI`（L2 / 單測）＋ 與實作同級之模型（補測／修錯） | [`task-loop`](../skills/task-loop/SKILL.md) | `f-check`、`f-ship-preflight` |
| **5. `review`** | 釘住 40 碼 `HEAD SHA` 做獨立唯讀審查，輸出 `VERDICT: SHIP \| NEEDS_WORK \| BLOCKED`（只擋 `HIGH`）；C3 加過 `Architect` 終審 | **絕不低於實作者等級**：C1 至少與作者同級（`low/medium`）；C2 `High`（`medium/high`）；C3 `High / Flagship`（`high`） | [`ship-review`](../skills/ship-review/SKILL.md) | `f-ship-preflight`（支援 `--local-only`）、`f-check` |
| **6. `deploy`** (`sre`, `ship`) | 唯讀部署前檢（Preflight）→ 高危正式異動必 `block` 等 Owner 拍板 → 執行與健康驗真；產物：部署 SHA 與 `/health` 證據 | `0-Token CLI`（事件休眠／預檢）＋ `Standard / Medium`（異常判讀與口語完整上下文決策卡） | [`task-loop`](../skills/task-loop/SKILL.md) | `f-notify`、`f-verify`（配對：`tt-sre`、`tt-sense`） |
| **7. `done`** | Same-SHA Squash Merge、離線合併驗真、安全清理 Worktree／分支、萃取長期記憶、接力下一顆切片；產物：已驗真 `merge_sha` | `0-Token CLI`（合併驗真／清理／結案）＋ `Fast / Low`（記憶檢視） | [`memory-distill`](../skills/memory-distill/SKILL.md)、[`factory-setup-doctor`](../skills/factory-setup-doctor/SKILL.md) | `f-verify-merge`、`f-gc`、`f-task-sync`、`f-memory-distill`、`f-memory-distill-bg` |

> **正在跑非軟體或客製流程（內容影音、研究分析、行銷、日常營運，或 3–8 站軟體變體）？**
> 直接執行 [**`pipeline-builder`**](../skills/pipeline-builder/SKILL.md)（5 題跨領域訪談）即可產出專屬的 **3–8 站動態流水線**（非軟體場景自動關閉 `sensing.worktree_roles` 與 `sensing.pr_ci`，絕不強綁 Git／PR／Orca），同時 100% 沿用同一套反掉球追蹤、決策腦、模型分級與分級審查紀律。現成非軟體藍圖範例：[`templates/pipelines/content-studio-5stage.json`](../templates/pipelines/content-studio-5stage.json)、[`templates/pipelines/video-factory-8stage.json`](../templates/pipelines/video-factory-8stage.json)、[`templates/pipelines/research-analysis-4stage.json`](../templates/pipelines/research-analysis-4stage.json)。

### 去廠商化分級與跨廠商切換規則

- **四個通用等級**：
  - **`0-Token CLI`**：確定性檢查（lint、語法、機密掃描、預檢、合併驗真、清理、看板操作）一律交給本機工具，不花 LLM 額度。
  - **`Fast / Low`**：輕量快速模型配低推論深度（接單、路由、C0 文案、機械整理）。
  - **`Standard / Medium`**：主力標準模型配中推論深度（C1 實作、常規測試、一般規格）。
  - **`High / Flagship`**：各家旗艦高推理模型配中～高推論深度（C2/C3 規格、複雜實作、獨立程式碼審查、Architect 終審）。
- **只訂閱單一廠商也能 100% 跑完**：只需把上面等級對應到你這家廠商的輕量／主力／旗艦模型，並在 `review` 時**另開一個獨立唯讀工作階段**即可。
- **單一廠商達額度上限時的切換順序（嚴守審查不降級紅線）**：
  1. **同等級換另一家執行器**（例如 Claude Code ↔ Codex ↔ Antigravity ↔ Grok CLI 的同級高推理模型，在獨立唯讀工作階段接手）——**`review` 與 `C3` 一律只能走這條路**。
  2. **同模型降推論深度**——僅允許用於 **C0 / C1 實作**；**嚴禁**用於獨立審查或 `C3`。
  3. **乾淨停車，絕不硬降級**：`f-task-sync update <id> waiting --wait-for "quota reset <time>" --next "<exact resume step>"`，先改做下一張 `ready` 任務。
- **獨立審查硬紅線**：**永遠不可拿較弱等級的模型去審查較強模型寫出來的程式碼**，也不可在未告知的情況下默默降級。

---

## 4. 跨執行器對等與零門檻降級手冊

> **常見疑問：「我沒有裝 Antigravity（沒有內建 `/grill-me`），也沒有 Claude Code 訂閱（沒有內建 `/ship`），功能會打折嗎？」**
> **不會。** 廠商內建的斜線指令只是捷徑；`F-Team` 把整套流程封裝成標準 Markdown Skills（`~/.agents/skills/`）與 0-Token CLI，**工作流、Skills、L1 安全閘門與獨立審查在 Claude Code、Codex、Antigravity、Grok CLI 四家 100% 功能對等**（缺少對應原生生命週期 Hook 處由受管規則區塊補齊，細節見 [`docs/06-harness-hooks.md`](06-harness-hooks.md)）。

### 4.1 廠商內建功能 vs. `F-Team` 跨執行器標準 Skill 對照表

| 工作流能力 | 廠商內建捷徑（選配） | `F-Team` 跨執行器標準方案（4 家完全通用） | 適用範圍與說明 |
|---|---|---|---|
| **規格逐題拷問** | Antigravity 內建 `/grill-me` | [`skills/grill-me/SKILL.md`](../skills/grill-me/SKILL.md) | 沒裝 Antigravity 一樣跑完整決策樹、先查碼 + `f-decide match` + 口語完整上下文決策卡 |
| **PR 審查與安全合併** | Claude Code 內建 `/ship` | [`skills/ship-review/SKILL.md`](../skills/ship-review/SKILL.md) + `f-ship-preflight` | 零 Claude 訂閱也具備釘住 40 碼 SHA、C1–C3 分級、`HIGH`-only 阻擋與 `--local-only` 模式（限制預檢工具本身不連網、不呼叫 `gh`；非目標倉腳本 OS 沙盒，機密專案仍需外部唯讀與網路隔離） |
| **日常 7 階段執行迴圈** | — | [`skills/task-loop/SKILL.md`](../skills/task-loop/SKILL.md) | 四家共用同一套契約、切片、L2/L3、Same-SHA 合併與 40% 交接規範 |
| **0→1 產品探索（Flow B）** | — | [`skills/product-discovery/SKILL.md`](../skills/product-discovery/SKILL.md) | 競品掃描 → 一頁式 `opportunity-brief.md` → `f-new-project` |
| **對話記憶萃取** | — | [`skills/memory-distill/SKILL.md`](../skills/memory-distill/SKILL.md) + `f-memory-distill` / `f-memory-distill-bg` | 互動預覽 + 對話結束兩段式背景安全合併（衝突暫存待審） |
| **安裝、升級與環境健檢** | — | [`skills/factory-setup-doctor/SKILL.md`](../skills/factory-setup-doctor/SKILL.md) + `f-bootstrap` / `f-verify` / `f-hooks` | 四家共用同一套安裝、Upgrade Mode、修復決策樹與 30 秒煙測 |
| **客製流水線藍圖** | — | [`skills/pipeline-builder/SKILL.md`](../skills/pipeline-builder/SKILL.md) | 獨立模式由 `F-Team` 提供；配對 `tracking-task`（`tt`）時，由 `tt` 的安裝器自動將 `~/.agents/skills/pipeline-builder` 升級指向 `tt` 的 Schema v1 正本，支援 `tt-sync pipelines` 即時熱更新 |

### 4.2 四種執行器的一行複製貼上啟動指令（不依賴任何廠商斜線指令）

**互動對話內（四家完全一樣）**：只要直接用自然語言點名 Skill 名稱或路徑即可觸發：
- 拷問規格：`請照 grill-me skill（~/.agents/skills/grill-me/SKILL.md）逐題拷問這份需求：<需求或 spec 路徑>`
- 獨立審查：`請先跑 f-ship-preflight --pr <N>（保密專案改用 --local-only），再照 ship-review skill 審查並輸出 VERDICT`
- 推進任務：`請照 task-loop skill 檢查看板並推進下一個可開工切片`
- 0→1 探索：`請照 product-discovery skill 評估這個題目：<新點子>`
- 記憶萃取：`請照 memory-distill skill 檢視本次對話可沉澱的長期決策`
- 客製流程：`請照 pipeline-builder skill 替 <project> 設計自訂流水線`

**終端一行啟動（Headless／另開獨立工作階段，四家對等寫法）**：

以 `ship-review` 為例（將提示詞中的 `ship-review` 換成 `grill-me`、`task-loop`、`product-discovery`、`memory-distill` 或 `pipeline-builder` 即可觸發對應 Skill）：

| 執行器 | 一行複製貼上啟動指令（免廠商專屬斜線指令） |
|---|---|
| **Claude Code** | `claude --permission-mode plan -p "Run f-ship-preflight --pr 12 (or --local-only), then follow ~/.agents/skills/ship-review/SKILL.md and emit the pinned-SHA VERDICT."` |
| **Codex** | `codex exec --sandbox read-only "Run f-ship-preflight --pr 12 (or --local-only), then follow ~/.agents/skills/ship-review/SKILL.md and emit the pinned-SHA VERDICT."` |
| **Antigravity** | `agy --mode plan -p "Run f-ship-preflight --pr 12 (or --local-only), then follow ~/.agents/skills/ship-review/SKILL.md and emit the pinned-SHA VERDICT."` |
| **Grok CLI** | `grok --permission-mode plan -p "Run f-ship-preflight --pr 12 (or --local-only), then follow ~/.agents/skills/ship-review/SKILL.md and emit the pinned-SHA VERDICT."` |

> **小提醒**：
> - 跑非唯讀任務（如 `task-loop` 開發或 `grill-me` 寫回 spec）時，拿掉 `--permission-mode plan` / `--sandbox read-only` / `--mode plan`，讓執行器在正常開發模式運作。
> - 若審查在無網路沙盒中進行，請先在自己的終端把預檢寫成暫存檔（`f-ship-preflight --pr 12 > "$PREFLIGHT"`）再把路徑交給唯讀執行器，詳見 [`skills/ship-review/SKILL.md`](../skills/ship-review/SKILL.md) §6。

---

## 下一步延伸閱讀

- **完整單一專案實戰（`acme-shop` C3 演練）**：[`docs/WALKTHROUGH-E2E.md`](WALKTHROUGH-E2E.md)
- **配對 `tracking-task`（`tt`）實況看板與自架 Hub**：[`docs/PAIRING-WITH-TRACKING-TASK.md`](PAIRING-WITH-TRACKING-TASK.md)
- **Orca 6 角色工廠完整安裝**：[`docs/QUICKSTART-ORCA.md`](QUICKSTART-ORCA.md) · [`templates/orca-bots/BOT-SOUL-TEMPLATE.md`](../templates/orca-bots/BOT-SOUL-TEMPLATE.md)
- **AI Agent 日常操作速查**：[`docs/LLM-OPERATIONS.md`](LLM-OPERATIONS.md)
