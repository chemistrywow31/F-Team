# End-to-End Walkthrough: `acme-shop`（7-Stage Pipeline 完整實戰演練）

本文件以虛構電商專案 **`acme-shop`** 為例，從業主的一句需求一路走到正式機驗真上線，完整展示 **7 階段流水線（`dispatch -> spec -> dev -> test -> review -> deploy -> done`）**、**Decision-Before-Ask**、**C3 高危雙審**、**Same-SHA 直接 Squash 合併**、**安全清理** 與 **Webhook 喚醒 0-Token SRE** 的真實指令與產物流。

> **虛構場景**：Owner 要求為 `acme-shop` 新增「金流 Webhook 驗簽自動退款」端點。因涉及金流與加密簽章驗證，複雜度自動定級為 **`C3`（高危）**，完整走過每一個品質與安全關卡。
> **雙倉提示**：主線展示 **`F-Team` 獨立運作**的真實指令；若已配對 [`tracking-task` (`tt`)](PAIRING-WITH-TRACKING-TASK.md)，各關鍵階段附有對應的 `tt-sync` / `tt-sre` / `tt-hub-webhook-pusher` 實況看板指令。

---

## Stage 1 — `dispatch`：業主下單 → `bot:dispatcher` 接單、建檔、路由（絕不寫碼）

**Owner 訊息給 `bot:dispatcher`**：
> 「幫 `acme-shop` 加上金流退款 Webhook，收到合法簽章的退款通知後自動更新訂單狀態並支援重試冪等，上線前先給我確認。」

**`bot:dispatcher` 執行（0 程式碼編輯、0 細部拆解）**：
```bash
# 1. 先查未完成任務防重複、防掉球
f-task-sync board acme-shop

# 2. 立即入帳（dispatch 階段，定級 C3）
f-task-sync add acme-shop "Implement verified refund webhook with idempotency" \
  --stage dispatch --complexity C3 --repo your-org/acme-shop --runner orca
# 輸出: {"ok": true, "id": "acme-shop-0501-a1b2c3", "project": "acme-shop", "state": "ready", "meta": {"complexity": "C3", "repo": "your-org/acme-shop", "harness": "orca", "stage": "dispatch"}}

# 3. 路由給專案指揮官（bot:dispatcher 職責到此為止，不拆工程子任務）
orca orchestration send --to bot:acme-lead --type handoff \
  --subject "acme-shop refund webhook (C3)" \
  --body "Task acme-shop-0501-a1b2c3 logged at dispatch; please own spec -> done and route C3 final gate to bot:architect + deploy to bot:sre."
```

> **業主隔天補一句「退款也要寄通知信」怎麼辦？** 這張任務還沒開工（`waiting` / `ready` / `todo`）且屬同一主題，所以**原地更新、不重複開單**：
> ```bash
> f-task-sync update acme-shop-0501-a1b2c3 --append-note "Owner: also send a notification email after a successful refund"
> # 省略 state = 保留目前狀態，不產生狀態轉換；用 f-task-sync show acme-shop-0501-a1b2c3 檢視累積備註
> ```
> 只有真正獨立的交付物才另外 `add`，並用 `--after acme-shop-0501-a1b2c3` 掛在這張之後自動接力。

> **配對 `tracking-task` (`tt`) 時**：將建檔改為 `tt-sync add acme-shop "Implement verified refund webhook with idempotency" --stage dispatch --complexity C3`，8-bit 實況看板（`http://127.0.0.1:8764`）會立刻在 Dispatch 工位亮起任務卡片；追加需求同樣優先用 `tt-sync update` 原地更新，而不是再 `tt-sync add` 一張。

---

## Stage 2 — `spec`：`bot:acme-lead` 讀地圖 → Decision Brain → `grill-me` → 凍結契約與切片

**`bot:acme-lead` 接棒並推進至 `spec`**：
```bash
f-task-sync update acme-shop-0501-a1b2c3 spec --runner claude --next "Read CODEMAP, check policies, run grill-me"
cat "$HOME/repos/acme-shop/docs/CODEMAP.md"
```

### 2.1 Decision-Before-Ask（先查 0-Token 政策庫，不無故打擾業主）
```bash
# 查詢 1：HMAC 簽章演算法是否有既定原則
f-decide match --project acme-shop --topic "webhook signature verification algorithm"
# 若已有常駐政策 -> OUTCOME: AUTO_DECIDE
# CITATION: Policy (*/architecture): Standardize webhook HMAC-SHA256 with constant-time compare
# -> Project-Lead 直接採用並在契約註記 1 行，不打擾業主！

# 查詢 2：退款重試是否允許部分退款（查無既定政策）
f-decide match --project acme-shop --topic "allow partial refund webhook or full refund only"
# 輸出 -> OUTCOME: NO_MATCH_OR_CONFLICT (附帶 5 要素決策卡草稿，送人前依 task-loop §2 展開為口語完整上下文)
```

