# 06 — Harness Hooks: Inventory, Auto-Install & Doctor（各執行器 Hook 盤點、自動安裝與體檢）

工廠的幾個核心機制（安全紅線、受保護母目錄、防掉球提醒、決策記憶、40% Context 交接、任務心跳）都靠各執行器的「Hook 類設定」才會自動發生。新機器預設沒有這些設定，所以 `F-Team` 用 **`f-hooks`** 一次裝好並可隨時體檢：

```bash
f-bootstrap --with-skills --init-pointer --init-decisions --verify   # 首次安裝：預設就會跑 f-hooks install
f-hooks install            # 之後任何時候重跑（冪等；第二次執行不改任何檔案）
f-hooks verify             # 只檢查 Hook 類設定（唯讀）
f-verify                   # 全機體檢（已內含 f-hooks verify 的所有項目）
f-hooks status             # 各執行器最後一次真的觸發 Hook 的時間
f-hooks uninstall          # 只移除 F-Team 自己裝的項目
```

---

## 1. 合併保證（Merge Guarantees）

`f-hooks install` 對你既有的設定檔只做「附加式合併」：

| 保證 | 做法 |
|---|---|
| **不覆蓋** | 既有的 key、Hook、規則文字全部保留；F-Team 項目只 append 在各事件清單最後（不重排，Codex 的信任狀態以索引記錄） |
| **先備份** | 任何既有檔案被改動前，先寫 `<檔名>.f-team.bak-<時間戳>`；沒有變更就不寫檔也不產生備份 |
| **冪等** | 以指令字串辨識自己的項目（不在你的 JSON 裡塞標記欄位）；重跑結果位元組完全相同 |
| **壞檔不碰** | 既有檔案不是合法 JSON 或結構不符時，回報 `[FAIL]` 並原封不動，結束碼 `1` |
| **保留屬性** | 沿用原檔權限；透過軟連結寫入時保留軟連結本身 |
| **不改寫 TOML** | Grok `config.toml` 只在你沒有 `[permission]` 表時於檔尾附加；已有就標 `[manual]` 由你自行合併 |
| **`--dry-run`** | 只列出將做的事，完全不寫檔 |

規則檔（`CLAUDE.md` / `AGENTS.md` / `GEMINI.md`）：不存在就建立；已是你自己的一般檔案就在檔尾插入一段有標記的受管區塊（`F-TEAM:GUARDRAILS`，可重複更新、區塊外文字不動）；指向 F-Team 指標檔的軟連結就更新指標檔；指向其他檔案的軟連結一律不改，改為提示 `[manual]` 並由體檢標 `WARN`。

---

## 2. Hook 類機制完整盤點（Mechanism × Harness）

圖例：**Native** = 執行器原生生命週期 Hook 自動執行；**Rule** = 以全域規則檔的受管區塊作為等效護欄（執行器沒有對應 Hook 或無法取得所需訊號時）。

