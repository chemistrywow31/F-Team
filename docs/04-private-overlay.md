# 04 — Private Config Overlay Guide（私有設定與個人 Overlay 分離架構）

`F-Team` 是公開的開源基礎設施層。為了確保你既能享受公開社群更新、又絕對不會把個人機器路徑、內部專案代號、Webhook 金鑰或正式機維運腳本外洩到公開倉庫，強烈建議採用 **「公開基礎層 + 私有 Overlay 層」** 的雙層結構。

---

## 1. 雙層分離原則

| 層級 | 存放位置 | 是否公開 | 應放內容 | 絕不可放 |
|---|---|---|---|---|
| **Public Base** | `F-Team`（本倉庫） | 公開（MIT） | 通用 CLI（`bin/`）、跨執行器 Skills、Hook 範例、通用角色範本、工作流文件 | 任何個人路徑、真實帳號、私有專案名、Token、內網 IP、正式機腳本 |
| **Local Config** | `~/.config/f-team/config.env` | 僅本機（不入版控） | `FTEAM_PROTECTED_ROOTS`、`FTEAM_REPO_MAP`、`FTEAM_NOTIFY_CMD`、自訂 DB/Alert 路徑 | — |
| **Private Overlay** | 你自己的私有 Repo（如 `my-factory-private`） | **Private** | 個人化 Bot SOUL（含專屬專案清單）、正式機健康檢查與備份腳本、私有領域 Skills、部署紅線清冊 | 明文金鑰（金鑰仍放本機 `~/.config` 或 Secret Manager） |

---

## 2. 推薦的私有 Overlay 目錄結構

```text
my-factory-private/          # 獨立 Private Git Repo
├── active/                  # 進行中專案的 <=60 行契約檔（FTEAM_ACTIVE_DIR 指向此處）
│   ├── my-saas/
│   │   └── billing-v2.md
│   └── internal-api/
│       └── auth-refactor.md
├── souls/                   # 以 F-Team/templates/bot-souls/ 為底客製化的個人 Bot 角色
│   ├── assistant.md
│   ├── saas-lead.md
│   └── architect.md
├── ops/                     # 私有正式機巡檢、備份腳本（異常統一呼叫 f-notify send）
│   ├── healthcheck.sh
│   └── backup-db.sh
├── skills/                  # 僅限內部系統使用的私有 Skills（連結進 ~/.agents/skills/）
│   └── deploy-internal/
│       └── SKILL.md
└── bootstrap-private.sh     # 連結私有 skills 與寫入本機 ~/.config/f-team/config.env
```

---

## 3. 串接方式範例

### Step 1：把 `~/.config/f-team/config.env` 指向私有 Overlay
```bash
FTEAM_WORKSPACE_ROOT="$HOME/workspace"
FTEAM_PROTECTED_ROOTS="$HOME/workspace:$HOME/client-repos"
FTEAM_ACTIVE_DIR="$HOME/my-factory-private/active"
FTEAM_TASK_DB="$HOME/.local/share/f-team/tasks.sqlite3"
FTEAM_REPO_MAP="my-saas=my-org/my-saas,internal-api=my-org/internal-api"
FTEAM_ALERT_DIR="$HOME/my-factory-private/alerts"
FTEAM_NOTIFY_CMD="$HOME/my-factory-private/ops/send-alert.sh"
```

### Step 2：私有維運腳本統一呼叫 `f-notify`
所有私有巡檢或排程腳本不需重複寫冷卻去重與 Webhook 重試邏輯，直接呼叫 `f-notify send` 即可：
```bash
if ! curl -fsS --max-time 10 "https://api.my-private-app.example/health" >/dev/null; then
  f-notify send \
    --source "healthcheck" \
    --key "api-health" \
    --severity critical \
    --title "Production API healthcheck failed" \
    --body "GET /health timed out or returned non-2xx"
fi
```
恢復時加上 `--recovery`，自動清除冷卻計時並留存恢復紀錄：
```bash
f-notify send \
  --source "healthcheck" \
  --key "api-health" \
  --recovery \
  --title "Production API recovered" \
  --body "GET /health returned 200 OK"
```

### Step 3：安全同步上游 `F-Team` 更新
因為個人資訊全部落在 `~/.config/f-team/config.env` 與私有 Overlay，更新 `F-Team` 只需：
```bash
cd /path/to/F-Team
git pull --ff-only origin main
./install.sh --with-skills
```
不會產生任何合併衝突，也不會意外把私有檔案帶回公開倉庫。