**`bot:acme-lead` 透過 `grill-me` 只送出 1 張口語化、完整上下文決策卡（零裸內部 ID、零 Commit SHA、零行話）**：
> 1. **這是哪件事**：我們正在幫 `acme-shop` 補上自動退款通知處理，讓顧客申請退款時系統能自動完成入帳。
> 2. **現況與真實影響**：查過既有訂單結構，目前只記錄全額退款狀態；如果這版硬加部分退款，需要改動帳務分錄表，風險與測試量都會加倍。
> 3. **現在要拍板什麼**：這一版應該先只支援全額退款，還是連部分退款一起做？
> 4. **選項利弊與推薦**：方案 A — 先只做全額退款＋防重複入帳（推薦：風險小、上線快，部分退款拆下一版） vs. 方案 B — 一次做完部分退款（涵蓋情境較廣，但帳務表異動風險高、時程拉長）。
> 5. **生效範圍**：適用 `acme-shop` 本次功能；若同意「v1 先做最小安全閉環、延伸需求拆 v2」，回覆「同意並存規則」即可記成常駐原則（`f-decide put`）。

**Owner 回覆**：「同意全額退款先上，並存成規則。」

**`bot:acme-lead` 立刻沉澱常駐政策，並凍結 ≤60 行契約**：
```bash
f-decide put --scope acme-shop --category product --action AUTO_DECIDE \
  --title "Refund webhook v1 supports full refunds only" \
  --rule "Limit v1 refund flows to full-order idempotent refunds; defer partial refunds to a separate scoped spec." \
  --keywords "partial refund,full refund,refund scope"
```

凍結契約寫入 `$HOME/.local/share/f-team/active/acme-shop/refund-webhook.md`（≤60 行）：
```markdown
---
project: acme-shop
slug: refund-webhook
stage: spec
complexity: C3
task_id: "acme-shop-0501-a1b2c3"
owner_role: "Project-Lead"
updated_at: "2026-05-01 10:15"
---

# Goal
- Verify signed refund webhooks via HMAC-SHA256, apply idempotent full-order refund, and reject replay/invalid signatures.

# Scope Fence
- **In Scope**: signature middleware, idempotency key table/check, full-order refund handler, unit + replay tests.
- **Out of Scope**: partial refunds, UI dashboard changes.

# Invariants & Red Lines
- Constant-time signature verify; duplicate webhook event IDs return 200 no-op; never log secret keys or payloads with tokens.

# Ordered PR Slices
- [ ] PR-1 (`C1`): Pure signature verifier + idempotency store helper (pure logic separated from HTTP I/O)
- [ ] PR-2 (`C3`): DB migration + `/webhooks/refund` route + integration/replay tests + deploy handoff

# Decisions Locked
- 2026-05-01: HMAC-SHA256 constant-time compare (AUTO_DECIDE standing policy); v1 full-refund only (Owner approved & saved via f-decide put).
```

---

## Stage 3 — `dev`：隔離 Child Worktree 開發 + L1/L2 自動守門

`bot:acme-lead` 依循序垂直切片先執行 PR-1（合併清理後再從最新 `origin/main` 開 PR-2）；以下展示 PR-2（`C3`）在隔離工作樹的開發流程：

```bash
f-task-sync update acme-shop-0501-a1b2c3 dev --runner claude --next "Implement PR-2 in isolated child worktree"

# 在受管理的 $HOME/workspaces/ 建立隔離子工作樹（絕不在 $HOME/repos/ 頂層建目錄）
git -C "$HOME/repos/acme-shop" fetch origin main
git -C "$HOME/repos/acme-shop" worktree add \
  "$HOME/workspaces/acme-shop/feat-refund-webhook" -b feat/refund-webhook origin/main

cd "$HOME/workspaces/acme-shop/feat-refund-webhook"
# ... 實作完成後提交：.git/hooks/pre-commit 自動觸發 0-Token f-pre-commit（快速掃描 lint、語法與機密檔）
git add src/webhooks/refund.py migrations/004_refund_events.sql tests/test_refund_webhook.py docs/CODEMAP.md
git commit -m "feat(refund): add HMAC-verified idempotent refund webhook"
```

