"""Docs <-> CLI alignment: links resolve, documented commands and flags exist, rules are present."""

from __future__ import annotations

import re
import subprocess
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
BIN = REPO / "bin"

# Companion `tracking-task` commands that the docs are allowed to reference (its install-cli link list).
KNOWN_TT = {
    "tt-sync", "tt-sense", "tt-sre", "tt-verify-merge", "tt-gc", "tt-mem", "tt-mail", "tt-mcp",
    "tt-hub-mcp", "tt-hubd", "tt-hub-sync", "tt-serve", "tt-track", "tt-hook-ping", "tt-hook-ping.sh",
    "tt-hub-webhook-pusher",
    "tt-hub",  # MCP server name used in `claude mcp add tt-hub -- tt mcp`
}
# `f-` words that are names, not CLIs.
F_NOT_CLI = re.compile(r"^f-team")
STALE = {
    "~/.grok/hooks.json": "Grok global hooks are drop-in files under ~/.grok/hooks/",
    "GROK.md": "Grok reads ~/.grok/AGENTS.md",
    "config/mcp.json": "unverified Antigravity MCP path",
    "12 支": "the CLI count is 14",
    "12 `f-": "the CLI count is 14",
}
IN_PLACE_MARKERS = ("--append-note", "原地更新", "in place")
QUEUED_STATES = re.compile(r"`waiting`\s*/\s*`ready`\s*/\s*`todo`")
# The hook inventory documents the legacy single-file location on purpose (as something to migrate away from).
STALE_EXEMPT = {("docs/06-harness-hooks.md", "~/.grok/hooks.json")}
CODE_SPAN = re.compile(r"`([^`\n]+)`")
TOKEN = re.compile(r"(?<![\w./-])((?:f|tt)-[a-z][a-z0-9]*(?:-[a-z0-9]+)*(?:\.py|\.sh)?)(?![\w-])")
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
FLAG = re.compile(r"(?<![\w-])--[a-z][a-z0-9-]*")  # also matches optional forms such as `[--title]`
SPLIT = re.compile(r"\|\||&&|[|;]|\$\(")


def tracked_markdown() -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard", "*.md"],
        cwd=REPO, capture_output=True, text=True, check=True,
    ).stdout.split("\n")
    return [REPO / line for line in out if line]


def code_segments(text: str) -> list[str]:
    """Fenced code lines plus inline code spans."""
    segments: list[str] = []
    in_fence = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            segments.append(line)
        else:
            segments.extend(CODE_SPAN.findall(line))
    return segments


def invocations(text: str, prefix: str) -> list[tuple[str, list[str]]]:
    """(command, [--flags]) for each documented invocation whose command starts with `prefix`."""
    found: list[tuple[str, list[str]]] = []
    for segment in code_segments(text):
        for piece in SPLIT.split(segment.split(" # ")[0]):
            words = piece.strip().split()
            while words and (words[0] in {"python3", "bash", "sh"} or "=" in words[0]):
                words = words[1:]
            if not words:
                continue
            command = words[0].rsplit("/", 1)[-1].strip("\"'")
            if not command.startswith(prefix):
                continue
            flags = [m.group(0) for w in words[1:] for m in [FLAG.search(w)] if m]
            found.append((command, flags))
    return found


class DocsAlignmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.docs = {path: path.read_text(encoding="utf-8") for path in tracked_markdown()}
        cls.clis = {p.name for p in BIN.iterdir() if p.is_file()}

    def test_relative_links_resolve(self) -> None:
        broken = []
        for path, text in self.docs.items():
            for target in LINK.findall(text):
                if re.match(r"[a-z]+:", target) or target.startswith("#") or "<" in target:
                    continue
                if not (path.parent / target.split("#")[0]).exists():
                    broken.append(f"{path.relative_to(REPO)} -> {target}")
        self.assertEqual(broken, [])

    def test_documented_commands_exist(self) -> None:
        unknown = set()
        for path, text in self.docs.items():
            for token in TOKEN.findall(text):
                if token.startswith("f-"):
                    if not F_NOT_CLI.match(token) and token not in self.clis:
                        unknown.add(f"{path.relative_to(REPO)}: {token}")
                elif token not in KNOWN_TT:
                    unknown.add(f"{path.relative_to(REPO)}: {token}")
        self.assertEqual(sorted(unknown), [])

    def test_documented_flags_exist_in_cli_source(self) -> None:
        sources = {name: (BIN / name).read_text(encoding="utf-8") for name in self.clis}
        sources["install.sh"] = (REPO / "install.sh").read_text(encoding="utf-8")
        missing = set()
        checked = 0
        for path, text in self.docs.items():
            for prefix in ("f-", "install.sh"):
                for command, flags in invocations(text, prefix):
                    source = sources.get(command)
                    if source is None:
                        continue
                    for flag in flags:
                        checked += 1
                        if flag not in source:
                            missing.add(f"{path.relative_to(REPO)}: {command} {flag}")
        self.assertEqual(sorted(missing), [])
        self.assertGreater(checked, 100, "flag extraction found suspiciously few documented flags")

    def test_every_cli_and_subcommand_is_documented(self) -> None:
        """Reverse direction: nothing a CLI offers is missing from the docs."""
        corpus = "\n".join(self.docs.values())
        undocumented = []
        for name in sorted(self.clis):
            if name not in corpus:
                undocumented.append(name)
            source = (BIN / name).read_text(encoding="utf-8")
            for sub in re.findall(r"add_parser\(\s*\"([a-z-]+)\"", source):
                if not re.search(rf"{re.escape(name)}\s+{re.escape(sub)}(?![\w-])", corpus):
                    undocumented.append(f"{name} {sub}")
        self.assertEqual(undocumented, [])

    def test_every_add_instruction_carries_the_in_place_rule(self) -> None:
        lacking = [
            str(path.relative_to(REPO))
            for path, text in self.docs.items()
            if re.search(r"(f-task-sync|tt-sync) add\b", text) and not any(m in text for m in IN_PLACE_MARKERS)
        ]
        self.assertEqual(lacking, [])

    def test_rule_is_stated_in_the_core_guides(self) -> None:
        for rel in (
            "README.md",
            "docs/LLM-OPERATIONS.md",
            "docs/PAIRING-WITH-TRACKING-TASK.md",
            "docs/03-workflows.md",
            "skills/task-loop/SKILL.md",
            "templates/orca-bots/dispatcher/SOUL.md",
            "templates/orca-bots/project-lead/SOUL.md",
            "templates/pattern-b/AGENTS.md",
            "templates/AGENTS.template.md",
            "templates/pattern-b/RUNNER-GUARDRAILS.md",
        ):
            text = self.docs[REPO / rel]
            self.assertTrue("--append-note" in text, f"{rel}: in-place update command missing")
            self.assertTrue(QUEUED_STATES.search(text), f"{rel}: queued states (waiting/ready/todo) missing")

    def test_stale_paths_and_counts_are_gone(self) -> None:
        hits = []
        files = dict(self.docs)
        for extra in list((REPO / "hooks").glob("*")) + list((REPO / "templates").rglob("*.example")):
            if extra.is_file():
                files[extra] = extra.read_text(encoding="utf-8")
        for path, text in files.items():
            for needle, why in STALE.items():
                if needle in text and (str(path.relative_to(REPO)), needle) not in STALE_EXEMPT:
                    hits.append(f"{path.relative_to(REPO)}: {needle!r} ({why})")
        self.assertEqual(hits, [])

    def test_codemap_stays_within_budget(self) -> None:
        lines = (REPO / "docs" / "CODEMAP.md").read_text(encoding="utf-8").splitlines()
        self.assertLessEqual(len(lines), 160)

    def test_codemap_title_names_the_project_not_a_checkout_folder(self) -> None:
        """Regenerating the map inside a linked worktree must not publish that folder's name."""
        title = (REPO / "docs" / "CODEMAP.md").read_text(encoding="utf-8").splitlines()[0]
        self.assertEqual(title, "# F-Team — Architecture & Helper Map (CODEMAP)")


if __name__ == "__main__":
    unittest.main()
