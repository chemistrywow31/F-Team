-- Minimal Durable SRE Mailbox Schema (Standalone F-Team)
-- Initialize via:
--   sqlite3 "$HOME/.local/share/f-team/mailbox.sqlite3" < templates/sre-webhook/sre-mailbox-init.sql
-- Or via:
--   python3 templates/sre-webhook/sre-mailbox-enqueue.py.example --init-db
--
-- Note: If paired with tracking-task (tt), use `tt-sre` / `tt-mail` + `tt-hub-webhook-pusher`
-- instead of wiring this standalone table manually (see docs/PAIRING-WITH-TRACKING-TASK.md).

CREATE TABLE IF NOT EXISTS mailbox (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  project TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT 'deploy',
  target_role TEXT NOT NULL DEFAULT 'sre',
  task_id TEXT NOT NULL DEFAULT '',
  subject TEXT NOT NULL,
  payload_json TEXT NOT NULL DEFAULT '{}',
  created_at INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_mailbox_target_id ON mailbox (target_role, id);