| # | 機制 | Claude Code | Codex | Antigravity / Gemini | Grok CLI | 自動安裝 | 體檢項目 |
|---|---|---|---|---|---|---|---|
| 1 | **L1 安全紅線**（強推、直推主幹、`worktree prune`、`gc --prune`、`curl\|sh`、讀機密檔） | Native `PreToolUse` | Native `PreToolUse` + execpolicy 規則檔 | Native `PreToolUse`（具名群組） | Native `PreToolUse`（drop-in）+ `[permission]` 規則 | `f-hooks install` | `hooks_<runner>`、`hook_exec_<runner>`、`safety_guard_smoke`、`codex_rules`、`grok_permissions` |
| 2 | **受保護母目錄寫入攔截**（`FTEAM_PROTECTED_ROOTS`） | 同 #1 Hook | 同 #1 Hook | 同 #1 Hook | 同 #1 Hook | `f-hooks install` + `config.env` 預設 `$HOME/repos` | `config_env`、`protected_roots_hygiene`、`hook_exec_<runner>` |
| 3 | **開場防掉球提醒**（看板、立即登記、`--after` 串接、同主題原地更新） | Native `SessionStart` 注入 | Native `SessionStart` 注入 | Rule（`PreInvocation` 只送心跳） | Native `SessionStart` 注入 | `f-hooks install` | `hook_exec_<runner>`、`guardrails_<runner>` |
| 4 | **共同決策記憶：先查再問**（`f-decide match` / `tt-mem match`） | Native `SessionStart` 注入 + Rule | Native `SessionStart` 注入 + Rule | Rule | Native `SessionStart` 注入 + Rule | `f-hooks install`、`f-bootstrap --init-decisions` | `guardrails_<runner>`、`decision_db_ro`、`hub_mcp`（選配） |
| 5 | **Context 40% 交接提醒** | Native `UserPromptSubmit` + `PostToolUse`（讀對話紀錄用量） | Native 事件已接線；可讀 rollout 的 `token_count` 與回報的視窗大小，Hook 輸入未帶對話紀錄路徑時退回 Rule | Rule | Native 事件已接線；讀不到用量時退回 Rule | `f-hooks install` | `hooks_<runner>`、`guardrails_<runner>` |
| 6 | **任務心跳／自動觸發 `tt-`**（轉送 `tt-hook-ping`，供實況看板與 `tt-sense`） | Native `SessionStart` / `PostToolUse` / `Stop` | Native 同左 | Native `PreInvocation` / `PostToolUse` / `Stop` | Native 同 Claude | `f-hooks install`（偵測到已另外掛 `tt-hook-ping` 時自動不重複轉送） | `hook_activity`、`f-hooks status` |
| 7 | **全域規則掛載**（Pattern B 指標檔 + 受管護欄區塊） | `~/.claude/CLAUDE.md` | `~/.codex/AGENTS.md` | `~/.gemini/config/GEMINI.md`、`~/.gemini/GEMINI.md` | `~/.grok/AGENTS.md` | `f-bootstrap --init-pointer`、`f-hooks install` | `guardrails_<runner>` |
| 8 | **可攜式 Skills**（`factory-setup-doctor`、`memory-distill`、`task-loop` 等） | `~/.claude/skills/` | `~/.codex/skills/` | `~/.agents/skills/` | `~/.grok/skills/` | `f-bootstrap --with-skills [--with-<runner>]` | `portable_skills` |
| 9 | **L2 `pre-commit`**（Git Hook，逐倉） | 與執行器無關 | 同左 | 同左 | 同左 | `f-new-project` 自動；既有倉 `f-hooks install --repo <path>` | `f-hooks verify --repo <path>` → `git_pre_commit` |
| 10 | **共享 Hub MCP**（選配；`tt mcp`） | `claude mcp add` | `codex mcp add` | 依 `tracking-task/examples/hub-mcp-client-configs.json` | 同左 | 不自動安裝（需先裝 `tracking-task`；CLI 功能等價） | `hub_mcp`（未裝為 `SKIP`） |
| 11 | **背景排程**（`f-task-sync reconcile`、暫存清理；配對時 `tt-sense`） | 與執行器無關 | 同左 | 同左 | 同左 | 不自動安裝（系統服務需你明確同意；見 `templates/schedules/`） | 手動；變更後重跑 `f-verify` |
| 12 | **Orca Bot `SOUL.md`**（6 角色規則） | Orca | Orca | Orca | Orca | [`AGENT-README.md`](../AGENT-README.md) §7 的安全複製迴圈 | `orca_bots` |

> **Orca worker 與其他通用 harness**：Orca 派出的 worker 就是上述 CLI 之一，會直接沿用該執行器的全域 Hook 與規則檔，不需另外設定。完全沒有 Hook 能力的 harness，請讓它讀取 `templates/pattern-b/RUNNER-GUARDRAILS.md`（即受管區塊的內容）作為等效護欄。

### 各執行器實際寫入的檔案