> **配對 `tracking-task` (`tt`) 時**：執行 `tt-sync update acme-shop-0501-a1b2c3 dev --runner claude --next "Implement PR-2 in isolated child worktree"`，搭配 `tt-hook-ping.sh` 心跳 Hook，看板角色會即時顯示正在編輯與跑指令。

---

## Stage 4 — `test`：L2 本地全檢 + C3 分級實測（誠實標註 `NOT_RUN`）

```bash
f-task-sync update acme-shop-0501-a1b2c3 test --next "Run L2 f-check + C3 security/idempotency tests"

# Stage 2 of L2: 一鍵全倉靜態檢查（0 Token）
f-check .

# L3 C3 必測：主流程 + 無效簽章拒絕 + 重放冪等 + 併發重複請求
pytest -v tests/test_refund_webhook.py
gitleaks detect --no-git --source . --redact

# 推送 feature branch（f-guard-safety.py 放行 feature branch，永遠阻擋 push main / --force）
git push -u origin feat/refund-webhook
gh pr create --title "feat(refund): verified idempotent refund webhook" --body "Implements PR-2 per active/acme-shop/refund-webhook.md. NOT_RUN: live gateway sandbox callback (verified via deterministic fixture)."
```

---

## Stage 5 — `review`：`ship-review`（`f-ship-preflight`）+ C3 `bot:architect` 終審 → Same-SHA 直接 Squash 合併與清理

```bash
HEAD_SHA="$(git rev-parse --short HEAD)"   # 例: 8f3c21a9
f-task-sync update acme-shop-0501-a1b2c3 review --pr 48 --sha "$HEAD_SHA" \
  --next "Run ship-review (f-ship-preflight, high) + bot:architect C3 final gate on SHA $HEAD_SHA"
```

1. **獨立 PR Review**：
   - 先跑 0-Token `f-ship-preflight --pr <N>` 釘住 `HEAD SHA` 與 CI 狀態，再以 [`ship-review`](../skills/ship-review/SKILL.md)（任何執行器）或 Claude Code `/ship` 審查（C3 對應推論深度 `high`）。
   - *(若是保密／不推送專案，強制改跑 `ship-review --local-only` 或本機唯讀 `/code-review`；若遇額度限制則切到 Codex / Antigravity / Grok 開獨立唯讀工作階段，絕不降級模型。)*
   - 產出結果：`VERDICT: SHIP`（`head SHA: 8f3c21a9`，`0 HIGH`，1 條非阻擋 `ADVISORY`）。
2. **C3 `bot:architect` 終審**：
   - `bot:architect` 核對同一顆 **`head SHA: 8f3c21a9`** 的 diff、遷移冪等性、測試證據與 `gitleaks` 輸出，給出 `VERDICT: SHIP`。
3. **GitHub Actions CI（L2 第 3 段）**：同一顆 `8f3c21a9` 綠燈。
4. **Same-SHA Approval & Direct Squash Merge Loop（自動閉環）**：
   ```bash
   # 同一個 head SHA 同時具備 Independent Review SHIP + Architect SHIP + CI 綠燈 -> 直接合併！
   gh pr merge 48 --squash --delete-branch
   MERGE_SHA="$(git -C "$HOME/repos/acme-shop" fetch origin main && git -C "$HOME/repos/acme-shop" rev-parse --short origin/main)"

   # L4 合併驗真 + Squash-Safe 清理工作樹與分支（永不執行 worktree prune / gc --prune）
   f-verify-merge "$HOME/repos/acme-shop" "$MERGE_SHA" --require-clean
   f-gc "$HOME/repos/acme-shop" --pr 48

   # 推進看板至 Stage 6（deploy）—— 注意：f-task-sync 只更新任務狀態，不會寫入 SRE Mailbox
   f-task-sync update acme-shop-0501-a1b2c3 deploy --sha "$MERGE_SHA" \
     --next "Handoff to bot:sre on <DEPLOY_HOST> for read-only preflight + Owner deploy approval"
   ```

---

## Stage 6 — `deploy`：寫入 SRE Mailbox → Webhook 喚醒 0-Token `bot:sre` → 唯讀 Preflight → `block` 等拍板 → 執行驗真

### 6.1 派發部署喚醒事件（Standalone vs. Paired 二選一）

