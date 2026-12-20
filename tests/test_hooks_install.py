"""Unit tests for bin/f-hooks: idempotent, non-destructive merge + read-only doctor."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import REPO_ROOT, clean_env, load_script, snapshot_tree

F_HOOKS = REPO_ROOT / "bin" / "f-hooks"
hooks = load_script("f_hooks_under_test", F_HOOKS)


class HooksTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name) / "home"
        self.home.mkdir()
        self.prefix = self.home / ".local"
        (self.prefix / "bin").mkdir(parents=True)
        for tool in ("f-guard-safety.py", "f-hook-lifecycle", "f-pre-commit"):
            os.symlink(REPO_ROOT / "bin" / tool, self.prefix / "bin" / tool)
        self.env = clean_env(self.home)
        self.pointer = self.home / ".config" / "f-team" / "LOCAL-FACTORY-POINTER.md"

    def run_cli(self, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(F_HOOKS), *args, "--prefix", str(self.prefix)],
            env=self.env, capture_output=True, text=True, check=check,
        )

    def install(self, runners: str = "all", dry_run: bool = False) -> dict:
        return hooks.run_install(self.home, self.prefix, hooks.detect_runners(self.home, runners), self.pointer, [], dry_run)

    def commands(self, rel: str) -> list[str]:
        data = json.loads((self.home / rel).read_text(encoding="utf-8"))
        runner = "agy" if rel.startswith(".gemini") else "claude"
        return [
            h["command"]
            for container in hooks.event_containers(data, runner)
            for entries in container.values()
            for h in hooks.iter_hook_dicts(entries)
        ]


class TestInstallMerge(HooksTestCase):
    def test_fresh_install_wires_every_runner_and_second_run_is_a_noop(self) -> None:
        first = self.install()
        self.assertTrue(first["ok"], first["problems"])
        for rel in (
            ".claude/settings.json", ".codex/hooks.json", ".gemini/config/hooks.json",
            ".grok/hooks/f-team-safety-guard.json", ".grok/hooks/f-team-lifecycle.json",
            ".codex/rules/f-team-safety.rules", ".grok/config.toml",
            ".claude/CLAUDE.md", ".codex/AGENTS.md", ".gemini/config/GEMINI.md", ".gemini/GEMINI.md", ".grok/AGENTS.md",
        ):
            self.assertTrue((self.home / rel).is_file(), f"missing {rel}")
        # Grok reads AGENTS.md from ~/.grok and hooks from ~/.grok/hooks/*.json (regression guards)
        self.assertFalse((self.home / ".grok" / "GROK.md").exists())
        self.assertFalse((self.home / ".grok" / "hooks.json").exists())

        before = snapshot_tree(self.home)
        second = self.install()
        self.assertTrue(second["ok"])
        self.assertEqual(snapshot_tree(self.home), before, "second install must change nothing (no rewrites, no backups)")
        self.assertFalse(any(".f-team.bak-" in name for name in before), "fresh install must not leave backups")

    def test_existing_user_settings_and_hooks_are_preserved_and_only_appended(self) -> None:
        claude = self.home / ".claude"
        claude.mkdir()
        user = {
            "model": "custom-model",
            "permissions": {"allow": ["Bash(ls:*)"], "deny": ["Read(./secrets/**)"]},
            "env": {"MY_FLAG": "1"},
            "hooks": {
                "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "/opt/mine/pre.sh"}]}],
                "Stop": [{"hooks": [{"type": "command", "command": "/opt/mine/stop.sh", "timeout": 3}]}],
                "Notification": [{"hooks": [{"type": "command", "command": "/opt/mine/notify.sh"}]}],
            },
            "statusLine": {"type": "command", "command": "echo hi"},
        }
        settings = claude / "settings.json"
        settings.write_text(json.dumps(user, indent=4), encoding="utf-8")
        os.chmod(settings, 0o640)

        self.assertTrue(self.install("claude")["ok"])
        merged = json.loads(settings.read_text(encoding="utf-8"))
        for key in ("model", "permissions", "env", "statusLine"):
            self.assertEqual(merged[key], user[key], f"user key '{key}' must be untouched")
        self.assertEqual(merged["hooks"]["Notification"], user["hooks"]["Notification"])
        # User entries keep their position (index 0); F-Team entries are appended after them
        self.assertEqual(merged["hooks"]["PreToolUse"][0], user["hooks"]["PreToolUse"][0])
        self.assertEqual(merged["hooks"]["Stop"][0], user["hooks"]["Stop"][0])
        self.assertIn("f-guard-safety.py --runtime claude", merged["hooks"]["PreToolUse"][1]["hooks"][0]["command"])
        self.assertIn("--event stop", merged["hooks"]["Stop"][1]["hooks"][0]["command"])
        self.assertEqual(os.stat(settings).st_mode & 0o777, 0o640, "file mode must be preserved")
        backups = list(claude.glob("settings.json.f-team.bak-*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(json.loads(backups[0].read_text(encoding="utf-8")), user, "backup must hold the original")

        before = settings.read_text(encoding="utf-8")
        self.assertTrue(self.install("claude")["ok"])
        self.assertEqual(settings.read_text(encoding="utf-8"), before)
        self.assertEqual(len(list(claude.glob("settings.json.f-team.bak-*"))), 1, "no-op run must not add backups")

    def test_legacy_manually_merged_guard_is_not_duplicated(self) -> None:
        claude = self.home / ".claude"
        claude.mkdir()
        legacy = json.loads((REPO_ROOT / "hooks" / "claude-settings.example.json").read_text(encoding="utf-8"))
        legacy_cmd = "python3 -I " + str(self.prefix / "bin" / "f-guard-safety.py") + " --runtime claude"
        legacy["hooks"]["PreToolUse"][0]["hooks"][0]["command"] = legacy_cmd
        (claude / "settings.json").write_text(json.dumps(legacy), encoding="utf-8")
        self.assertTrue(self.install("claude")["ok"])
        cmds = self.commands(".claude/settings.json")
        self.assertEqual(sum("f-guard-safety.py" in c for c in cmds), 1)
        self.assertIn(legacy_cmd, cmds, "a working user-wrapped guard command is kept verbatim")

    def test_stale_guard_path_is_repaired_in_place(self) -> None:
        codex = self.home / ".codex"
        codex.mkdir()
        stale = {"hooks": {"PreToolUse": [
            {"hooks": [{"type": "command", "command": "/opt/other/first.sh"}]},
            {"hooks": [{"type": "command", "command": "/gone/bin/f-guard-safety.py --runtime codex"}]},
        ]}}
        (codex / "hooks.json").write_text(json.dumps(stale), encoding="utf-8")
        self.assertTrue(self.install("codex")["ok"])
        data = json.loads((codex / "hooks.json").read_text(encoding="utf-8"))
        pre = data["hooks"]["PreToolUse"]
        self.assertEqual(len(pre), 2, "repair happens in place: Codex trust state is index-based")
        self.assertEqual(pre[0]["hooks"][0]["command"], "/opt/other/first.sh")
        self.assertIn(str(self.prefix / "bin" / "f-guard-safety.py"), pre[1]["hooks"][0]["command"])

    def test_invalid_or_unexpected_user_json_is_refused_and_left_untouched(self) -> None:
        claude = self.home / ".claude"
        claude.mkdir()
        settings = claude / "settings.json"
        for bad in ('{"hooks": {"PreToolUse": [', '["not", "an", "object"]', '{"hooks": {"PreToolUse": {"oops": 1}}}'):
            settings.write_text(bad, encoding="utf-8")
            result = self.install("claude")
            self.assertFalse(result["ok"])
            self.assertTrue(result["problems"])
            self.assertEqual(settings.read_text(encoding="utf-8"), bad, "invalid user file must never be rewritten")
            self.assertEqual(list(claude.glob("*.bak-*")), [])
        proc = self.run_cli("install", "--runners", "claude", check=False)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("[FAIL]", proc.stderr)

    def test_dry_run_writes_nothing(self) -> None:
        (self.home / ".claude").mkdir()
        (self.home / ".claude" / "settings.json").write_text('{"model": "x"}', encoding="utf-8")
        before = snapshot_tree(self.home)
        result = self.install(dry_run=True)
        self.assertTrue(result["ok"])
        self.assertTrue(any("[dry-run]" in a for a in result["actions"]))
        self.assertEqual(snapshot_tree(self.home), before)

    def test_auto_detection_only_touches_installed_runners(self) -> None:
        (self.home / ".codex").mkdir()
        result = self.install("auto")
        self.assertEqual(result["runners"], ["codex"])
        self.assertFalse((self.home / ".claude").exists())
        self.assertFalse((self.home / ".grok").exists())
        with self.assertRaises(ValueError):
            hooks.detect_runners(self.home, "claude,bogus")

    def test_agy_named_groups_keep_foreign_groups(self) -> None:
        cfg = self.home / ".gemini" / "config"
        cfg.mkdir(parents=True)
        foreign = {"other-tool": {"PreInvocation": [{"type": "command", "command": "/opt/x/pre.sh", "timeout": 5}]}}
        (cfg / "hooks.json").write_text(json.dumps(foreign), encoding="utf-8")
        self.assertTrue(self.install("agy")["ok"])
        data = json.loads((cfg / "hooks.json").read_text(encoding="utf-8"))
        self.assertEqual(data["other-tool"], foreign["other-tool"])
        self.assertIn("--runtime agy", data["f-team-safety-guard"]["PreToolUse"][0]["hooks"][0]["command"])
        self.assertEqual(set(data["f-team-lifecycle"]), {"PreInvocation", "PostToolUse", "Stop"})
        self.assertNotIn("_comment", data)

    def test_separately_wired_heartbeat_disables_forwarding(self) -> None:
        claude = self.home / ".claude"
        claude.mkdir()
        existing = {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "tt-hook-ping.sh --runtime claude --event stop"}]}]}}
        (claude / "settings.json").write_text(json.dumps(existing), encoding="utf-8")
        self.assertTrue(self.install("claude")["ok"])
        life = [c for c in self.commands(".claude/settings.json") if "f-hook-lifecycle" in c]
        self.assertEqual(len(life), 5)
        self.assertTrue(any("--event session-end" in c for c in life), "Claude wires native SessionEnd")
        self.assertTrue(all(c.endswith("--no-heartbeat-forward") for c in life), "must not double-ping the tracker")

    def test_grok_tracker_dropin_converges_whatever_its_file_name(self) -> None:
        """Grok loads every ~/.grok/hooks/*.json, so the tracker heartbeat may live under any name."""
        tracker = {"hooks": {event: [{"hooks": [{"type": "command", "command": f"/opt/tt/bin/tt-hook-ping.sh --runtime grok --event {name} --quiet"}]}]
                             for event, name in (("SessionStart", "session_start"), ("PostToolUse", "tool_use"), ("Stop", "stop"))}}
        for file_name in ("zz-tracker.json", "tt-heartbeat.json", "00 my hooks.json"):
            with self.subTest(dropin=file_name):
                hooks_dir = self.home / ".grok" / "hooks"
                for old in hooks_dir.glob("*.json") if hooks_dir.exists() else []:
                    old.unlink()
                self.assertTrue(self.install("grok")["ok"])
                life = hooks_dir / "f-team-lifecycle.json"
                self.assertNotIn("--no-heartbeat-forward", life.read_text(encoding="utf-8"))

                dropin = hooks_dir / file_name
                dropin.write_text(json.dumps(tracker), encoding="utf-8")
                check = {c["id"]: c for c in hooks.collect_checks(self.home, self.prefix, ["grok"])}["hooks_grok"]
                self.assertEqual(check["status"], "WARN")
                self.assertIn("sent twice", check["detail"])

                self.assertTrue(self.install("grok")["ok"], "re-install is the advertised fix and must work")
                data = json.loads(life.read_text(encoding="utf-8"))
                forwarding = [
                    h["command"] for c in hooks.event_containers(data, "grok") for e in c.values() for h in hooks.iter_hook_dicts(e)
                    if any(f"--event {k}" in h["command"] for k in hooks.HEARTBEAT_KINDS) and hooks.NO_FORWARD_FLAG not in h["command"]
                ]
                self.assertEqual(forwarding, [])
                self.assertEqual(json.loads(dropin.read_text(encoding="utf-8")), tracker, "the tracker drop-in is never edited")
                check = {c["id"]: c for c in hooks.collect_checks(self.home, self.prefix, ["grok"])}["hooks_grok"]
                self.assertEqual(check["status"], "PASS")
                before = life.read_text(encoding="utf-8")
                self.assertTrue(self.install("grok")["ok"])
                self.assertEqual(life.read_text(encoding="utf-8"), before, "converged state is idempotent")

    def test_heartbeat_hook_added_after_install_is_flagged_then_converged(self) -> None:
        """The tracker's own installer may wire its heartbeat after ours: the doctor says so, a re-run fixes it."""
        self.assertTrue(self.install("claude")["ok"])
        settings = self.home / ".claude" / "settings.json"
        data = json.loads(settings.read_text(encoding="utf-8"))
        data["hooks"]["Stop"].append({"hooks": [{"type": "command", "command": "/opt/tt/bin/tt-hook-ping.sh --runtime claude --event stop --quiet"}]})
        settings.write_text(json.dumps(data), encoding="utf-8")

        check = {c["id"]: c for c in hooks.collect_checks(self.home, self.prefix, ["claude"])}["hooks_claude"]
        self.assertEqual(check["status"], "WARN")
        self.assertIn("sent twice", check["detail"])
        self.assertIn("f-hooks install", check["detail"])

        self.assertTrue(self.install("claude")["ok"])
        cmds = self.commands(".claude/settings.json")
        life = [c for c in cmds if "f-hook-lifecycle" in c]
        self.assertTrue(all(c.endswith("--no-heartbeat-forward") for c in life))
        self.assertEqual(sum("tt-hook-ping.sh" in c for c in cmds), 1, "the tracker's own hook is kept")
        check = {c["id"]: c for c in hooks.collect_checks(self.home, self.prefix, ["claude"])}["hooks_claude"]
        self.assertEqual(check["status"], "PASS")


class TestRulesAndPolicies(HooksTestCase):
    def test_existing_rules_file_gets_a_managed_block_and_keeps_user_text(self) -> None:
        claude = self.home / ".claude"
        claude.mkdir()
        rules = claude / "CLAUDE.md"
        rules.write_text("# My rules\n\n- always use tabs\n", encoding="utf-8")
        self.assertTrue(self.install("claude")["ok"])
        text = rules.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# My rules\n\n- always use tabs\n"))
        self.assertEqual(text.count(hooks.BLOCK_BEGIN), 1)
        self.assertIn("Update in place, never duplicate", text)
        self.assertTrue(self.install("claude")["ok"])
        self.assertEqual(rules.read_text(encoding="utf-8"), text, "block upsert must be idempotent")

        # An outdated managed block is refreshed without touching text around it
        outdated = text.replace("Decision-Before-Ask", "OLD-TEXT") + "\n## Footer kept\n"
        rules.write_text(outdated, encoding="utf-8")
        self.assertTrue(self.install("claude")["ok"])
        refreshed = rules.read_text(encoding="utf-8")
        self.assertNotIn("OLD-TEXT", refreshed)
        self.assertTrue(refreshed.rstrip().endswith("## Footer kept"))
        self.assertEqual(refreshed.count(hooks.BLOCK_BEGIN), 1)

    def test_pointer_symlink_is_updated_but_foreign_symlink_target_is_never_edited(self) -> None:
        self.pointer.parent.mkdir(parents=True)
        self.pointer.write_text("# Local pointer\n", encoding="utf-8")
        foreign = self.home / "dotfiles" / "rules.md"
        foreign.parent.mkdir()
        foreign.write_text("# dotfiles rules\n", encoding="utf-8")
        (self.home / ".claude").mkdir()
        (self.home / ".codex").mkdir()
        os.symlink(self.pointer, self.home / ".claude" / "CLAUDE.md")
        os.symlink(foreign, self.home / ".codex" / "AGENTS.md")

        result = self.install("claude,codex")
        self.assertTrue(result["ok"])
        self.assertTrue((self.home / ".claude" / "CLAUDE.md").is_symlink(), "symlink itself must survive")
        self.assertIn(hooks.BLOCK_BEGIN, self.pointer.read_text(encoding="utf-8"))
        self.assertEqual(foreign.read_text(encoding="utf-8"), "# dotfiles rules\n")
        self.assertTrue(any("[manual]" in a and "dotfiles" in a for a in result["actions"]))

        checks = {c["id"]: c for c in hooks.collect_checks(self.home, self.prefix)}
        self.assertEqual(checks["guardrails_claude"]["status"], "PASS")
        self.assertEqual(checks["guardrails_codex"]["status"], "WARN", "silent drop is not allowed: doctor must flag it")
        self.assertEqual(checks["runner_codex"]["status"], "WARN")
        # The advice must be something that can actually clear the warning
        detail = checks["guardrails_codex"]["detail"]
        self.assertIn("by hand", detail)
        self.assertNotIn("run `f-hooks install`", detail)
        foreign.write_text("# dotfiles rules\n\n" + hooks.guardrail_block(), encoding="utf-8")
        checks = {c["id"]: c for c in hooks.collect_checks(self.home, self.prefix)}
        self.assertEqual(checks["guardrails_codex"]["status"], "PASS")

    def test_grok_permission_table_is_appended_only_when_absent(self) -> None:
        grok = self.home / ".grok"
        grok.mkdir()
        cfg = grok / "config.toml"
        cfg.write_text('[ui]\ntheme = "dark"\n', encoding="utf-8")
        self.assertTrue(self.install("grok")["ok"])
        text = cfg.read_text(encoding="utf-8")
        self.assertTrue(text.startswith('[ui]\ntheme = "dark"\n'))
        self.assertIn("git worktree prun[e]", text)
        try:
            import tomllib
        except ImportError:  # Python 3.10 has no stdlib TOML parser
            tomllib = None
        if tomllib is not None:
            parsed = tomllib.loads(text)
            self.assertEqual(parsed["ui"]["theme"], "dark")
            self.assertTrue(parsed["permission"]["rules"])

        own = '[permission]\nrules = [{ action = "ask", tool = "bash", pattern = "make *" }]\n'
        cfg.write_text(own, encoding="utf-8")
        result = self.install("grok")
        self.assertTrue(result["ok"])
        self.assertEqual(cfg.read_text(encoding="utf-8"), own, "a user [permission] table is never rewritten")
        checks = {c["id"]: c for c in hooks.collect_checks(self.home, self.prefix)}
        self.assertEqual(checks["grok_permissions"]["status"], "WARN")

    def test_user_owned_codex_rules_file_is_kept(self) -> None:
        rules = self.home / ".codex" / "rules" / "f-team-safety.rules"
        rules.parent.mkdir(parents=True)
        rules.write_text("# my own rules\n", encoding="utf-8")
        result = self.install("codex")
        self.assertTrue(result["ok"])
        self.assertEqual(rules.read_text(encoding="utf-8"), "# my own rules\n")
        self.assertTrue(any("[manual]" in a for a in result["actions"]))

    def test_git_pre_commit_attach_is_idempotent_and_never_replaces_a_user_hook(self) -> None:
        repo = self.home / "repo"
        repo.mkdir()
        subprocess.run(["git", "init", "-q", str(repo)], env=self.env, check=True)
        actions: list[str] = []
        self.assertEqual(hooks.install_git_pre_commit(repo, self.prefix / "bin", False, actions), [])
        link = repo / ".git" / "hooks" / "pre-commit"
        self.assertTrue(link.is_symlink())
        hooks.install_git_pre_commit(repo, self.prefix / "bin", False, actions)
        self.assertTrue(any("[ok]" in a for a in actions))

        link.unlink()
        link.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        hooks.install_git_pre_commit(repo, self.prefix / "bin", False, actions)
        self.assertEqual(link.read_text(encoding="utf-8"), "#!/bin/sh\nexit 0\n")
        self.assertTrue(any("[manual]" in a for a in actions))


class TestDoctorAndUninstall(HooksTestCase):
    def test_doctor_reports_missing_broken_and_invalid_configs(self) -> None:
        (self.home / ".claude").mkdir()
        checks = {c["id"]: c for c in hooks.collect_checks(self.home, self.prefix)}
        self.assertEqual(checks["hooks_claude"]["status"], "WARN")
        self.assertEqual(checks["guardrails_claude"]["status"], "WARN")
        self.assertEqual(checks["runner_codex"]["status"], "SKIP")
        self.assertIn("f-hooks install", checks["hooks_claude"]["detail"])

        self.assertTrue(self.install("claude")["ok"])
        checks = {c["id"]: c for c in hooks.collect_checks(self.home, self.prefix)}
        for cid in ("hooks_claude", "hook_exec_claude", "guardrails_claude", "runner_claude"):
            self.assertEqual(checks[cid]["status"], "PASS", checks[cid]["detail"])

        # Broken executable target -> FAIL
        (self.prefix / "bin" / "f-hook-lifecycle").unlink()
        checks = {c["id"]: c for c in hooks.collect_checks(self.home, self.prefix)}
        self.assertEqual(checks["hooks_claude"]["status"], "FAIL")
        self.assertEqual(checks["runner_claude"]["status"], "FAIL")

        # Invalid JSON -> FAIL
        (self.home / ".claude" / "settings.json").write_text("{broken", encoding="utf-8")
        checks = {c["id"]: c for c in hooks.collect_checks(self.home, self.prefix)}
        self.assertEqual(checks["hooks_claude"]["status"], "FAIL")
        self.assertIn("invalid JSON", checks["hooks_claude"]["detail"])

    def test_doctor_is_read_only(self) -> None:
        self.assertTrue(self.install()["ok"])
        before = snapshot_tree(self.home)
        proc = self.run_cli("verify", "--strict", "--json")
        report = json.loads(proc.stdout)
        self.assertTrue(report["ok"])
        self.assertEqual(report["summary"]["fail"], 0)
        self.assertEqual(report["summary"]["warn"], 0)
        self.assertEqual(snapshot_tree(self.home), before, "verify must not write anything (not even hook state)")

    def test_legacy_grok_hooks_json_is_flagged(self) -> None:
        grok = self.home / ".grok"
        grok.mkdir()
        (grok / "hooks.json").write_text((REPO_ROOT / "hooks" / "grok-hook.example.json").read_text(encoding="utf-8"), encoding="utf-8")
        self.assertTrue(self.install("grok")["ok"])
        checks = {c["id"]: c for c in hooks.collect_checks(self.home, self.prefix)}
        self.assertEqual(checks["grok_legacy_hooks_file"]["status"], "WARN")
        self.assertEqual(checks["hooks_grok"]["status"], "PASS")

    def test_uninstall_removes_only_f_team_entries(self) -> None:
        claude = self.home / ".claude"
        claude.mkdir()
        user = {"model": "m", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "/opt/mine/stop.sh"}]}]}}
        (claude / "settings.json").write_text(json.dumps(user), encoding="utf-8")
        (claude / "CLAUDE.md").write_text("# mine\n", encoding="utf-8")
        self.assertTrue(self.install()["ok"])
        result = hooks.run_uninstall(self.home, self.prefix, list(hooks.RUNNERS), self.pointer, False)
        self.assertTrue(result["ok"])
        self.assertEqual(json.loads((claude / "settings.json").read_text(encoding="utf-8")), user)
        self.assertEqual((claude / "CLAUDE.md").read_text(encoding="utf-8"), "# mine\n")
        self.assertFalse((self.home / ".grok" / "hooks" / "f-team-lifecycle.json").exists())
        self.assertEqual(json.loads((self.home / ".gemini" / "config" / "hooks.json").read_text(encoding="utf-8")), {})


if __name__ == "__main__":
    unittest.main()
