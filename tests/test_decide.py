"""Unit tests for bin/f-decide (0-token Decision Brain CLI)."""

from __future__ import annotations

import importlib.machinery
import importlib.util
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


def _load_decide_module():
    loader = importlib.machinery.SourceFileLoader("f_decide_mod", str(DECIDE))
    spec = importlib.util.spec_from_loader("f_decide_mod", loader)
    assert spec is not None
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


DECIDE_MOD = _load_decide_module()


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
        for needle in (
            "1. What This Is (Project & Original Goal):",
            "2. Where We Are & Real-World Impact:",
            "3. Your Call (One Plain Question):",
            "4. Options & Real Consequences:",
            "5. Scope of This Decision:",
            "skills/task-loop/SKILL.md §2",
        ):
            self.assertIn(needle, res["decision_card"])
        self.assertNotIn("4-line", res["decision_card"].lower())
        self.assertFalse(self.db.exists(), "match must never create or mutate DB")

        # 2. Security redline query triggers MUST_ASK even before init
        red = self.run_cli("match", "--project", "acme-shop", "--topic", "run production db migration", "--json")
        self.assertEqual(red["outcome"], "MUST_ASK")
        self.assertEqual(red["reason"], "security_redline")
        self.assertIn("5. Scope of This Decision:", red["decision_card"])
        self.assertIn("skills/task-loop/SKILL.md §2", red["decision_card"])
        self.assertFalse(self.db.exists())

        # 3. Plain-text CLI output for both MUST_ASK and NO_MATCH_OR_CONFLICT uses the 5-block draft header (never 4-Line)
        for topic, expected_outcome in (
            ("choose button border radius", "NO_MATCH_OR_CONFLICT"),
            ("run production db migration", "MUST_ASK"),
        ):
            proc = subprocess.run(
                [sys.executable, str(DECIDE), "--db", str(self.db), "match", "--project", "acme-shop", "--topic", topic],
                env=self.env,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn(f"OUTCOME: {expected_outcome}", proc.stdout)
            self.assertIn("Conversational Full-Context Decision Card", proc.stdout)
            self.assertIn("skills/task-loop/SKILL.md §2", proc.stdout)
            self.assertIn("5. Scope of This Decision:", proc.stdout)
            self.assertNotIn("4-line", proc.stdout.lower())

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

    def _get_policy_row(self, policy_id: str) -> dict:
        with sqlite3.connect(self.db) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM policy WHERE id = ?", (policy_id,)).fetchone()
            self.assertIsNotNone(row, f"missing policy row {policy_id}")
            return dict(row)

    def test_default_auto_record_hit_and_cli_flags(self) -> None:
        self.run_cli("init")
        pol = self.run_cli(
            "put",
            "--scope",
            "acme-shop",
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
        pid = pol["id"]

        # 1. Default match (without --record-hit) automatically records hit
        m_default = self.run_cli("match", "--project", "acme-shop", "--topic", "webhook signature format", "--json")
        self.assertEqual(m_default["outcome"], "AUTO_DECIDE")
        self.assertTrue(m_default["recorded_hit"])
        self.assertFalse(m_default["hit_deduped"])
        self.assertIsNotNone(m_default["primary_policy"])
        self.assertEqual(m_default["primary_policy"]["id"], pid)
        self.assertEqual(m_default["primary_policy"]["hit_count"], 1)
        row = self._get_policy_row(pid)
        self.assertEqual(row["hit_count"], 1)
        self.assertGreater(row["last_hit_at"], 0)
        self.assertEqual(len(row["last_hit_query_hash"]), 16)

        # 2. --record-hit is accepted for backward compatibility (different query increments immediately)
        m_compat = self.run_cli(
            "match",
            "--project",
            "acme-shop",
            "--topic",
            "verify hmac digest",
            "--record-hit",
            "--json",
        )
        self.assertEqual(m_compat["outcome"], "AUTO_DECIDE")
        self.assertTrue(m_compat["recorded_hit"])
        self.assertFalse(m_compat["hit_deduped"])
        self.assertEqual(m_compat["primary_policy"]["hit_count"], 2)
        self.assertEqual(self._get_policy_row(pid)["hit_count"], 2)

        # 3. --no-record-hit dry-run does NOT increment hit_count or last_hit_at
        before = self._get_policy_row(pid)
        m_dry = self.run_cli(
            "match",
            "--project",
            "acme-shop",
            "--topic",
            "another hmac check",
            "--no-record-hit",
            "--json",
        )
        self.assertEqual(m_dry["outcome"], "AUTO_DECIDE")
        self.assertFalse(m_dry["recorded_hit"])
        self.assertFalse(m_dry["hit_deduped"])
        self.assertEqual(m_dry["primary_policy"]["hit_count"], 2)
        after = self._get_policy_row(pid)
        self.assertEqual(after["hit_count"], before["hit_count"])
        self.assertEqual(after["last_hit_at"], before["last_hit_at"])
        self.assertEqual(after["last_hit_query_hash"], before["last_hit_query_hash"])

        # 4. --record-hit and --no-record-hit are mutually exclusive
        proc = subprocess.run(
            [
                sys.executable,
                str(DECIDE),
                "--db",
                str(self.db),
                "match",
                "--project",
                "acme-shop",
                "--topic",
                "hmac",
                "--record-hit",
                "--no-record-hit",
            ],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 2)

    def test_no_match_or_conflict_and_unseeded_redline_never_record_hit(self) -> None:
        # Create DB via put WITHOUT init so built-in redlines are not in DB
        p1 = self.run_cli(
            "put",
            "--scope",
            "demo-notes",
            "--category",
            "ui",
            "--action",
            "AUTO_DECIDE",
            "--title",
            "Compact rows",
            "--rule",
            "Use compact rows",
            "--keywords",
            "table density",
        )
        p2 = self.run_cli(
            "put",
            "--scope",
            "demo-notes",
            "--category",
            "ui",
            "--action",
            "MUST_ASK",
            "--title",
            "Ask on table density",
            "--rule",
            "Confirm before changing density",
            "--keywords",
            "table density",
        )

        # No match -> no hit recorded
        m_none = self.run_cli("match", "--project", "demo-notes", "--topic", "unrelated topic xyz", "--json")
        self.assertEqual(m_none["outcome"], "NO_MATCH_OR_CONFLICT")
        self.assertIsNone(m_none["primary_policy"])
        self.assertFalse(m_none["recorded_hit"])
        self.assertFalse(m_none["hit_deduped"])

        # Conflict -> no hit recorded
        m_conf = self.run_cli("match", "--project", "demo-notes", "--topic", "adjust table density", "--json")
        self.assertEqual(m_conf["outcome"], "NO_MATCH_OR_CONFLICT")
        self.assertEqual(m_conf["reason"], "conflicting_policies")
        self.assertIsNone(m_conf["primary_policy"])
        self.assertFalse(m_conf["recorded_hit"])
        self.assertFalse(m_conf["hit_deduped"])
        self.assertEqual(self._get_policy_row(p1["id"])["hit_count"], 0)
        self.assertEqual(self._get_policy_row(p2["id"])["hit_count"], 0)

        # Built-in fallback redline not seeded in DB -> recorded_hit=False and NOT falsely deduped
        m_unseeded = self.run_cli("match", "--project", "demo-notes", "--topic", "deploy to prod", "--json")
        self.assertEqual(m_unseeded["outcome"], "MUST_ASK")
        self.assertEqual(m_unseeded["reason"], "security_redline")
        self.assertFalse(m_unseeded["recorded_hit"])
        self.assertFalse(m_unseeded["hit_deduped"])

    def test_legacy_seeded_redline_normalizes_on_read_without_mutating_db_or_custom_rules(self) -> None:
        # 1. Seed a legacy DB with the unmodified old built-in prod-mutation rule
        legacy_rule = (
            "Run read-only preflight first, block with a " + "4" + "-line Decision Card, "
            "and wait for explicit Owner approval before mutating production."
        )
        self.run_cli("init")
        with sqlite3.connect(str(self.db)) as conn:
            conn.execute(
                "UPDATE policy SET rule = ? WHERE id = ?",
                (legacy_rule, "builtin-redline-prod-mutation"),
            )
            conn.commit()

        # Pure read-only match (--no-record-hit) normalizes primary_policy.rule & matched[0].rule without writing DB
        res = self.run_cli(
            "match", "--project", "acme-shop", "--topic", "run production db migration", "--no-record-hit", "--json"
        )
        self.assertEqual(res["outcome"], "MUST_ASK")
        self.assertIn("conversational, full-context Decision Card", res["primary_policy"]["rule"])
        self.assertIn("conversational, full-context Decision Card", res["matched"][0]["rule"])
        self.assertNotIn("4" + "-line", res["primary_policy"]["rule"].lower())
        self.assertNotIn("4" + "-line", res["matched"][0]["rule"].lower())

        # Verify --no-record-hit left the underlying DB row untouched
        with sqlite3.connect(str(self.db)) as conn:
            stored_after_ro = conn.execute(
                "SELECT rule FROM policy WHERE id = ?", ("builtin-redline-prod-mutation",)
            ).fetchone()[0]
        self.assertEqual(stored_after_ro, legacy_rule)

        # Re-running init + match still returns the aligned rule
        self.run_cli("init")
        res_after_init = self.run_cli(
            "match", "--project", "acme-shop", "--topic", "run production db migration", "--no-record-hit", "--json"
        )
        self.assertIn("conversational, full-context Decision Card", res_after_init["primary_policy"]["rule"])
        self.assertIn("conversational, full-context Decision Card", res_after_init["matched"][0]["rule"])

        # 2. A user-customized rule on the same built-in ID MUST be preserved verbatim
        custom_rule = "Custom org policy: require two approvers and a maintenance ticket before production mutation."
        with sqlite3.connect(str(self.db)) as conn:
            conn.execute(
                "UPDATE policy SET rule = ? WHERE id = ?",
                (custom_rule, "builtin-redline-prod-mutation"),
            )
            conn.commit()

        res_custom = self.run_cli(
            "match", "--project", "acme-shop", "--topic", "run production db migration", "--no-record-hit", "--json"
        )
        self.assertEqual(res_custom["primary_policy"]["rule"], custom_rule)
        self.assertEqual(res_custom["matched"][0]["rule"], custom_rule)

    def test_anti_inflation_dedupe_window_and_override(self) -> None:
        self.run_cli("init")
        pol = self.run_cli(
            "put",
            "--scope",
            "acme-shop",
            "--category",
            "architecture",
            "--action",
            "AUTO_DECIDE",
            "--title",
            "Standardize webhook signing",
            "--rule",
            "Always use HMAC-SHA256",
            "--keywords",
            "hmac,webhook signature",
        )
        pid = pol["id"]
        t0 = 1_800_000_000

        # 1. First hit at t0 -> recorded
        r1 = DECIDE_MOD.match_policies(self.db, "acme-shop", "webhook signature format", now=t0)
        self.assertTrue(r1["recorded_hit"])
        self.assertFalse(r1["hit_deduped"])
        self.assertEqual(r1["primary_policy"]["hit_count"], 1)
        self.assertEqual(self._get_policy_row(pid)["last_hit_at"], t0)

        # 2. Retry within 30s with identical normalized fingerprint (case + whitespace) -> deduped
        r2 = DECIDE_MOD.match_policies(self.db, "  acme-shop  ", "  Webhook   Signature   FORMAT ", now=t0 + 15)
        self.assertEqual(r2["outcome"], "AUTO_DECIDE")
        self.assertFalse(r2["recorded_hit"])
        self.assertTrue(r2["hit_deduped"])
        self.assertEqual(r2["primary_policy"]["hit_count"], 1)
        self.assertEqual(self._get_policy_row(pid)["hit_count"], 1)
        self.assertEqual(self._get_policy_row(pid)["last_hit_at"], t0)

        # Fingerprint normalization: lowercase + collapsed whitespace on project|category|query -> 16-char sha256
        fp_a = DECIDE_MOD._hit_query_fingerprint("Acme-Shop", "Architecture", "  Webhook   Signature  ")
        fp_b = DECIDE_MOD._hit_query_fingerprint("acme-shop", "architecture", "webhook signature")
        self.assertEqual(fp_a, fp_b)
        self.assertEqual(len(fp_a), 16)

        # 3. Still deduped at t0 + 29s
        r3 = DECIDE_MOD.match_policies(self.db, "acme-shop", "webhook signature format", now=t0 + 29)
        self.assertFalse(r3["recorded_hit"])
        self.assertTrue(r3["hit_deduped"])
        self.assertEqual(self._get_policy_row(pid)["hit_count"], 1)

        # 4. Different query hitting the same policy within 30s -> counts immediately
        r4 = DECIDE_MOD.match_policies(self.db, "acme-shop", "hmac key verification", now=t0 + 20)
        self.assertTrue(r4["recorded_hit"])
        self.assertFalse(r4["hit_deduped"])
        self.assertEqual(r4["primary_policy"]["hit_count"], 2)
        self.assertEqual(self._get_policy_row(pid)["hit_count"], 2)
        self.assertEqual(self._get_policy_row(pid)["last_hit_at"], t0 + 20)

        # 5. Same query again after >= 30s window expires -> counts again
        r5 = DECIDE_MOD.match_policies(self.db, "acme-shop", "hmac key verification", now=t0 + 50)
        self.assertTrue(r5["recorded_hit"])
        self.assertFalse(r5["hit_deduped"])
        self.assertEqual(r5["primary_policy"]["hit_count"], 3)
        self.assertEqual(self._get_policy_row(pid)["hit_count"], 3)
        self.assertEqual(self._get_policy_row(pid)["last_hit_at"], t0 + 50)

        # 6. dedupe_window_sec <= 0 disables dedupe immediately
        r6 = DECIDE_MOD.match_policies(
            self.db,
            "acme-shop",
            "hmac key verification",
            dedupe_window_sec=0,
            now=t0 + 51,
        )
        self.assertTrue(r6["recorded_hit"])
        self.assertFalse(r6["hit_deduped"])
        self.assertEqual(self._get_policy_row(pid)["hit_count"], 4)

    def test_legacy_db_auto_migration_for_missing_hit_columns(self) -> None:
        # Case A: Legacy DB missing hit_count, last_hit_at, and last_hit_query_hash
        self.db.parent.mkdir(parents=True, exist_ok=True)
        now = 1_750_000_000
        with sqlite3.connect(self.db) as conn:
            conn.executescript(
                """
                CREATE TABLE policy (
                  id TEXT PRIMARY KEY,
                  scope TEXT NOT NULL,
                  category TEXT NOT NULL,
                  action TEXT NOT NULL,
                  title TEXT NOT NULL,
                  rule TEXT NOT NULL,
                  keywords TEXT NOT NULL DEFAULT '',
                  rationale TEXT NOT NULL DEFAULT '',
                  status TEXT NOT NULL DEFAULT 'active',
                  superseded_by TEXT,
                  created_at INTEGER NOT NULL,
                  updated_at INTEGER NOT NULL,
                  last_reviewed_at INTEGER NOT NULL
                );
                """
            )
            conn.execute(
                """
                INSERT INTO policy (
                  id, scope, category, action, title, rule, keywords, rationale,
                  status, superseded_by, created_at, updated_at, last_reviewed_at
                ) VALUES (
                  'pol-legacy-1', 'acme-shop', 'architecture', 'AUTO_DECIDE',
                  'Use SQLite WAL mode', 'Enable WAL mode for local SQLite',
                  'sqlite wal,wal mode', '', 'active', NULL, ?, ?, ?
                )
                """,
                (now, now, now),
            )
            conn.commit()

        # Dry-run on legacy DB must succeed without mutating legacy schema
        dry = self.run_cli("match", "--project", "acme-shop", "--topic", "enable sqlite wal", "--no-record-hit", "--json")
        self.assertEqual(dry["outcome"], "AUTO_DECIDE")
        self.assertFalse(dry["recorded_hit"])
        self.assertFalse(dry["hit_deduped"])
        with sqlite3.connect(self.db) as conn:
            cols_before = {row[1] for row in conn.execute("PRAGMA table_info(policy)").fetchall()}
        self.assertNotIn("last_hit_query_hash", cols_before)

        # Normal match triggers idempotent ALTER TABLE migration and records hit
        hit = self.run_cli("match", "--project", "acme-shop", "--topic", "enable sqlite wal", "--json")
        self.assertEqual(hit["outcome"], "AUTO_DECIDE")
        self.assertTrue(hit["recorded_hit"])
        self.assertFalse(hit["hit_deduped"])
        self.assertEqual(hit["primary_policy"]["hit_count"], 1)
        with sqlite3.connect(self.db) as conn:
            cols_after = {row[1] for row in conn.execute("PRAGMA table_info(policy)").fetchall()}
        self.assertTrue({"hit_count", "last_hit_at", "last_hit_query_hash"}.issubset(cols_after))

        # Case B: Partially migrated DB having hit_count & last_hit_at but missing last_hit_query_hash
        partial_db = self.base / "state" / "partial_legacy.sqlite3"
        with sqlite3.connect(partial_db) as conn:
            conn.executescript(
                """
                CREATE TABLE policy (
                  id TEXT PRIMARY KEY,
                  scope TEXT NOT NULL,
                  category TEXT NOT NULL,
                  action TEXT NOT NULL,
                  title TEXT NOT NULL,
                  rule TEXT NOT NULL,
                  keywords TEXT NOT NULL DEFAULT '',
                  rationale TEXT NOT NULL DEFAULT '',
                  status TEXT NOT NULL DEFAULT 'active',
                  superseded_by TEXT,
                  created_at INTEGER NOT NULL,
                  updated_at INTEGER NOT NULL,
                  last_reviewed_at INTEGER NOT NULL,
                  hit_count INTEGER NOT NULL DEFAULT 0,
                  last_hit_at INTEGER NOT NULL DEFAULT 0
                );
                """
            )
            conn.execute(
                """
                INSERT INTO policy (
                  id, scope, category, action, title, rule, keywords, rationale,
                  status, superseded_by, created_at, updated_at, last_reviewed_at,
                  hit_count, last_hit_at
                ) VALUES (
                  'pol-legacy-2', 'acme-shop', 'ops', 'AUTO_DECIDE',
                  'Keep staging automatic', 'Auto deploy staging',
                  'staging deploy', '', 'active', NULL, ?, ?, ?, 5, 1749999000
                )
                """,
                (now, now, now),
            )
            conn.commit()

        r_mig = DECIDE_MOD.match_policies(partial_db, "acme-shop", "run staging deploy", now=now)
        self.assertTrue(r_mig["recorded_hit"])
        self.assertFalse(r_mig["hit_deduped"])
        self.assertEqual(r_mig["primary_policy"]["hit_count"], 6)
        with sqlite3.connect(partial_db) as conn:
            cols_partial = {row[1] for row in conn.execute("PRAGMA table_info(policy)").fetchall()}
            row_val = conn.execute(
                "SELECT hit_count, last_hit_at, last_hit_query_hash FROM policy WHERE id = 'pol-legacy-2'"
            ).fetchone()
        self.assertIn("last_hit_query_hash", cols_partial)
        self.assertEqual(row_val[0], 6)
        self.assertEqual(row_val[1], now)
        self.assertEqual(len(row_val[2]), 16)


if __name__ == "__main__":
    unittest.main()
