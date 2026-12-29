# Contributing to F-Team

感謝你對 **F-Team** 的興趣與貢獻！本專案旨在打造一套輕量、高信任、零第三方依賴且跨執行器（Claude Code / Antigravity / Grok Build CLI / Codex / Orca）的個人 AI 軟體工廠工具組。

## 設計原則

1. **零第三方 Python 依賴**：`bin/` 下的 Python 工具僅使用 Python 3 標準函式庫，Shell 腳本保持 macOS 與 Linux 相容的 Bash。
2. **100% 開源無外洩紅線**：禁止在程式碼、範例、測試或文件內寫入任何個人路徑、真實帳號、私有專案名稱、金鑰、Token 或內網資訊；個人設定一律透過 `FTEAM_*` 環境變數或 `~/.config/f-team/config.env` 注入。
3. **小顆垂直 PR**：依 `AGENTS.md` 中的 C0–C3 複雜度分級提交精簡 PR，不夾帶無關重構或假設性抽象。

## 開發與提交前檢查

在建立 Pull Request 前，請於專案根目錄執行完整 L2 + L3 驗證：

```bash
# 1. 單元測試（含開源去敏掃描 test_oss_sanitization.py）
python3 -m unittest discover -s tests -p 'test_*.py' -v

# 2. Python Lint（與 .github/workflows/ci.yml 及 AGENTS.md 完全一致）
ruff check lib/distill_core.py bin/f-guard-safety.py bin/f-codemap bin/f-gc bin/f-notify bin/f-task-sync bin/f-decide bin/f-memory-distill bin/f-memory-distill-bg bin/f-verify bin/f-hooks bin/f-hook-lifecycle bin/f-ship-preflight templates/sre-webhook/sre-webhook-pusher.py.example templates/sre-webhook/sre-mailbox-enqueue.py.example tests

# 3. Shell 語法檢查（逐檔驗證，避免單次 bash -n 忽略第 2 支以後的腳本）
for f in install.sh bin/f-bootstrap bin/f-pre-commit bin/f-check bin/f-verify-merge bin/f-new-project templates/workstation/backup-workstation.sh.example; do bash -n "$f"; done

# 4. 安裝器 Dry-Run（含 Hook 合併預覽；不寫入任何檔案）
./install.sh --dry-run --with-hooks
./bin/f-bootstrap --dry-run --with-skills --init-pointer --init-decisions

# 5. 若有新增／搬移模組，更新架構地圖
bin/f-codemap . --write
```

## 審查標準

- PR Verdict 統一為 `SHIP | NEEDS_WORK | BLOCKED`。
- 僅對 **`HIGH`** 等級缺陷（主流程壞掉、安全／機密外洩風險、破壞 `main`、測試造假）阻擋合併；`MED`/`LOW` 以非阻擋的 `ADVISORY` 建議呈現。
- 若有未執行的檢查項目，請在 PR 說明中誠實標註 `NOT_RUN` 與原因。