| 執行器 | Hook 設定 | 規則檔 | 宣告式政策 |
|---|---|---|---|
| Claude Code | `~/.claude/settings.json`（`hooks.*`） | `~/.claude/CLAUDE.md` | — |
| Codex | `~/.codex/hooks.json`（`hooks.*`） | `~/.codex/AGENTS.md` | `~/.codex/rules/f-team-safety.rules` |
| Antigravity / Gemini | `~/.gemini/config/hooks.json`（具名群組 `f-team-safety-guard`、`f-team-lifecycle`） | `~/.gemini/config/GEMINI.md`、`~/.gemini/GEMINI.md` | — |
| Grok CLI | `~/.grok/hooks/f-team-safety-guard.json`、`~/.grok/hooks/f-team-lifecycle.json` | `~/.grok/AGENTS.md` | `~/.grok/config.toml` `[permission]` |

Hook 指令一律寫成 `<prefix>/bin/...` 的絕對路徑（依你實際的 `--prefix`）。

---

## 3. 生命週期 Hook 做了什麼（`f-hook-lifecycle`）

| 事件 | 行為 |
|---|---|
| `session-start` | 注入工廠護欄提醒：本專案未結任務（唯讀查詢，不存在就不建立）、同主題原地更新規則、先查決策記憶、40% 交接、受保護母目錄；若有待審決策衝突或背景 worker 連續失敗 ≥ 2 次，附加 1–2 行提醒；並轉送心跳 |
| `user-prompt` / `post-tool` | 讀對話紀錄的實際用量；達 `FTEAM_HANDOFF_PCT`（預設 40）時提醒交接，每跨 10% 再提醒一次 |
| `stop` | 轉送心跳，並以冷卻去抖（`FTEAM_DISTILL_STOP_COOLDOWN_SEC`，預設 120 秒）+ offset/指紋檢查點執行 Stage 1 0-token 記憶預篩 |
| `session-end` | Claude Code 原生接線：略過 `Stop` 冷卻立即掃描尚未記錄檢查點的新回合，有候選才入佇列並背景啟動 `f-memory-distill-bg drain` |

- 永遠以結束碼 `0` 結束、不會擋住執行器；遇到壞輸入一律靜默略過。
- **防遞迴紅線**：入口最頂端先檢查 `FTEAM_DISTILL_IN_PROGRESS=1`，若成立立即靜默 `exit 0`（0 輸出、0 寫檔、0 子程序）；Stage 2 啟動任何 LLM CLI 或決策庫子程序皆強制注入 `FTEAM_DISTILL_IN_PROGRESS=1` 與 `FTEAM_DISTILL_SOURCE=f-memory-distill-bg`。
- **兩段式背景記憶萃取**：預設啟用；若希望完全零背景模型呼叫或處理機密專案，設 `FTEAM_BG_DISTILL=0` 即可關閉。Stage 1 為 0-Token 預篩，零候選時直接靜默退出（不建佇列、不開 worker）；≥1 候選才寫入 `${XDG_CONFIG_HOME:-~/.config}/f-team/pending-distill.jsonl`（`0600`）並以 detached 啟動 `f-memory-distill-bg drain`（單實例 `fcntl.flock`、Stage 2 子程序於空白 `0700` 暫存工作目錄呼叫模型 CLI，各後端實際限制為 `claude` `--tools ""`、`codex` `--sandbox read-only`、`gemini` `--approval-mode plan`，預設偵測順序 `claude,codex,gemini`——是否出網與耗用額度取決於該模型後端，**Grok-only 用戶需自行設定 `FTEAM_DISTILL_LLM_CMD` 並於自訂命令內自行限制工具權限**；失敗指數退避保留佇列、輸出安全閘門、衝突與 `security_redline` 永不自動 `supersede` 而暫存於 `pending-conflicts.jsonl`，亦支援 `FTEAM_DECIDE_FLAVOR=auto|f-decide|tt-mem`）。健康狀態顯示於 `f-hooks status` 與 `f-verify` 的 `bg_distill` 項目，並可用 `f-memory-distill-bg status` / `f-memory-distill-bg conflicts` 檢視。
- 視窗大小依序決定：`FTEAM_CONTEXT_WINDOW`（全域覆寫）→ 執行器回報值（Codex 會回報）→ `FTEAM_MODEL_WINDOWS`（依模型，例：`"my-model-*=1m"`，只有 `*` 是萬用字元）→ 模型名稱帶 `[1m]` 標記 → 預設 `200000`；同一個工作階段只要曾超過該視窗（目前用量、先前紀錄或壓縮前用量），之後一律視為 `1000000`。
- Claude 格式的對話紀錄不會記錄視窗大小，所以**未設定**的 1M 工作階段在用量超過 20 萬前仍以 20 萬計算；這時提醒會寫明 `of an assumed 200,000-token window` 並附上可貼進 `config.env` 的 `FTEAM_MODEL_WINDOWS` 設定。
- 暫時停用：`touch ~/.config/f-team/DISABLED_LIFECYCLE_HOOKS`（安全閘門另有 `DISABLED_SAFETY_GUARD`）。