**路徑 A — `F-Team` 獨立運作（使用內建 Mailbox 範本與推送器）**：
```bash
# 首次初始化 SQLite mailbox 表（冪等；缺少 DB 時 pusher 會明確回報非零錯誤，絕不靜默吞掉）
python3 "$HOME/workspaces/F-Team/templates/sre-webhook/sre-mailbox-enqueue.py.example" --init-db

# 1. 寫入脫敏部署事件（內建 Layer-2 Hub 紅線守衛：拒寫保密專案或機密片段）
python3 "$HOME/workspaces/F-Team/templates/sre-webhook/sre-mailbox-enqueue.py.example" \
  --project acme-shop --kind deploy --target-role sre \
  --task-id acme-shop-0501-a1b2c3 \
  --subject "Deploy verified merge_sha ${MERGE_SHA}" \
  --payload-json "{\"merge_sha\":\"${MERGE_SHA}\",\"host\":\"<DEPLOY_HOST>\"}"

# 2. Control Host 出站推送（?mode=ro 唯讀讀表 + Layer-1 紅線 + 精確去重整批送出 + chmod 0600 HMAC-SHA256）
python3 "$HOME/.local/bin/sre-webhook-pusher.py"
```

> **路徑 B — 配對 `tracking-task` (`tt`) 時（免手接 SQLite 寫入器）**：
> ```bash
> tt-sre dispatch acme-shop "Deploy verified refund webhook to <DEPLOY_HOST>" \
>   --task-id acme-shop-0501-a1b2c3 --sha "$MERGE_SHA"
> # 由背景常駐的 tt-hub-webhook-pusher 自動讀取共享 Mailbox 並推送簽章 Webhook 喚醒 bot:sre
> ```

### 6.2 `<DEPLOY_HOST>` 的 `bot:sre` 事件喚醒（平時 0 Token）
1. **回寫 `start`**：確認喚醒，目標 `acme-shop` @ `MERGE_SHA`。
2. **執行 100% 唯讀 Preflight**（檢查目標 commit 存在、磁碟空間充足、資料庫備份新鮮、migration dry-run 通過、rollback 腳本就緒），回寫 **`update`** 心跳。
3. **命中 `security_redline`（正式機高危變更）** → 回寫 **`block`** 並送出 1 張 **口語化、完整上下文決策卡**：
   > 1. **這是哪件事**：`acme-shop` 的自動退款功能已完成審查並合併，準備上線讓顧客退款可自動入帳。
   > 2. **現況與真實影響**：正式機唯讀部署前檢查已通過（備份與回滾方案皆就緒）；上線重載服務時，線上結帳會有約 3 秒的短暫重連窗口。
   > 3. **現在要拍板什麼**：現在核准套用資料庫遷移並上線，還是延後到離峰時段？
   > 4. **選項利弊與推薦**：現在部署（推薦：立刻啟用自動退款且回滾就緒，代價是約 3 秒重連） vs. 延後離峰（避開當下重連，但自動退款延後生效）。
   > 5. **生效範圍**：僅適用本次上線；正式機異動依安全紅線永遠維持人工核准（`MUST_ASK`）。
4. **Owner 拍板核准**：「核准部署。」
5. **`bot:sre` 執行與線上驗真**：拉取精確的 `MERGE_SHA`、套用遷移、重載服務、呼叫 `GET https://acme-shop.example.com/health` 確認 `200 OK` 且 5 分鐘錯誤率 `0.0%`。

---

## Stage 7 — `done`：SRE 回寫驗真證據 → 結案 → 立刻銜接下一顆切片

```bash
# bot:sre 回寫 done（附帶已部署 SHA 與 healthcheck 證據）並回到 0-Token 休眠
# Control Host 同步看板結案：
f-task-sync update acme-shop-0501-a1b2c3 done --sha "$MERGE_SHA" \
  --note "Deployed on <DEPLOY_HOST> @ $MERGE_SHA; GET /health 200 OK, 0.0% 5m error rate"

# 驗證剩餘看板並立即推進下一筆排程任務
f-task-sync board acme-shop
```

> **配對 `tracking-task` (`tt`) 時**：`bot:sre` 執行 `tt-sre done acme-shop-0501-a1b2c3 --project acme-shop --sha "$MERGE_SHA" --host "<DEPLOY_HOST>" --healthcheck "GET /health 200 OK, 0.0% 5m error rate"`，8-bit 實況看板立即切到 `done` 並記錄部署證據。

整趟流程結束時：
- 受保護母目錄 `$HOME/repos/` 零污染、隔離 worktree 與合併分支已由 `f-gc` 清空。
- Owner 全程只介入了 **2 張口語化、完整上下文決策卡**（產品邊界 1 次 + 正式機上線紅線 1 次），其中產品邊界已沉澱進 `f-decide`，下次同類問題直接 0-Token `AUTO_DECIDE`。
