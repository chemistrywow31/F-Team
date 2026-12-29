"""Public open-source zero-leak sanitization guard for F-Team.

Scans every file in the repository using generic public-repo hygiene rules:
1. No hardcoded personal OS home directory paths (always use $HOME or ~/).
2. No real secret or token material (private keys, GitHub PATs, AWS/Google/Slack/sk- keys).
3. No private LAN or Tailscale IP addresses / hostnames (non-RFC5737).
4. No non-example email domains.
5. Optional machine-local private denylist loaded from `FTEAM_AUDIT_TERMS_FILE`
   (or `~/.config/f-team/audit-terms.txt` when present on a developer workstation;
   cleanly skipped when absent in public CI).
"""

from __future__ import annotations

import json
import os
import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", "__pycache__", ".ruff_cache", ".pytest_cache", ".venv", "venv", "node_modules"}

GENERIC_LEAK_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("macos-home-path", re.compile("/" + "Users" + "/[A-Za-z0-9._-]+")),
    ("linux-home-path", re.compile("/" + "home" + "/[A-Za-z0-9._-]+")),
    (
        "private-lan-or-cgnat-ip",
        re.compile(
            r"\b(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}"
            r"|192\.168\.\d{1,3}\.\d{1,3}"
            r"|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}"
            r"|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3})\b"
        ),
    ),
    ("tailscale-hostname", re.compile(r"\b[A-Za-z0-9-]+\.ts\.net\b", re.IGNORECASE)),
]

