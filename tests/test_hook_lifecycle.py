"""Tests for bin/f-hook-lifecycle: reminders, 40% context handoff, heartbeat forwarding, safety contracts."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import REPO_ROOT, clean_env, snapshot_tree

LIFECYCLE = REPO_ROOT / "bin" / "f-hook-lifecycle"
TASK_SYNC = REPO_ROOT / "bin" / "f-task-sync"

STUB_PING = """#!/bin/sh
# Test stub standing in for tracking-task's tt-hook-ping.sh: records each invocation.
printf '%s\\n' "$*" >> "$HOME/tt-ping.log"
cat >/dev/null
exit 0
"""


def claude_transcript(path: Path, context_tokens: int) -> None:
    lines = [
        {"type": "user", "message": {"role": "user", "content": "hi"}},
        {"type": "assistant", "message": {"role": "assistant", "usage": {
            "input_tokens": 12, "cache_creation_input_tokens": 1000,
            "cache_read_input_tokens": context_tokens - 1012, "output_tokens": 50}}},
        {"type": "attachment", "note": "trailing non-usage line"},
    ]
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")


def codex_rollout(path: Path, input_tokens: int, window: int) -> None:
    lines = [
        {"type": "session_meta", "payload": {"cwd": "/tmp"}},
        {"type": "event_msg", "payload": {"type": "token_count", "info": {
            "total_token_usage": {"input_tokens": input_tokens * 40},
            "last_token_usage": {"input_tokens": input_tokens, "output_tokens": 10},
            "model_context_window": window}}},
    ]
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")


class LifecycleTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name) / "home"
        self.home.mkdir()
        self.env = clean_env(self.home)
        self.repo = self.home / "workspaces" / "acme-shop"
        (self.repo / ".git").mkdir(parents=True)

    def hook(self, runtime: str, event: str, payload: dict | str | None = None, *extra: str,
             env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
        stdin = payload if isinstance(payload, str) else json.dumps(payload or {})
        return subprocess.run(
            [sys.executable, str(LIFECYCLE), "--runtime", runtime, "--event", event, *extra],
            input=stdin, env=env or self.env, capture_output=True, text=True, timeout=20, check=False,
        )

    def context(self, proc: subprocess.CompletedProcess) -> str:
        self.assertEqual(proc.returncode, 0, proc.stderr)
        if not proc.stdout.strip():
            return ""
        return json.loads(proc.stdout)["hookSpecificOutput"]["additionalContext"]


class TestSessionReminder(LifecycleTestCase):
    def test_session_start_injects_guardrails_and_open_backlog(self) -> None:
        db = self.home / ".local" / "share" / "f-team" / "tasks.sqlite3"
        for args in (
            ["add", "acme-shop", "Refund webhook", "--id", "t1", "--stage", "dev"],
            ["add", "acme-shop", "Refund UI", "--id", "t2", "--after", "t1"],
            ["add", "other", "Unrelated", "--id", "o1"],
        ):
            subprocess.run([sys.executable, str(TASK_SYNC), *args], env=self.env, capture_output=True, text=True, check=True)
        self.assertTrue(db.is_file())

        proc = self.hook("claude", "session-start", {"cwd": str(self.repo), "session_id": "s1"})
        out = json.loads(proc.stdout)
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "SessionStart")
        text = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("F-Team factory guardrails", text)
        self.assertIn("2 open task(s) for acme-shop", text)
        self.assertIn("t1 [running] Refund webhook", text)
        self.assertNotIn("Unrelated", text)
        self.assertIn("f-decide match", text)                    # shared decision memory
        self.assertIn("--append-note", text)                     # update in place, not a duplicate add
        self.assertIn("do not `add` a duplicate", text)
        self.assertIn("40%", text)                               # context handoff
        self.assertIn("active", text)

    def test_linked_worktree_resolves_to_the_primary_project(self) -> None:
        wt = self.home / "workspaces" / "wt-feature"
        wt.mkdir()
        (wt / ".git").write_text(f"gitdir: {self.repo}/.git/worktrees/wt-feature\n", encoding="utf-8")
        text = self.context(self.hook("codex", "session-start", {"cwd": str(wt)}))
        self.assertIn("f-task-sync board acme-shop", text)

    def test_never_creates_databases_and_readonly_mode_writes_nothing(self) -> None:
        before = snapshot_tree(self.home)
        env = dict(self.env, FTEAM_HOOK_READONLY="1")
        for event in ("session-start", "user-prompt", "post-tool", "stop"):
            self.assertEqual(self.hook("claude", event, {"cwd": str(self.repo)}, env=env).returncode, 0)
        self.assertEqual(snapshot_tree(self.home), before)

        self.hook("claude", "session-start", {"cwd": str(self.repo)})
        self.assertFalse((self.home / ".local" / "share" / "f-team" / "tasks.sqlite3").exists(), "hook must not create the task DB")
        fired = self.home / ".local" / "state" / "f-team" / "hooks" / "fired" / "claude.session-start.json"
        self.assertTrue(fired.is_file(), "normal mode records that the hook fired")

    def test_paired_mode_mentions_tracker_commands(self) -> None:
        bindir = self.home / "bin"
        bindir.mkdir()
        for name in ("tt-sync", "tt-hook-ping.sh"):
            (bindir / name).write_text(STUB_PING, encoding="utf-8")
            os.chmod(bindir / name, 0o755)
        env = clean_env(self.home, extra_path=bindir)
        text = self.context(self.hook("claude", "session-start", {"cwd": str(self.repo)}, env=env))
        self.assertIn("tt-sync board acme-shop", text)
        self.assertIn("tt-sync update <id> --append-note", text)
        self.assertIn("tt-mem match", text)


class TestContextHandoff(LifecycleTestCase):
    def test_reminder_fires_once_per_step_at_or_above_40_percent(self) -> None:
        tr = self.home / "session.jsonl"
        payload = {"cwd": str(self.repo), "session_id": "sess-a", "transcript_path": str(tr)}

        claude_transcript(tr, 60_000)   # 30% of the default 200k window
        self.assertEqual(self.context(self.hook("claude", "user-prompt", payload)), "")

        claude_transcript(tr, 90_000)   # 45%
        text = self.context(self.hook("claude", "user-prompt", payload))
        self.assertIn("F-Team context handoff", text)
        self.assertIn("~45%", text)
        self.assertIn("Handoff State", text)
        self.assertIn("acme-shop", text)
        self.assertIn("f-task-sync update <id> --next", text)
        self.assertEqual(self.context(self.hook("claude", "user-prompt", payload)), "", "same 10% step: stay quiet")

        claude_transcript(tr, 104_000)  # 52% -> next step reminds again
        out = json.loads(self.hook("claude", "user-prompt", payload).stdout)
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
        self.assertIn("~52%", out["hookSpecificOutput"]["additionalContext"])

    def test_post_tool_event_and_threshold_and_window_overrides(self) -> None:
        tr = self.home / "session.jsonl"
        claude_transcript(tr, 50_000)   # 25% of 200k
        payload = {"cwd": str(self.repo), "session_id": "sess-b", "transcript_path": str(tr)}
        self.assertEqual(self.context(self.hook("claude", "post-tool", payload)), "")

        env = dict(self.env, FTEAM_HANDOFF_PCT="20")
        payload["session_id"] = "sess-c"
        out = json.loads(self.hook("claude", "post-tool", payload, env=env).stdout)
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "PostToolUse")
        self.assertIn("threshold 20%", out["hookSpecificOutput"]["additionalContext"])

        env = dict(self.env, FTEAM_CONTEXT_WINDOW="100000")
        payload["session_id"] = "sess-d"
        self.assertIn("~50%", self.context(self.hook("claude", "user-prompt", payload, env=env)))

    def test_extended_window_sessions_do_not_false_alarm(self) -> None:
        tr = self.home / "session.jsonl"
        claude_transcript(tr, 300_000)  # above 200k => treated as a 1M window (30%)
        payload = {"cwd": str(self.repo), "session_id": "sess-e", "transcript_path": str(tr)}
        self.assertEqual(self.context(self.hook("claude", "user-prompt", payload)), "")
        claude_transcript(tr, 450_000)  # 45% of 1M
        self.assertIn("~45%", self.context(self.hook("claude", "user-prompt", payload)))

    def test_codex_rollout_uses_the_reported_context_window(self) -> None:
        tr = self.home / "rollout.jsonl"
        codex_rollout(tr, 120_000, 258_400)  # 46%
        payload = {"cwd": str(self.repo), "session_id": "cx-1", "transcript_path": str(tr)}
        self.assertIn("~46%", self.context(self.hook("codex", "user-prompt", payload)))
        codex_rollout(tr, 50_000, 258_400)   # 19%
        payload["session_id"] = "cx-2"
        self.assertEqual(self.context(self.hook("codex", "user-prompt", payload)), "")

    def test_missing_or_unreadable_transcript_is_silent(self) -> None:
        payload = {"cwd": str(self.repo), "session_id": "x", "transcript_path": str(self.home / "nope.jsonl")}
        self.assertEqual(self.context(self.hook("claude", "user-prompt", payload)), "")
        self.assertEqual(self.context(self.hook("claude", "user-prompt", {"cwd": str(self.repo)})), "")


class TestContractsAndHeartbeat(LifecycleTestCase):
    def test_always_exits_zero_and_respects_runtime_stdout_contracts(self) -> None:
        for runtime in ("claude", "codex", "grok", "agy"):
            for event in ("session-start", "user-prompt", "post-tool", "stop"):
                for stdin in ("", "not json at all", "[1, 2]", '{"cwd": 5}'):
                    proc = self.hook(runtime, event, stdin)
                    self.assertEqual(proc.returncode, 0, f"{runtime}/{event}/{stdin!r}: {proc.stderr}")
                    if runtime == "agy":
                        want = {"decision": ""} if event == "stop" else {}
                        self.assertEqual(json.loads(proc.stdout), want, "Antigravity/Gemini need a JSON object every time")
                    elif proc.stdout.strip():
                        json.loads(proc.stdout)
        bad = subprocess.run([sys.executable, str(LIFECYCLE), "--event", "bogus"], env=self.env, capture_output=True, text=True, check=False)
        self.assertEqual(bad.returncode, 0, "usage errors must never block the host tool")

    def test_heartbeat_is_forwarded_to_the_tracker_hook_when_installed(self) -> None:
        bindir = self.home / "bin"
        bindir.mkdir()
        ping = bindir / "tt-hook-ping.sh"
        ping.write_text(STUB_PING, encoding="utf-8")
        os.chmod(ping, 0o755)
        env = clean_env(self.home, extra_path=bindir)
        log = self.home / "tt-ping.log"

        self.hook("claude", "session-start", {"cwd": str(self.repo)}, env=env)
        self.hook("claude", "post-tool", {"cwd": str(self.repo)}, env=env)
        self.hook("agy", "stop", {"cwd": str(self.repo)}, env=env)
        self.hook("claude", "user-prompt", {"cwd": str(self.repo)}, env=env)   # not a heartbeat event
        self.assertEqual(
            log.read_text(encoding="utf-8").splitlines(),
            [
                "--runtime claude --event session_start --quiet",
                "--runtime claude --event tool_use --quiet",
                "--runtime gemini --event stop --quiet",
            ],
        )

        log.unlink()
        self.hook("claude", "stop", {"cwd": str(self.repo)}, "--no-heartbeat-forward", env=env)
        self.assertFalse(log.exists(), "--no-heartbeat-forward must skip the tracker hook")

    def test_owner_disable_flag_silences_reminders(self) -> None:
        flag = self.home / ".config" / "f-team" / "DISABLED_LIFECYCLE_HOOKS"
        flag.parent.mkdir(parents=True)
        flag.write_text("", encoding="utf-8")
        proc = self.hook("claude", "session-start", {"cwd": str(self.repo)})
        self.assertEqual((proc.returncode, proc.stdout), (0, ""))
        self.assertEqual(json.loads(self.hook("agy", "session-start", {}).stdout), {})


if __name__ == "__main__":
    unittest.main()
