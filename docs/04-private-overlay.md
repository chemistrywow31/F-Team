# 04 — Private Config Overlay & Pattern B Separation Guide

`F-Team` 是完全公開、通用的開源基礎設施層。為了讓你同時享受上游更新、又絕對不把個人機器路徑、私有專案名單、Webhook 金鑰或正式機腳本外洩到公開倉庫，採用 **Pattern B 雙層規則 + 私有 Overlay 倉庫** 的三層結構。

---

## 1. 三層分離原則

| 層級 | 存放位置 | 是否公開 | 應放內容 | 絕不可放 |
|---|---|---|---|---|
| **Public Base** | `F-Team`（本倉庫）＋ 各專案可攜式 `AGENTS.md` | 公開（MIT） | 通用 CLI（`bin/`）、可攜式 Skills、Hook 範例、通用 6 角色範本（`templates/orca-bots/`）、Pattern B 範本、工作流文件 | 任何個人路徑、真實帳號、私有專案名、Token、內網 IP、正式機腳本 |
| **Machine-Local Outside Git** | `~/.config/f-team/{config.env, LOCAL-FACTORY-POINTER.md, webhook.env}` | 僅本機（絕不入 Git） | `FTEAM_PROTECTED_ROOTS`、`FTEAM_REPO_MAP`、本機路徑指標（軟連結進各 Runner 全域規則）、`chmod 0600` Webhook 金鑰 | 絕不可提交至任何 Git 倉庫 |
| **Private Overlay / Backup** | 你的**私有** Repo（如 `my-factory-private`） | **Private** | `WORKSTATION-SSOT.md`、`active/` 契約檔、客製化 Bot SOULs、零機密備份快照、私有領域 Skills | 明文金鑰、`.env`、`webhook.env`、`*.pem`、`*.key`、`*.sqlite3`（強制過 `gitleaks`） |

---

## 2. 推薦的私有 Overlay 目錄結構

```text
my-factory-private/                # 獨立 Private Git Repo（受 backup-workstation.sh + gitleaks 把關）
├── WORKSTATION-SSOT.md            # 以 F-Team/templates/workstation/WORKSTATION-SSOT.template.md 為底
├── MANUAL-SECRETS-CHECKLIST.md    # 零機密手動還原清單（僅記檔名與登入指令）
├── active/                        # 進行中專案的 <=60 行契約檔（FTEAM_ACTIVE_DIR 指向此處）
│   └── acme-shop/
│       └── refund-webhook.md
├── bots/                          # 以 F-Team/templates/orca-bots/ 為底客製化的個人 Bot SOULs
│   ├── dispatcher/SOUL.md
│   ├── architect/SOUL.md
│   ├── ui-director/SOUL.md
│   ├── acme-lead/SOUL.md
│   ├── helpdesk/SOUL.md
│   └── sre/SOUL.md
├── ops/                           # 私有正式機巡檢腳本（異常統一呼叫 f-notify send）
│   └── healthcheck.sh
└── snapshot/                      # backup-workstation.sh.example 產出的零機密設定快照
```

---

## 3. 串接方式範例

### Step 1：指向私有 Overlay 並掛載 Pattern B 全域規則
```bash
# ~/.config/f-team/config.env (chmod 0600)
FTEAM_WORKSPACE_ROOT="$HOME/workspaces"
FTEAM_PROTECTED_ROOTS="$HOME/repos"
FTEAM_TMP_DIR="$HOME/.cache/factory-tmp"
FTEAM_ACTIVE_DIR="$HOME/my-factory-private/active"
FTEAM_TASK_DB="$HOME/.local/share/f-team/tasks.sqlite3"
FTEAM_DECISION_DB="$HOME/.local/share/f-team/decisions.sqlite3"
FTEAM_REPO_MAP="acme-shop=your-org/acme-shop"
FTEAM_ALERT_DIR="$HOME/.local/share/f-team/alerts"
FTEAM_NOTIFY_CMD="orca orchestration send --to bot:dispatcher --type handoff --subject {subject} --body {body}"
```

```bash
# 將本機 Pattern B 指標軟連結至所有已安裝執行器並做唯讀驗證
f-bootstrap --with-skills --link-rules "$HOME/.config/f-team/LOCAL-FACTORY-POINTER.md" --verify
```

### Step 2：私有維運腳本統一呼叫 `f-notify`
所有私有巡檢腳本不需重複寫冷卻去重與重試邏輯，直接呼叫 `f-notify send` 即可：
```bash
if ! curl -fsS --max-time 10 "https://acme-shop.example.com/health" >/dev/null; then
  f-notify send \
    --source "healthcheck" \
    --key "acme-shop-health" \
    --severity critical \
    --title "Production API healthcheck failed" \
    --body "GET /health timed out or returned non-2xx"
fi
```
恢復時加上 `--recovery`，自動清除 30 分鐘冷卻計時並留存恢復紀錄：
```bash
f-notify send \
  --source "healthcheck" \
  --key "acme-shop-health" \
  --recovery \
  --title "Production API recovered" \
  --body "GET /health returned 200 OK"
```

### Step 3：安全同步上游 `F-Team` 更新與零機密備份
```bash
# 1. 拉取上游 F-Team 並冪等刷新軟連結與驗證
cd "$HOME/workspaces/F-Team"
git pull --ff-only origin main
f-bootstrap --with-skills --verify

# 2. 執行零機密私有備份（白名單 + 黑名單 + 強制 gitleaks 閘門）
backup-workstation.sh --dry-run
backup-workstation.sh
```

完整跨機 SRE Webhook 架構與 Anti-Rot 防腐化紀律，請參閱 [`docs/05-sre-deployment-and-workstation.md`](05-sre-deployment-and-workstation.md)。