# Assemble secret-prefix regexes from fragments so this test never embeds forbidden literals
SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("private-key-header", re.compile("-----BEGIN " + r"[A-Z0-9 ]*" + "PRIVATE " + "KEY-----")),
    ("github-pat", re.compile(r"\b(" + "ghp" + "_" + r"[A-Za-z0-9]{20,}|" + "github" + "_pat_" + r"[A-Za-z0-9_]{20,})\b")),
    ("aws-access-key", re.compile(r"\b" + "AK" + "IA" + r"[0-9A-Z]{16}\b")),
    ("google-api-key", re.compile(r"\b" + "AI" + "za" + r"[0-9A-Za-z_-]{35}\b")),
    ("slack-token", re.compile(r"\b" + "xo" + r"x[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("api-sk-key", re.compile(r"\b" + "sk" + r"-(?:proj-|ant-)?[A-Za-z0-9_-]{24,}\b")),
]

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
ALLOWED_EMAIL_DOMAINS = {"example.com", "example.org", "users.noreply.github.com"}


def load_optional_local_audit_terms() -> list[tuple[str, re.Pattern[str]]]:
    """Load optional developer-local denylist terms from FTEAM_AUDIT_TERMS_FILE if present."""
    raw = os.environ.get("FTEAM_AUDIT_TERMS_FILE")
    if raw:
        path = Path(os.path.expanduser(raw))
    else:
        cfg_root = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
        path = cfg_root / "f-team" / "audit-terms.txt"

    if not path.is_file():
        return []

    patterns: list[tuple[str, re.Pattern[str]]] = []
    for idx, raw_line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("re:"):
            patterns.append((f"local-term-{idx}", re.compile(line[3:], re.IGNORECASE)))
        else:
            patterns.append((f"local-term-{idx}", re.compile(re.escape(line), re.IGNORECASE)))
    return patterns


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
        local_terms = load_optional_local_audit_terms()

        for path in iter_repo_files():
            rel = path.relative_to(REPO_ROOT).as_posix()
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue

            for lineno, line in enumerate(text.splitlines(), start=1):
                for label, pat in GENERIC_LEAK_PATTERNS:
                    if pat.search(line):
                        violations.append(f"{rel}:{lineno}: leak pattern [{label}]")
                for label, pat in SECRET_PATTERNS:
                    if pat.search(line):
                        violations.append(f"{rel}:{lineno}: secret pattern [{label}]")
                for label, pat in local_terms:
                    if pat.search(line):
                        violations.append(f"{rel}:{lineno}: external audit term [{label}]")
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

        # 2. Standalone SRE mailbox schema/writer and tracking-task pairing doc exist
        self.assertTrue((REPO_ROOT / "templates" / "sre-webhook" / "sre-mailbox-init.sql").is_file())
        self.assertTrue((REPO_ROOT / "templates" / "sre-webhook" / "sre-mailbox-enqueue.py.example").is_file())
        self.assertTrue((REPO_ROOT / "docs" / "PAIRING-WITH-TRACKING-TASK.md").is_file())

        # 3. All template JSON files parse cleanly and 7-stage pipeline conforms to Schema v1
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
        self.assertIn("closed", by_id["done"]["aliases"])

        # 3b. Generic non-software dynamic pipeline templates conform strictly to tt Schema v1 (3-8 stages, sensing off)
        bp_keys = {"id", "name", "description", "theme", "stages", "sensing", "fast_tracks", "builtin"}
        st_keys = {
            "key", "label", "short_label", "room", "staffing", "state_hint",
            "shelf_label", "short_shelf_label", "keywords", "weight",
        }
        rooms = {"exec_suite", "multi_desk", "studio_lab", "review_gallery", "publish_gate"}
        for name in (
            "content-studio-5stage.json",
            "research-analysis-4stage.json",
            "video-factory-8stage.json",
        ):
            bp_path = REPO_ROOT / "templates" / "pipelines" / name
            self.assertTrue(bp_path.is_file(), f"missing non-software pipeline template: {name}")
            bp = json.loads(bp_path.read_text(encoding="utf-8"))
            self.assertLessEqual(set(bp), bp_keys, f"{name}: unexpected top-level keys")
            self.assertRegex(bp["id"], r"^[a-z0-9][a-z0-9_-]{0,39}$")
            self.assertTrue(1 <= len(bp["name"].strip()) <= 40, f"{name}: name must be 1..40 chars")
            self.assertLessEqual(len(bp.get("description", "")), 160, f"{name}: description must be <=160 chars")
            self.assertNotIn("/", bp["name"], f"{name}: ASCII slash not allowed in name")
            self.assertNotIn("/", bp.get("description", ""), f"{name}: ASCII slash not allowed in description")
            self.assertEqual(bp["sensing"], {"worktree_roles": False, "pr_ci": False})
            stages = bp["stages"]
            self.assertTrue(3 <= len(stages) <= 8, f"{name}: stage count must be 3..8")
            keys = [s["key"] for s in stages]
            self.assertEqual(len(keys), len(set(keys)), f"{name}: duplicate stage keys")
            for idx, st in enumerate(stages):
                self.assertLessEqual(set(st), st_keys, f"{name}: unexpected stage keys")
                self.assertRegex(st["key"], r"^[a-z0-9][a-z0-9_-]{0,24}$")
                self.assertTrue(1 <= len(st["label"].strip()) <= 16, f"{name}: {st['key']} label must be 1..16 chars")
                self.assertTrue(1 <= len(st["short_label"].strip()) <= 6, f"{name}: {st['key']} short_label must be 1..6 chars")
                self.assertNotIn("/", st["label"], f"{name}: {st['key']} ASCII slash not allowed in label")
                self.assertLessEqual(len(st.get("shelf_label", "")), 16)
                self.assertLessEqual(len(st.get("short_shelf_label", "")), 6)
                self.assertLessEqual(len(st.get("keywords", [])), 32)
                self.assertIn(st["room"], rooms)
                self.assertIn(st["state_hint"], {"running", "review", "closed"})
                is_terminal = idx == len(stages) - 1
                self.assertEqual(st["staffing"] == "terminal", is_terminal)
                if is_terminal:
                    self.assertEqual(st.get("shelf_label", ""), "")
                    self.assertEqual(st.get("short_shelf_label", ""), "")
                    self.assertEqual(st.get("keywords", []), [])

        vf = json.loads((REPO_ROOT / "templates" / "pipelines" / "video-factory-8stage.json").read_text(encoding="utf-8"))
        self.assertEqual(vf["id"], "video-factory-8stage")
        self.assertEqual(vf["theme"], "factory")
        self.assertEqual(vf["fast_tracks"], [])
        self.assertEqual(
            [s["key"] for s in vf["stages"]],
            ["brief", "lookdev", "storyboard", "render", "gate", "audio", "finish", "publish"],
        )
        vf_by_key = {s["key"]: s for s in vf["stages"]}
        self.assertEqual(
            {k: vf_by_key[k]["label"] for k in ("brief", "lookdev", "storyboard", "render")},
            {
                "brief": "Research & Brief",
                "lookdev": "Lookdev Cleanup",
                "storyboard": "Script & Prompts",
                "render": "Motion Render",
            },
        )
        self.assertNotIn("script", vf_by_key["brief"]["keywords"])
        self.assertNotIn("腳本", vf_by_key["brief"]["keywords"])
        self.assertIn("script", vf_by_key["storyboard"]["keywords"])
        self.assertIn("prompt", vf_by_key["storyboard"]["keywords"])
        self.assertNotIn("previz", vf_by_key["storyboard"]["keywords"])
        self.assertEqual(vf_by_key["publish"]["shelf_label"], "")
        self.assertEqual(vf_by_key["publish"]["short_shelf_label"], "")
        self.assertEqual(vf_by_key["publish"]["keywords"], [])
        vf_raw = json.dumps(vf, ensure_ascii=False).lower()
        for vendor_term in ("kl" + "ing", "higgs" + "field", "run" + "way", "so" + "ra", "mid" + "journey", "#" + "d16"):
            self.assertNotIn(vendor_term, vf_raw, f"video-factory-8stage.json leaked private/vendor term: {vendor_term}")

        # 4. Line-count hygiene invariants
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
