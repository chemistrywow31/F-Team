"""Blank-HOME end-to-end test: bootstrap -> doctor -> installed hooks really execute.

Proves the onboarding contract for a brand-new user (human or LLM):
  (a) `f-bootstrap` succeeds on an empty HOME with 0 errors,
  (b) pre-existing user settings / hooks / rules survive a merge (and a second run is a no-op),
  (c) the doctor (`f-verify --strict`) reports 0 FAIL and 0 WARN,
  (d) the hook commands *read back from the installed configs* fire the safety guard,
      the protected-root guard, the backlog/decision-memory reminder, the 40% context
      handoff reminder and the tracker heartbeat,
  (e) `f-bootstrap --with-skills` links every skill (the `factory-setup-doctor` installer/doctor
      included) and the smoke test that skill documents really passes on the fresh install.

Every subprocess gets an env built from scratch (see helpers.clean_env) so nothing can
leak into, or out of, the developer's real HOME.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import REPO_ROOT, clean_env, load_script, snapshot_tree

BOOTSTRAP = REPO_ROOT / "bin" / "f-bootstrap"
hooks = load_script("f_hooks_e2e", REPO_ROOT / "bin" / "f-hooks")

ALL_RUNNER_FLAGS = ["--with-claude", "--with-codex", "--with-agy", "--with-grok"]
SKILLS_DIR = REPO_ROOT / "skills"
DOCTOR_SKILL = SKILLS_DIR / "factory-setup-doctor" / "SKILL.md"
BOOTSTRAP_FLAGS = ["--with-skills", *ALL_RUNNER_FLAGS, "--init-pointer", "--init-decisions", "--verify"]

STUB_TT_PING = """#!/bin/sh
# Stand-in for tracking-task's tt-hook-ping.sh (linked into ~/.local/bin by its installer).
printf '%s\\n' "$*" >> "$HOME/tt-ping.log"
cat >/dev/null
exit 0
"""

HOOK_FILES = {
    "claude": [".claude/settings.json"],
    "codex": [".codex/hooks.json"],
    "agy": [".gemini/config/hooks.json"],
    "grok": [".grok/hooks/f-team-safety-guard.json", ".grok/hooks/f-team-lifecycle.json"],
}


class BlankHomeE2E(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name) / "blank-home"
        self.home.mkdir()
        self.bin = self.home / ".local" / "bin"
        # Same PATH a user gets after following the quickstart (`export PATH="$HOME/.local/bin:$PATH"`)
        self.env = clean_env(self.home, extra_path=self.bin)

    # ------------------------------------------------------------------ helpers
    def bootstrap(self, *flags: str) -> subprocess.CompletedProcess:
        proc = subprocess.run(
            ["bash", str(BOOTSTRAP), *(flags or BOOTSTRAP_FLAGS)],
            env=self.env, capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, f"bootstrap failed:\n{proc.stdout}\n{proc.stderr}")
        self.assertNotIn("ERROR", proc.stdout + proc.stderr)
        self.assertNotIn("[FAIL]", proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stdout + proc.stderr)
        return proc

    def cli(self, tool: str, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        """Run an installed CLI by bare name, resolved through the blank HOME's ~/.local/bin."""
        return subprocess.run([tool, *args], env=self.env, capture_output=True, text=True, check=check)

    def doctor(self) -> dict:
        proc = self.cli("f-verify", "--strict", "--json", check=False)
        report = json.loads(proc.stdout)
        failing = [c for c in report["checks"] if c["status"] in ("FAIL", "WARN")]
        self.assertEqual(proc.returncode, 0, f"doctor not clean: {failing}")
        return report

    def installed_command(self, runner: str, event: str, kind: str) -> str:
        """Read a hook command back out of the config the runner itself would load."""
        for rel in HOOK_FILES[runner]:
            data = json.loads((self.home / rel).read_text(encoding="utf-8"))
            hook = hooks.find_hook(data, runner, {"event": event, "kind": kind})
            if hook is not None:
                return hook["command"]
        self.fail(f"{runner}: no installed {event}/{kind} hook")

    def fire(self, command: str, payload: dict) -> subprocess.CompletedProcess:
        """Execute the installed command the way a runner does: through the shell, JSON on stdin."""
        proc = subprocess.run(
            ["/bin/sh", "-c", command], input=json.dumps(payload), env=self.env,
            capture_output=True, text=True, timeout=30, check=False,
        )
        self.assertEqual(proc.returncode, 0, f"hook exited {proc.returncode}: {command}\n{proc.stderr}")
        return proc

    def documented_block(self, marker: str) -> str:
        """The fenced shell block that follows `marker` in the factory-setup-doctor skill."""
        after = DOCTOR_SKILL.read_text(encoding="utf-8").split(marker, 1)[1]
        return after.split("```bash\n", 1)[1].split("```", 1)[0]

    # ------------------------------------------------------------------ (e)
    def test_with_skills_installs_the_setup_doctor_and_every_other_skill_idempotently(self) -> None:
        skills = sorted(p.parent.name for p in SKILLS_DIR.glob("*/SKILL.md"))
        self.assertIn("factory-setup-doctor", skills)
        self.assertEqual(list(self.home.iterdir()), [], "precondition: HOME is blank")

        first = self.bootstrap("--with-skills").stdout
        linked = self.home / ".agents" / "skills"
        self.assertEqual(sorted(p.name for p in linked.iterdir()), skills)
        for name in skills:
            link = linked / name
            self.assertTrue(link.is_symlink(), name)
            self.assertEqual(link.resolve(), (SKILLS_DIR / name).resolve())
            self.assertIn(f"[linked] {link}", first)
        # The skill is readable through the link under the name an agent triggers it by
        installed = (linked / "factory-setup-doctor" / "SKILL.md").read_text(encoding="utf-8")
        self.assertEqual(installed, DOCTOR_SKILL.read_text(encoding="utf-8"))
        self.assertIn("\nname: factory-setup-doctor\n", installed)

        report = json.loads(self.cli("f-verify", "--json", check=False).stdout)
        portable = next(c for c in report["checks"] if c["id"] == "portable_skills")
        self.assertEqual(portable["status"], "PASS", portable)
        self.assertIn(f"all {len(skills)} portable skills linked", portable["detail"])

        # Idempotency: the same command again changes nothing and reports every link as already there
        before = snapshot_tree(self.home)
        second = self.bootstrap("--with-skills").stdout
        self.assertEqual(snapshot_tree(self.home), before, "second --with-skills run must be a no-op")
        for name in skills:
            self.assertIn(f"[ok] {linked / name}", second)
        self.assertNotIn("[linked]", second)

        # Runner-specific skill directories receive it too
        self.bootstrap("--with-skills", "--with-claude", "--with-codex", "--with-grok")
        for runner_dir in (".claude", ".codex", ".grok"):
            for name in ("factory-setup-doctor", "ship-review"):
                self.assertTrue((self.home / runner_dir / "skills" / name / "SKILL.md").is_file(), f"{runner_dir}: {name}")

    def run_documented(self, *markers: str, cwd: Path, env: dict[str, str] | None = None, drop: str = "") -> str:
        """Run the skill's blocks in one fresh shell, the checkout-locating block first, exactly as written."""
        blocks = [self.documented_block(marker) for marker in ("Locate the checkouts first:", *markers)]
        if drop:
            blocks = ["\n".join(line for line in block.splitlines() if not line.startswith(drop)) for block in blocks]
        script = "\n".join(blocks)
        proc = subprocess.run(
            ["bash", "-euo", "pipefail", "-c", script], env=env or self.env, cwd=cwd,
            capture_output=True, text=True, timeout=180, check=False,
        )
        self.assertEqual(proc.returncode, 0, f"documented commands failed:\n{script}\n{proc.stdout}\n{proc.stderr}")
        return proc.stdout

    def test_setup_doctor_documented_install_doctor_and_smoke_commands_pass_on_a_blank_home(self) -> None:
        """Run the skill's own Step 1.2 -> 2.1 -> 3.1 (standalone) commands exactly as written."""
        (self.home / ".claude").mkdir()  # one installed runner, as on a real first install
        elsewhere = self.home / "some-project"
        elsewhere.mkdir()

        # First install: the skill is read from the checkout, nothing is on PATH yet
        out = self.run_documented("### 1.2 Install F-Team", cwd=REPO_ROOT)
        self.assertIn(f"F-Team checkout: {REPO_ROOT}", out)
        self.assertIn("tracking-task checkout: none (standalone mode)", out)
        for skills_dir in (".agents/skills", ".claude/skills"):  # the detected runner can trigger it by name
            link = self.home / skills_dir / "factory-setup-doctor"
            self.assertEqual(link.resolve(), (SKILLS_DIR / "factory-setup-doctor").resolve(), skills_dir)
        self.assertFalse((self.home / ".codex").exists(), "a runner that is not installed must not be force-wired")
        self.assertFalse((self.home / ".grok").exists())

        # Later runs: triggered by name from some other project, the checkout is found through the skill link
        before = snapshot_tree(self.home)
        again = self.run_documented("### 1.2 Install F-Team", cwd=elsewhere)
        self.assertIn(f"F-Team checkout: {REPO_ROOT.resolve()}", again)
        self.assertEqual(snapshot_tree(self.home), before, "re-running the documented install must be a no-op")

        self.run_documented("### 2.1 Run the doctors", cwd=elsewhere, drop="tt ")

        smoke = self.run_documented("\nStandalone mode:\n", cwd=elsewhere)
        self.assertIn("[READY] factory-smoke-", smoke)
        self.assertIn("OUTCOME: MUST_ASK (security_redline)", smoke)
        self.assertIn('"state": "closed"', smoke)
        shown = json.loads(self.cli("f-task-sync", "board", "factory-smoke", "--json").stdout)
        self.assertEqual(shown["count"], 0, "the smoke task must be closed")
        # In-place edit kept one task instead of opening a second one
        everything = self.cli("f-task-sync", "board", "factory-smoke", "--all").stdout
        self.assertEqual(everything.count("factory-smoke-"), 1, everything)

    @unittest.skipUnless(os.environ.get("FTEAM_TT_REPO"), "set FTEAM_TT_REPO to a tracking-task checkout")
    def test_setup_doctor_documented_paired_flow_passes_on_a_blank_home(self) -> None:
        """Step 1.2 -> 1.3 -> all three strict doctors -> paired smoke, against a copy of tracking-task."""
        tt_copy = Path(self._tmp.name) / "tracking-task"
        tt_copy.mkdir()
        archive = subprocess.run(
            ["git", "-C", os.path.expanduser(os.environ["FTEAM_TT_REPO"]), "archive", "HEAD"], capture_output=True, check=True,
        )
        subprocess.run(["tar", "-x", "-C", str(tt_copy)], input=archive.stdout, check=True)
        (self.home / ".claude").mkdir()
        env = {**self.env, "TT_ROOT": str(tt_copy)}

        out = self.run_documented("### 1.2 Install F-Team", "### 1.3 Paired mode only", cwd=REPO_ROOT, env=env)
        self.assertIn(f"tracking-task checkout: {tt_copy}", out)
        # F-Team keeps owning its installer skill; the tracker takes over only its own pipeline-builder
        skills = self.home / ".agents" / "skills"
        self.assertEqual((skills / "factory-setup-doctor").resolve(), (SKILLS_DIR / "factory-setup-doctor").resolve())
        self.assertEqual((skills / "pipeline-builder").resolve(), (tt_copy / "skills" / "pipeline-builder").resolve())

        # Once `tt` is installed the checkout is found through its link, without TT_ROOT
        located = self.run_documented(cwd=self.home)
        self.assertIn(f"tracking-task checkout: {tt_copy.resolve()}", located)

        doctors = self.run_documented("### 2.1 Run the doctors", cwd=self.home)
        self.assertIn("result: PASS", doctors)
        self.assertIn("0 WARN", doctors)
        self.assertNotIn("heartbeat is sent twice", doctors)

        smoke = self.run_documented("\nPaired mode:\n", cwd=self.home)
        self.assertIn("[READY] factory-smoke-", smoke)
        self.assertIn("OUTCOME: MUST_ASK (security_redline)", smoke)
        self.assertIn('"verdict":', smoke)
        self.assertIn('"state": "closed"', smoke)

    # ------------------------------------------------------------------ (a) + (c)
    def test_fresh_blank_home_bootstrap_then_doctor_is_100_percent_clean(self) -> None:
        self.assertEqual(list(self.home.iterdir()), [], "precondition: HOME is blank")
        out = self.bootstrap().stdout
        self.assertIn("0 WARN", out)
        self.assertIn("0 FAIL", out)

        report = self.doctor()
        self.assertTrue(report["ok"])
        self.assertTrue(report["read_only"])
        self.assertEqual((report["summary"]["fail"], report["summary"]["warn"]), (0, 0))
        status = {c["id"]: c["status"] for c in report["checks"]}
        expected_pass = ["installed_version", "cli_tools", "config_env", "factory_dirs", "portable_skills", "safety_guard_smoke",
                         "codex_rules", "grok_permissions", "protected_roots_hygiene", "decision_db_ro", "bg_distill"]
        for runner in hooks.RUNNERS:
            expected_pass += [f"hooks_{runner}", f"hook_exec_{runner}", f"guardrails_{runner}", f"runner_{runner}"]
        for cid in expected_pass:
            self.assertEqual(status.get(cid), "PASS", f"{cid} -> {status.get(cid)}")

        # Every CLI resolves by bare name; private config is owner-only; default protected root exists
        for tool in ("f-hooks", "f-hook-lifecycle", "f-guard-safety.py", "f-task-sync", "f-decide", "f-verify", "f-memory-distill-bg"):
            self.assertTrue((self.bin / tool).exists(), tool)
        cfg = self.home / ".config" / "f-team" / "config.env"
        self.assertEqual(os.stat(cfg).st_mode & 0o777, 0o600)
        self.assertIn('FTEAM_PROTECTED_ROOTS="$HOME/repos"', cfg.read_text(encoding="utf-8"))
        self.assertTrue((self.home / "repos").is_dir())
        # Global rules reach every runner at the path it really reads
        pointer = self.home / ".config" / "f-team" / "LOCAL-FACTORY-POINTER.md"
        for rel in (".claude/CLAUDE.md", ".codex/AGENTS.md", ".gemini/config/GEMINI.md", ".gemini/GEMINI.md", ".grok/AGENTS.md"):
            self.assertEqual((self.home / rel).resolve(), pointer.resolve(), rel)
        self.assertIn(hooks.BLOCK_BEGIN, pointer.read_text(encoding="utf-8"))

        # Idempotency: a second full bootstrap changes no file and leaves no backups
        before = snapshot_tree(self.home)
        self.bootstrap()
        after = snapshot_tree(self.home)
        self.assertEqual(after, before, "second bootstrap must be a byte-identical no-op")
        self.assertFalse(any(".f-team.bak-" in name for name in after))
        self.doctor()

        # `f-hooks verify` (hook-only doctor) agrees
        hv = json.loads(self.cli("f-hooks", "verify", "--strict", "--json").stdout)
        self.assertEqual((hv["summary"]["fail"], hv["summary"]["warn"]), (0, 0))

    # ------------------------------------------------------------------ (b)
    def test_preexisting_custom_user_settings_survive_install_and_reinstall(self) -> None:
        user_claude = {
            "model": "my-favorite-model",
            "env": {"EDITOR": "vim"},
            "permissions": {"allow": ["Bash(npm test:*)"], "defaultMode": "acceptEdits"},
            "hooks": {
                "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "/opt/user/audit.sh"}]}],
                "SessionStart": [{"hooks": [{"type": "command", "command": "/opt/user/hello.sh"}]}],
            },
            "statusLine": {"type": "command", "command": "/opt/user/status.sh"},
        }
        user_codex = {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "/opt/user/codex-stop.sh", "timeout": 5}]}]}}
        user_agy = {"my-group": {"PreInvocation": [{"type": "command", "command": "/opt/user/agy.sh", "timeout": 5}]}}
        user_grok_hook = {"hooks": {"Notification": [{"hooks": [{"type": "command", "command": "/opt/user/grok-notify.sh"}]}]}}
        files = {
            ".claude/settings.json": json.dumps(user_claude, indent=2),
            ".claude/CLAUDE.md": "# My personal Claude rules\n\n- Prefer small diffs.\n",
            ".codex/hooks.json": json.dumps(user_codex),
            ".codex/config.toml": 'model = "my-codex-model"\n',
            ".gemini/config/hooks.json": json.dumps(user_agy),
            ".grok/hooks/mine.json": json.dumps(user_grok_hook),
            ".grok/config.toml": '[ui]\ntheme = "dark"\n',
            ".config/f-team/config.env": 'FTEAM_PROTECTED_ROOTS="$HOME/code"\nFTEAM_REPO_MAP="mine=me/mine"\n',
        }
        for rel, text in files.items():
            p = self.home / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        (self.home / "code").mkdir()

        self.bootstrap()
        self.doctor()

        merged = json.loads((self.home / ".claude/settings.json").read_text(encoding="utf-8"))
        for key in ("model", "env", "permissions", "statusLine"):
            self.assertEqual(merged[key], user_claude[key], f"user key {key} changed")
        self.assertEqual(merged["hooks"]["PreToolUse"][0], user_claude["hooks"]["PreToolUse"][0])
        self.assertEqual(merged["hooks"]["SessionStart"][0], user_claude["hooks"]["SessionStart"][0])
        self.assertEqual(len(merged["hooks"]["PreToolUse"]), 2)
        self.assertEqual(len(merged["hooks"]["SessionStart"]), 2)

        rules = (self.home / ".claude/CLAUDE.md").read_text(encoding="utf-8")
        self.assertFalse((self.home / ".claude/CLAUDE.md").is_symlink(), "an existing rules file is never replaced by a symlink")
        self.assertTrue(rules.startswith(files[".claude/CLAUDE.md"]))
        self.assertIn(hooks.BLOCK_BEGIN, rules)

        codex = json.loads((self.home / ".codex/hooks.json").read_text(encoding="utf-8"))
        self.assertEqual(codex["hooks"]["Stop"][0], user_codex["hooks"]["Stop"][0])
        self.assertEqual((self.home / ".codex/config.toml").read_text(encoding="utf-8"), files[".codex/config.toml"])
        agy = json.loads((self.home / ".gemini/config/hooks.json").read_text(encoding="utf-8"))
        self.assertEqual(agy["my-group"], user_agy["my-group"])
        self.assertEqual(json.loads((self.home / ".grok/hooks/mine.json").read_text(encoding="utf-8")), user_grok_hook)
        self.assertTrue((self.home / ".grok/config.toml").read_text(encoding="utf-8").startswith(files[".grok/config.toml"]))
        self.assertEqual((self.home / ".config/f-team/config.env").read_text(encoding="utf-8"), files[".config/f-team/config.env"])

        # Each modified pre-existing file has exactly one backup holding the original bytes
        for rel in (".claude/settings.json", ".claude/CLAUDE.md", ".codex/hooks.json", ".gemini/config/hooks.json", ".grok/config.toml"):
            p = self.home / rel
            backups = list(p.parent.glob(p.name + ".f-team.bak-*"))
            self.assertEqual(len(backups), 1, rel)
            self.assertEqual(backups[0].read_text(encoding="utf-8"), files[rel], rel)

        # Re-running on top of the merged state is a strict no-op
        before = snapshot_tree(self.home)
        self.bootstrap()
        self.assertEqual(snapshot_tree(self.home), before)
        self.doctor()

    # ------------------------------------------------------------------ (d)
    def test_installed_hooks_really_fire_guard_backlog_memory_ctx_and_tracker_heartbeat(self) -> None:
        self.bootstrap()
        project = self.home / "workspaces" / "acme-shop"
        (project / ".git").mkdir(parents=True)
        cwd = str(project)

        # --- Safety guard + Protected Repo Roots write-guard, per runner, from the installed config
        for runner in ("claude", "codex", "grok"):
            guard = self.installed_command(runner, "PreToolUse", "guard")
            self.assertIn(str(self.bin / "f-guard-safety.py"), guard, "command must use the real prefix as an absolute path")
            deny = self.fire(guard, {"cwd": cwd, "tool_name": "Bash", "tool_input": {"command": "git push --force origin main"}})
            self.assertEqual(json.loads(deny.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")
            secret = self.fire(guard, {"cwd": cwd, "tool_name": "Read", "tool_input": {"file_path": f"{cwd}/.env"}})
            self.assertEqual(json.loads(secret.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")
            stray = self.fire(guard, {"cwd": cwd, "tool_name": "Write", "tool_input": {"file_path": str(self.home / "repos" / "tmp-scratch" / "x.txt")}})
            self.assertEqual(json.loads(stray.stdout)["hookSpecificOutput"]["permissionDecision"], "deny", "protected root guard")
            ok = self.fire(guard, {"cwd": cwd, "tool_name": "Bash", "tool_input": {"command": "git push -u origin feat/x"}})
            self.assertEqual(ok.stdout.strip(), "")
        agy_guard = self.installed_command("agy", "PreToolUse", "guard")
        deny = self.fire(agy_guard, {"cwd": cwd, "toolCall": {"name": "run_command", "args": {"CommandLine": "git worktree prune"}}})
        self.assertEqual(json.loads(deny.stdout)["decision"], "deny")
        self.assertEqual(json.loads(self.fire(agy_guard, {"cwd": cwd, "toolCall": {"name": "run_command", "args": {"CommandLine": "ls"}}}).stdout), {})

        # --- Anti-drop backlog with --after chain + in-place update, through the installed CLIs
        self.cli("f-task-sync", "add", "acme-shop", "PR-1 refund webhook", "--id", "pr1", "--stage", "dev", "--complexity", "C2")
        queued = json.loads(self.cli("f-task-sync", "add", "acme-shop", "PR-2 refund UI", "--id", "pr2", "--after", "pr1").stdout)
        self.assertEqual(queued["state"], "waiting")
        edited = json.loads(self.cli("f-task-sync", "update", "pr2", "--append-note", "also cover partial refunds").stdout)
        self.assertEqual((edited["state"], edited["state_changed"]), ("waiting", False))
        board = json.loads(self.cli("f-task-sync", "board", "acme-shop", "--json").stdout)
        self.assertEqual(board["count"], 2, "appending a requirement must not create a duplicate task")

        # --- SessionStart reminder (backlog + decision memory + update-in-place + 40% rule) per runner
        for runner in ("claude", "codex", "grok"):
            start = self.installed_command(runner, "SessionStart", "session-start")
            text = json.loads(self.fire(start, {"cwd": cwd, "session_id": f"{runner}-1"}).stdout)["hookSpecificOutput"]["additionalContext"]
            self.assertIn("2 open task(s) for acme-shop", text)
            self.assertIn("pr1 [running]", text)
            self.assertIn("f-decide match", text)
            self.assertIn("--append-note", text)
            self.assertIn("40%", text)
            self.assertIn(str(self.home / "repos"), text)
        agy_start = self.installed_command("agy", "PreInvocation", "session-start")
        self.assertEqual(json.loads(self.fire(agy_start, {"cwd": cwd}).stdout), {})

        # --- Shared decision memory: query-before-ask, default hit tracking, writeback
        redline = self.cli("f-decide", "match", "--project", "acme-shop", "--topic", "deploy to production").stdout
        self.assertIn("OUTCOME: MUST_ASK (security_redline)", redline)
        self.cli("f-decide", "put", "--scope", "acme-shop", "--category", "workflow", "--action", "AUTO_DECIDE",
                 "--title", "Squash merge", "--rule", "Always squash merge feature PRs", "--keywords", "squash,merge")
        hit = json.loads(self.cli("f-decide", "match", "--project", "acme-shop", "--topic", "should we squash merge this PR", "--json").stdout)
        self.assertEqual(hit["outcome"], "AUTO_DECIDE")
        self.assertEqual(hit["primary_policy"]["hit_count"], 1, "hit counting is on by default")
        dry = json.loads(self.cli("f-decide", "match", "--project", "acme-shop", "--topic", "squash merge again please",
                                  "--no-record-hit", "--json").stdout)
        self.assertEqual(dry["primary_policy"]["hit_count"], 1, "--no-record-hit must not count")

        # --- Context 40% handoff reminder from the installed UserPromptSubmit / PostToolUse hooks
        transcript = self.home / "session.jsonl"
        transcript.write_text(json.dumps({"type": "assistant", "message": {"usage": {
            "input_tokens": 10, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 85_990, "output_tokens": 5}}}) + "\n",
            encoding="utf-8")
        prompt = self.installed_command("claude", "UserPromptSubmit", "user-prompt")
        payload = {"cwd": cwd, "session_id": "ctx-1", "transcript_path": str(transcript)}
        ctx = json.loads(self.fire(prompt, payload).stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("F-Team context handoff", ctx)
        self.assertIn("~43%", ctx)
        self.assertIn(f"{self.home}/.local/share/f-team/active/acme-shop/<slug>.md", ctx)
        self.assertEqual(self.fire(prompt, payload).stdout.strip(), "", "one reminder per 10% step")
        post = self.installed_command("claude", "PostToolUse", "post-tool")
        payload["session_id"] = "ctx-2"
        self.assertIn("context handoff", self.fire(post, payload).stdout)

        # --- Tracker heartbeat: once tracking-task's hook is on PATH the installed hooks trigger it
        ping = self.bin / "tt-hook-ping.sh"
        ping.write_text(STUB_TT_PING, encoding="utf-8")
        os.chmod(ping, 0o755)
        self.fire(self.installed_command("claude", "SessionStart", "session-start"), {"cwd": cwd})
        self.fire(self.installed_command("codex", "PostToolUse", "post-tool"), {"cwd": cwd})
        self.fire(self.installed_command("grok", "Stop", "stop"), {"cwd": cwd})
        self.fire(self.installed_command("agy", "Stop", "stop"), {"cwd": cwd})
        self.assertEqual(
            (self.home / "tt-ping.log").read_text(encoding="utf-8").splitlines(),
            [
                "--runtime claude --event session_start --quiet",
                "--runtime codex --event tool_use --quiet",
                "--runtime grok --event stop --quiet",
                "--runtime gemini --event stop --quiet",
            ],
        )

        # --- Closing the parent auto-relays the queued slice (no dropped ball)
        closed = json.loads(self.cli("f-task-sync", "update", "pr1", "done", "--sha", "abc1234").stdout)
        self.assertEqual(closed["relayed"], ["pr2"])
        shown = json.loads(self.cli("f-task-sync", "show", "pr2", "--json").stdout)
        self.assertEqual(shown["task"]["state"], "ready")
        self.assertEqual(shown["notes"], ["also cover partial refunds"])

        # --- Hooks left evidence that they fired; the doctor is still clean afterwards
        status = json.loads(self.cli("f-hooks", "status", "--json").stdout)
        self.assertEqual(status["checks"][0]["status"], "PASS")
        self.doctor()


if __name__ == "__main__":
    unittest.main()
