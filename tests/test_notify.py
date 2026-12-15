"""Unit tests for bin/f-notify (inbox, 30m cooldown, escalation, recovery, pluggable hook)."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BIN = REPO_ROOT / "bin" / "f-notify"


class TestNotify(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.alert_dir = self.base / "alerts"
        self.env = os.environ.copy()
        self.env["FTEAM_CONFIG"] = str(self.base / "nonexistent-config.env")
        self.env["FTEAM_NOTIFY_CMD"] = ""

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_cli(self, *args: str, env_override: dict[str, str] | None = None) -> dict:
        env = self.env.copy()
        if env_override:
            env.update(env_override)
        proc = subprocess.run(
            [sys.executable, str(BIN), "--dir", str(self.alert_dir), *args],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(proc.stdout)

    def test_send_cooldown_escalate_recovery_ack_and_status(self) -> None:
        # Default cooldown is 30 minutes (1800s)
        r1 = self.run_cli(
            "send",
            "--source",
            "healthcheck",
            "--key",
            "api-gateway",
            "--severity",
            "warn",
            "--title",
            "degraded",
            "--body",
            "HTTP 502",
        )
        self.assertFalse(r1["suppressed"])
        self.assertEqual(r1["record"]["delivery"], "inbox_only")
        aid = r1["record"]["id"]

        # Duplicate within default 30m cooldown is suppressed
        r2 = self.run_cli(
            "send",
            "--source",
            "healthcheck",
            "--key",
            "api-gateway",
            "--severity",
            "warn",
            "--title",
            "degraded",
            "--body",
            "HTTP 502",
        )
        self.assertTrue(r2["suppressed"])

        # Escalation to critical bypasses cooldown
        r3 = self.run_cli(
            "send",
            "--source",
            "healthcheck",
            "--key",
            "api-gateway",
            "--severity",
            "critical",
            "--title",
            "hard outage",
            "--body",
            "HTTP 000",
        )
        self.assertFalse(r3["suppressed"])

        u = self.run_cli("unread", "--json")
        self.assertEqual(u["count"], 2)

        # Recovery clears cooldown and logs recovery record
        r4 = self.run_cli(
            "send",
            "--source",
            "healthcheck",
            "--key",
            "api-gateway",
            "--recovery",
            "--title",
            "recovered",
            "--body",
            "HTTP 200",
        )
        self.assertFalse(r4["suppressed"])
        self.assertEqual(r4["record"]["severity"], "recovery")

        st = self.run_cli("status")
        self.assertEqual(st["unread"], 3)
        self.assertEqual(st["active_cooldowns"], 0)

        a1 = self.run_cli("ack", aid)
        self.assertEqual(a1["acked"], 1)
        a2 = self.run_cli("ack", "--all")
        self.assertEqual(a2["acked"], 2)
        u2 = self.run_cli("unread", "--json")
        self.assertEqual(u2["count"], 0)

    def test_dry_run_writes_nothing(self) -> None:
        r = self.run_cli("send", "--source", "test", "--key", "k1", "--title", "t", "--dry-run")
        self.assertEqual(r["record"]["delivery"], "dry_run")
        u = self.run_cli("unread", "--json")
        self.assertEqual(u["count"], 0)

    def test_pluggable_notify_cmd_receives_payload_without_shell_injection(self) -> None:
        capture_file = self.base / "captured.json"
        pwn_marker = self.base / "pwned"
        hook_script = self.base / "notify_hook.py"
        hook_script.write_text(
            "#!/usr/bin/env python3\n"
            "import json, os, sys\n"
            "data = {\n"
            "  'argv': sys.argv[1:],\n"
            "  'env_id': os.environ.get('FTEAM_ALERT_ID'),\n"
            "  'stdin': json.loads(sys.stdin.read()),\n"
            "}\n"
            f"open({str(capture_file)!r}, 'w', encoding='utf-8').write(json.dumps(data))\n",
            encoding="utf-8",
        )
        hook_script.chmod(hook_script.stat().st_mode | stat.S_IEXEC)

        malicious_title = f"alert $(touch {pwn_marker}); echo bad"
        cmd_tpl = f"{sys.executable} {hook_script} --subject {{subject}} --key {{key}}"
        r = self.run_cli(
            "send",
            "--source",
            "ci",
            "--key",
            "build-1",
            "--title",
            malicious_title,
            "--body",
            "details",
            env_override={"FTEAM_NOTIFY_CMD": cmd_tpl},
        )
        self.assertEqual(r["record"]["delivery"], "delivered")
        self.assertFalse(pwn_marker.exists(), "shell injection must never execute")

        captured = json.loads(capture_file.read_text(encoding="utf-8"))
        self.assertEqual(captured["env_id"], r["record"]["id"])
        self.assertEqual(captured["stdin"]["key"], "build-1")
        self.assertIn(malicious_title, captured["argv"][1])


if __name__ == "__main__":
    unittest.main()
