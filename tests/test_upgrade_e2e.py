"""Simulate prior-release installs (0.1.0 receipt, v0.2.0 and v0.3.0 git archives) and verify in-place upgrades."""

from __future__ import annotations

import json
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import REPO_ROOT, clean_env, snapshot_tree


def _copy_working_tree(src: Path, dst: Path) -> None:
    """Copy current repo working tree (excluding .git and caches) into dst to simulate `git pull`."""
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(
        src,
        dst,
        ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc", ".ruff_cache", ".pytest_cache"),
    )


class UpgradeTests(unittest.TestCase):
    def test_upgrade_preserves_settings(self) -> None:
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
            marker.write_text("0.1.0\n", encoding="utf-8")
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
                self.assertEqual(
                    run("f-memory-distill", "--version").stdout.strip(),
                    "f-memory-distill " + marker.read_text(encoding="utf-8").strip(),
                )
                self.assertEqual(
                    run("f-memory-distill-bg", "--version").stdout.strip(),
                    "f-memory-distill-bg " + marker.read_text(encoding="utf-8").strip(),
                )
                self.assertFalse(any("memory-distill." in path for path in snapshot_tree(home)))
                doctor = run("f-verify", "--strict", "--json")
                self.assertEqual(doctor.returncode, 0, doctor.stdout + doctor.stderr)
                checks = {c["id"]: c["status"] for c in json.loads(doctor.stdout)["checks"]}
                self.assertEqual(checks["installed_version"], "PASS")
                self.assertEqual(checks["bg_distill"], "PASS")

    def test_fresh_home_upgrade_v0_2_0_to_current(self) -> None:
        self._fresh_home_upgrade("0.2.0")

    def test_fresh_home_upgrade_v0_3_0_to_current(self) -> None:
        self._fresh_home_upgrade("0.3.0")

    def _fresh_home_upgrade(self, old: str) -> None:
        """Fresh empty HOME: install release `old` from git archive -> upgrade in place to this checkout."""
        current = (REPO_ROOT / "VERSION").read_text(encoding="utf-8").strip()
        probe = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "--verify", f"v{old}"],
            capture_output=True, text=True, check=False,
        )
        base_ref = f"v{old}" if probe.returncode == 0 else ""
        if not base_ref:
            probe_main = subprocess.run(
                ["git", "-C", str(REPO_ROOT), "rev-parse", "--verify", "main"],
                capture_output=True, text=True, check=False,
            )
            if probe_main.returncode == 0:
                ver_main = subprocess.run(
                    ["git", "-C", str(REPO_ROOT), "show", "main:VERSION"],
                    capture_output=True, text=True, check=False,
                ).stdout.strip()
                if ver_main == old:
                    base_ref = "main"
        if not base_ref:
            self.skipTest(f"v{old} git ref not available in shallow checkout")

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            home = base / "home"
            home.mkdir()
            (home / ".claude").mkdir()
            checkout = base / "F-Team"
            checkout.mkdir()
            bins = home / ".local/bin"
            env = clean_env(home, bins)

            archive = subprocess.run(
                ["git", "-C", str(REPO_ROOT), "archive", base_ref],
                capture_output=True, check=True,
            )
            subprocess.run(["tar", "-x", "-C", str(checkout)], input=archive.stdout, check=True)
            self.assertEqual((checkout / "VERSION").read_text(encoding="utf-8").strip(), old)

            def run(*cmd):
                return subprocess.run(cmd, env=env, cwd=checkout, text=True, capture_output=True, check=False)

            # 1. Install the old release on a fresh empty HOME
            ins_old = run("bash", str(checkout / "bin/f-bootstrap"), "--with-skills", "--with-claude", "--init-pointer", "--init-decisions", "--verify")
            self.assertEqual(ins_old.returncode, 0, ins_old.stdout + ins_old.stderr)
            marker = home / ".config/f-team/installed-version"
            self.assertEqual(marker.read_text(encoding="utf-8").strip(), old)
            self.assertEqual(stat.S_IMODE(marker.stat().st_mode), 0o600)
            self.assertFalse((bins / "f-ship-preflight").exists())
            self.assertFalse((home / ".agents/skills/ship-review").exists())
            if old == "0.2.0":
                self.assertFalse((bins / "f-memory-distill-bg").exists())
                old_claude = json.loads((home / ".claude/settings.json").read_text(encoding="utf-8"))
                self.assertNotIn("SessionEnd", old_claude["hooks"])

            # 2. Customize user config.env (must survive byte-identical)
            cfg = home / ".config/f-team/config.env"
            custom_cfg = b'# user config from the old release\nFTEAM_PROTECTED_ROOTS="$HOME/repos"\nFTEAM_HANDOFF_PCT=42\n'
            cfg.write_bytes(custom_cfg)
            cfg.chmod(0o600)

            # 3. Pull the current release into the same checkout directory
            _copy_working_tree(REPO_ROOT, checkout)
            self.assertEqual((checkout / "VERSION").read_text(encoding="utf-8").strip(), current)

            # 4. Pre-upgrade f-verify detects version lag
            lag = json.loads(run(str(checkout / "bin/f-verify"), "--json").stdout)
            ver_check = next(c for c in lag["checks"] if c["id"] == "installed_version")
            self.assertEqual(ver_check["status"], "WARN")
            self.assertIn(f"installed v{old} vs repo v{current}", ver_check["detail"])

            # 5. Run documented upgrade (without --force)
            ins_new = run("bash", str(checkout / "bin/f-bootstrap"), "--with-skills", "--with-claude", "--verify")
            self.assertEqual(ins_new.returncode, 0, ins_new.stdout + ins_new.stderr)

            # 6. Custom config preserved, marker 0600 == current, new CLI + skill linked, SessionEnd wired, doctors green
            self.assertEqual(cfg.read_bytes(), custom_cfg)
            self.assertEqual(marker.read_text(encoding="utf-8").strip(), current)
            self.assertEqual(stat.S_IMODE(marker.stat().st_mode), 0o600)
            self.assertEqual(run("f-memory-distill-bg", "--version").stdout.strip(), f"f-memory-distill-bg {current}")
            self.assertEqual(run("f-ship-preflight", "--version").stdout.strip(), f"f-ship-preflight {current}")
            for skills_dir in (".agents/skills", ".claude/skills"):
                self.assertIn("\nname: ship-review\n", (home / skills_dir / "ship-review/SKILL.md").read_text(encoding="utf-8"))
            new_claude = json.loads((home / ".claude/settings.json").read_text(encoding="utf-8"))
            self.assertIn("SessionEnd", new_claude["hooks"])

            doctor = run("f-verify", "--strict", "--json")
            self.assertEqual(doctor.returncode, 0, doctor.stdout + doctor.stderr)
            doc_checks = {c["id"]: c["status"] for c in json.loads(doctor.stdout)["checks"]}
            self.assertEqual(doc_checks["installed_version"], "PASS")
            self.assertEqual(doc_checks["cli_tools"], "PASS")
            self.assertEqual(doc_checks["portable_skills"], "PASS")
            self.assertEqual(doc_checks["hooks_claude"], "PASS")
            self.assertEqual(doc_checks["hook_exec_claude"], "PASS")
            self.assertEqual(doc_checks["bg_distill"], "PASS")

            status = run("f-hooks", "status", "--json")
            self.assertEqual(status.returncode, 0, status.stdout + status.stderr)
            st_checks = {c["id"]: c["status"] for c in json.loads(status.stdout)["checks"]}
            self.assertEqual(st_checks["bg_distill"], "PASS")


if __name__ == "__main__":
    unittest.main()
