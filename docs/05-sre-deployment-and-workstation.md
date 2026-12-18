# 05 — Event-Driven SRE Deployment & Reproducible Workstation Blueprint

本文件深入說明個人軟體工廠的最後兩根支柱：
- **Pillar 5**：跨機事件驅動 SRE 部署與喚醒架構（自架優先、0-Token 休眠、3 層機密紅線、Preflight 門檻）。
- **Pillar 6**：可重現工作站藍圖、零機密重建清單、零機密私有備份與 **Anti-Rot 防腐化紀律**。

---

## Part 1 — 跨機事件驅動 SRE 部署與喚醒模式（Self-Hosted First）

為了在不依賴雲端 SaaS 佇列、且不讓維運 Bot 24 小時輪詢燒光 Token 的前提下自動化部署與健檢，建議採用 **Control Host → Outbound HTTPS Webhook → Deployment Host SRE** 的事件驅動拓樸：

```mermaid
flowchart LR
    PL["Control Host<br/>Project-Lead / f-task-sync"] -->|write deploy event| MB["Durable Mailbox SQLite<br/>(Layer 2 Hub Guard)"]
    MB -->|"read-only URI (?mode=ro)"| PUSH["Outbound Webhook Pusher<br/>Dedup + Coalesce (15s)<br/>chmod 0600 webhook.env<br/>(Layer 1 Egress Guard)"]
    PUSH -->|"HTTPS POST + HMAC-SHA256"| ING["<DEPLOY_HOST> Ingestor<br/>Signature Verify<br/>(Layer 3 Ingress Guard)"]
    ING -->|wake on event| SRE["bot:SRE (0-Token Idle)"]
    SRE -->|read-only check| OK["Auto-Complete -> done"]
    SRE -->|high-risk mutation| PRE["Read-Only Preflight -> block<br/>4-Line Decision Card"]
    PRE -->|Owner approves| EXEC["Deploy Verified SHA + Healthcheck -> done"]
```

### 1. Control Host 出站 HTTPS Webhook Pusher
完整零依賴參考實作見 [`templates/sre-webhook/sre-webhook-pusher.py.example`](../templates/sre-webhook/sre-webhook-pusher.py.example) 與 [`templates/sre-webhook/webhook.env.example`](../templates/sre-webhook/webhook.env.example)：
1. **唯讀資料庫存取**：Pusher 永遠以 `sqlite3.connect("file:<path>?mode=ro", uri=True)` 開啟 Durable Mailbox，絕不與主流程競爭寫鎖或意外修改業務資料。
2. **去重與合併視窗（Dedup + Coalescing）**：依事件內容雜湊去重，並在 `SRE_COALESCE_SECONDS`（預設 15 秒）內把連續突發事件合併成單一喚醒批次，避免喚醒風暴。
3. **外部機密設定權限強制檢查**：Webhook URL 與 HMAC-SHA256 金鑰存放於 Git 之外的 `~/.config/f-team/webhook.env`；Pusher 啟動時與 `f-verify` 都會檢查檔案權限必須為 **`chmod 0600`**，權限過寬直接拒跑。

### 2. Deployment Host 0-Token Idle SRE 與權限分級
對應角色範本見 [`templates/orca-bots/sre/SOUL.md`](../templates/orca-bots/sre/SOUL.md)：
- **0-Token 待機**：平時不輪詢 LLM，僅由通過驗簽的 Webhook 事件（或 Owner 主動點名）喚醒。
- **唯讀健檢自動結案**：`/health` 巡檢、磁碟／記憶體檢查、憑證到期日、備份狀態檢查自動執行並回寫 `done`（異常才走 `f-notify send` 30 分鐘去重告警）。
- **高危正式機變更四步鐵律**：任何正式機部署、服務重啟、DB Migration、設定／密鑰切換或回滾，**必跑唯讀 Preflight → 回寫 `block` 並送出 4 行白話決策卡等待業主明確核准 → 收到核准後才執行精確 `merge_sha` → 執行線上健檢並回寫 `done`**。

### 3. 標準 SRE 進度回寫協議
完整 Payload 範例見 [`templates/sre-webhook/sre-progress-payload.example.json`](../templates/sre-webhook/sre-progress-payload.example.json)：

| 狀態 | 觸發時機 | 必填證據欄位 |
|---|---|---|
| `start` | 收到合法 Webhook 喚醒瞬間 | `project`, `task_id`, `host`, `target_sha` |
| `update` | 長時間前置檢查或滾動更新心跳 | `summary`（進度摘要，絕不含機密） |
| `block` | 唯讀 Preflight 完成，等待業主核准高危變更 | `preflight` 檢核結果 + 4 行白話 `decision_card` |
| `done` | 健檢或部署完成並驗真 | `deployed_sha`, `healthcheck`（HTTP 狀態碼、錯誤率） |

