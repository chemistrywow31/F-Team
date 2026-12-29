"""Docs <-> CLI alignment: links resolve, documented commands and flags exist, rules are present."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import clean_env, load_script

REPO = Path(__file__).resolve().parents[1]
BIN = REPO / "bin"
SKILLS = REPO / "skills"
HUMAN_README = REPO / "README.md"
AGENT_README = REPO / "AGENT-README.md"
DOCTOR_SKILL = SKILLS / "factory-setup-doctor" / "SKILL.md"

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
    "12 支": "the CLI count is 17",
    "12 `f-": "the CLI count is 17",
    "4 份可攜式": "the skill count is 7",
    "5 份可攜式": "the skill count is 7",
    "6 份可攜式": "the skill count is 7",
    "14 支": "the CLI count is 17",
    "14 `f-": "the CLI count is 17",
    "15 支": "the CLI count is 17",
    "15 `f-": "the CLI count is 17",
    "16 支": "the CLI count is 17",
    "16 `f-": "the CLI count is 17",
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
HEADING = re.compile(r"^#{1,6}\s+(.*?)\s*$")
FENCE = re.compile(r"^```(\w*)\s*$")

# CLIs whose `--help` is side-effect free. Never add `f-new-project`, `f-check` or `f-pre-commit`:
# they do not implement `--help` and would act on the argument instead.
HELP_SAFE = (
    "f-bootstrap", "f-codemap", "f-decide", "f-gc", "f-hook-lifecycle", "f-hooks", "f-notify",
    "f-task-sync", "f-verify", "f-memory-distill", "f-memory-distill-bg", "f-ship-preflight", "install.sh",
)

# `tracking-task` invocations the three entry files (README, AGENT-README, factory-setup-doctor) may use,
# each checked against that repository's own `--help`. A command or flag outside this table fails the
# suite, so the entry files cannot drift onto an unverified `tt` interface. Set FTEAM_TT_REPO to a
# `tracking-task` checkout to re-verify the table against the live `--help` output.
TT_PINNED: dict[str, set[str]] = {
    "tt doctor": {"--harness", "--strict", "--json"},
    "tt onboard install": {"--harness", "--dry-run"},
    "tt mcp": set(),
    "tt-sync add": {"--stage", "--complexity", "--no-wake"},
    "tt-sync update": {"--append-note", "--note", "--no-wake"},
    "tt-sync board": set(),
    "tt-mem match": {"--project", "--no-record-hit", "--json"},
    "tt-track migrate": {"--ai-native"},
    "tt-sense": {"--dry-run"},
    "tt-serve": {"--port"},
    "install-cli": {"--dry-run", "--init-config", "--with-skills", "--with-hooks", "--harness", "--doctor"},
    "install-ui": {"--python", "--port"},
}
TT_WITH_SUBCOMMANDS = ("tt", "tt-sync", "tt-mem", "tt-track")

# Doctor check ids and message fragments the repair decision tree is keyed on.
DOCTOR_CHECK_IDS = (
    "hooks_<runner>", "hook_exec_<runner>", "guardrails_<runner>", "codex_rules", "grok_permissions",
    "installed_version", "grok_legacy_hooks_file", "cli_tools", "config_env", "portable_skills", "factory_dirs",
    "webhook_env_perms", "orca_bots", "protected_roots_hygiene", "decision_db_ro", "task_db_ro", "bg_distill",
)
DOCTOR_MESSAGES = (
    "heartbeat is sent twice", "config dir missing", "is not in your current PATH",
    "which is never rewritten", "would not parse", "hook command(s) broken",
)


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


def command_lines(text: str) -> list[list[str]]:
    """Word lists of every documented shell command, the command name (path stripped) first."""
    found: list[list[str]] = []
    for segment in code_segments(text):
        for piece in SPLIT.split(segment.split(" # ")[0]):
            words = piece.strip().split()
            while words and (words[0] in {"python3", "bash", "sh"} or "=" in words[0]):
                words = words[1:]
            if words:
                found.append([words[0].rsplit("/", 1)[-1].strip("\"'"), *words[1:]])
    return found


def flags_of(words: list[str]) -> list[str]:
    return [m.group(0) for w in words[1:] for m in [FLAG.search(w)] if m]


def invocations(text: str, prefix: str) -> list[tuple[str, list[str]]]:
    """(command, [--flags]) for each documented invocation whose command starts with `prefix`."""
    return [(words[0], flags_of(words)) for words in command_lines(text) if words[0].startswith(prefix)]


def heading_anchors(text: str) -> set[str]:
    """Anchors GitHub generates for the headings of a Markdown file (fenced code ignored)."""
    anchors: set[str] = set()
    seen: dict[str, int] = {}
    in_fence = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        match = None if in_fence else HEADING.match(line)
        if not match:
            continue
        slug = re.sub(r"[^\w\- ]", "", match.group(1).lower()).replace(" ", "-")
        count = seen.get(slug, 0)
        seen[slug] = count + 1
        anchors.add(slug if count == 0 else f"{slug}-{count}")
    return anchors


def fenced_blocks(text: str) -> list[tuple[str, list[str]]]:
    """(language, lines) of every fenced code block."""
    blocks: list[tuple[str, list[str]]] = []
    current: tuple[str, list[str]] | None = None
    for line in text.splitlines():
        fence = FENCE.match(line.strip())
        if fence and current is None:
            current = (fence.group(1), [])
        elif fence:
            blocks.append(current)
            current = None
        elif current is not None:
            current[1].append(line)
    return blocks


def frontmatter(text: str) -> dict[str, str]:
    lines = text.splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        return {}
    fields: dict[str, str] = {}
    for line in lines[1:lines.index("---", 1)]:
        key, sep, value = line.partition(":")
        if sep:
            fields[key.strip()] = value.strip()
    return fields


def tt_key(words: list[str]) -> str | None:
    """Pinned-table key for a `tracking-task` invocation; None when `words` is a bare mention or not `tt`."""
    command = words[0]
    if command not in TT_WITH_SUBCOMMANDS and not command.startswith("tt-") and command not in TT_PINNED:
        return None
    if len(words) == 1:
        return None
    if command not in TT_WITH_SUBCOMMANDS:
        return command
    bare = [w for w in words[1:3] if re.fullmatch(r"[a-z][a-z-]*", w)]
    for size in (2, 1):
        key = " ".join([command, *bare[:size]])
        if len(bare) >= size and key in TT_PINNED:
            return key
    return " ".join(words[:2])


class DocsAlignmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.docs = {path: path.read_text(encoding="utf-8") for path in tracked_markdown()}
        cls.clis = {p.name for p in BIN.iterdir() if p.is_file()}

    def test_relative_links_resolve(self) -> None:
        broken = []
        for path, text in self.docs.items():
            for target in LINK.findall(text):
                if re.match(r"[a-z]+:", target) or "<" in target:
                    continue
                rel, _, fragment = target.partition("#")
                dest = (path.parent / rel) if rel else path
                if not dest.exists():
                    broken.append(f"{path.relative_to(REPO)} -> {target}")
                elif fragment and dest.suffix == ".md" and fragment not in heading_anchors(dest.read_text(encoding="utf-8")):
                    broken.append(f"{path.relative_to(REPO)} -> {target} (no such heading)")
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
            "AGENT-README.md",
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


class HelpAlignmentTests(unittest.TestCase):
    """Every documented `f-*` flag is accepted by the real `--help` of that command (and subcommand)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.docs = {path: path.read_text(encoding="utf-8") for path in tracked_markdown()}
        cls._tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls._tmp.cleanup)
        cls.env = clean_env(Path(cls._tmp.name))
        cls._help: dict[tuple[str, ...], str] = {}

    @classmethod
    def help_text(cls, command: str, *sub: str) -> str:
        key = (command, *sub)
        if key not in cls._help:
            path = REPO / command if command == "install.sh" else BIN / command
            shebang = path.read_text(encoding="utf-8").splitlines()[0]
            runner = "bash" if "bash" in shebang else sys.executable
            proc = subprocess.run(
                [runner, str(path), *sub, "--help"], env=cls.env, cwd=cls._tmp.name,
                capture_output=True, text=True, timeout=30, check=False,
            )
            assert proc.returncode == 0, f"{' '.join(key)} --help exited {proc.returncode}: {proc.stderr}"
            cls._help[key] = proc.stdout
        return cls._help[key]

    @classmethod
    def subcommands(cls, command: str) -> set[str]:
        choices = re.search(r"\{([a-z,-]+)\}", cls.help_text(command))
        return set(choices.group(1).split(",")) if choices else set()

    def test_help_is_side_effect_free(self) -> None:
        for command in HELP_SAFE:
            self.help_text(command)
        self.assertEqual(list(Path(self._tmp.name).iterdir()), [], "--help must not write into HOME or the cwd")

    def test_documented_flags_are_in_the_real_help_output(self) -> None:
        missing = set()
        checked = 0
        for path, text in self.docs.items():
            for words in command_lines(text):
                command = words[0]
                if command not in HELP_SAFE:
                    continue
                sub = next((w for w in words[1:] if w in self.subcommands(command)), None)
                accepted = self.help_text(command) + (self.help_text(command, sub) if sub else "")
                for flag in flags_of(words):
                    checked += 1
                    if not re.search(rf"(?<![\w-]){re.escape(flag)}(?![\w-])", accepted):
                        missing.add(f"{path.relative_to(REPO)}: {' '.join(filter(None, (command, sub)))} {flag}")
        self.assertEqual(sorted(missing), [])
        self.assertGreater(checked, 100, "flag extraction found suspiciously few documented flags")


