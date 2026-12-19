"""Unit tests for bin/f-codemap generator (Go/Python/TS/JS/Shell + MANUAL_NOTES)."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BIN = REPO_ROOT / "bin" / "f-codemap"


class TestCodemap(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        subprocess.run(["git", "init", "-b", "main"], cwd=self.repo, check=True, capture_output=True)
        (self.repo / "app.py").write_text("def start_server():\n    pass\n", encoding="utf-8")
        (self.repo / "lib").mkdir()
        (self.repo / "lib" / "helpers.py").write_text(
            "def fmt_money(x):\n    return x\ndef _priv():\n    pass\n",
            encoding="utf-8",
        )
        (self.repo / "lib" / "fake_store.py").write_text("class FakeStore:\n    pass\n", encoding="utf-8")
        (self.repo / "pkg").mkdir()
        (self.repo / "pkg" / "worker.go").write_text(
            "package pkg\nfunc RunWorker() {}\nfunc internal() {}\n",
            encoding="utf-8",
        )
        (self.repo / "web").mkdir()
        (self.repo / "web" / "client.ts").write_text(
            "export function fetchItems() { return []; }\n",
            encoding="utf-8",
        )
        (self.repo / "scripts").mkdir()
        (self.repo / "scripts" / "deploy.sh").write_text(
            "#!/usr/bin/env bash\ndeploy_release() {\n  echo ok\n}\n",
            encoding="utf-8",
        )
        (self.repo / "bin").mkdir()
        (self.repo / "bin" / "cli-tool").write_text(
            "#!/usr/bin/env python3\ndef run_cli():\n    return 0\n",
            encoding="utf-8",
        )
        (self.repo / "tests").mkdir()
        (self.repo / "tests" / "test_app.py").write_text("def test_ok():\n    pass\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=self.repo, check=True)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_title_uses_the_project_name_even_when_run_inside_a_linked_worktree(self) -> None:
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
        subprocess.run([*git, "commit", "-q", "-m", "init"], cwd=self.repo, check=True, capture_output=True)
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        worktree = Path(scratch.name) / "scratch-branch-folder"
        subprocess.run([*git, "worktree", "add", "-q", "-b", "wt", str(worktree)], cwd=self.repo, check=True, capture_output=True)

        primary = subprocess.run([sys.executable, str(BIN), str(self.repo)], check=True, capture_output=True, text=True).stdout
        linked = subprocess.run([sys.executable, str(BIN), str(worktree)], check=True, capture_output=True, text=True).stdout
        expected = f"# {self.repo.resolve().name} — Architecture & Helper Map (CODEMAP)"
        self.assertEqual(primary.splitlines()[0], expected)
        self.assertEqual(linked.splitlines()[0], expected, "a worktree folder name must never become the title")
        self.assertNotIn("scratch-branch-folder", linked)

    def test_generates_compact_map_and_preserves_manual_notes(self) -> None:
        subprocess.run([sys.executable, str(BIN), str(self.repo), "--write"], check=True, capture_output=True)
        cmap = self.repo / "docs" / "CODEMAP.md"
        text = cmap.read_text(encoding="utf-8")

        self.assertIn("`app.py`", text)
        self.assertIn("`lib/helpers.py`", text)
        self.assertIn("fmt_money", text)
        self.assertIn("RunWorker", text)
        self.assertIn("fetchItems", text)
        self.assertIn("deploy_release", text)
        self.assertIn("run_cli", text)
        self.assertNotIn("_priv", text)
        self.assertNotIn("fake_store.py", text)
        self.assertNotIn("test_app.py", text)
        self.assertLessEqual(len(text.splitlines()), 160)

        # Customize MANUAL_NOTES and verify verbatim preservation on refresh
        marker_start = "<!-- MANUAL_NOTES_START -->"
        marker_end = "<!-- MANUAL_NOTES_END -->"
        custom_block = f"{marker_start}\n- Core billing pipeline: `app.py` -> `lib/helpers.py`\n{marker_end}"
        s_idx = text.index(marker_start)
        e_idx = text.index(marker_end) + len(marker_end)
        cmap.write_text(text[:s_idx] + custom_block + text[e_idx:], encoding="utf-8")

        subprocess.run([sys.executable, str(BIN), str(self.repo), "--write"], check=True, capture_output=True)
        text2 = cmap.read_text(encoding="utf-8")
        self.assertIn("Core billing pipeline: `app.py` -> `lib/helpers.py`", text2)
        self.assertLessEqual(len(text2.splitlines()), 160)


if __name__ == "__main__":
    unittest.main()
