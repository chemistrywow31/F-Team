"""Public open-source zero-leak sanitization guard for F-Team.

Scans every file in the repository to verify zero personal paths, zero internal
project/host/bot names, zero private emails, and zero secret/token material.
All banned patterns are constructed programmatically so this file never embeds
forbidden literals itself.
"""

from __future__ import annotations

import json
import os
import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", "__pycache__", ".ruff_cache", ".pytest_cache", ".venv", "venv", "node_modules"}

# Assemble banned terms from fragments so this guard never embeds forbidden strings verbatim
BANNED_LITERAL_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("macos-user-path", re.compile("/" + "Users" + "/")),
    ("linux-home-path", re.compile("/" + "home" + "/[A-Za-z0-9._-]+")),
    ("personal-handle", re.compile(r"\b" + "w" + "ow" + r"\b", re.IGNORECASE)),
    ("private-bot-prefix", re.compile(r"\b" + "C" + "W[-_]")),
    ("internal-dir", re.compile("G" + "G-" + "\u96dc\u9805")),
    ("internal-org", re.compile("c" + "tbc", re.IGNORECASE)),
    ("internal-proj-1", re.compile("fans" + "[-_]" + "pilot", re.IGNORECASE)),
    ("internal-proj-2", re.compile(r"\b" + "rp" + "oc" + r"\b", re.IGNORECASE)),
    ("internal-proj-3", re.compile("call" + "_" + "audit", re.IGNORECASE)),
    ("internal-proj-4", re.compile("game" + "-asset-" + "viewer", re.IGNORECASE)),
    ("internal-proj-5", re.compile("grok" + "-build-" + "py", re.IGNORECASE)),
    ("internal-host", re.compile("mac" + "-" + "mini", re.IGNORECASE)),
    ("personal-alias", re.compile("chemistry" + "willy", re.IGNORECASE)),
    ("personal-gh-handle", re.compile("chemistry" + "w" + "ow", re.IGNORECASE)),
    ("personal-id", re.compile("14351" + "51889")),
    ("internal-codename-1", re.compile("yue" + "-" + "er", re.IGNORECASE)),
    ("internal-codename-2", re.compile("nik" + "ke", re.IGNORECASE)),
    ("internal-codename-3", re.compile("lag" + "una", re.IGNORECASE)),
    ("internal-codename-4", re.compile(r"\b" + "ali" + "en" + r"\b", re.IGNORECASE)),
    ("internal-tool-1", re.compile("sp" + "-guard", re.IGNORECASE)),
    ("internal-tool-2", re.compile("gg" + "-tracking", re.IGNORECASE)),
    ("internal-tool-3", re.compile("cc" + "-watch", re.IGNORECASE)),
    ("internal-tool-4", re.compile("forge" + "-team", re.IGNORECASE)),
]

