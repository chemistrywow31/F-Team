"""Unit tests for bin/f-pre-commit L2 automatic lint & secret hook."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HOOK = REPO_ROOT / "bin" / "f-pre-commit"


class TestPreCommit(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        subprocess.run(["git", "init", "-b", "main"], cwd=self.repo, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "dev@example.com"], cwd=self.repo, check=True)
        subprocess.run(["git", "config", "user.name", "F-Team Test"], cwd=self.repo, check=True)
        hook_dst = self.repo / ".git" / "hooks" / "pre-commit"
        hook_dst.symlink_to(HOOK)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def try_commit(self, filename: str, content: str) -> subprocess.CompletedProcess[str]:
        p = self.repo / filename
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        subprocess.run(["git", "add", filename], cwd=self.repo, check=True)
        return subprocess.run(
            ["git", "commit", "-m", f"test {filename}"],
            cwd=self.repo,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_blocks_secrets_private_key_bad_json_and_bad_python(self) -> None:
        r_secret = self.try_commit(".env", "API_TOKEN=123\n")
        self.assertNotEqual(r_secret.returncode, 0)
        self.assertIn("[secret]", r_secret.stderr)
        subprocess.run(["git", "rm", "--cached", ".env"], cwd=self.repo, check=True, capture_output=True)

        # Dynamically assemble private key header to avoid embedding a literal header in test code
        dashes = "-" * 5
        pk_header = f"{dashes}BEGIN RSA PRIVATE KEY{dashes}\n"
        r_pk = self.try_commit("leaked.txt", pk_header + "body\n")
        self.assertNotEqual(r_pk.returncode, 0)
        self.assertIn("[secret]", r_pk.stderr)
        subprocess.run(["git", "rm", "--cached", "leaked.txt"], cwd=self.repo, check=True, capture_output=True)

        r_json = self.try_commit("broken.json", "{bad json")
        self.assertNotEqual(r_json.returncode, 0)
        self.assertIn("[json]", r_json.stderr)
        subprocess.run(["git", "rm", "--cached", "broken.json"], cwd=self.repo, check=True, capture_output=True)

        r_py = self.try_commit("bad.py", "def f():\n    return undefined_var_xyz\n")
        self.assertNotEqual(r_py.returncode, 0)
        self.assertTrue("[ruff]" in r_py.stderr or "[py_compile]" in r_py.stderr, r_py.stderr)
        subprocess.run(["git", "rm", "--cached", "bad.py"], cwd=self.repo, check=True, capture_output=True)

    def test_allows_clean_code_json_and_env_example(self) -> None:
        r_ok = self.try_commit(".env.example", "FOO=bar\n")
        self.assertEqual(r_ok.returncode, 0, r_ok.stderr)

        r_json = self.try_commit("ok.json", '{"ok": true}\n')
        self.assertEqual(r_json.returncode, 0, r_json.stderr)

        # Adding a source file without docs/CODEMAP.md is now blocked by default
        r_missing_map = self.try_commit("good.py", "def add(a: int, b: int) -> int:\n    return a + b\n")
        self.assertNotEqual(r_missing_map.returncode, 0)
        self.assertIn("[codemap]", r_missing_map.stderr)

        # Refreshing and staging docs/CODEMAP.md lets the clean commit pass
        subprocess.run(
            ["python3", "-B", str(REPO_ROOT / "bin" / "f-codemap"), str(self.repo), "--write"],
            check=True,
            capture_output=True,
        )
        subprocess.run(["git", "add", "docs/CODEMAP.md"], cwd=self.repo, check=True)
        r_py = subprocess.run(
            ["git", "commit", "-m", "test good.py with codemap"],
            cwd=self.repo,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(r_py.returncode, 0, r_py.stderr)


if __name__ == "__main__":
    unittest.main()