### 4. 三層保密／機密紅線防護（3-Layer Redline Enforcement）
任何機密金鑰或標記為「保密／不可外流」的專案，在跨機路徑上受到三道獨立閘門同時阻擋：

| 防線層級 | 位置 | 攔截內容與動作 |
|---|---|---|
| **Layer 1 — Sender / Pusher** | Control Host 出站前（`check_redline()`） | 攔截 `SRE_CONFIDENTIAL_REPOS` 清單專案、私鑰標頭、PAT / `sk-` / `AKIA`、`.env` 賦值與自訂 `SRE_REDLINE_DENY_PATTERNS`；直接丟棄並記錄脫敏告警，**0 Byte 出網** |
| **Layer 2 — Hub / Mailbox** | Control Host 寫入 Mailbox / `f-notify` 前 | 禁止將原始 `.env`、私鑰或保密專案 diff 寫入跨機共享佇列；`f-guard-safety.py` 與 `f-pre-commit` 同步在本機攔截讀取與提交 |
| **Layer 3 — Ingestor / Receiver** | `<DEPLOY_HOST>` 驗簽收件端與 `bot:SRE` | 驗證 HMAC-SHA256 簽章與時間戳防重放（±5 分鐘）；重跑同一套保密／機密正規檢查，拒絕任何不合規 Payload 進入 SRE 上下文 |

---

## Part 2 — 可重現工作站藍圖與 Anti-Rot 防腐化紀律

換新電腦或系統重灌時，整個個人軟體工廠應能在 30 分鐘內從零重建，同時**絕不把任何機密存進 Git 備份**。對應範本全部收錄在 [`templates/workstation/`](../templates/workstation/)：

### 1. 四件套可重現結構
1. **Workstation Architecture & Rebuild SSOT**（[`templates/workstation/WORKSTATION-SSOT.template.md`](../templates/workstation/WORKSTATION-SSOT.template.md)）：
   - 存放於你的**私有**工作站備份倉（絕不入公開倉），記錄主機拓樸、目錄樹、已裝 Runner 與 Pattern B 軟連結、`launchd`/`cron` 排程、Bot 名單與裸機重建步驟。**零機密**。
2. **Idempotent Bootstrap + 100% Read-Only Verify**（`bin/f-bootstrap` + `bin/f-verify`）：
   - `f-bootstrap --dry-run` 預覽變更；`f-bootstrap --with-skills --init-decisions --link-rules ... --verify` 冪等套用。
   - `f-verify --json` 嚴格唯讀（零寫檔、SQLite `?mode=ro`），重建完成唯一驗收標準為 **`0 FAIL`**。
3. **Zero-Secret Manual Checklist**（[`templates/workstation/MANUAL-SECRETS-CHECKLIST.md`](../templates/workstation/MANUAL-SECRETS-CHECKLIST.md)）：
   - 明確列出需從密碼管理器手動還原的 `chmod 0600` 檔案（SSH key、`config.env`、`webhook.env`、各專案 `.env`）與互動登入指令（`orca`、`gh auth login`、各 AI Runner 登入），清單本身不存任何真實值。
4. **Zero-Secret Private Backup**（[`templates/workstation/backup-workstation.sh.example`](../templates/workstation/backup-workstation.sh.example)）：
   - 採用 **顯式白名單（Whitelist）** + **確定性機密黑名單（Denylist：排除 `.env`、`webhook.env`、`config.env`、`*.pem`、`*.key`、`auth.json`、`*.sqlite3`）** + **強制 `gitleaks detect` 閘門**，通過 0 發現後才允許提交至私有備份倉。

### 2. Anti-Rot Discipline（防腐化鐵律）
工具鏈最常壞掉的原因不是初版沒寫好，而是幾個月後隨手改了一個排程、Hook 或 Bot 路由卻忘了同步文件與重建腳本。

**硬性規範**：凡是修改以下任一項目，**必須在同一個任務內**同步更新 `WORKSTATION-SSOT.md` + `bootstrap` + `verify` + 零機密備份腳本，並實跑 `f-verify` 確認 **`0 FAIL`** 才算結案：
1. 背景排程或常駐服務（`launchd` plist / `cron` / `systemd` timer）
2. 共用安全 Hook 或 `f-*` CLI 工具
3. 各執行器的 MCP 掛載或 Pattern B 全域規則軟連結
4. 非機密工廠設定（`config.env` 結構、Pipeline Blueprint JSON）
5. 受保護專案母目錄清單（`FTEAM_PROTECTED_ROOTS`）
6. Orca Bot 角色名單或跨專案路由規則
