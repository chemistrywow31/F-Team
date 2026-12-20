"""Simulate a pre-distillation install and exercise the documented upgrade twice."""

import json
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import REPO_ROOT, clean_env, snapshot_tree


class UpgradeTests(unittest.TestCase):
    def test_upgrade_preserves_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            bins = home / ".local/bin"
            env = clean_env(home, bins)

            def run(*cmd):
                return subprocess.run(cmd, env=env, cwd=home, text=True, capture_output=True, check=False)

            config = home / ".config/f-team"
            config.mkdir(parents=True)
            original = b'# custom settings\nFTEAM_PROTECTED_ROOTS="$HOME/repos"\nFTEAM_HANDOFF_PCT=45\n'
            settings = config / "config.env"
            settings.write_bytes(original)
            settings.chmod(0o600)
            marker = config / "installed-version"
            marker.write_text("0.1.0\n")
            marker.chmod(0o600)
            before = run(REPO_ROOT / "bin/f-verify", "--json")
            version = next(c for c in json.loads(before.stdout)["checks"] if c["id"] == "installed_version")
            self.assertEqual(version["status"], "WARN")
            self.assertIn("installed v0.1.0 vs repo v", version["detail"])
            self.assertIn("UPGRADE.md", version["detail"])
            for _ in range(2):
                proc = run(REPO_ROOT / "bin/f-bootstrap", "--with-skills", "--verify")
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                self.assertEqual(settings.read_bytes(), original)
                self.assertEqual(marker.read_bytes(), (REPO_ROOT / "VERSION").read_bytes())
                self.assertEqual(stat.S_IMODE(marker.stat().st_mode), 0o600)
                self.assertTrue((home / ".agents/skills/memory-distill/SKILL.md").is_file())
                self.assertEqual(run("f-memory-distill", "--version").stdout.strip(),
                                 "f-memory-distill " + marker.read_text().strip())
                self.assertFalse(any("memory-distill." in path for path in snapshot_tree(home)))
                doctor = run("f-verify", "--strict", "--json")
                self.assertEqual(doctor.returncode, 0, doctor.stdout + doctor.stderr)
                checks = {c["id"]: c["status"] for c in json.loads(doctor.stdout)["checks"]}
                self.assertEqual(checks["installed_version"], "PASS")
