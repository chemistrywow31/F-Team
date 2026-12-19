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

    def run_cli_fail(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(TASK_SYNC), "--db", str(self.db), *args],
            env=self.env, capture_output=True, text=True, check=False,
        )

    def task_row(self, task_id: str) -> dict:
        conn = sqlite3.connect(str(self.db))
        conn.row_factory = sqlite3.Row
        try:
            return dict(conn.execute("SELECT * FROM task WHERE id = ?", (task_id,)).fetchone())
        finally:
            conn.close()

    def test_after_chain_queues_children_and_auto_relays_when_parents_close(self) -> None:
        self.run_cli("add", "acme", "PR-1 skeleton", "--id", "p1", "--stage", "dev")
        c2 = json.loads(self.run_cli("add", "acme", "PR-2 api", "--id", "p2", "--after", "p1"))
        self.assertEqual(c2["state"], "waiting")
        self.assertEqual(c2["meta"]["after"], "p1")
        self.assertEqual(self.task_row("p2")["wait_for"], "after:p1")
        # Repeatable and comma-separated forms are both accepted
        c3 = json.loads(self.run_cli("add", "acme", "PR-3 ui", "--id", "p3", "--after", "p1", "--after", "p2"))
        c4 = json.loads(self.run_cli("add", "acme", "PR-4 docs", "--id", "p4", "--after", "p1,p2"))
        self.assertEqual((c3["meta"]["after"], c4["meta"]["after"]), ("p1,p2", "p1,p2"))
        board = self.run_cli("board", "acme")
        self.assertIn("[WAITING] p2", board)
        self.assertIn("after:p1", board)

        # Unknown or self-referencing parents are rejected (a typo must not silently drop the chain)
        bad = self.run_cli_fail("add", "acme", "typo", "--after", "nope")
        self.assertEqual(bad.returncode, 2)
        self.assertIn("--after task not found: nope", bad.stderr)
        self.assertEqual(self.run_cli_fail("add", "acme", "self", "--id", "s1", "--after", "s1").returncode, 2)

        # Closing p1 relays only p2 (p3/p4 still wait on p2)
        done1 = json.loads(self.run_cli("update", "p1", "done", "--sha", "aaa111"))
        self.assertEqual(done1["relayed"], ["p2"])
        self.assertEqual(self.task_row("p2")["state"], "ready")
        self.assertIsNone(self.task_row("p2")["wait_for"])
        self.assertEqual(self.task_row("p3")["state"], "waiting")

        done2 = json.loads(self.run_cli("update", "p2", "done"))
        self.assertEqual(sorted(done2["relayed"]), ["p3", "p4"])
        self.assertIn("unblocked", self.task_row("p3")["next_action"])

        # A child added after its parents already closed starts ready, keeping the lineage in meta
        late = json.loads(self.run_cli("add", "acme", "PR-5 follow-up", "--id", "p5", "--after", "p1"))
        self.assertEqual(late["state"], "ready")
        self.assertEqual(late["meta"]["after"], "p1")

        # A slice filed under a later stage still queues behind its open parent, keeps the stage, then relays
        self.run_cli("add", "acme", "PR-7 schema", "--id", "p7", "--stage", "spec")
        staged = json.loads(self.run_cli("add", "acme", "PR-8 api", "--id", "p8", "--stage", "spec", "--after", "p7"))
        self.assertEqual((staged["state"], staged["meta"]["stage"]), ("waiting", "spec"))
        self.assertEqual(json.loads(self.run_cli("update", "p7", "done"))["relayed"], ["p8"])
        self.assertEqual(self.task_row("p8")["state"], "ready")
        # An explicit --state is respected even with an open parent
        self.run_cli("add", "acme", "PR-9 base", "--id", "p9")
        forced = json.loads(self.run_cli("add", "acme", "PR-10 hotfix", "--id", "p10", "--state", "running", "--after", "p9"))
        self.assertEqual(forced["state"], "running")

        # --after on update re-queues a not-yet-started task behind an open parent
        self.run_cli("add", "acme", "PR-6", "--id", "p6")
        requeued = json.loads(self.run_cli("update", "p6", "--after", "p3"))
        self.assertEqual(requeued["state"], "waiting")
        self.assertEqual(json.loads(self.run_cli("update", "p3", "done"))["relayed"], ["p6"])

    def test_update_without_state_edits_in_place_and_never_transitions(self) -> None:
        self.run_cli("add", "acme", "Export report", "--id", "q1", "--runner", "claude")
        self.run_cli("add", "acme", "Parent", "--id", "q0", "--stage", "dev")
        self.run_cli("update", "q1", "--after", "q0")
        before = self.task_row("q1")
        self.assertEqual(before["state"], "waiting")

        out = json.loads(self.run_cli("update", "q1", "--title", "Export report (CSV + XLSX)",
                                      "--append-note", "Owner also wants XLSX output"))
        self.assertEqual((out["prev_state"], out["state"], out["state_changed"]), ("waiting", "waiting", False))
        self.assertEqual(out["title"], "Export report (CSV + XLSX)")
        self.assertNotIn("relayed", out)
        after = self.task_row("q1")
        self.assertEqual(after["title"], "Export report (CSV + XLSX)")
        for col in ("state", "runner", "wait_for", "next_action", "handoff_ref", "term", "paused"):
            self.assertEqual(after[col], before[col], f"in-place edit must not touch '{col}'")

        # Notes accumulate (untruncated) instead of replacing each other
        long_note = "second requirement " + "x" * 400
        self.run_cli("update", "q1", "--append-note", long_note)
        shown = json.loads(self.run_cli("show", "q1", "--json"))
        self.assertEqual(shown["notes"], ["Owner also wants XLSX output", long_note])
        self.assertEqual(shown["task"]["state"], "waiting")
        kinds = [e["kind"] for e in shown["events"]]
        self.assertEqual(kinds.count("note"), 2)
        self.assertEqual(kinds.count("retitle"), 1)
        self.assertNotIn("progress", kinds[kinds.index("retitle"):], "no spurious transition event")
        self.assertIn("note 2: second requirement", self.run_cli("show", "q1"))

        # Same works on ready/todo tasks, and no duplicate task appears on the board
        self.run_cli("add", "acme", "Another", "--id", "q2")
        ready = json.loads(self.run_cli("update", "q2", "--append-note", "more scope", "--next", "start after lunch"))
        self.assertEqual((ready["state"], ready["state_changed"]), ("ready", False))
        self.assertEqual(self.task_row("q2")["next_action"], "start after lunch")
        self.assertEqual(json.loads(self.run_cli("board", "acme", "--json"))["count"], 3)

        # A bare `update <id>` is a usage error, and unknown IDs still fail
        bare = self.run_cli_fail("update", "q2")
        self.assertEqual(bare.returncode, 2)
        self.assertIn("nothing to update", bare.stderr)
        self.assertEqual(self.run_cli_fail("update", "missing", "--append-note", "x").returncode, 2)

        # Passing a state together with the edit flags still performs the transition
        both = json.loads(self.run_cli("update", "q2", "dev", "--append-note", "kickoff"))
        self.assertEqual((both["state"], both["state_changed"], both["meta"]["stage"]), ("running", True, "dev"))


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

    # ------------------------------------------------------------------ relay on every close path
    def events(self, task_id: str, kind: str) -> list[str]:
        conn = sqlite3.connect(str(self.db))
        try:
            rows = conn.execute(
                "SELECT evidence_ref FROM event WHERE task_id = ? AND kind = ? ORDER BY rowid", (task_id, kind)
            ).fetchall()
            return [r[0] for r in rows]
        finally:
            conn.close()

    def gh_merged_shim(self) -> dict[str, str]:
        shim_dir = self.base / "shim-bin"
        shim_dir.mkdir(exist_ok=True)
        gh_shim = shim_dir / "gh"
        gh_shim.write_text(
            '#!/usr/bin/env bash\necho \'{"state":"MERGED","mergeCommit":{"oid":"deadbeef1234567890"}}\'\n',
            encoding="utf-8",
        )
        gh_shim.chmod(gh_shim.stat().st_mode | stat.S_IEXEC)
        return {"PATH": f"{shim_dir}:{os.environ.get('PATH', '')}"}

    def age_task(self, task_id: str, hours: float) -> None:
        conn = sqlite3.connect(str(self.db))
        try:
            conn.execute("UPDATE task SET last_at = ? WHERE id = ?", (int(time.time() - hours * 3600), task_id))
            conn.commit()
        finally:
            conn.close()

    def test_reconcile_closing_a_parent_relays_its_waiting_children_exactly_once(self) -> None:
        self.run_cli("add", "demo", "PR-1 parent", "--id", "P1", "--pr", "77", "--repo", "example-org/demo")
        self.run_cli("add", "demo", "PR-2 child", "--id", "C1", "--after", "P1")
        self.run_cli("add", "demo", "PR-3 grandchild", "--id", "G1", "--after", "C1")
        self.run_cli("add", "demo", "Other open work", "--id", "X1")
        self.run_cli("add", "demo", "PR-4 needs both", "--id", "B1", "--after", "P1,X1")
        self.assertEqual(self.task_row("C1")["state"], "waiting")

        env = self.gh_merged_shim()
        dry = json.loads(self.run_cli("reconcile", "--dry-run", env_override=env))
        self.assertEqual((dry["auto_closed"], dry["relayed"]), (1, []))
        self.assertEqual(self.task_row("C1")["state"], "waiting", "dry-run must not relay")

        rec = json.loads(self.run_cli("reconcile", env_override=env))
        self.assertEqual(rec["auto_closed"], 1)
        self.assertEqual(rec["relayed"], ["C1"])
        child = self.task_row("C1")
        self.assertEqual((child["state"], child["wait_for"]), ("ready", None))
        self.assertIn("P1", child["next_action"])
        self.assertIn("PR merged", child["next_action"])
        self.assertEqual(self.task_row("G1")["state"], "waiting", "a grandchild waits for its own parent")
        self.assertEqual(self.task_row("B1")["state"], "waiting", "a child with another open parent keeps waiting")

        # No duplicate wake: every later close path leaves the already-relayed child alone
        again = json.loads(self.run_cli("reconcile", env_override=env))
        self.assertEqual(again["relayed"], [])
        late_done = json.loads(self.run_cli("update", "P1", "done", "--sha", "abc1234"))
        self.assertNotIn("relayed", late_done)
        self.assertEqual(len(self.events("C1", "relay")), 1)

    def test_archive_stale_closing_a_parent_relays_fresh_children_and_archives_stale_ones(self) -> None:
        self.run_cli("add", "demo", "Abandoned parent", "--id", "P2")
        self.run_cli("add", "demo", "Fresh child", "--id", "C2", "--after", "P2")
        self.run_cli("add", "demo", "Stale child", "--id", "C3", "--after", "P2")
        self.age_task("P2", 48)
        self.age_task("C3", 48)

        dry = json.loads(self.run_cli("archive-stale", "--older-than-hours", "24", "--dry-run"))
        self.assertEqual((dry["archived_count"], dry["relayed"]), (2, []))
        self.assertEqual(self.task_row("C2")["state"], "waiting")

        out = json.loads(self.run_cli("archive-stale", "--older-than-hours", "24"))
        self.assertEqual(out["archived_count"], 2)
        self.assertEqual(out["relayed"], ["C2"])
        fresh = self.task_row("C2")
        self.assertEqual((fresh["state"], fresh["wait_for"]), ("ready", None))
        self.assertIn("archived as stale", fresh["next_action"], "the owner is told why the prerequisite closed")
        self.assertEqual(self.task_row("C3")["state"], "closed")
        self.assertEqual(self.events("C3", "relay"), [], "a stale child is archived, never woken first")

        self.assertEqual(json.loads(self.run_cli("archive-stale", "--older-than-hours", "24"))["relayed"], [])
        self.assertEqual(len(self.events("C2", "relay")), 1)

    def test_children_left_waiting_on_closed_parents_are_healed(self) -> None:
        """A board written before the relay covered every close path still recovers."""
        self.run_cli("add", "demo", "Parent", "--id", "P3")
        self.run_cli("add", "demo", "Stuck child", "--id", "C4", "--after", "P3")
        self.run_cli("add", "demo", "Parked on purpose", "--id", "C5", "--after", "P3")
        self.run_cli("update", "C5", "waiting", "--wait-for", "quota reset 18:00")
        conn = sqlite3.connect(str(self.db))
        try:  # simulate a parent closed without any relay (older version or another tool on the same DB)
            conn.execute("UPDATE task SET state = 'closed' WHERE id = 'P3'")
            conn.commit()
        finally:
            conn.close()

        # An explicit `done` on the already-closed parent re-runs the relay
        healed = json.loads(self.run_cli("update", "P3", "done"))
        self.assertEqual((healed["state_changed"], healed["relayed"]), (False, ["C4"]))
        self.assertEqual(self.task_row("C5")["state"], "waiting", "a manual wait reason is never auto-relayed")

        # reconcile sweeps the whole board; an in-place edit of a closed task never relays
        self.run_cli("add", "demo", "Parent 2", "--id", "P4")
        self.run_cli("add", "demo", "Stuck child 2", "--id", "C6", "--after", "P4")
        conn = sqlite3.connect(str(self.db))
        try:
            conn.execute("UPDATE task SET state = 'closed' WHERE id = 'P4'")
            conn.commit()
        finally:
            conn.close()
        edit = json.loads(self.run_cli("update", "P4", "--append-note", "post-mortem link"))
        self.assertNotIn("relayed", edit)
        self.assertEqual(self.task_row("C6")["state"], "waiting")
        self.assertEqual(json.loads(self.run_cli("reconcile"))["relayed"], ["C6"])
        self.assertIn("found already closed", self.task_row("C6")["next_action"])
        self.assertNotIn("PR merged", self.task_row("C6")["next_action"], "no PR was merged for P4")

        # Pointing a queued task at prerequisites that are already closed un-queues it
        self.run_cli("add", "demo", "Parent 3", "--id", "P5")
        self.run_cli("add", "demo", "Child 3", "--id", "C7", "--after", "P5")
        moved = json.loads(self.run_cli("update", "C7", "--after", "P3,P4"))
        self.assertEqual((moved["prev_state"], moved["state"], moved["state_changed"]), ("waiting", "ready", True))
        self.assertIsNone(self.task_row("C7")["wait_for"])

    def test_initial_note_survives_the_first_append(self) -> None:
        self.run_cli("add", "demo", "Export report", "--id", "N1", "--note", "Owner: CSV first, weekly cadence")
        self.run_cli("update", "N1", "--append-note", "Also add XLSX")
        self.run_cli("update", "N1", "--append-note", "And a monthly rollup")
        shown = json.loads(self.run_cli("show", "N1", "--json"))
        self.assertEqual(shown["notes"], ["Owner: CSV first, weekly cadence", "Also add XLSX", "And a monthly rollup"])
        self.assertEqual(shown["task"]["state"], "ready")
        self.assertIn("note 1: Owner: CSV first, weekly cadence", self.run_cli("show", "N1"))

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
