"""Integration tests for install.sh, f-new-project, f-verify-merge, f-gc, and f-check."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
INSTALLER = REPO_ROOT / "install.sh"
NEW_PROJECT = REPO_ROOT / "bin" / "f-new-project"
VERIFY_MERGE = REPO_ROOT / "bin" / "f-verify-merge"
F_GC = REPO_ROOT / "bin" / "f-gc"
F_CHECK = REPO_ROOT / "bin" / "f-check"


class TestInstallAndBootstrap(unittest.TestCase):
    def test_installer_dry_run_and_apply_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            fake_home = base / "home"
            fake_home.mkdir()
            prefix = fake_home / ".local"

            env = os.environ.copy()
            env["HOME"] = str(fake_home)
            env["XDG_CONFIG_HOME"] = str(fake_home / ".config")
            env["XDG_DATA_HOME"] = str(fake_home / ".local" / "share")

            # 1. Dry run must exit 0 and write nothing
            dry = subprocess.run(
                ["bash", str(INSTALLER), "--dry-run", "--prefix", str(prefix), "--with-skills", "--with-claude", "--with-grok"],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("dry-run", dry.stdout)
            self.assertFalse((prefix / "bin").exists())
            self.assertFalse((fake_home / ".config" / "f-team" / "config.env").exists())

            # 2. Real install
            res = subprocess.run(
                ["bash", str(INSTALLER), "--prefix", str(prefix), "--with-skills", "--with-claude", "--with-grok"],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("Done!", res.stdout)
            for tool in (
                "f-guard-safety.py",
                "f-pre-commit",
                "f-check",
                "f-codemap",
                "f-verify-merge",
                "f-gc",
                "f-task-sync",
                "f-notify",
                "f-new-project",
                "f-decide",
                "f-bootstrap",
                "f-verify",
                "f-memory-distill",
                "f-memory-distill-bg",
                "f-ship-preflight",
            ):
                link = prefix / "bin" / tool
                self.assertTrue(link.is_symlink(), f"missing symlink: {link}")
                self.assertEqual(link.resolve(), (REPO_ROOT / "bin" / tool).resolve())

            for skill in ("factory-setup-doctor", "memory-distill", "task-loop", "ship-review", "product-discovery", "grill-me", "pipeline-builder"):
                self.assertTrue((fake_home / ".agents" / "skills" / skill).is_symlink())
                self.assertTrue((fake_home / ".claude" / "skills" / skill).is_symlink())
                self.assertTrue((fake_home / ".grok" / "skills" / skill).is_symlink())

            cfg = fake_home / ".config" / "f-team" / "config.env"
            self.assertTrue(cfg.is_file())
            cfg.write_text("# user customized\nFTEAM_PROTECTED_ROOTS='custom'\n", encoding="utf-8")

            # 3. Second run must be idempotent and NEVER overwrite user config.env
            subprocess.run(
                ["bash", str(INSTALLER), "--prefix", str(prefix), "--with-skills"],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("# user customized", cfg.read_text(encoding="utf-8"))

    def test_new_project_bootstraps_python_node_go(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ws = base / "workspace"
            active = base / "active"
            env = os.environ.copy()
            env["FTEAM_ACTIVE_DIR"] = str(active)
            env["FTEAM_CONFIG"] = str(base / "nonexistent.env")

            for stack in ("python", "node", "go"):
                name = f"sample-{stack}"
                subprocess.run(
                    ["bash", str(NEW_PROJECT), name, "--root", str(ws), "--stack", stack],
                    env=env,
                    capture_output=True,
                    text=True,
                    check=True,
                )
                proj = ws / name
                self.assertTrue((proj / ".git").is_dir())
                self.assertTrue((proj / ".git" / "hooks" / "pre-commit").is_symlink())
                self.assertIn(name, (proj / "AGENTS.md").read_text(encoding="utf-8"))
                self.assertEqual((proj / "CLAUDE.md").read_text(encoding="utf-8").strip(), "@AGENTS.md")
                self.assertTrue((proj / ".github" / "workflows" / "ci.yml").is_file())
                self.assertTrue((proj / "docs" / "CODEMAP.md").is_file())
                contract = active / name / "mvp.md"
                self.assertTrue(contract.is_file())
                self.assertIn(f"project: {name}", contract.read_text(encoding="utf-8"))

    def test_verify_merge_gc_and_check_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            repo = base / "repo"
            wt_clean = base / "wt-clean"
            wt_dirty = base / "wt-dirty"
            repo.mkdir()

            def git(*args: str, cwd: Path = repo) -> str:
                p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True)
                return p.stdout.strip()

            git("init", "-b", "main")
            git("config", "user.email", "dev@example.com")
            git("config", "user.name", "F-Team Test")
            (repo / "app.py").write_text("def ok() -> int:\n    return 1\n", encoding="utf-8")
            subprocess.run(
                [sys.executable, "-B", str(REPO_ROOT / "bin" / "f-codemap"), str(repo), "--write"],
                check=True,
                capture_output=True,
            )
            git("add", ".")
            git("commit", "-m", "initial commit")
            main_sha = git("rev-parse", "HEAD")

            # Verify f-check passes on clean python repo with fresh CODEMAP
            chk = subprocess.run(["bash", str(F_CHECK), str(repo)], capture_output=True, text=True, check=True)
            self.assertIn("f-check PASS", chk.stdout)

            # Verify f-verify-merge succeeds on main commit and fails on unmerged branch commit
            vm_ok = subprocess.run(
                ["bash", str(VERIFY_MERGE), str(repo), main_sha, "--ref", "main", "--no-fetch", "--require-clean"],
                capture_output=True,
                text=True,
                check=True,
            )
            data_ok = json.loads(vm_ok.stdout)
            self.assertTrue(data_ok["ok"])
            self.assertTrue(data_ok["on_first_parent"])
            self.assertTrue(data_ok["clean_tree"])

            # Create a merged branch with a clean worktree + another merged branch with a dirty worktree
            git("worktree", "add", str(wt_clean), "-b", "feat/merged-clean")
            git("worktree", "add", str(wt_dirty), "-b", "feat/merged-dirty")
            (wt_dirty / "untracked.txt").write_text("do not delete me\n", encoding="utf-8")

            # Also create an unmerged branch to prove f-verify-merge rejects it
            git("checkout", "-b", "feat/unmerged")
            (repo / "wip.py").write_text("x = 1\n", encoding="utf-8")
            git("add", "wip.py")
            git("commit", "-m", "wip")
            wip_sha = git("rev-parse", "HEAD")
            git("checkout", "main")

            vm_fail = subprocess.run(
                ["bash", str(VERIFY_MERGE), str(repo), wip_sha, "--ref", "main", "--no-fetch"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(vm_fail.returncode, 1)
            self.assertFalse(json.loads(vm_fail.stdout)["verified"])

            # Run f-gc --all-merged --dry-run then apply
            gc_dry = subprocess.run(
                [sys.executable, str(F_GC), str(repo), "--all-merged", "--dry-run"],
                capture_output=True,
                text=True,
                check=True,
            )
            d_dry = json.loads(gc_dry.stdout)
            self.assertEqual(d_dry["worktrees_removed"], 1)
            self.assertTrue(wt_clean.exists())

            gc_apply = subprocess.run(
                [sys.executable, str(F_GC), str(repo), "--all-merged"],
                capture_output=True,
                text=True,
                check=True,
            )
            d_apply = json.loads(gc_apply.stdout)
            self.assertEqual(d_apply["worktrees_removed"], 1)
            self.assertFalse(wt_clean.exists(), "clean merged worktree must be removed")
            self.assertTrue(wt_dirty.exists(), "dirty worktree must be preserved")
            self.assertIn("feat/unmerged", git("branch", "--list"))

    def test_f_check_catches_syntax_error_in_second_shell_script(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "a_good.sh").write_text("#!/usr/bin/env bash\necho ok\n", encoding="utf-8")
            (repo / "b_broken.sh").write_text("#!/usr/bin/env bash\nif true; then\n  echo missing_fi\n", encoding="utf-8")
            env = os.environ.copy()
            env["FTEAM_SKIP_CODEMAP"] = "1"
            res = subprocess.run(["bash", str(F_CHECK), str(repo)], env=env, capture_output=True, text=True, check=False)
            self.assertNotEqual(res.returncode, 0, "f-check must fail when the 2nd shell script has a syntax error")
            self.assertIn("b_broken.sh", res.stderr)


if __name__ == "__main__":
    unittest.main()