---

## 4. 需要你親手做的事

| 項目 | 原因 | 做法 |
|---|---|---|
| **Codex 信任新 Hook** | Codex 首次啟動會要求確認新加入的 Hook | 啟動 Codex 後依提示核准 |
| **Grok 資料夾信任** | Grok 的全域 Hook 在資料夾受信任後才執行 | 在專案內執行 `/hooks-trust` |
| **確認真的有觸發** | 「已接線」不等於「執行器已啟用」 | 開一個工作階段後執行 `f-hooks status`（或 `f-verify` 的 `hook_activity`） |
| **既有 `[permission]` 或自訂規則檔** | 不改寫你的 TOML／非 F-Team 管理的檔案 | 依 `[manual]` 提示自行合併 |
| **之後才裝 `tt` 自己的心跳 Hook** | 兩邊都送會重複回報；體檢以 `WARN`（heartbeat is sent twice）提醒 | 重跑 `f-hooks install`（自動停止轉送；Grok 會檢查 `~/.grok/hooks/` 下所有 `*.json`，與檔名無關） |
| **全域規則檔是指向他處的符號連結** | `F-Team` 不會改寫不屬於它管理的檔案；體檢 `guardrails_<runner>` 以 `WARN` 提醒 | 把 `templates/pattern-b/RUNNER-GUARDRAILS.md` 的護欄區塊親手貼進該檔，或用 `f-hooks install --pointer <file>` 指定你自己的指標檔 |
| **舊版 `~/.grok/hooks.json`** | Grok 不讀這個檔（全域 Hook 在 `~/.grok/hooks/*.json`） | 重跑 `f-hooks install` 後刪除舊檔 |

---

## 5. 驗證方式

```bash
f-hooks verify --strict        # WARN 也視為失敗
f-verify --strict --json       # 全機；summary.fail == 0 且 summary.warn == 0
python3 -m unittest discover -s tests -p 'test_blank_home_e2e.py' -v   # 空白 HOME 端到端
```

體檢出現 `WARN` / `FAIL` 時，照 [`factory-setup-doctor`](../skills/factory-setup-doctor/SKILL.md) Skill 的修復決策樹處理（可自動修的先備份再修；會動到你既有檔案的先給最小 diff 等你確認；修完重跑直到全綠）。

`hook_exec_<runner>` 會把**已安裝設定檔裡的指令**原樣交給 shell 執行（唯讀模式）：安全閘門必須擋下強推並放行一般指令，生命週期 Hook 必須回傳符合該執行器格式的輸出。

### 交接時整理長期記憶

每次對話首次達到交接門檻（預設 40%）時，原本的提醒會帶上 `memory-distill`。後續用量級距不再重複這句，`Stop` 也不輸出。設 `FTEAM_MEMORY_DISTILL_NUDGE=0` 可關閉這句提示。結案時由 [task-loop](../skills/task-loop/SKILL.md) 引導人工檢查。