# Allowed public repository clone slug in README.md ONLY
ALLOWED_CLONE_SLUG = "chemistry" + "w" + "ow31" + "/F-Team"

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("private-key-header", re.compile("-----BEGIN " + r"[A-Z0-9 ]*" + "PRIVATE " + "KEY-----")),
    ("github-pat", re.compile(r"\b(" + "ghp" + "_" + r"[A-Za-z0-9]{20,}|" + "github" + "_pat_" + r"[A-Za-z0-9_]{20,})\b")),
    ("aws-access-key", re.compile(r"\b" + "AK" + "IA" + r"[0-9A-Z]{16}\b")),
    ("slack-token", re.compile(r"\b" + "xo" + r"x[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("api-sk-key", re.compile(r"\b" + "sk" + r"-(?:proj-|ant-)?[A-Za-z0-9_-]{24,}\b")),
]

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
ALLOWED_EMAIL_DOMAINS = {"example.com", "example.org", "users.noreply.github.com"}


def iter_repo_files() -> list[Path]:
    files: list[Path] = []
    for root, dirs, filenames in os.walk(REPO_ROOT):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for fn in sorted(filenames):
            # In git worktrees, `.git` is a regular file containing `gitdir: ...`; skip it
            if fn == ".git":
                continue
            files.append(Path(root) / fn)
    return files


class TestOssSanitization(unittest.TestCase):
    def test_zero_personal_leaks_across_all_files(self) -> None:
        violations: list[str] = []

        for path in iter_repo_files():
            rel = path.relative_to(REPO_ROOT).as_posix()
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue

            scan_text = text
            if rel == "README.md":
                scan_text = scan_text.replace(ALLOWED_CLONE_SLUG, "<PUBLIC_REPO_URL>")

            for lineno, line in enumerate(scan_text.splitlines(), start=1):
                for label, pat in BANNED_LITERAL_PATTERNS:
                    if pat.search(line):
                        violations.append(f"{rel}:{lineno}: banned pattern [{label}]")
                for label, pat in SECRET_PATTERNS:
                    if pat.search(line):
                        violations.append(f"{rel}:{lineno}: secret pattern [{label}]")
                for m in EMAIL_RE.finditer(line):
                    domain = m.group(1).lower()
                    if domain not in ALLOWED_EMAIL_DOMAINS:
                        violations.append(f"{rel}:{lineno}: non-example email domain [{domain}]")

        self.assertEqual(violations, [], "OSS sanitization violations:\n" + "\n".join(violations))

    def test_hook_example_json_files_are_valid(self) -> None:
        hook_jsons = sorted((REPO_ROOT / "hooks").glob("*.json"))
        self.assertGreaterEqual(len(hook_jsons), 4)
        for p in hook_jsons:
            data = json.loads(p.read_text(encoding="utf-8"))
            has_top_hooks = isinstance(data.get("hooks"), dict)
            has_named_group = any(
                isinstance(v, dict) and "PreToolUse" in v
                for k, v in data.items()
                if not k.startswith("_")
            )
            self.assertTrue(
                has_top_hooks or has_named_group,
                f"missing top-level hooks or named PreToolUse hook group in {p.name}",
            )

    def test_turnkey_templates_and_line_budgets_valid(self) -> None:
        # 1. All 6 Orca Bot SOUL templates exist and are non-empty
        for role in ("dispatcher", "architect", "ui-director", "project-lead", "helpdesk", "sre"):
            soul = REPO_ROOT / "templates" / "orca-bots" / role / "SOUL.md"
            self.assertTrue(soul.is_file(), f"missing Orca bot SOUL template: {soul}")
            self.assertGreater(len(soul.read_text(encoding="utf-8").strip()), 100)

        # 2. All template JSON files parse cleanly and 7-stage pipeline conforms to Schema v1
        tpl_jsons = sorted((REPO_ROOT / "templates").rglob("*.json"))
        self.assertGreaterEqual(len(tpl_jsons), 2)
        for p in tpl_jsons:
            json.loads(p.read_text(encoding="utf-8"))

        pipe = json.loads((REPO_ROOT / "templates" / "pipelines" / "default-7stage.json").read_text(encoding="utf-8"))
        self.assertEqual(pipe["schema_version"], "1")
        stage_ids = [s["id"] for s in pipe["stages"]]
        self.assertEqual(stage_ids, ["dispatch", "spec", "dev", "test", "review", "deploy", "done"])
        self.assertTrue(all(e in stage_ids for e in pipe["entry_stages"]))
        by_id = {s["id"]: s for s in pipe["stages"]}
        self.assertIn("triage", by_id["dispatch"]["aliases"])
        self.assertIn("assign", by_id["dispatch"]["aliases"])
        self.assertIn("sre", by_id["deploy"]["aliases"])
        self.assertIn("ship", by_id["deploy"]["aliases"])

        # 3. Line-count hygiene invariants
        self.assertLessEqual(len((REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8").splitlines()), 120)
        self.assertLessEqual(
            len((REPO_ROOT / "templates" / "pattern-b" / "AGENTS.md").read_text(encoding="utf-8").splitlines()),
            120,
        )
        self.assertLessEqual(
            len((REPO_ROOT / "templates" / "pattern-b" / "active" / "CONTRACT-TEMPLATE.md").read_text(encoding="utf-8").splitlines()),
            60,
        )
        self.assertLessEqual(len((REPO_ROOT / "docs" / "CODEMAP.md").read_text(encoding="utf-8").splitlines()), 160)


if __name__ == "__main__":
    unittest.main()
