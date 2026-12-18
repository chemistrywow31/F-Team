"""Integration tests for bin/f-bootstrap, bin/f-verify (100% read-only), and SRE redline helpers."""

from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BOOTSTRAP = REPO_ROOT / "bin" / "f-bootstrap"
VERIFY = REPO_ROOT / "bin" / "f-verify"
SRE_PUSHER = REPO_ROOT / "templates" / "sre-webhook" / "sre-webhook-pusher.py.example"


def _load_sre_pusher_module():
    loader = importlib.machinery.SourceFileLoader("sre_webhook_pusher", str(SRE_PUSHER))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec is not None
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class TestBootstrapAndVerify(unittest.TestCase):
    def _make_env(self, fake_home: Path) -> dict[str, str]:
        env = os.environ.copy()
        env["HOME"] = str(fake_home)
        env["XDG_CONFIG_HOME"] = str(fake_home / ".config")
        env["XDG_DATA_HOME"] = str(fake_home / ".local" / "share")
        env.pop("FTEAM_CONFIG", None)
        env.pop("FTEAM_PROTECTED_ROOTS", None)
        env.pop("FTEAM_WEBHOOK_ENV", None)
        return env

    def test_verify_is_strictly_read_only_on_empty_home(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = Path(tmp) / "empty-home"
            fake_home.mkdir()
            env = self._make_env(fake_home)

            proc = subprocess.run(
                [sys.executable, str(VERIFY), "--prefix", str(fake_home / ".local"), "--json"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 1)
            report = json.loads(proc.stdout)
            self.assertTrue(report["read_only"])
            self.assertGreater(report["summary"]["fail"], 0)
            # CRITICAL: f-verify must create ZERO files or directories
            self.assertEqual(list(fake_home.iterdir()), [], "f-verify MUST be 100% read-only")

    def test_bootstrap_dry_run_then_apply_graceful_fallback_and_verify_zero_fail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = Path(tmp) / "home"
            fake_home.mkdir()
            prefix = fake_home / ".local"
            env = self._make_env(fake_home)

            # Simulate only Claude Code installed (Codex / AGY / Grok absent -> graceful fallback SKIP)
            claude_dir = fake_home / ".claude"
            claude_dir.mkdir()
            (claude_dir / "settings.json").write_text(
                (REPO_ROOT / "hooks" / "claude-settings.example.json").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            pointer_src = fake_home / ".config" / "f-team" / "LOCAL-FACTORY-POINTER.md"
            pointer_src.parent.mkdir(parents=True)
            pointer_src.write_text("# Local Pointer\n", encoding="utf-8")

            # 1. Dry-run creates no bin dir or skills
            dry = subprocess.run(
                [
                    "bash",
                    str(BOOTSTRAP),
                    "--dry-run",
                    "--prefix",
                    str(prefix),
                    "--with-skills",
                    "--init-decisions",
                    "--link-rules",
                    str(pointer_src),
                ],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("dry-run", dry.stdout)
            self.assertFalse((prefix / "bin").exists())
            self.assertFalse((claude_dir / "CLAUDE.md").exists())

            # 2. Apply bootstrap + --verify
            res = subprocess.run(
                [
                    "bash",
                    str(BOOTSTRAP),
                    "--prefix",
                    str(prefix),
                    "--with-skills",
                    "--init-decisions",
                    "--link-rules",
                    str(pointer_src),
                    "--verify",
                ],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("0 FAIL", res.stdout)
            self.assertTrue((claude_dir / "CLAUDE.md").is_symlink())
            self.assertFalse((fake_home / ".codex").exists(), "uninstalled runner must be skipped gracefully")

            # 3. Run standalone f-verify --json and check statuses
            vproc = subprocess.run(
                [sys.executable, str(VERIFY), "--prefix", str(prefix), "--json"],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            rep = json.loads(vproc.stdout)
            self.assertTrue(rep["ok"])
            self.assertEqual(rep["summary"]["fail"], 0)
            by_id = {c["id"]: c["status"] for c in rep["checks"]}
            self.assertEqual(by_id["cli_tools"], "PASS")
            self.assertEqual(by_id["portable_skills"], "PASS")
            self.assertEqual(by_id["safety_guard_smoke"], "PASS")
            self.assertEqual(by_id["runner_claude"], "PASS")
            self.assertEqual(by_id["runner_codex"], "SKIP")
            self.assertEqual(by_id["decision_db_ro"], "PASS")

            # 4. Open permissions on webhook.env -> FAIL; chmod 0600 -> PASS
            wh = fake_home / ".config" / "f-team" / "webhook.env"
            wh.write_text('SRE_WEBHOOK_URL="https://deploy.example.com/hook"\n', encoding="utf-8")
            wh.chmod(0o644)
            v_bad = subprocess.run(
                [sys.executable, str(VERIFY), "--prefix", str(prefix), "--json"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(v_bad.returncode, 1)
            bad_by_id = {c["id"]: c["status"] for c in json.loads(v_bad.stdout)["checks"]}
            self.assertEqual(bad_by_id["webhook_env_perms"], "FAIL")

            wh.chmod(0o600)
            v_ok = subprocess.run(
                [sys.executable, str(VERIFY), "--prefix", str(prefix), "--json"],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            ok_by_id = {c["id"]: c["status"] for c in json.loads(v_ok.stdout)["checks"]}
            self.assertEqual(ok_by_id["webhook_env_perms"], "PASS")

            # 5. Corrupt runner hook JSON -> FAIL
            (claude_dir / "settings.json").write_text("{broken json", encoding="utf-8")
            v_corrupt = subprocess.run(
                [sys.executable, str(VERIFY), "--prefix", str(prefix), "--json"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(v_corrupt.returncode, 1)
            c_by_id = {c["id"]: c["status"] for c in json.loads(v_corrupt.stdout)["checks"]}
            self.assertEqual(c_by_id["runner_claude"], "FAIL")

    def test_sre_webhook_pusher_redline_and_chmod_0600_guard(self) -> None:
        mod = _load_sre_pusher_module()
        with tempfile.TemporaryDirectory() as tmp:
            env_f = Path(tmp) / "webhook.env"
            env_f.write_text('SRE_WEBHOOK_URL="https://deploy.example.com/hook"\n', encoding="utf-8")
            env_f.chmod(0o644)
            with self.assertRaises(PermissionError):
                mod.load_secure_env(env_f)

            env_f.chmod(0o600)
            loaded = mod.load_secure_env(env_f)
            self.assertEqual(loaded["SRE_WEBHOOK_URL"], "https://deploy.example.com/hook")

        # Layer-1 confidential project block
        v1 = mod.check_redline({"project": "vault-repo", "subject": "deploy"}, {"vault-repo"}, [])
        self.assertIsNotNone(v1)
        self.assertIn("confidential", v1)

        # Layer-1 secret pattern block (assembled dynamically so test embeds zero real secrets)
        fake_pat = "ghp" + "_" + ("a" * 24)
        v2 = mod.check_redline({"project": "acme-shop", "payload_json": fake_pat}, set(), [])
        self.assertIsNotNone(v2)
        self.assertIn("secret", v2)

        # Clean deploy event passes Layer-1 check
        v3 = mod.check_redline({"project": "acme-shop", "subject": "deploy merge_sha 8f3c21a9"}, {"vault-repo"}, [])
        self.assertIsNone(v3)


if __name__ == "__main__":
    unittest.main()
