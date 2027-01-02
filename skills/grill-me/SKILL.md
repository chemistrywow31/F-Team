---
name: grill-me
description: 逐題拷問一份規格或需求，直到沿設計決策樹把每一支都解完；先查程式碼與 Decision Brain（f-decide match）避免重複打擾業主；每題附建議答案，查不到的以口語化、完整上下文決策卡對齊；最後把「/grill-me Q&A」寫進目標 spec 並改進內文。
argument-hint: <spec 路徑 | brief 路徑 | 需求描述>
---

# /grill-me

參數：`$ARGUMENTS`

核心原則：把任務的每個關鍵面向拷問到明確共識為止。沿設計決策樹依相依順序逐支解掉；**能從程式碼查到的自己查、能從 Decision Brain 查到的直接引用**，絕不重複問業主。

## 1. 找目標
- 參數是 spec 檔路徑 → 那就是目標 spec。
- 參數是 brief 或一段指示 → 先讀完 brief 與前置檔案；以 brief 指定的產出 spec 為目標，嚴守邊界（如不改程式、不 push）。
- 參數只是需求描述 → 在目前目錄新建 `spec-<短 slug>-<YYYYMMDD>.md`，開頭保留需求原文。
- 沒給參數 → 問一句「要拷問哪份 spec 或需求？」；無人可答時立即停下並回報缺參數。

## 2. 判斷模式
- **headless**：參數或 brief 明示「無人回答／自行回答／不要回問／不要等人」，或無互動提問管道可用。
- **互動**：其他情況。

## 3. 拷問迴圈（先查碼 + Decision-Before-Ask）
1. 讀目標 spec、相關程式與 `docs/CODEMAP.md`，列出設計決策樹（上游到下游）。
   - **先查再複述（零額外往返）**：先完成第 2 步查碼與 Decision Brain 0-Token 查詢，過濾掉可自行確認的題目，不在開問前另增等待確認輪次。
   - **隨 Q1 附白話複述**：**互動模式**在開出 Q1 開頭順帶以 2–3 句白話複述業主目標與根本問題（調查／除錯類分列**已觀察事實**與**候選假設**，並註明目前暫未修改任何程式碼），讓業主回覆 Q1 時一併糾偏；**headless 模式**將複述與關鍵假設寫入目標 spec 後直接往下解題。
2. 每題先執行兩次 0-Token 查詢：
   - **查程式碼／文件**：查得到就直接記錄答案與 `path:line`，不問人。
   - **查 Decision Brain**：依 [`skills/task-loop/SKILL.md`](../task-loop/SKILL.md#2-decision-before-ask-loop-0-token-decision-brain) §2 選庫——單機用 `f-decide match --project <project> --topic "<問題>"`，配對 `tt` 用 `tt-mem match "<問題>" --project <project> --json`（採用 `AUTO_DECIDE`／`DECIDE_AND_NOTIFY` 前必先過 §2 共用前置核對：檢查適用紅線、例外、安全 Hook 與人工核准，需核准即進第 3 步改問人）：
     - `AUTO_DECIDE`：通過前置核對後採用並用 1 行引用既定政策，不打擾業主。
     - `DECIDE_AND_NOTIFY`：通過前置核對後採用並在摘要中簡短告知業主。
     - `MUST_ASK` 或 `NO_MATCH_OR_CONFLICT`：進入第 3 步。
3. 必須由決策者拍板的題目：
   - **互動**：一次只問一題，採用 **口語化、完整上下文決策卡**（像真人同事 15 秒匯報，零裸內部 ID／Commit SHA／欄位代號／未解釋縮寫或裸路徑；完整標準與 Bad vs. Good 範例見 [`skills/task-loop/SKILL.md`](../task-loop/SKILL.md#2-decision-before-ask-loop-0-token-decision-brain)）：
     1. **這是哪件事（專案＋最初目標）**：一句口語喚起記憶。
     2. **目前做到哪、發生什麼事、對真實使用有什麼影響**：交代進度、卡點與對使用者／資料／速度／成本的具體影響。
     3. **現在要拍板什麼（一句直白問句）**：非開發者也聽得懂的核心選擇。
     4. **每個選項的真實後果（白話利弊對照＋推薦）**：寫清楚各選項會做什麼、好處與代價，並標明推薦與理由。
     5. **這次決定的生效範圍**：只適用本次任務、本專案，或沉澱成常駐原則（依 `task-loop` §2 選用對應庫寫入）。
   - **headless**：不提問、**絕不以問句結束該輪**。依既定預設與程式現況推導最合理答案，標記「假設」，收斂至 `Open Questions（OQ）` 供 Owner 裁定；不替 Owner 偷渡產品取捨或安全紅線。
4. 新答案展開新分支即往下追；所有高影響分支解完（或使用者喊停）即收尾（通常 3–10 題，不湊數）。

## 4. 寫回 spec（只改目標 spec，不改程式）
在目標 spec 加入（已有段落則續編題號）：

```markdown
## /grill-me Q&A

**Q1：<問題>**
- 答：<答案>
- 出處：`path:line` ｜ `f-decide` 政策引用 ｜ Owner 回覆
- 標記：已證實 ｜ 政策引用（AUTO_DECIDE） ｜ 假設（→ OQ-1） ｜ Owner 決定
- 已改進內文：§<節>（未改則省略）

## Open Questions（待 Owner 裁定）

**OQ-1：<題目>**
- 專案與最初目標：…
- 現況與真實影響：…
- 選項利弊與推薦：A（建議預設）… ／ B …
- 目前規格暫用：A（假設）
- 生效範圍：本次任務 ／ 本專案 ／ 常駐原則待確認（依 `task-loop` §2 選庫：`f-decide` 或 `tt-mem`）
```

- 每個定案同步更新 spec 內文並標註「已改進內文：§x」。
- 若 Owner 明確確認某決策可重用為常駐原則，依 [`task-loop`](../task-loop/SKILL.md#2-decision-before-ask-loop-0-token-decision-brain) §2 選庫先查再寫——單機用 `f-decide put`／`supersede`（中文補具體 `keywords`），配對用 `tt-mem put`／`supersede`（填 `when_trigger` 等結構化欄位）；寫入後一律以同庫回查驗證，不跨庫寫回或自動雙寫。
- 所有 `path:line` 出處必須實際讀檔確認過；不確定行號就只寫檔名。
- 明確區分**實證觀察**（實際讀碼、測試或資料佐證的已驗證事實）與**建議**（候選方案、推薦或推論），不可混寫為已證實結論。

## 5. 收尾
精簡回報：目標 spec 路徑、總題數、已證實／政策引用／假設／Owner 決定各幾題、以及 OQ 清單。
