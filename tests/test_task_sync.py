"""Unit tests for bin/f-task-sync (self-initializing SQLite DB + all subcommands)."""

from __future__ import annotations

import json
import os
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TASK_SYNC = REPO_ROOT / "bin" / "f-task-sync"


class TestTaskSync(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        # Deliberately point to a nonexistent nested directory to prove self-initialization
        self.db = self.base / "nested" / "tasks.sqlite3"
        self.env = os.environ.copy()
        self.env["FTEAM_CONFIG"] = str(self.base / "nonexistent-config.env")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_cli(self, *args: str, env_override: dict[str, str] | None = None) -> str:
        env = self.env.copy()
        if env_override:
            env.update(env_override)
        proc = subprocess.run(
            [sys.executable, str(TASK_SYNC), "--db", str(self.db), *args],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        return proc.stdout

    def test_self_init_add_board_update_done_and_archive_stale(self) -> None:
        # Board works immediately on a brand-new nonexistent DB
        empty_board = json.loads(self.run_cli("board", "--json"))
        self.assertEqual(empty_board["count"], 0)
        self.assertTrue(self.db.is_file())

        # Add task
        r1 = json.loads(
            self.run_cli(
                "add",
                "demo-app",
                "Implement CSV export",
                "--complexity",
                "C2",
                "--item",
                "42",
                "--runner",
                "claude",
                "--repo",
                "example-org/demo-app",
            )
        )
        self.assertTrue(r1["ok"])
        self.assertEqual(r1["project"], "demo-app")
        tid = r1["id"]

        b1 = json.loads(self.run_cli("board", "demo-app", "--json"))
        self.assertEqual(b1["count"], 1)
        self.assertEqual(b1["tasks"][0]["state"], "ready")

        # Update to running + PR
        u1 = json.loads(self.run_cli("update", tid, "running", "--runner", "grok", "--pr", "108", "--next", "Run CI"))
        self.assertEqual(u1["state"], "running")
        self.assertEqual(u1["meta"]["harness"], "grok")
        self.assertEqual(u1["meta"]["pr"], "108")

        # Mark done
        u2 = json.loads(self.run_cli("update", tid, "done", "--sha", "abc1234"))
        self.assertEqual(u2["state"], "closed")
        self.assertEqual(u2["meta"]["merge_sha"], "abc1234")

        b2 = json.loads(self.run_cli("board", "--json"))
        self.assertEqual(b2["count"], 0)

        # Insert an old stale task and verify dry-run + archive-stale
        old_ts = int(time.time()) - 72 * 3600
        with sqlite3.connect(self.db) as conn:
            conn.execute(
                "INSERT INTO task (id,project,title,state,driver,next_action,last_action,last_at,check_at,paused,paused_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,1,?)",
                ("stale-1", "demo-app", "legacy work", "blocked", "harness", "wait", "old", old_ts, old_ts, old_ts),
            )
            conn.commit()

        dry = json.loads(self.run_cli("archive-stale", "--older-than-hours", "24", "--dry-run"))
        self.assertEqual(dry["archived_count"], 1)
        still_open = json.loads(self.run_cli("board", "--json"))
        self.assertEqual(still_open["count"], 1)

        arc = json.loads(self.run_cli("archive-stale", "--older-than-hours", "24"))
        self.assertEqual(arc["archived_count"], 1)
        b3 = json.loads(self.run_cli("board", "--json"))
        self.assertEqual(b3["count"], 0)

    def test_reconcile_auto_closes_merged_pr_using_gh_shim(self) -> None:
        r = json.loads(
            self.run_cli(
                "add",
                "demo-app",
                "Fix parser bug",
                "--pr",
                "77",
                "--repo",
                "example-org/demo-app",
            )
        )
        tid = r["id"]

        # Create a fake `gh` binary in a temp bin dir returning MERGED for PR 77
        shim_dir = self.base / "shim-bin"
        shim_dir.mkdir()
        gh_shim = shim_dir / "gh"
        gh_shim.write_text(
            '#!/usr/bin/env bash\necho \'{"state":"MERGED","mergeCommit":{"oid":"deadbeef1234567890"}}\'\n',
            encoding="utf-8",
        )
        gh_shim.chmod(gh_shim.stat().st_mode | stat.S_IEXEC)

        path_env = {"PATH": f"{shim_dir}:{os.environ.get('PATH', '')}"}
        rec = json.loads(self.run_cli("reconcile", env_override=path_env))
        self.assertEqual(rec["checked_prs"], 1)
        self.assertEqual(rec["auto_closed"], 1)
        self.assertEqual(rec["items"][0]["id"], tid)
        self.assertEqual(rec["items"][0]["merge_sha"], "deadbeef1234")

        board = json.loads(self.run_cli("board", "--json"))
        self.assertEqual(board["count"], 0)

    def test_seven_stage_pipeline_aliases_and_backward_compat_entry(self) -> None:
        # 1. Start at dispatch via alias 'triage'
        t1 = json.loads(self.run_cli("add", "acme-shop", "Refund webhook", "--stage", "triage", "--complexity", "C3"))
        self.assertEqual(t1["state"], "ready")
        self.assertEqual(t1["meta"]["stage"], "dispatch")

        # 2. Backward-compatible direct entry at 'spec' and 'dev'
        t2 = json.loads(self.run_cli("add", "acme-shop", "Direct spec entry", "--stage", "spec"))
        self.assertEqual(t2["state"], "running")
        self.assertEqual(t2["meta"]["stage"], "spec")

        t3 = json.loads(self.run_cli("add", "acme-shop", "Direct dev entry", "--state", "dev"))
        self.assertEqual(t3["state"], "running")
        self.assertEqual(t3["meta"]["stage"], "dev")

        # 3. Walk t1 through spec -> dev -> test -> review -> deploy (alias 'sre') -> done
        for stage_arg, expected_state, expected_stage in (
            ("spec", "running", "spec"),
            ("dev", "running", "dev"),
            ("test", "running", "test"),
            ("review", "review", "review"),
            ("sre", "running", "deploy"),
        ):
            u = json.loads(self.run_cli("update", t1["id"], stage_arg))
            self.assertEqual(u["state"], expected_state)
            self.assertEqual(u["meta"]["stage"], expected_stage)

        # Filter board by stage alias 'ship' -> matches 'deploy'
        dep_board = json.loads(self.run_cli("board", "acme-shop", "--stage", "ship", "--json"))
        self.assertEqual(dep_board["count"], 1)
        self.assertEqual(dep_board["tasks"][0]["id"], t1["id"])

        # Close via done and verify 'closed' stage alias is accepted
        u_done = json.loads(self.run_cli("update", t1["id"], "done", "--sha", "8f3c21a9"))
        self.assertEqual(u_done["state"], "closed")
        self.assertEqual(u_done["meta"]["stage"], "done")
        self.assertEqual(u_done["meta"]["merge_sha"], "8f3c21a9")

        u_closed = json.loads(self.run_cli("update", t2["id"], "closed", "--stage", "closed"))
        self.assertEqual(u_closed["state"], "closed")
        self.assertEqual(u_closed["meta"]["stage"], "done")


if __name__ == "__main__":
    unittest.main()
