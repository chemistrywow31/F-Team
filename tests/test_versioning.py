"""Installer receipts and checkout versions from a temporary HOME."""

import json
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import REPO_ROOT, clean_env

VERSION = (REPO_ROOT / "VERSION").read_text().strip()


class VersionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.env = dict(clean_env(self.home), XDG_CONFIG_HOME=str(self.home / "xdg"))
        self.marker = self.home / "xdg/f-team/installed-version"

    def cli(self, name, *args, check=True):
        return subprocess.run([REPO_ROOT / name, *args], env=self.env, cwd=self.home,
                              capture_output=True, text=True, check=check)

    def test_version_and_receipts(self):
        self.assertRegex(VERSION, r"^\d+\.\d+\.\d+$")
        for name in ("f-bootstrap", "f-verify", "f-memory-distill", "f-memory-distill-bg", "f-ship-preflight"):
            self.assertEqual(self.cli("bin/" + name, "--version").stdout.strip(), f"{name} {VERSION}")
        self.assertEqual(list(self.home.iterdir()), [])
        for installer in ("install.sh", "bin/f-bootstrap"):
            for option in ("--dry-run", "--help"):
                self.cli(installer, option)
                self.assertFalse(self.marker.exists())
            self.cli(installer)
            self.assertEqual(self.marker.read_text().strip(), VERSION)
            self.assertEqual(stat.S_IMODE(self.marker.stat().st_mode), 0o600)
            stamp = self.marker.stat().st_mtime_ns
            self.cli(installer)
            self.assertEqual(self.marker.stat().st_mtime_ns, stamp)
            self.marker.unlink()
        self.assertFalse((self.home / ".config/f-team/installed-version").exists())

    def test_read_only_doctor_and_failed_install(self):
        for value in (None, "9.9.9", "malformed", VERSION):
            if value:
                self.marker.parent.mkdir(parents=True, exist_ok=True)
                self.marker.write_text(value)
                self.marker.chmod(0o644)
            report = json.loads(self.cli("bin/f-verify", "--json", check=False).stdout)
            check = next(c for c in report["checks"] if c["id"] == "installed_version")
            self.assertEqual(check["status"], "WARN")
            self.assertIn("UPGRADE.md", check["detail"])
            self.assertIn("./bin/f-bootstrap --with-skills --verify", check["detail"])
            if value is None:
                self.assertIn("unknown (pre-versioning)", check["detail"])
            self.assertEqual(self.marker.read_text() if self.marker.exists() else None, value)
        self.marker.write_text("0.1.0")
        result = self.cli("bin/f-bootstrap", "--link-rules", "missing", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.marker.read_text(), "0.1.0")