class HumanAgentSplitTests(unittest.TestCase):
    """README.md is for people, AGENT-README.md is for agents, and the two never drift apart."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.human = HUMAN_README.read_text(encoding="utf-8")
        cls.agent = AGENT_README.read_text(encoding="utf-8")
        cls.skill = DOCTOR_SKILL.read_text(encoding="utf-8")

    def test_human_readme_is_short_and_carries_no_build_steps(self) -> None:
        self.assertLessEqual(len(self.human.splitlines()), 120, "README.md is the skimmable human page")
        languages = [language for language, _ in fenced_blocks(self.human)]
        self.assertEqual(sorted(languages), ["mermaid", "text"], "build commands belong in AGENT-README.md")
        for needle in ("f-bootstrap", "install.sh", "f-hooks install", "install-cli"):
            self.assertNotIn(needle, self.human, f"README.md must not carry the build step {needle!r}")

    def test_human_readme_hands_the_build_to_the_agent_readme(self) -> None:
        self.assertIn("[`AGENT-README.md`](AGENT-README.md)", self.human)
        self.assertRegex(self.human, r"詳細建置步驟與完整命令規格.*AGENT-README\.md")
        for heading in ("## 為什麼要這樣用", "## 架構一覽", "## 你會用到的 Skills", "## 文件導覽"):
            self.assertIn(heading, self.human)
        for mechanism in ("**Harness**", "**Pattern B**", "**多執行器安全 Hook**", "`tracking-task`"):
            self.assertIn(mechanism, self.human)

    def test_copy_paste_prompt_is_three_lines_and_needs_no_installed_skill(self) -> None:
        prompts = [lines for language, lines in fenced_blocks(self.human) if language == "text"]
        self.assertEqual(len(prompts), 1)
        prompt = prompts[0]
        self.assertEqual(len(prompt), 3, "the starter prompt is exactly 3 lines")
        self.assertTrue(all(line.strip() for line in prompt))
        self.assertIn("AGENT-README.md", prompt[0])
        self.assertIn("skills/factory-setup-doctor/SKILL.md", prompt[0])
        self.assertTrue(AGENT_README.is_file() and DOCTOR_SKILL.is_file())

    def test_human_readme_lists_every_skill_that_exists(self) -> None:
        for skill in sorted(p.parent.name for p in SKILLS.glob("*/SKILL.md")):
            self.assertIn(f"[`{skill}`](skills/{skill}/SKILL.md)", self.human)

    def test_agent_readme_covers_every_required_topic(self) -> None:
        headings = [line for line in self.agent.splitlines() if line.startswith("## ")]
        for number, topic in enumerate((
            "Prerequisites", "Install Path A", "Install Path B", "Hooks: Idempotent Install & Verification",
            "Databases: Migration & Decision Brain", "Pattern B Rule Mounting", "Orca Bot Roster",
            "Handling Summary", "30-Second Acceptance Smoke Test", "Mandatory Guardrails", "Deep Specs",
        ), start=1):
            self.assertTrue(
                any(h.startswith(f"## {number}. ") and topic in h for h in headings), f"section {number} ({topic}) missing",
            )
        for needle in (
            "./bin/f-bootstrap --with-skills --init-pointer --init-decisions", "./scripts/install-cli", "f-hooks install",
            "f-hooks verify --strict", "f-verify --strict", "f-decide init", "tt-track migrate --ai-native",
            "tt onboard install", "LOCAL-FACTORY-POINTER.md", "heartbeat is sent twice", "[permission]", "PATH",
        ):
            self.assertIn(needle, self.agent)

    def test_agent_readme_points_at_the_deep_specs_instead_of_copying_them(self) -> None:
        self.assertIn("](README.md)", self.agent)
        for rel in (
            "docs/LLM-OPERATIONS.md", "docs/PAIRING-WITH-TRACKING-TASK.md", "docs/06-harness-hooks.md",
            "docs/QUICKSTART-ORCA.md", "docs/03-workflows.md", "docs/04-private-overlay.md", "AGENTS.md",
            "skills/factory-setup-doctor/SKILL.md", "skills/task-loop/SKILL.md", "skills/product-discovery/SKILL.md",
        ):
            self.assertIn(f"]({rel})", self.agent)
        self.assertLessEqual(len(self.agent.splitlines()), 300, "AGENT-README.md is an entry file, not a second manual")

    def test_deep_docs_point_back_at_the_agent_entry(self) -> None:
        for rel in ("docs/GETTING-STARTED.md", "docs/LLM-OPERATIONS.md", "docs/QUICKSTART-ORCA.md",
                    "docs/PAIRING-WITH-TRACKING-TASK.md", "docs/02-setup-0-to-1.md", "docs/06-harness-hooks.md"):
            text = (REPO / rel).read_text(encoding="utf-8")
            self.assertIn("](../AGENT-README.md)", text, rel)
            self.assertIn("](../skills/factory-setup-doctor/SKILL.md)", text, rel)

    def test_onboarding_system_and_dr_egg_template_stay_aligned(self) -> None:
        guide = (REPO / "docs" / "GETTING-STARTED.md").read_text(encoding="utf-8")
        soul = (REPO / "templates" / "orca-bots" / "BOT-SOUL-TEMPLATE.md").read_text(encoding="utf-8")
        for needle in (
            "Mode A", "Mode B", "Mode C", "Flow A", "Flow B",
            "dispatch", "spec", "dev", "test", "review", "deploy", "done",
            "0-Token CLI", "Fast / Low", "Standard / Medium", "High / Flagship",
            "Claude Code", "Codex", "Antigravity", "Grok CLI",
            "f-ship-preflight", "ship-review", "grill-me", "pipeline-builder",
            "BOT-SOUL-TEMPLATE.md",
            "content-studio-5stage.json", "video-factory-8stage.json", "research-analysis-4stage.json",
        ):
            self.assertIn(needle, guide, f"docs/GETTING-STARTED.md missing {needle!r}")
        for pillar in ("One Job", "Trust Ladder (L1–L3)", "How I Work", "Anti-Jobs (Never)", "Minimal MCP Tool Surface"):
            self.assertIn(pillar, soul, f"BOT-SOUL-TEMPLATE.md missing {pillar!r}")
        for entry in (self.human, self.agent, self.skill):
            self.assertIn("docs/GETTING-STARTED.md", entry)
            self.assertIn("templates/orca-bots/BOT-SOUL-TEMPLATE.md", entry)
            self.assertIn("3–8", entry)
        self.assertIn("Next Step: Ready to Build", self.skill)
        pb = (SKILLS / "pipeline-builder" / "SKILL.md").read_text(encoding="utf-8")
        for needle in (
            "3–8", "Default Preset", "Software Engineering", "Content / Video", "Research Analysis",
            "Ops & Marketing", "Fully Custom", "worktree_roles", "pr_ci",
            "content-studio-5stage.json", "video-factory-8stage.json", "research-analysis-4stage.json",
            "~/.config/tt/pipelines.json", "~/.config/f-team/pipelines/",
        ):
            self.assertIn(needle, pb, f"skills/pipeline-builder/SKILL.md missing {needle!r}")
        tl = (SKILLS / "task-loop" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Default Preset", tl)
        self.assertIn("pipeline-builder", tl)

    def test_smoke_test_is_identical_in_the_skill_and_the_agent_readme(self) -> None:
        def smoke(text: str) -> list[str]:
            return [line for _, lines in fenced_blocks(text) if any("SMOKE_ID=" in x for x in lines) for line in lines]

        self.assertEqual(len(smoke(self.skill)), 11, "5 standalone + 6 paired smoke commands")
        self.assertEqual(smoke(self.agent), smoke(self.skill))

    def test_tt_invocations_stay_inside_the_pinned_table(self) -> None:
        unpinned = set()
        used: set[str] = set()
        for path, text in ((HUMAN_README, self.human), (AGENT_README, self.agent), (DOCTOR_SKILL, self.skill)):
            for words in command_lines(text):
                key = tt_key(words)
                if key is None:
                    continue
                used.add(key)
                if key not in TT_PINNED:
                    unpinned.add(f"{path.relative_to(REPO)}: {key}")
                    continue
                for flag in flags_of(words):
                    if flag not in TT_PINNED[key]:
                        unpinned.add(f"{path.relative_to(REPO)}: {key} {flag}")
        self.assertEqual(sorted(unpinned), [])
        self.assertEqual(sorted(set(TT_PINNED) - used), [], "pinned tt commands nothing documents any more")

    @unittest.skipUnless(os.environ.get("FTEAM_TT_REPO"), "set FTEAM_TT_REPO to a tracking-task checkout")
    def test_pinned_tt_table_matches_the_live_tracking_task_help(self) -> None:
        tt_repo = Path(os.environ["FTEAM_TT_REPO"]).expanduser()
        self.assertIn("Upgrade Mode", (tt_repo / "AGENT-README.md").read_text())
        self.assertIn((tt_repo / "VERSION").read_text().strip(), (tt_repo / "UPGRADE.md").read_text())
        self.assertFalse((tt_repo / "skills/factory-setup-doctor").exists())
        drift = []
        with tempfile.TemporaryDirectory() as tmp:
            env = clean_env(Path(tmp))
            for key, flags in sorted(TT_PINNED.items()):
                name, *sub = key.split()
                if name.startswith("install-"):
                    # Installer scripts are read, never run: not all of them implement `--help`.
                    source = (tt_repo / "scripts" / name).read_text(encoding="utf-8")
                    drift += [f"{key} {flag}" for flag in sorted(flags) if f"{flag})" not in source]
                    continue
                argv = [sys.executable, str(tt_repo / "bin" / "tt"), *([name[3:]] if name != "tt" else []), *sub]
                proc = subprocess.run([*argv, "--help"], env=env, cwd=tmp, capture_output=True, text=True, timeout=30, check=False)
                if proc.returncode != 0:
                    drift.append(f"{key}: --help exited {proc.returncode}")
                    continue
                drift += [f"{key} {flag}" for flag in sorted(flags) if not re.search(rf"(?<![\w-]){re.escape(flag)}(?![\w-])", proc.stdout)]
            self.assertEqual(list(Path(tmp).iterdir()), [], "--help must not write into HOME or the cwd")
        self.assertEqual(drift, [])


class SetupDoctorSkillTests(unittest.TestCase):
    """Structure of `skills/factory-setup-doctor/SKILL.md` and its agreement with the doctors it drives."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.skill = DOCTOR_SKILL.read_text(encoding="utf-8")
        cls.entry_docs = cls.skill + AGENT_README.read_text(encoding="utf-8")
        cls.sources = "\n".join(
            path.read_text(encoding="utf-8") for path in (BIN / "f-hooks", BIN / "f-verify", REPO / "install.sh")
        )

    def test_every_skill_has_valid_frontmatter(self) -> None:
        skills = sorted(SKILLS.glob("*/SKILL.md"))
        self.assertIn(DOCTOR_SKILL, skills)
        for path in skills:
            fields = frontmatter(path.read_text(encoding="utf-8"))
            self.assertEqual(fields.get("name"), path.parent.name, path)
            self.assertTrue(fields.get("description"), f"{path}: description missing")
            self.assertLessEqual(len(fields["description"]), 1024, f"{path}: description too long")

    def test_skill_is_in_the_bootstrap_install_list(self) -> None:
        on_disk = sorted(p.parent.name for p in SKILLS.glob("*/SKILL.md"))
        expected = load_script("f_verify_docs", BIN / "f-verify").EXPECTED_SKILLS
        self.assertEqual(sorted(expected), on_disk, "f-verify EXPECTED_SKILLS must list exactly the skills/ directories")
        self.assertIn("factory-setup-doctor", expected)
        # `f-bootstrap --with-skills` delegates to install.sh, which links every skills/* directory
        self.assertIn('"${SCRIPT_DIR}"/skills/*', (REPO / "install.sh").read_text(encoding="utf-8"))
        self.assertIn("INSTALL_ARGS+=(--with-skills)", (BIN / "f-bootstrap").read_text(encoding="utf-8"))

    def test_three_step_loop_sections_are_present_and_ordered(self) -> None:
        headings = [line for line in self.skill.splitlines() if line.startswith("#")]
        wanted = [
            "## 0. Start Here", "## Step 1 — Setup", "### 1.1 Detect", "### 1.2 Install F-Team", "### 1.3 Paired mode only",
            "## Step 2 — Doctor", "### 2.1 Run the doctors", "### 2.2 Runner base state", "### 2.3 Repair decision tree",
            "### 2.4 Loop rules", "## Step 3 — Smoke Test & Handoff", "### 3.1 30-second smoke test", "### 3.2 Report",
            "## Red Lines",
        ]
        positions = [next((i for i, h in enumerate(headings) if h.startswith(w)), -1) for w in wanted]
        self.assertNotIn(-1, positions, [w for w, pos in zip(wanted, positions) if pos == -1])
        self.assertEqual(positions, sorted(positions), "sections out of order")

    def test_setup_step_detects_runners_tools_and_the_tracker(self) -> None:
        detect = next(lines for _, lines in fenced_blocks(self.skill) if any(line.startswith("for tool in") for line in lines))
        probe = " ".join(detect)
        for tool in ("python3", "git", "gitleaks", "ruff", "gh", "orca", "claude", "codex", "grok", "gemini", "tt"):
            self.assertRegex(probe, rf"(?<![\w-]){tool}(?![\w-])")
        for runner_dir in (".claude", ".codex", ".gemini", ".grok", ".orca"):
            self.assertIn(runner_dir, probe)
        for needle in (
            "skills/factory-setup-doctor/SKILL.md", "set -- --with-skills --init-pointer --init-decisions",
            '"$FTEAM_ROOT/bin/f-bootstrap" --dry-run "$@"', '"$FTEAM_ROOT/bin/f-bootstrap" "$@"',
            '"$TT_ROOT/scripts/install-cli" --init-config --with-skills --with-hooks', "tt-track migrate --ai-native",
            "f-decide init", "LOCAL-FACTORY-POINTER.md", "Antigravity", "Gemini CLI",
        ):
            self.assertIn(needle, self.skill)

    def test_skill_never_depends_on_the_working_directory_after_locating_the_checkouts(self) -> None:
        """Once installed the skill is triggered from any project directory, so repo paths must be anchored."""
        blocks = [lines for language, lines in fenced_blocks(self.skill) if language == "bash"]
        locate = blocks[0]
        self.assertTrue(any("FTEAM_ROOT=" in line for line in locate) and any("TT_ROOT=" in line for line in locate))
        relative = [line for lines in blocks[1:] for line in lines if re.search(r"(^|\s)(\./|\.\./|cd )", line)]
        self.assertEqual(relative, [], "use $FTEAM_ROOT / $TT_ROOT instead of a relative path")
        body = self.skill.split("## Step 2")[1]
        for repo_path in ("hooks/grok-config.example.toml", "templates/pattern-b/RUNNER-GUARDRAILS.md"):
            self.assertIn(f"`$FTEAM_ROOT/{repo_path}`", body)
        # The runner flags the install adds are real f-bootstrap flags, and only skill-linking runners get one
        flags_line = next(line for lines in blocks for line in lines if '"--with-$runner"' in line)
        runners = re.search(r"for runner in ([a-z ]+);", flags_line).group(1).split()
        self.assertEqual(runners, ["claude", "codex", "grok"])
        bootstrap = (BIN / "f-bootstrap").read_text(encoding="utf-8")
        for runner in runners:
            self.assertIn(f"--with-{runner}) WITH_{runner.upper()}=1; WITH_SKILLS=1", bootstrap)

    def test_doctor_step_runs_the_three_doctors_in_order_and_checks_the_runners(self) -> None:
        doctors = next(lines for _, lines in fenced_blocks(self.skill) if any(line.startswith("f-verify --strict") for line in lines))
        self.assertEqual(
            [line.split(" # ")[0].strip() for line in doctors],
            ["tt doctor --strict", "f-hooks verify --strict", "f-verify --strict"],
        )
        for needle in ("tt doctor --harness all --strict", "f-hooks verify --runners all --strict",
                       "`gh auth status`", "`claude doctor`", "`/hooks-trust`", "Approve the hooks when Codex asks"):
            self.assertIn(needle, self.skill)

    def test_runner_names_documented_for_both_doctors_are_the_real_ones(self) -> None:
        hooks = load_script("f_hooks_docs", BIN / "f-hooks")
        self.assertIn("--runners " + ",".join(hooks.RUNNERS), self.skill)
        self.assertIn("--harness claude,codex,gemini,antigravity,grok", self.skill)

    def test_naming_every_runner_is_a_warning_for_one_that_is_absent(self) -> None:
        """The skill's caveat about `--runners all --strict` must stay true."""
        hooks = load_script("f_hooks_docs_all", BIN / "f-hooks")
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home / ".claude").mkdir()
            named = {c["id"]: c["status"] for c in hooks.collect_checks(home, home / ".local", list(hooks.RUNNERS))}
            detected = {c["id"]: c["status"] for c in hooks.collect_checks(home, home / ".local")}
        self.assertEqual(named["hooks_codex"], "WARN")
        self.assertEqual(detected["runner_codex"], "SKIP")

    def test_repair_tree_covers_the_four_named_failures_with_safe_classes(self) -> None:
        tree = self.skill.split("### 2.3 Repair decision tree")[1].split("### 2.4")[0]
        rows = [line for line in tree.splitlines() if line.startswith("| ")]
        for label, klass in (("**Double heartbeat**", "AUTO"), ("**Missing `PATH`**", "CONFIRM"),
                             ("**Existing Grok `[permission]` table**", "CONFIRM"), ("**Broken JSON / TOML**", "CONFIRM")):
            row = next((r for r in rows if r.startswith(f"| {label}")), None)
            self.assertIsNotNone(row, f"{label} row missing")
            self.assertIn(klass, row.split("|")[2])
        for principle in ("backs up", "minimal diff", "re-run 2.1", "At most three rounds", "only CONFIRM items remain"):
            self.assertIn(principle, self.skill)

    def test_check_ids_and_messages_exist_in_the_doctors(self) -> None:
        for check_id in DOCTOR_CHECK_IDS:
            self.assertTrue(f"`{check_id}`" in self.entry_docs, f"{check_id} is pinned but no longer documented")
            literal = f'"{check_id}"' if "<" not in check_id else 'f"' + check_id.replace("<runner>", "{runner}") + '"'
            self.assertIn(literal, self.sources, f"{check_id} is not a real doctor check")
        for message in DOCTOR_MESSAGES:
            self.assertTrue(message in self.skill, f"{message!r} is pinned but the skill no longer quotes it")
            self.assertTrue(message in self.sources, f"the doctors no longer print {message!r}")

    def test_smoke_step_and_handoff(self) -> None:
        smoke = self.skill.split("### 3.1 30-second smoke test")[1]
        for needle in ("f-task-sync add factory-smoke", "--append-note", "f-task-sync board factory-smoke",
                       "f-decide match --project factory-smoke", "tt-sync add factory-smoke", "tt-mem match",
                       "done --note", "**Cleanup**", "OUTCOME: MUST_ASK (security_redline)"):
            self.assertIn(needle, smoke)
        for skill in ("task-loop", "product-discovery", "grill-me", "pipeline-builder"):
            self.assertIn(f"[`{skill}`](../{skill}/SKILL.md)", smoke)


