"""Unit tests for bin/f-decide (0-token Decision Brain CLI)."""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DECIDE = REPO_ROOT / "bin" / "f-decide"


class TestDecide(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.db = self.base / "state" / "decisions.sqlite3"
        self.env = os.environ.copy()
        self.env["FTEAM_CONFIG"] = str(self.base / "nonexistent-config.env")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_cli(self, *args: str) -> dict:
        proc = subprocess.run(
            [sys.executable, str(DECIDE), "--db", str(self.db), *args],
            env=self.env,
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(proc.stdout)

    def test_match_on_missing_db_is_read_only_and_enforces_security_redline(self) -> None:
        # 1. Non-redline query on nonexistent DB -> NO_MATCH_OR_CONFLICT and DB file NOT created
        res = self.run_cli("match", "--project", "acme-shop", "--topic", "choose button border radius", "--json")
        self.assertEqual(res["outcome"], "NO_MATCH_OR_CONFLICT")
        self.assertIn("1. Project & Context:", res["decision_card"])
        self.assertIn("4. Save as Standing Policy?:", res["decision_card"])
        self.assertFalse(self.db.exists(), "match must never create or mutate DB")

        # 2. Security redline query triggers MUST_ASK even before init
        red = self.run_cli("match", "--project", "acme-shop", "--topic", "run production db migration", "--json")
        self.assertEqual(red["outcome"], "MUST_ASK")
        self.assertEqual(red["reason"], "security_redline")
        self.assertIn("decision_card", red)
        self.assertFalse(self.db.exists())

    def test_init_put_precedence_conflict_redline_override_supersede_and_stale(self) -> None:
        init1 = self.run_cli("init")
        self.assertTrue(init1["ok"])
        self.assertGreaterEqual(init1["seeded_redlines"], 4)

        # Idempotent second init seeds 0
        init2 = self.run_cli("init")
        self.assertEqual(init2["seeded_redlines"], 0)

        # Add global AUTO_DECIDE policy
        p_global = self.run_cli(
            "put",
            "--scope",
            "*",
            "--category",
            "architecture",
            "--action",
            "AUTO_DECIDE",
            "--title",
            "Use HMAC-SHA256 for webhook signatures",
            "--rule",
            "Always verify webhooks with constant-time HMAC-SHA256",
            "--keywords",
            "hmac,webhook signature",
        )
        m1 = self.run_cli("match", "--project", "acme-shop", "--topic", "webhook signature format", "--json")
        self.assertEqual(m1["outcome"], "AUTO_DECIDE")
        self.assertIn("HMAC-SHA256", m1["citation"])

        # Add project-scoped DECIDE_AND_NOTIFY policy that takes precedence over global '*'
        self.run_cli(
            "put",
            "--scope",
            "acme-shop",
            "--category",
            "architecture",
            "--action",
            "DECIDE_AND_NOTIFY",
            "--title",
            "Notify Owner on new acme-shop webhook endpoints",
            "--rule",
            "Implement with HMAC-SHA256 and send a 1-line heads-up",
            "--keywords",
            "webhook signature",
        )
        m2 = self.run_cli("match", "--project", "acme-shop", "--topic", "webhook signature format", "--json")
        self.assertEqual(m2["outcome"], "DECIDE_AND_NOTIFY")

        # Security redline STILL wins even when an AUTO_DECIDE policy matches the same topic
        m_red = self.run_cli(
            "match",
            "--project",
            "acme-shop",
            "--topic",
            "webhook signature with production deploy",
            "--json",
        )
        self.assertEqual(m_red["outcome"], "MUST_ASK")
        self.assertEqual(m_red["reason"], "security_redline")

        # Conflicting policies at same scope -> NO_MATCH_OR_CONFLICT
        self.run_cli(
            "put",
            "--scope",
            "demo-notes",
            "--category",
            "ui",
            "--action",
            "AUTO_DECIDE",
            "--title",
            "Use compact table",
            "--rule",
            "Prefer compact table rows",
            "--keywords",
            "table density",
        )
        self.run_cli(
            "put",
            "--scope",
            "demo-notes",
            "--category",
            "ui",
            "--action",
            "MUST_ASK",
            "--title",
            "Confirm table layout",
            "--rule",
            "Ask before changing table density",
            "--keywords",
            "table density",
        )
        m_conf = self.run_cli("match", "--project", "demo-notes", "--topic", "adjust table density", "--json")
        self.assertEqual(m_conf["outcome"], "NO_MATCH_OR_CONFLICT")
        self.assertEqual(m_conf["reason"], "conflicting_policies")

        # Supersede global policy atomically
        sup = self.run_cli(
            "supersede",
            p_global["id"],
            "--action",
            "DECIDE_AND_NOTIFY",
            "--rule",
            "Use HMAC-SHA256 with timestamp replay check",
        )
        self.assertTrue(sup["ok"])
        new_id = sup["new_id"]

        listed = self.run_cli("list", "--scope", "*", "--json")
        by_id = {p["id"]: p for p in listed["policies"]}
        self.assertEqual(by_id[p_global["id"]]["status"], "superseded")
        self.assertEqual(by_id[p_global["id"]]["superseded_by"], new_id)
        self.assertEqual(by_id[new_id]["status"], "active")

        # Backdate last_reviewed_at to 120 days ago -> stale detects it -> touch clears staleness
        old_ts = int(time.time()) - 120 * 86400
        with sqlite3.connect(self.db) as conn:
            conn.execute("UPDATE policy SET last_reviewed_at = ? WHERE id = ?", (old_ts, new_id))
            conn.commit()

        st1 = self.run_cli("stale", "--days", "90", "--json")
        self.assertEqual(st1["stale_count"], 1)
        self.assertEqual(st1["policies"][0]["id"], new_id)

        self.run_cli("touch", new_id)
        st2 = self.run_cli("stale", "--days", "90", "--json")
        self.assertEqual(st2["stale_count"], 0)

    def test_security_redlines_always_override_permissive_policies_on_everyday_phrases(self) -> None:
        self.run_cli("init")
        # Add an ordinary permissive AUTO_DECIDE policy matching `deploy` and `staging`
        self.run_cli(
            "put",
            "--scope",
            "*",
            "--category",
            "ops",
            "--action",
            "AUTO_DECIDE",
            "--title",
            "Staging deploys are automatic",
            "--rule",
            "Deploy staging builds automatically without asking",
            "--keywords",
            "deploy,staging,push,restart,更新",
        )

        # Everyday phrasing for prod, plurals, push-to-main, and Chinese redlines MUST ALL return MUST_ASK
        redline_phrases = [
            "deploy to prod",
            "deploy new api tokens",
            "push directly to main",
            "push commits to master",
            "rotate api keys in staging",
            "deploy secrets to server",
            "force push feature branch",
            "正式機重啟",
            "更新正式環境金鑰",
            "部署到生產環境",
            "強推分支",
            "直推 main",
            "公開倉發布密鑰",
        ]
        for phrase in redline_phrases:
            res = self.run_cli("match", "--project", "acme-shop", "--topic", phrase, "--json")
            self.assertEqual(
                res["outcome"],
                "MUST_ASK",
                f"redline phrase '{phrase}' must ALWAYS return MUST_ASK (got {res['outcome']})",
            )
            self.assertEqual(res["reason"], "security_redline", f"expected security_redline for '{phrase}'")

        # Non-redline word containing 'prod' substring ('product') MUST NOT false-match bare 'prod'
        ok_staging = self.run_cli(
            "match",
            "--project",
            "acme-shop",
            "--topic",
            "deploy product catalog to staging",
            "--json",
        )
        self.assertEqual(ok_staging["outcome"], "AUTO_DECIDE")


if __name__ == "__main__":
    unittest.main()
