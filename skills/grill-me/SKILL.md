---
name: grill-me
description: 逐題拷問一份規格或需求，直到沿設計決策樹把每一支都解完；先查程式碼與 Decision Brain（f-decide match）避免重複打擾業主；每題附建議答案，查不到的以 4 行白話決策卡對齊；最後把「/grill-me Q&A」寫進目標 spec 並改進內文。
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
2. 每題先執行兩次 0-Token 查詢：
   - **查程式碼／文件**：查得到就直接記錄答案與 `path:line`，不問人。
   - **查 Decision Brain**：執行 `f-decide match --project <project> --topic "<問題>"`：
     - `AUTO_DECIDE`：直接採用並用 1 行引用既定政策，不打擾業主。
     - `DECIDE_AND_NOTIFY`：直接採用並在摘要中簡短告知業主。
     - `MUST_ASK` 或 `NO_MATCH_OR_CONFLICT`：進入第 3 步。
3. 必須由決策者拍板的題目：
   - **互動**：一次只問一題，採用 **4 行白話決策卡**（零內部 ID、零 Commit SHA、零欄位代號或行話）：
     1. **專案與背景**：用白話說明目前在做什麼。
     2. **卡關問題與風險**：需要拍板的選擇與做錯的代價。
     3. **建議方案 vs. 替代方案**：方案 A（建議）對比方案 B。
     4. **是否存成常駐原則？**：確認後可寫入 `f-decide put` 避免下次重問。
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
- 專案與背景：…
- 風險與選項：A（建議預設）… ／ B …
- 目前規格暫用：A（假設）
- 是否存成常駐原則：待確認（`f-decide put`）
```

- 每個定案同步更新 spec 內文並標註「已改進內文：§x」。
- 若 Owner 同意將某決策存成常駐原則，立即執行 `f-decide put`（或 `f-decide supersede`）沉澱。
- 所有 `path:line` 出處必須實際讀檔確認過；不確定行號就只寫檔名。

## 5. 收尾
精簡回報：目標 spec 路徑、總題數、已證實／政策引用／假設／Owner 決定各幾題、以及 OQ 清單。