class AntiOverengineeringGateDocsTests(unittest.TestCase):
    """Portable anti-overengineering, anti-paranoia, and query/ops efficiency gate invariants."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.ship_review = (SKILLS / "ship-review" / "SKILL.md").read_text(encoding="utf-8")
        cls.task_loop = (SKILLS / "task-loop" / "SKILL.md").read_text(encoding="utf-8")

    def test_ship_review_enforces_r1_to_r5_as_blocking_high_not_advisory(self) -> None:
        sec3 = self.ship_review.split("## 3. Review by Tier")[1].split("## 4. Verdict")[0]
        sec4 = self.ship_review.split("## 4. Verdict")[1].split("## 5. Ship Commands")[0]

        self.assertIn("Anti-Overengineering / Anti-Paranoia / Query & Ops Efficiency Check", sec3)
        for flag in ("**R1", "**R2", "**R3", "**R4", "**R5"):
            self.assertIn(flag, sec3, f"ship-review §3 missing {flag}")
        for needle in (
            "SQLite",
            "full-table scan",
            "hot paths",
            "replay ledgers",
            "YAGNI",
            "always-on daemons",
            "fragile state machines",
            "30%–50%",
        ):
            self.assertIn(needle, sec3, f"ship-review §3 missing {needle!r}")

        for label, section in (("§3 Severity", sec3), ("§4 Verdict", sec4)):
            self.assertIn("directly blocking `HIGH` (`NEEDS_WORK`)", section, f"{label} must classify R1–R5 as blocking HIGH")
            self.assertIn("MUST NOT be downgraded to `ADVISORY`", section, f"{label} must forbid downgrading R1–R5 to ADVISORY")

    def test_task_loop_enforces_pre_dev_pragmatism_gate_in_section_3(self) -> None:
        sec3 = self.task_loop.split("## 3. Scope Lock, Engineering Craft & Root Hygiene")[1].split("## 4. Complexity Index")[0]
        self.assertIn("Pre-Dev Pragmatism & Anti-Overengineering Gate", sec3)
        for needle in (
            "C2 or C3",
            "BEFORE entering `dev`",
            "**R1",
            "**R2",
            "**R3",
            "**R4",
            "**R5",
            "SQLite",
            "full-table scan",
            "replay ledgers",
            "YAGNI",
            "always-on daemons",
            "30%–50%",
            "do not enter `dev`",
            "frozen contract",
        ):
            self.assertIn(needle, sec3, f"task-loop §3 missing {needle!r}")

    def test_gate_docs_stay_vendor_neutral_and_leak_free(self) -> None:
        forbidden = (
            ("personal-home-path", re.compile(r"/(?:Users|home)/[A-Za-z0-9._-]+")),
            ("hardcoded-model-id", re.compile(r"\b(?:gpt|gemini|claude|grok)-\d(?:\.\d+)?-[a-z0-9-]+\b", re.IGNORECASE)),
            ("internal-decision-id", re.compile(r"\bdec_\d{8}_[a-z0-9]+\b", re.IGNORECASE)),
        )
        for rel, text in (
            ("skills/ship-review/SKILL.md", self.ship_review),
            ("skills/task-loop/SKILL.md", self.task_loop),
        ):
            for label, pat in forbidden:
                self.assertIsNone(pat.search(text), f"{rel} leaked forbidden pattern [{label}]")


class DecisionCardStandardDocsTests(unittest.TestCase):
    """Conversational & full-context human Decision Card writing standard stays intact and aligned."""

    STALE_CARD_RE = re.compile(r"4-line|four-line|4\s*行(?:白話)?決策卡|四行(?:白話)?決策卡", re.IGNORECASE)

    @classmethod
    def setUpClass(cls) -> None:
        cls.task_loop = (SKILLS / "task-loop" / "SKILL.md").read_text(encoding="utf-8")
        cls.workflows = (REPO / "docs" / "03-workflows.md").read_text(encoding="utf-8")
        cls.llm_ops = (REPO / "docs" / "LLM-OPERATIONS.md").read_text(encoding="utf-8")
        cls.agent_readme = AGENT_README.read_text(encoding="utf-8")
        cls.agents_md = (REPO / "AGENTS.md").read_text(encoding="utf-8")
        cls.guardrails = (REPO / "templates" / "pattern-b" / "RUNNER-GUARDRAILS.md").read_text(encoding="utf-8")
        cls.pointer = (REPO / "templates" / "pattern-b" / "LOCAL-FACTORY-POINTER.md.example").read_text(encoding="utf-8")

    def test_task_loop_defines_conversational_five_block_standard_and_bad_vs_good_example(self) -> None:
        sec2 = self.task_loop.split("## 2. Decision-Before-Ask Loop")[1].split("## 3. Scope Lock")[0]
        # Verify headings AND substantive rule prose (not just headings)
        for needle in (
            "Human Decision Card Writing Standard (Conversational & Full-Context Decision Prompts)",
            "real colleague",
            "15 seconds",
            "scrolling back through hours of chat history",
            "Hard Red Lines",
            "No compressed engineering memo style",
            "never write terse bullet-jargon",
            "No bare internal identifiers as sole references",
            "raw task IDs",
            "commit SHAs",
            "internal field codes",
            "No unexplained acronyms or bare file paths",
            "translate technical terms into user-facing effects",
            "Mandatory 5 Self-Contained Context Blocks",
            "1. **What this is (Project + Original Goal)**",
            "what we originally set out to achieve",
            "2. **Where we are, what happened, and real-world impact**",
            "tangible impact on real users, live data, speed, or cost",
            "3. **What needs your call right now (one plain question)**",
            "non-developer can understand it immediately",
            "4. **Real consequences of each option (plain-language trade-offs + recommendation)**",
            "spell out what each option does, its upside, its cost or risk",
            "5. **Scope of this decision**",
            "only to this task, to this project, or should be saved as a standing policy",
            "f-decide put",
            "Bad vs. Good Decision Card Example",
        ):
            self.assertIn(needle, sec2, f"task-loop §2 missing substantive standard text {needle!r}")

        # Verify Bad vs. Good examples have real contrasting content and Good stays 15s-scannable (<=160 words)
        bad_block = sec2.split("> **Bad (")[1].split("> **Good (")[0]
        good_block = sec2.split("> **Good (")[1]
        for anti_pattern in ("PR #4", "src/orders/store.py", "9a1b2c3"):
            self.assertIn(anti_pattern, bad_block, f"Bad example should illustrate anti-pattern {anti_pattern!r}")
        for good_signal in (
            "Online Store",
            "support staff",
            "phone numbers and addresses",
            "breaks database indexing",
            "slows lookup from instant to several seconds",
            "Your call",
            "Option A",
            "Recommended",
            "stays instant",
            "Option B",
            "slows search dramatically",
            "Scope",
            "standing policy",
            "f-decide put",
        ):
            self.assertIn(good_signal, good_block, f"Good example missing substantive prose {good_signal!r}")
        self.assertNotIn("src/orders/store.py", good_block, "Good example must not leak bare file paths")
        self.assertNotIn("PR #4", good_block, "Good example must not use bare PR numbers")
        good_words = len(re.findall(r"\b\w+\b", good_block))
        self.assertLessEqual(good_words, 160, f"Good example should stay concise for a 15s read (got {good_words} words)")

    def test_sre_progress_payload_example_has_valid_five_block_decision_card(self) -> None:
        import json

        payload_path = REPO / "templates" / "sre-webhook" / "sre-progress-payload.example.json"
        raw = payload_path.read_text(encoding="utf-8")
        self.assertIsNone(self.STALE_CARD_RE.search(raw), "sre-progress-payload.example.json has stale 4-line wording")
        data = json.loads(raw)
        block_ev = next(ev for ev in data["examples"] if ev.get("status") == "block")
        card = block_ev["decision_card"]
        self.assertEqual(len(card), 5, "SRE block decision_card example must have 5 self-contained blocks")
        joined = "\n".join(card)
        for needle in ("1. What This Is:", "2. Where We Are & Real-World Impact:", "3. Your Call:", "4. Options & Consequences:", "Recommended", "5. Scope:"):
            self.assertIn(needle, joined, f"SRE decision_card example missing {needle!r}")

    def test_zero_stale_four_line_decision_card_wording_across_repo(self) -> None:
        """Prevent regressions back to the old 4-line Decision Card across docs, skills, templates, and bin/f-decide."""
        targets = list(tracked_markdown()) + [
            REPO / "bin" / "f-decide",
            REPO / "templates" / "pattern-b" / "LOCAL-FACTORY-POINTER.md.example",
            REPO / "templates" / "sre-webhook" / "sre-progress-payload.example.json",
        ]
        stale_hits = []
        for path in targets:
            text = path.read_text(encoding="utf-8")
            m = self.STALE_CARD_RE.search(text)
            if m:
                stale_hits.append(f"{path.relative_to(REPO)}: {m.group(0)!r}")
        self.assertEqual(stale_hits, [], f"Stale 4-line Decision Card wording found: {stale_hits}")

    def test_core_guides_skills_and_templates_reference_conversational_decision_card_standard(self) -> None:
        anchor = "skills/task-loop/SKILL.md#2-decision-before-ask-loop-0-token-decision-brain"
        for label, text in (
            ("AGENT-README.md", self.agent_readme),
            ("AGENTS.md", self.agents_md),
            ("docs/LLM-OPERATIONS.md", self.llm_ops),
            ("docs/03-workflows.md", self.workflows),
        ):
            self.assertIn(anchor, text, f"{label} must cross-link to the task-loop §2 SSOT")

        for rel in ("skills/grill-me/SKILL.md", "skills/product-discovery/SKILL.md"):
            text = (REPO / rel).read_text(encoding="utf-8")
            self.assertIn("task-loop/SKILL.md#2-decision-before-ask-loop-0-token-decision-brain", text, rel)

        for needle in ("15 秒", "這是哪件事", "對真實使用有什麼影響", "現在要拍板什麼", "每個選項的真實後果", "這次決定的生效範圍"):
            self.assertIn(needle, self.workflows, f"docs/03-workflows.md missing {needle!r}")

        self.assertIn(self.guardrails.strip(), self.pointer, "LOCAL-FACTORY-POINTER.md.example guardrails drifted from RUNNER-GUARDRAILS.md")
        for rel in (
            "templates/pattern-b/RUNNER-GUARDRAILS.md",
            "templates/pattern-b/AGENTS.md",
            "templates/AGENTS.template.md",
            "templates/orca-bots/BOT-SOUL-TEMPLATE.md",
            "templates/orca-bots/ROSTER-MANIFEST.md",
            "templates/orca-bots/dispatcher/SOUL.md",
            "templates/orca-bots/project-lead/SOUL.md",
            "templates/orca-bots/architect/SOUL.md",
            "templates/orca-bots/ui-director/SOUL.md",
            "templates/orca-bots/helpdesk/SOUL.md",
            "templates/orca-bots/sre/SOUL.md",
        ):
            text = (REPO / rel).read_text(encoding="utf-8")
            self.assertIn("conversational, full-context decision card", text.lower(), rel)
            self.assertIn("skills/task-loop/SKILL.md", text, f"{rel} must point to task-loop SSOT")


class PairedTrackerStateSyncDocsTests(unittest.TestCase):
    """Paired `tt` three-state sync (`decision` / `waiting` / `running`) stays aligned across rules, skills, and docs."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.guardrails = (REPO / "templates" / "pattern-b" / "RUNNER-GUARDRAILS.md").read_text(encoding="utf-8")
        cls.pointer = (REPO / "templates" / "pattern-b" / "LOCAL-FACTORY-POINTER.md.example").read_text(encoding="utf-8")
        cls.task_loop = (SKILLS / "task-loop" / "SKILL.md").read_text(encoding="utf-8")
        cls.pairing = (REPO / "docs" / "PAIRING-WITH-TRACKING-TASK.md").read_text(encoding="utf-8")
        cls.llm_ops = (REPO / "docs" / "LLM-OPERATIONS.md").read_text(encoding="utf-8")
        cls.workflows = (REPO / "docs" / "03-workflows.md").read_text(encoding="utf-8")

    def test_runner_guardrails_and_pointer_enforce_three_state_paired_sync(self) -> None:
        self.assertIn(self.guardrails.strip(), self.pointer)
        rule3 = next(line for line in self.guardrails.splitlines() if line.startswith("3. "))
        for needle in (
            "Decision-Before-Ask",
            "tt-sync update <id> decision --question",
            "--option",
            "tt-sync update <id> waiting",
            "project_busy",
            "`running`",
            "automatically retires any unanswered `open` decision card",
        ):
            self.assertIn(needle, rule3, f"RUNNER-GUARDRAILS.md rule 3 missing {needle!r}")

    def test_task_loop_section_2_defines_paired_three_state_sync_and_decision_retire(self) -> None:
        sec2 = self.task_loop.split("## 2. Decision-Before-Ask Loop")[1].split("## 3. Scope Lock")[0]
        for needle in (
            "Paired Tracker State Sync",
            "tt-sync update <id> decision --question",
            "--option",
            "tt-sync update <id> waiting --wait-for",
            "project_busy",
            "tt-sync update <id> running",
            "Leaving `decision`",
            "automatically retires any unanswered `open` decision card",
            "f-task-sync update <id> decision --note",
        ):
            self.assertIn(needle, sec2, f"task-loop §2 missing {needle!r}")

    def test_pairing_llm_ops_and_workflows_stay_aligned_on_three_states(self) -> None:
        for rel, text, extra in (
            ("docs/PAIRING-WITH-TRACKING-TASK.md", self.pairing, ("待批准", "自動收斂未回答的 `open` 決策卡")),
            ("docs/LLM-OPERATIONS.md", self.llm_ops, ("--recommend", "automatically retires any unanswered `open` decision card")),
            ("docs/03-workflows.md", self.workflows, ("待批准", "自動收斂未回答的 `open` 決策卡")),
        ):
            for needle in (
                "tt-sync update <id> decision --question",
                "--option",
                "tt-sync update <id> waiting --wait-for",
                "project_busy",
                "`running`",
                *extra,
            ):
                self.assertIn(needle, text, f"{rel} missing {needle!r}")

    def test_state_sync_docs_stay_leak_free(self) -> None:
        forbidden = (
            ("personal-home-path", re.compile(r"/(?:Users|home)/[A-Za-z0-9._-]+")),
            ("internal-decision-id", re.compile(r"\bdec_\d{8}_[a-z0-9]+\b", re.IGNORECASE)),
        )
        for rel, text in (
            ("templates/pattern-b/RUNNER-GUARDRAILS.md", self.guardrails),
            ("templates/pattern-b/LOCAL-FACTORY-POINTER.md.example", self.pointer),
            ("skills/task-loop/SKILL.md", self.task_loop),
            ("docs/PAIRING-WITH-TRACKING-TASK.md", self.pairing),
            ("docs/LLM-OPERATIONS.md", self.llm_ops),
            ("docs/03-workflows.md", self.workflows),
        ):
            for label, pat in forbidden:
                self.assertIsNone(pat.search(text), f"{rel} leaked forbidden pattern [{label}]")

    def test_pairing_section_6_documents_collab_bots_sensing_cleanly(self) -> None:
        self.assertIn("## 6.", self.pairing)
        sec6 = self.pairing.split("## 6.", 1)[1]
        for needle in (
            "[projects.",
            ".collab_bots]",
            "owner_bot",
            "tt-sync add",
            "--stage",
            "免學、免跑任何 `tt` 指令",
            "單一歸屬",
        ):
            self.assertIn(needle, sec6, f"docs/PAIRING-WITH-TRACKING-TASK.md §6 missing {needle!r}")
        self.assertRegex(sec6, r'\{\s*stage\s*=\s*"[^"]+"\s*,\s*label\s*=\s*"[^"]+"\s*\}')
        self.assertRegex(sec6, r'=\s*"[a-z0-9_-]+"')
        for token in TOKEN.findall(sec6):
            if token.startswith("f-"):
                self.assertTrue(F_NOT_CLI.match(token) or (BIN / token).is_file(), f"unknown f-* token in §6: {token}")
            else:
                self.assertIn(token, KNOWN_TT, f"unknown tt-* token in §6: {token}")
        for label, pat in (
            ("personal-home-path", re.compile(r"/(?:Users|home)/[A-Za-z0-9._-]+")),
            ("private-rule-code", re.compile(r"#" + r"d16\b", re.IGNORECASE)),
            ("internal-decision-id", re.compile(r"\bdec_\d{8}_[a-z0-9]+\b", re.IGNORECASE)),
        ):
            self.assertIsNone(pat.search(sec6), f"docs/PAIRING-WITH-TRACKING-TASK.md §6 leaked [{label}]")


class ReleaseDocsTests(unittest.TestCase):
    def test_version_and_upgrade_checklist(self):
        version = (REPO / "VERSION").read_text().strip()
        for name in ("README.md", "AGENT-README.md"):
            text = (REPO / name).read_text()
            self.assertIn("v" + version if name == "README.md" else "Upgrade Mode", text)
            for link in ("UPGRADE.md", "CHANGELOG.md"):
                self.assertIn(f"]({link})", text)
        for name in ("UPGRADE.md", "CHANGELOG.md"):
            text = (REPO / name).read_text()
            for item in ("v0.1.0", "v" + version, "New CLIs", "New Skills", "New Hooks", "New Rules",
                         "New DB Migrations", "New Config Keys", "Auto-applied idempotently", "Manual / opt-in"):
                self.assertIn(item, text, name)
        self.assertIn("./bin/f-bootstrap --with-skills --verify", (REPO / "UPGRADE.md").read_text())


if __name__ == "__main__":
    unittest.main()
