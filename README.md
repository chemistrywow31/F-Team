# F-Team — 個人 AI 軟體工廠（Open-Source Edition）

**繁體中文** · [English](README.en.md)

快速導覽：[30 秒開始](#30-秒開始把這-3-行貼給你的-coding-agent) · [3 種模式](#裝完之後怎麼起步3-種模式一覽不綁單一訂閱不需先裝-orca) · [支援平台](#支援平台macos--linux--windows-wsl2) · [為什麼要這樣用](#為什麼要這樣用) · [架構一覽](#架構一覽) · [Skills](#你會用到的-skills) · [文件導覽](#文件導覽)

**v0.5.0** · [升級清單](UPGRADE.md) · [版本紀錄](CHANGELOG.md) · [零門檻起步手冊](docs/GETTING-STARTED.md)

更新原本的 repo 後，執行 `./bin/f-verify` 比對安裝版本，或請 `factory-setup-doctor` 進入 Upgrade Mode，檢查缺少的元件並重跑健檢。

> 把「安全紅線、任務不掉球、決策不重問、分級審查」做成一套裝進 Coding Agent 的工廠紀律。零第三方 Python 依賴、零個資入庫，原生支援 Claude Code、Codex、Antigravity 與 Grok CLI，可單獨使用，也可搭配 `tracking-task`（`tt`）。

> 🤖 **這份 README 給人看。詳細建置步驟與完整命令規格，請交給你的 AI Agent 讀 [`AGENT-README.md`](AGENT-README.md)。**

---

## 30 秒開始：把這 3 行貼給你的 Coding Agent

先 `git clone https://github.com/chemistrywow31/F-Team.git`，在該目錄開啟你的 Coding Agent，貼上：

```text
請讀這個 repo 根目錄的 AGENT-README.md，再照 skills/factory-setup-doctor/SKILL.md 的 Step 1 → 2 → 3 幫我安裝並健檢 F-Team（偵測到 tracking-task 就一起裝）。
可以自動修的先備份再修；會動到我既有設定檔的，先給我最小 diff，等我確認再改。
全部綠燈後跑 30 秒煙測，最後回報每項 PASS / WARN / FAIL，以及還需要我親手做的事。
```

這段提示詞直接指向 repo 裡的檔案，所以**還沒安裝任何全域 Skill 也能啟動**；裝完之後，同一份 Skill 就能用名稱 `factory-setup-doctor` 呼叫。

## 裝完之後怎麼起步：3 種模式一覽（不綁單一訂閱、不需先裝 Orca）

| 模式 | 需要什麼 | 怎麼運作 |
|---|---|---|
| **Mode A｜單一 Agent** | 任 1 種執行器（Claude Code / Codex / Antigravity / Grok CLI） | 本機 Hook + Skills + `f-task-sync` 跑完整 7 階段；另開唯讀終端跑 `ship-review` 獨立審查。 |
| **Mode B｜多執行器混搭** | 任 2 種以上執行器（免 Orca、免 Claude / Antigravity 訂閱） | 例如 Codex / Antigravity / Grok 開發，再由另一高階執行器跑 `f-ship-preflight` + `ship-review` 跨模型審查。 |
| **Mode C｜Orca 多 Bot 工廠** | Orca（從 `dispatcher` + `<project>-lead` 2 個 Bot 起步） | 依 [四柱 Bot 範本（單一職責／信任階梯／工作法／禁區）](templates/orca-bots/BOT-SOUL-TEMPLATE.md) 分離接單與開發，按需加 `architect` / `ui-director` / `sre`。 |

工作流、Skills、L1 安全閘門與獨立審查在四家執行器 **100% 功能對等**（缺原生生命週期 Hook 處由受管規則區塊補齊）——完整專案導入、7 階段模型分級與四執行器一行啟動指令見 [**`docs/GETTING-STARTED.md`**](docs/GETTING-STARTED.md)。

## 支援平台（macOS · Linux · Windows WSL2）

- **macOS / Linux**：原生支援。
- **Windows**：官方推薦且唯一支援完整工廠體驗的環境為 **WSL2（Ubuntu / Linux）**。請將 repo 與所有設定／狀態目錄（`~/.config/f-team`、`~/.local/...`）放在 **WSL2 原生 Linux 檔案系統（ext4，例如 `~/workspaces/...`）**，**嚴禁放在 `/mnt/c/...`**（避免 DrvFs `0777` 權限破壞 `0600` 檢查、`f-verify` 誤報與效能低落）；Coding Agent CLI 與開發工具（`git`、`python3`、`gh`、`ruff`、`gitleaks`）亦請直接安裝於 WSL2 內（repo 已透過 `.gitattributes` 鎖定 LF 換行）。
- **原生 Windows（PowerShell / CMD）與 Git Bash**：暫不支援完整工廠流程（因工具鏈依賴 POSIX `fcntl` 檔案鎖、`0600`/`os.fchmod` 權限檢查、Bash 與無副檔名執行檔、symlink 及 POSIX shell 安全守門）。完整說明見 [`docs/02-setup-0-to-1.md`](docs/02-setup-0-to-1.md)。

## 為什麼要這樣用

- **確定的事不花 Token**：語法、機密、合併驗真、清理這類有標準答案的檢查，全部交給本機工具，模型額度留給真正需要思考的地方。
- **紀律裝在 Hook，不靠 Agent 記性**：危險指令在執行前就被擋下；每次開工自動提醒看板與既有決策。
- **先查再做、先查再問**：動手前先看任務看板，發問前先查決策記憶，同一件事不會做兩次、也不會問你兩次。
- **力道跟著風險走**：變更依複雜度分成 C0–C3，決定要測多少、審多嚴；同一個版本審過且 CI 全綠就直接合併。
- **可公開、可重現**：repo 內不放任何個人路徑或機密；換一台機器，一條指令重建、一條指令驗證。

## 架構一覽

```mermaid
flowchart LR
    You["你（Owner）"] --> Agent["Coding Agent<br/>Claude Code · Codex · Antigravity · Grok CLI"]
    Agent --> Hooks["Harness Hook（自動觸發）<br/>安全紅線 · 防掉球提醒 · 40% 交接"]
    Hooks --> Rules["Pattern B 規則<br/>repo 內 AGENTS.md ｜ 本機指標檔"]
    Rules --> Flow["可自訂 3–8 站流水線<br/>預設軟體 7 站：dispatch → spec → dev → test → review → deploy → done"]
    Flow --> Gates["0-Token 閘門<br/>提交前檢查 → CI → 合併驗真 → 清理"]
    Flow -. 選配 .-> TT["tracking-task（tt）<br/>實況看板 · 背景感知 · 跨機 Hub"]
```

> **自訂 3–8 站動態流水線（[`pipeline-builder`](skills/pipeline-builder/SKILL.md)）**：預設 7 站僅為軟體 **Default Preset**，軟體變體與非軟體領域（內容影音、研究、營運）皆可透過 5 題訪談客製流程。
> - **啟動句範例**：對 Agent 說「`請照 pipeline-builder skill 替 <project> 設計自訂流水線`」即可開始 5 題訪談。
> - **寫入路徑**：獨立使用寫入 `~/.config/f-team/pipelines/<id>.json`；配對 `tt` 寫入 `~/.config/tt/pipelines.json`（Schema v1 熱更新）。
> - **範本入口（4 套）**：[`templates/pipelines/`](templates/pipelines/)（預設軟體 7 站＋內容創作 5 站、研究分析 4 站、AI 影音 8 站等非軟體範本）。

| 核心機制 | 它是什麼 | 你得到什麼 |
|---|---|---|
| **Harness** | 把規則、Hook、Skills 與 `f-*` 指令掛進各家 Coding Agent 的那一層。一條指令冪等安裝，一條指令唯讀健檢。 | 同一套紀律跨四種執行器；沒裝的執行器自動略過。 |
| **Pattern B** | 規則分兩層：repo 內只放可攜、零個資的 `AGENTS.md`；本機路徑與私有設定放在 Git 之外的指標檔。 | repo 可以放心開源或交給團隊，本機自動化照常運作。 |
| **多執行器安全 Hook** | 執行前的安全閘門（擋強推、直推主幹、讀機密檔、破壞工作樹），加上生命週期 Hook（開場提醒、Context 用到 40% 提醒交接）。只附加、先備份、不覆蓋你既有的設定。 | 不靠 Agent 自律，也不花 Token。 |
| **與 `tracking-task` 分工** | `F-Team` 管規則、安全與流程，可獨立運作；[`tracking-task`](https://github.com/chemistrywow31/tracking-task) 加上實況看板、背景感知與跨機 Hub。 | 先單裝就能用，需要時再並裝，兩邊不重複造輪子。 |

想看完整設計（五層防線、六角色分工、六大支柱、元件地圖、C0–C3 矩陣）：[`docs/01-architecture.md`](docs/01-architecture.md)。

## 你會用到的 Skills

對 Agent 說「用 `<skill 名稱>` ……」即可觸發；Claude Code 連結 Skill 目錄後也可以打 `/<skill 名稱>`。

| Skill | 什麼時候用 | 你要做的事 |
|---|---|---|
| [`memory-distill`](skills/memory-distill/SKILL.md) | 對話結束自動兩段式背景萃取、結案、交接，或整理長期決策時。 | Stage 1 0-Token 預篩（`Stop`/`SessionEnd`），有候選才由 Stage 2 於 `0700` 暫存目錄呼叫模型 CLI（預設偵測 `claude` `--tools ""`／`codex` `read-only`／`gemini` `plan`，出網與額度依後端；Grok-only 須自設 `FTEAM_DISTILL_LLM_CMD` 並自行限制工具）；機密專案或要零背景呼叫設 `FTEAM_BG_DISTILL=0`。衝突與紅線暫存待審（`f-memory-distill-bg conflicts`）。 |
| [`factory-setup-doctor`](skills/factory-setup-doctor/SKILL.md) | 第一次安裝、升級之後、或環境怪怪的時候。安裝 → 全套健檢與安全修復 → 30 秒煙測，一次跑完。 | 貼上面那 3 行；Agent 給你最小 diff 時回覆確認。 |
| [`task-loop`](skills/task-loop/SKILL.md) | 日常開發：做功能、修 Bug、出版。 | 說出需求；只有碰到紅線決策才會回來問你。 |
| [`ship-review`](skills/ship-review/SKILL.md) | PR 或本機分支要審查、要合併時。四種執行器走同一套流程，不需要 Claude 訂閱；先跑 0-Token 的 `f-ship-preflight` 釘住版本。 | 開一個新對話說「用 `ship-review` 審 PR 12」；保密或不可推送專案加 `--local-only`（限制預檢工具本身不連網、不呼叫 `gh`；非目標倉腳本 OS 沙盒，機密專案仍需外部唯讀與網路隔離）。 |
| [`product-discovery`](skills/product-discovery/SKILL.md) | 有新點子、要從零開一個產品。 | 給主題，審一頁機會簡報，決定做不做。 |
| [`grill-me`](skills/grill-me/SKILL.md) | 規格還模糊，想先被問清楚。 | 逐題回答（每題都附建議答案）。 |
| [`pipeline-builder`](skills/pipeline-builder/SKILL.md) | 軟體變體或非軟體流程（內容影音、研究、營運）自訂 3–8 站動態流水線（7 站僅為 Default Preset，4 套範本見 [`templates/pipelines/`](templates/pipelines/)）。 | 說「請照 `pipeline-builder` skill 替 `<project>` 設計自訂流水線」完成 5 題訪談，寫入 `~/.config/f-team/pipelines/<id>.json` 或配對 `~/.config/tt/pipelines.json`。 |

## 只有你能做的事

- **信任新 Hook**：Codex 首次啟動時核准；Grok 在專案內執行 `/hooks-trust`。
- **登入與自檢**：`gh auth login`；Claude Code 有狀況時跑 `claude doctor`。
- **確認 diff**：Agent 不會改寫你自己的設定檔，它會給最小 diff 等你點頭。
- **拍板紅線**：正式環境變更、不可逆操作、強推與直推主幹，一律等你明確核准。

## 文件導覽

| 想知道 | 看這裡 |
|---|---|
| 裝完之後怎麼開始（3 種模式、專案導入、7 階段矩陣、跨執行器對等） | [`docs/GETTING-STARTED.md`](docs/GETTING-STARTED.md) |
| 系統需求、從零安裝與 Windows（WSL2）指南 | [`docs/02-setup-0-to-1.md`](docs/02-setup-0-to-1.md) |
| 交給 Agent 的完整建置與操作入口 | [`AGENT-README.md`](AGENT-README.md) |
| 架構與設計理念 | [`docs/01-architecture.md`](docs/01-architecture.md) |
| 工作流（7 階段、決策、C0–C3、合併）與通用 Code Map 規範 | [`docs/03-workflows.md`](docs/03-workflows.md)、[`docs/CODEMAP-SPEC.md`](docs/CODEMAP-SPEC.md) |
| 搭配 `tracking-task` | [`docs/PAIRING-WITH-TRACKING-TASK.md`](docs/PAIRING-WITH-TRACKING-TASK.md) |
| 用一個範例專案走完全程 | [`docs/WALKTHROUGH-E2E.md`](docs/WALKTHROUGH-E2E.md) |
| 私有設定與跨機部署 | [`docs/04-private-overlay.md`](docs/04-private-overlay.md)、[`docs/05-sre-deployment-and-workstation.md`](docs/05-sre-deployment-and-workstation.md) |
| 貢獻、安全回報與授權 | [`CONTRIBUTING.md`](CONTRIBUTING.md)、[`SECURITY.md`](SECURITY.md)、[`LICENSE`](LICENSE)（MIT） |
