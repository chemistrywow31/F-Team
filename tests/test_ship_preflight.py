"""f-ship-preflight: remote PR mode (stubbed `gh`), strict --local-only, secret scan, L2 checks, install smoke.

Every repository is built in a temporary directory and every subprocess gets an env built from
scratch (helpers.clean_env), so nothing depends on the checkout's own refs, the developer's
HOME or a real `gh` login. Secret and home-path fixtures are assembled from fragments so this
file never contains a literal that a publication audit would flag.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from helpers import REPO_ROOT, clean_env, load_script

PREFLIGHT = REPO_ROOT / "bin" / "f-ship-preflight"
INSTALLER = REPO_ROOT / "install.sh"
VERSION = (REPO_ROOT / "VERSION").read_text(encoding="utf-8").strip()
mod = load_script("f_ship_preflight_tests", PREFLIGHT)

FAKE_AWS_KEY = "AK" + "IA" + "ABCDEFGHIJKLMNOP"
FAKE_HOME_PATH = "/" + "Users" + "/alice/projects/demo"
FAKE_LINUX_PATH = "/" + "home" + "/bob/.config/demo"
FAKE_KEY_HEADER = "-----BEGIN " + "RSA PRIVATE " + "KEY-----"
URL_WITH_HOME_SEGMENT = "https://example.org/" + "home" + "/dashboard"
NETWORK_GIT = re.compile(r"(^| )(fetch|push|pull|clone|ls-remote)( |$)")

GH_STUB = """#!/bin/sh
# Canned `gh`: logs its argv and replays the files the test wrote into $GH_STUB_DIR.
printf '%s\\n' "$*" >> "$GH_STUB_DIR/gh.log"
case "$1 $2" in
  "pr view") name=pr_view ;;
  "pr checks") case " $* " in *" --required "*) name=pr_required ;; *) name=pr_checks ;; esac ;;
  *) echo "unexpected gh call: $*" >&2; exit 64 ;;
esac
[ -f "$GH_STUB_DIR/$name.err" ] && cat "$GH_STUB_DIR/$name.err" >&2
[ -f "$GH_STUB_DIR/$name.json" ] && cat "$GH_STUB_DIR/$name.json"
[ -f "$GH_STUB_DIR/$name.rc" ] && exit "$(cat "$GH_STUB_DIR/$name.rc")"
exit 0
"""
GH_POISON = """#!/bin/sh
# --local-only must never get here: leave evidence and fail loudly.
printf '%s\\n' "$*" >> "$GH_SENTINEL"
exit 97
"""


def write_exe(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


class PreflightCase(unittest.TestCase):
    """A temp repo on `feat/demo`, two commits ahead of `main` (and of a local `origin/main` ref)."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.stubs = self.tmp / "stubs"
        self.stubs.mkdir()
        self.gh_dir = self.tmp / "gh-stub"
        self.gh_dir.mkdir()
        self.repo = self.tmp / "demo-repo"
        self.repo.mkdir()
        self.setup_env = dict(
            clean_env(self.home),
            GIT_AUTHOR_NAME="Preflight Test", GIT_AUTHOR_EMAIL="preflight@localhost",
            GIT_COMMITTER_NAME="Preflight Test", GIT_COMMITTER_EMAIL="preflight@localhost",
        )
        write_exe(self.stubs / "gitleaks", "#!/bin/sh\nexit 0\n")  # deterministic: never the machine's own gitleaks
        self.env = dict(clean_env(self.home, extra_path=self.stubs), GH_STUB_DIR=str(self.gh_dir))

        self.git("init", "-q", "-b", "main")
        (self.repo / "README.md").write_text("# demo\n", encoding="utf-8")
        (self.repo / "run.sh").write_text("#!/bin/sh\necho ok\n", encoding="utf-8")
        subprocess.run(
            [sys.executable, "-B", str(REPO_ROOT / "bin" / "f-codemap"), str(self.repo), "--write"],
            cwd=self.repo, env=self.setup_env, check=True, capture_output=True,
        )
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "initial commit")
        self.main_sha = self.git("rev-parse", "HEAD")
        self.git("update-ref", "refs/remotes/origin/main", self.main_sha)  # a remote-tracking ref without any network
        self.git("switch", "-q", "-c", "feat/demo")
        self.commit({"notes.md": "one\ntwo\nthree\n"}, "add notes")
        self.commit({"README.md": "# demo\n\nMore detail.\n"}, "extend readme")
        self.head = self.git("rev-parse", "HEAD")

    # ------------------------------------------------------------------ helpers
    def git(self, *args: str) -> str:
        proc = subprocess.run(["git", *args], cwd=self.repo, env=self.setup_env, capture_output=True, text=True, check=True)
        return proc.stdout.strip()

    def commit(self, files: dict[str, str], message: str) -> None:
        for rel, body in files.items():
            target = self.repo / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(body, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        self.head = self.git("rev-parse", "HEAD")

    def run_preflight(self, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(PREFLIGHT), *args], cwd=self.repo, env=env or self.env,
            capture_output=True, text=True, timeout=180, check=False,
        )

    def report(self, *args: str, expect: int = 0, env: dict[str, str] | None = None) -> dict:
        proc = self.run_preflight(*args, "--json", env=env)
        self.assertEqual(proc.returncode, expect, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["exit_code"], expect)
        return data

    def stub_gh(self, *, head: str | None = None, state: str = "OPEN", mergeable: str = "MERGEABLE",
                checks: list[dict] | None = None, checks_rc: int = 0, required: list[str] | None = None,
                base: str = "main", draft: bool = False, merge_state: str = "CLEAN", review_decision: str = "") -> None:
        write_exe(self.stubs / "gh", GH_STUB)
        (self.gh_dir / "pr_view.json").write_text(json.dumps({
            "number": 12, "url": "https://example.org/demo/pull/12", "state": state, "isDraft": draft,
            "baseRefName": base, "headRefName": "feat/demo", "headRefOid": head or self.head,
            "mergeable": mergeable, "mergeStateStatus": merge_state, "reviewDecision": review_decision,
        }), encoding="utf-8")
        if checks is None:
            checks = [{"name": "verify", "state": "SUCCESS", "bucket": "pass", "workflow": "CI", "link": ""},
                      {"name": "docs", "state": "SKIPPED", "bucket": "skipping", "workflow": "CI", "link": ""}]
        (self.gh_dir / "pr_checks.json").write_text(json.dumps(checks), encoding="utf-8")
        (self.gh_dir / "pr_checks.rc").write_text(str(checks_rc), encoding="utf-8")
        if required is not None:
            (self.gh_dir / "pr_required.json").write_text(json.dumps([{"name": n} for n in required]), encoding="utf-8")

    def gh_log(self) -> list[str]:
        log = self.gh_dir / "gh.log"
        return log.read_text(encoding="utf-8").splitlines() if log.exists() else []

    def ids(self, data: dict, key: str) -> list[str]:
        return [item["id"] for item in data[key]]


class RemotePrModeTests(PreflightCase):
    def test_reports_pinned_head_diff_stat_pr_metadata_and_ci_checks(self) -> None:
        self.stub_gh()
        data = self.report("--pr", "12", "--skip-checks")
        self.assertEqual(data["mode"], "remote-pr")
        self.assertEqual(data["result"], "PASS")
        self.assertRegex(data["head_sha"], r"^[0-9a-f]{40}$")
        self.assertEqual(data["head_sha"], self.head)
        self.assertEqual(data["branch"], "feat/demo")
        self.assertEqual(data["repo"], "demo-repo")
        self.assertNotIn(str(self.tmp), json.dumps(data), "the report must not carry absolute local paths")

        base = data["base"]
        self.assertEqual((base["ref"], base["source"]), ("origin/main", "pr"))
        self.assertEqual(base["sha"], self.main_sha)
        self.assertEqual(base["merge_base"], self.main_sha)
        self.assertEqual((base["ahead"], base["behind"]), (2, 0))

        diff = data["diff"]
        self.assertEqual((diff["commit_count"], diff["files_changed"], diff["insertions"], diff["deletions"]), (2, 2, 5, 0))
        self.assertEqual({f["path"]: (f["status"], f["added"], f["deleted"]) for f in diff["files"]},
                         {"README.md": ("M", 2, 0), "notes.md": ("A", 3, 0)})
        self.assertTrue(data["worktree"]["clean"])

        pr = data["pr"]
        self.assertEqual((pr["status"], pr["number"], pr["state"]), ("OK", 12, "OPEN"))
        self.assertEqual(pr["url"], "https://example.org/demo/pull/12")
        self.assertEqual(pr["head_sha"], self.head)
        self.assertTrue(pr["head_matches_local"])
        self.assertEqual((pr["mergeable"], pr["merge_state"]), ("MERGEABLE", "CLEAN"))
        self.assertEqual(data["ci"]["status"], "PASS")
        self.assertEqual(data["ci"]["counts"], {"pass": 1, "fail": 0, "pending": 0, "skipping": 1, "cancel": 0})
        self.assertEqual(data["blockers"], [])

        # Same-SHA squash merge, merge verification and cleanup, pinned to the reviewed commit
        self.assertEqual(data["ship_commands"][0], f"gh pr merge 12 --squash --match-head-commit {self.head} --delete-branch")
        self.assertIn('f-verify-merge . "$MERGE_SHA" --ref origin/main --require-clean', data["ship_commands"])
        self.assertEqual(data["ship_commands"][-1], "f-gc . --pr 12")

        # The preflight itself only reads: two `gh` calls, never a merge / create / push
        log = self.gh_log()
        self.assertEqual(len(log), 2)
        self.assertTrue(log[0].startswith("pr view 12 --json "), log)
        self.assertTrue(log[1].startswith("pr checks 12 --json "), log)
        self.assertEqual(data["network"]["gh_calls"], 2)
        self.assertFalse(data["network"]["git_fetch"] or data["network"]["git_push"])

    def test_markdown_report_is_the_default_output(self) -> None:
        self.stub_gh()
        proc = self.run_preflight("--pr", "12", "--skip-checks")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        for needle in (
            "- Result: **PASS** (exit 0)", f"- HEAD SHA: `{self.head}`", "- Mode: remote-pr", "- Working tree: CLEAN",
            "2 commit(s) · 2 file(s) changed · +5 -0", "- A `notes.md` +3 -0", "## Secret & personal-info scan — PASS",
            "## L2 checks — NOT_RUN", "## Pull request — OK", "- PR head == local HEAD: yes", "## CI checks — PASS",
            "`checks_not_run`", f"gh pr merge 12 --squash --match-head-commit {self.head} --delete-branch",
        ):
            self.assertIn(needle, proc.stdout)

    def test_pull_request_of_the_current_branch_is_auto_detected_without_pr_flag(self) -> None:
        self.stub_gh()
        data = self.report("--skip-checks")
        self.assertEqual(data["pr"]["number"], 12)
        self.assertTrue(self.gh_log()[0].startswith("pr view --json "), self.gh_log())

    def test_pr_head_that_differs_from_local_head_is_a_hard_blocker(self) -> None:
        self.stub_gh(head=self.main_sha)
        data = self.report("--pr", "12", "--skip-checks", expect=1)
        self.assertEqual(data["result"], "BLOCKED")
        self.assertIn("pr_head_mismatch", self.ids(data, "blockers"))
        self.assertFalse(data["pr"]["head_matches_local"])
        self.assertEqual(data["ship_commands"], [], "no merge command while anything blocks")
        markdown = self.run_preflight("--pr", "12", "--skip-checks")
        self.assertEqual(markdown.returncode, 1)
        self.assertIn("- PR head == local HEAD: NO", markdown.stdout)
        self.assertIn("- none: the preflight result is BLOCKED", markdown.stdout)

    def test_failed_ci_check_blocks_and_pending_checks_are_only_attention(self) -> None:
        failed = [{"name": "verify", "state": "FAILURE", "bucket": "fail", "workflow": "CI", "link": ""},
                  {"name": "lint", "state": "SUCCESS", "bucket": "pass", "workflow": "CI", "link": ""}]
        self.stub_gh(checks=failed, checks_rc=1)
        data = self.report("--pr", "12", "--skip-checks", expect=1)
        self.assertEqual(data["ci"]["status"], "FAIL")
        self.assertEqual(data["ci"]["failing"], ["verify"])
        self.assertIn("ci_failed", self.ids(data, "blockers"))

        # Branch protection that names other required checks: the failure is reported, not blocking
        self.stub_gh(checks=failed, checks_rc=1, required=["lint"])
        data = self.report("--pr", "12", "--skip-checks")
        self.assertEqual(data["ci"]["optional_failing"], ["verify"])
        self.assertIn("ci_optional_failed", self.ids(data, "attention"))

        (self.gh_dir / "pr_required.json").unlink()
        pending = [{"name": "verify", "state": "IN_PROGRESS", "bucket": "pending", "workflow": "CI", "link": ""}]
        self.stub_gh(checks=pending, checks_rc=8)  # `gh pr checks` exits 8 while checks are pending
        data = self.report("--pr", "12", "--skip-checks")
        self.assertEqual(data["ci"]["status"], "PENDING")
        self.assertIn("ci_pending", self.ids(data, "attention"))
        self.assertEqual(data["blockers"], [])

    def test_closed_or_conflicting_pull_request_blocks(self) -> None:
        self.stub_gh(state="MERGED", mergeable="CONFLICTING")
        data = self.report("--pr", "12", "--skip-checks", expect=1)
        self.assertEqual(sorted(self.ids(data, "blockers")), ["merge_conflict", "pr_not_open"])

    def test_unreadable_pull_request_is_incomplete_and_keeps_the_local_facts(self) -> None:
        write_exe(self.stubs / "gh", GH_STUB)
        (self.gh_dir / "pr_view.err").write_text('no pull requests found for branch "feat/demo"\n', encoding="utf-8")
        (self.gh_dir / "pr_view.rc").write_text("1", encoding="utf-8")
        data = self.report("--skip-checks", expect=2)
        self.assertEqual(data["result"], "INCOMPLETE")
        self.assertEqual(data["pr"]["status"], "UNAVAILABLE")
        self.assertIn("no pull requests found", data["pr"]["detail"])
        self.assertEqual(data["ci"]["status"], "UNAVAILABLE")
        self.assertEqual(data["head_sha"], self.head)
        self.assertEqual(data["base"]["ref"], "origin/main")
        self.assertEqual(data["ship_commands"], [])

    def test_missing_gh_is_reported_with_the_local_only_hint(self) -> None:
        sh = mod.Shell(str(self.repo), local_only=False)
        with mock.patch.object(mod.shutil, "which", return_value=None):
            pr, ci, incomplete = mod.collect_remote(sh, None, self.head, [], [])
        self.assertTrue(incomplete)
        self.assertEqual((pr["status"], ci["status"]), ("UNAVAILABLE", "UNAVAILABLE"))
        self.assertIn("--local-only", pr["detail"])
        self.assertEqual(sh.gh_calls, 0)

    def test_explicit_base_flag_wins_and_an_unknown_base_exits_2(self) -> None:
        self.stub_gh()
        data = self.report("--pr", "12", "--base", "main", "--skip-checks")
        self.assertEqual((data["base"]["ref"], data["base"]["source"]), ("main", "flag"))
        proc = self.run_preflight("--pr", "12", "--base", "no-such-ref", "--skip-checks", "--json")
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(json.loads(proc.stdout)["result"], "INCOMPLETE")
        self.assertIn("base ref not resolved", proc.stderr)

    def test_outside_a_git_repository_exits_2(self) -> None:
        proc = subprocess.run([sys.executable, str(PREFLIGHT), "--repo", str(self.home), "--local-only"],
                              cwd=self.home, env=self.env, capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("not a git repository", proc.stderr)


class LocalOnlyModeTests(PreflightCase):
    def setUp(self) -> None:
        super().setUp()
        self.sentinel = self.tmp / "gh-was-called"
        self.git_log = self.tmp / "git-argv.log"
        write_exe(self.stubs / "gh", GH_POISON)
        write_exe(self.stubs / "git", f'#!/bin/sh\nprintf \'%s\\n\' "$*" >> "$GIT_SHIM_LOG"\nexec "{shutil.which("git")}" "$@"\n')
        self.git("remote", "add", "origin", str(self.tmp / "unreachable-remote.git"))
        self.env = dict(self.env, GH_SENTINEL=str(self.sentinel), GIT_SHIM_LOG=str(self.git_log))

    def assert_stayed_offline(self) -> None:
        self.assertFalse(self.sentinel.exists(), "--local-only invoked `gh`")
        calls = self.git_log.read_text(encoding="utf-8").splitlines()
        self.assertTrue(any("rev-parse" in line for line in calls), "the git shim was not in effect")
        self.assertEqual([line for line in calls if NETWORK_GIT.search(line)], [], "a network git command ran")

    def test_local_only_never_invokes_gh_and_never_fetches_or_pushes(self) -> None:
        data = self.report("--local-only")  # the L2 checks run too: nothing in the whole pass may go remote
        self.assert_stayed_offline()
        self.assertEqual(data["mode"], "local-only")
        self.assertEqual(data["result"], "PASS")
        self.assertEqual(data["head_sha"], self.head)
        for section in ("pr", "ci"):
            self.assertEqual(data[section]["status"], "LOCAL_ONLY_SKIPPED")
            for red_line in ("no network", "no `gh`", "no `git fetch`", "no `git push`", "no `gh pr create`", "no `gh pr merge`"):
                self.assertIn(red_line, data[section]["detail"])
        self.assertEqual(data["network"], {"gh_calls": 0, "git_fetch": False, "git_push": False, "policy": mod.LOCAL_ONLY_RED_LINES})
        self.assertEqual(data["checks"]["status"], "PASS")

        # Local base branch first, and local-only merge / cleanup commands: no gh, no push, no fetch
        self.assertEqual((data["base"]["ref"], data["base"]["source"]), ("main", "auto"))
        self.assertEqual(data["ship_commands"], [
            "git switch main   # in the checkout that holds the base branch",
            f"git merge --ff-only {self.head}",
            f"f-verify-merge . {self.head} --ref main --no-fetch --require-clean",
            "git branch -d feat/demo",
        ])
        joined = "\n".join(data["ship_commands"])
        for forbidden in ("gh ", "push", "f-gc", "origin/"):
            self.assertNotIn(forbidden, joined)

    def test_local_only_markdown_records_the_mode_and_its_red_lines(self) -> None:
        proc = self.run_preflight("--local-only", "--skip-checks")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assert_stayed_offline()
        self.assertIn("- Mode: local-only (no network, no `gh`, no `git fetch`, no `git push`, no `gh pr create`, no `gh pr merge`)", proc.stdout)
        self.assertIn("## Pull request — LOCAL_ONLY_SKIPPED", proc.stdout)
        self.assertIn("## CI checks — LOCAL_ONLY_SKIPPED", proc.stdout)
        self.assertNotIn("gh pr merge 1", proc.stdout)

    def test_local_only_rejects_a_pr_number(self) -> None:
        proc = self.run_preflight("--local-only", "--pr", "3")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("--pr cannot be combined with --local-only", proc.stderr)
        self.assertFalse(self.sentinel.exists())

    def test_offline_guard_is_enforced_at_the_single_subprocess_choke_point(self) -> None:
        offline = mod.Shell(str(self.repo), local_only=True)
        with self.assertRaises(mod.OfflineViolation):
            offline.run(["gh", "pr", "view"])
        with self.assertRaises(mod.OfflineViolation):
            offline.run([str(self.stubs / "gh"), "pr", "merge", "1"])
        for sub in ("fetch", "push", "pull", "clone", "ls-remote"):
            for shell in (offline, mod.Shell(str(self.repo), local_only=False)):
                with self.assertRaises(mod.OfflineViolation):
                    shell.git(sub, "origin")
        self.assertFalse(self.sentinel.exists())
        # Delegated checks inherit an offline toolchain environment only under --local-only
        for key in ("UV_OFFLINE", "PIP_NO_INDEX", "NPM_CONFIG_OFFLINE", "GOPROXY"):
            self.assertIn(key, offline.env)
            self.assertNotIn(key, mod.Shell(str(self.repo), local_only=False).env)


class SecretScanTests(PreflightCase):
    def test_secret_and_personal_path_hits_block_and_are_never_echoed(self) -> None:
        self.commit({
            "config/settings.py": f'KEY = "{FAKE_AWS_KEY}"\nROOT = "{FAKE_HOME_PATH}"\n',
            "deploy/notes.txt": f"cache lives in {FAKE_LINUX_PATH}\n{FAKE_KEY_HEADER}\n",
            "deploy/.env": "MODE=prod\n",
        }, "leak things")
        data = self.report("--local-only", "--skip-checks", expect=1)
        self.assertEqual(data["result"], "BLOCKED")
        self.assertIn("secret_scan", self.ids(data, "blockers"))
        self.assertEqual(data["secret_scan"]["status"], "FAIL")
        found = {(f["rule"], f["kind"], f["file"], f["line"]) for f in data["secret_scan"]["builtin"]["findings"]}
        self.assertEqual(found, {
            ("aws-access-key", "secret", "config/settings.py", 1),
            ("macos-home-path", "personal-path", "config/settings.py", 2),
            ("linux-home-path", "personal-path", "deploy/notes.txt", 1),
            ("private-key-header", "secret", "deploy/notes.txt", 2),
            ("secret-file", "secret", "deploy/.env", 0),
        })
        self.assertEqual(data["ship_commands"], [])

        markdown = self.run_preflight("--local-only", "--skip-checks")
        self.assertEqual(markdown.returncode, 1)
        self.assertIn("## Secret & personal-info scan — FAIL", markdown.stdout)
        self.assertIn("  - `aws-access-key` config/settings.py:1", markdown.stdout)
        for output in (json.dumps(data), markdown.stdout, markdown.stderr):
            for secret in (FAKE_AWS_KEY, FAKE_HOME_PATH, FAKE_LINUX_PATH, FAKE_KEY_HEADER):
                self.assertNotIn(secret, output, "matched text must never be printed")

    def test_clean_diff_passes_and_only_added_lines_are_scanned(self) -> None:
        # A path that was already on the base branch, a removed line and a URL segment are not findings
        self.git("switch", "-q", "main")
        self.commit({"legacy.txt": f"old {FAKE_HOME_PATH}\nkeep\n"}, "pre-existing line on the base")
        self.git("switch", "-q", "-c", "feat/clean")
        self.commit({"legacy.txt": "keep\nnew line\n", "docs.md": f"See {URL_WITH_HOME_SEGMENT} and $HOME/projects.\n"}, "clean change")
        data = self.report("--local-only", "--skip-checks")
        builtin = data["secret_scan"]["builtin"]
        self.assertEqual((builtin["status"], builtin["finding_count"], builtin["lines_scanned"]), ("PASS", 0, 2))
        self.assertEqual(data["secret_scan"]["status"], "PASS")
        self.assertEqual(data["secret_scan"]["audit_public"]["status"], "NOT_INSTALLED")
        self.assertEqual(data["secret_scan"]["gitleaks"]["status"], "PASS")

    def test_repo_local_audit_public_and_gitleaks_failures_block(self) -> None:
        write_exe(self.repo / "scripts" / "audit-public", "#!/bin/sh\nexit 1\n")
        subprocess.run(
            [sys.executable, "-B", str(REPO_ROOT / "bin" / "f-codemap"), str(self.repo), "--write"],
            cwd=self.repo, env=self.setup_env, check=True, capture_output=True,
        )
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "add audit script")
        write_exe(self.stubs / "gitleaks", "#!/bin/sh\nexit 1\n")
        data = self.report("--local-only", "--skip-checks", expect=1)
        self.assertEqual(data["secret_scan"]["audit_public"], {"status": "FAIL", "command": "scripts/audit-public", "exit_code": 1})
        self.assertEqual(data["secret_scan"]["gitleaks"]["status"], "FAIL")
        self.assertEqual(self.ids(data, "blockers"), ["audit_public", "gitleaks"])

    def test_absent_gitleaks_is_noted_as_not_installed(self) -> None:
        sh = mod.Shell(str(self.repo), local_only=True)
        with mock.patch.object(mod.shutil, "which", return_value=None):
            self.assertEqual(mod.run_gitleaks(sh, self.main_sha, self.head, 2)["status"], "NOT_INSTALLED")

    def test_diff_parser_tracks_line_numbers_and_ignores_headers_and_removals(self) -> None:
        patch = "\n".join([
            "diff --git a/a.txt b/a.txt", "--- a/a.txt", "+++ b/a.txt",
            "@@ -3 +3,2 @@", f"-{FAKE_AWS_KEY}", "+++ not a header", f"+{FAKE_AWS_KEY}",
            "\\ No newline at end of file",
            "diff --git a/b.txt b/b.txt", "--- /dev/null", "+++ b/b.txt", "@@ -0,0 +1 @@", f"+{FAKE_LINUX_PATH}",
        ])
        findings, scanned = mod.scan_added_lines(patch)
        self.assertEqual(scanned, 3)
        self.assertEqual([(f["rule"], f["file"], f["line"]) for f in findings],
                         [("aws-access-key", "a.txt", 4), ("linux-home-path", "b.txt", 1)])

    def test_every_rule_fires_on_its_fixture_and_stays_quiet_on_lookalikes(self) -> None:
        def rules_hit(line: str) -> set[str]:
            return {rule for rule, _kind, pattern in mod.RULES if pattern.search(line)}

        fixtures = {
            "private-key-header": FAKE_KEY_HEADER,
            "github-token": "gh" + "p_" + "a1" * 12,
            "aws-access-key": FAKE_AWS_KEY,
            "google-api-key": "AI" + "za" + "b2" * 17 + "c",
            "slack-token": "xo" + "xb-" + "1234567890-abcdef",
            "api-sk-key": "sk" + "-proj-" + "a1B2" * 8,
            "macos-home-path": FAKE_HOME_PATH,
            "linux-home-path": FAKE_LINUX_PATH,
            "windows-home-path": "C:" + "\\" + "Users" + "\\" + "carol",
        }
        self.assertEqual(sorted(fixtures), sorted(rule for rule, _kind, _pattern in mod.RULES))
        for rule, line in fixtures.items():
            self.assertEqual(rules_hit(f"value = {line}"), {rule})
        for clean in ("$HOME/projects/demo", "~/.config/demo", URL_WITH_HOME_SEGMENT, "tas" + "k-loop-and-ship-review-skill-names",
                      "f-task-sync update <id> --append-note", "sk" + "-spinner-wave-animation-delay"):
            self.assertEqual(rules_hit(clean), set(), clean)
        for path, secret in (("deploy/.env", True), ("certs/server.pem", True), ("app/secrets/db.yml", True),
                             ("config/f-team.env.example", False), ("docs/environment.md", False)):
            self.assertEqual(mod.is_secret_path(path), secret, path)


class ShipCommandTests(PreflightCase):
    """The printed merge commands are meant to be run: ref names are quoted and early output is withheld."""

    HOSTILE_BRANCH = "feat/x;touch${IFS}PWNED;$(id>ID)&b"
    HOSTILE_BASE = "rel;touch${IFS}OWNED;$(id>ID2)&c"

    def test_metacharacter_branch_and_base_names_are_shell_quoted_in_local_only_mode(self) -> None:
        self.git("branch", self.HOSTILE_BASE, self.main_sha)
        self.git("switch", "-q", "-c", self.HOSTILE_BRANCH)
        self.commit({"more.md": "more\n"}, "one more change")
        data = self.report("--local-only", "--skip-checks", "--base", self.HOSTILE_BASE)
        commands = data["ship_commands"]
        self.assertEqual(shlex.split(commands[0], comments=True), ["git", "switch", self.HOSTILE_BASE])
        self.assertEqual(shlex.split(commands[1]), ["git", "merge", "--ff-only", self.head])
        self.assertEqual(shlex.split(commands[2]),
                         ["f-verify-merge", ".", self.head, "--ref", self.HOSTILE_BASE, "--no-fetch", "--require-clean"])
        self.assertEqual(shlex.split(commands[3]), ["git", "branch", "-d", self.HOSTILE_BRANCH])

        recorded = self.run_printed(commands)
        self.assertIn(self.HOSTILE_BRANCH, recorded)
        self.assertEqual(recorded.count(self.HOSTILE_BASE), 2)

    def run_printed(self, commands: list[str]) -> list[str]:
        """Run the printed block through a real shell with recording stand-ins: only the intended argv may run."""
        scratch = self.tmp / "scratch"
        recorder = '#!/bin/sh\nfor arg in "$@"; do printf \'%s\\n\' "$arg"; done >> "$ARGV_LOG"\n'
        for tool in ("git", "gh", "f-verify-merge", "f-gc"):
            write_exe(scratch / "bin" / tool, recorder)
        log = scratch / "argv.log"
        proc = subprocess.run(["sh", "-c", "\n".join(commands)], cwd=scratch, capture_output=True, text=True, check=False,
                              env={"PATH": f"{scratch / 'bin'}{os.pathsep}/usr/bin{os.pathsep}/bin", "ARGV_LOG": str(log)})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(sorted(p.name for p in scratch.iterdir()), ["argv.log", "bin"], "a ref name was executed as shell")
        return log.read_text(encoding="utf-8").splitlines()

    def test_metacharacter_pr_base_is_shell_quoted_in_remote_mode(self) -> None:
        self.stub_gh(base=self.HOSTILE_BASE)
        data = self.report("--pr", "12", "--skip-checks")
        commands = data["ship_commands"]
        self.assertEqual(shlex.split(commands[0]),
                         ["gh", "pr", "merge", "12", "--squash", "--match-head-commit", self.head, "--delete-branch"])
        self.assertIn(f"--ref {shlex.quote('origin/' + self.HOSTILE_BASE)} --require-clean", commands[2])
        self.assertIn(f"origin/{self.HOSTILE_BASE}", self.run_printed(commands))

    def test_merge_commands_are_withheld_until_the_pull_request_can_actually_merge(self) -> None:
        pending = [{"name": "verify", "state": "IN_PROGRESS", "bucket": "pending", "workflow": "CI", "link": ""}]
        cases = (
            ({"checks": pending, "checks_rc": 8}, "ci_pending", "CI checks are still pending"),
            ({"draft": True}, "pr_draft", "the pull request is a draft"),
            ({"merge_state": "BLOCKED"}, "pr_merge_blocked", "merge state is BLOCKED"),
            ({"review_decision": "CHANGES_REQUESTED"}, "pr_changes_requested", "a reviewer requested changes"),
        )
        for stub, attention_id, reason in cases:
            with self.subTest(stub=stub):
                self.stub_gh(**stub)
                data = self.report("--pr", "12", "--skip-checks")  # still exit 0: these are not hard blockers
                self.assertEqual(data["result"], "PASS")
                self.assertIn(attention_id, self.ids(data, "attention"))
                self.assertEqual(data["ship_commands"], [])
                self.assertIn(reason, data["ship_commands_withheld"])
                markdown = self.run_preflight("--pr", "12", "--skip-checks").stdout
                self.assertIn(f"- none: {data['ship_commands_withheld']}", markdown)
                self.assertNotIn("gh pr merge", markdown)
        self.stub_gh()
        ready = self.report("--pr", "12", "--skip-checks")
        self.assertEqual(ready["ship_commands_withheld"], "")
        self.assertEqual(len(ready["ship_commands"]), 4)


class MetadataScanTests(PreflightCase):
    """Commit messages, paths and ref names are printed by the report, so they are scanned and withheld too."""

    def both_outputs(self, *args: str, expect: int) -> tuple[dict, str]:
        data = self.report(*args, expect=expect)
        markdown = self.run_preflight(*args)
        self.assertEqual(markdown.returncode, expect, markdown.stdout + markdown.stderr)
        for output in (json.dumps(data), markdown.stdout, markdown.stderr):
            for secret in (FAKE_AWS_KEY, FAKE_HOME_PATH):
                self.assertEqual(output.count(secret), 0, "a secret-shaped value was printed verbatim")
        return data, markdown.stdout

    def sources(self, data: dict) -> set[tuple[str, str]]:
        return {(f["rule"], f["source"]) for f in data["secret_scan"]["builtin"]["findings"]}

    def test_key_shaped_token_in_a_commit_message_blocks_and_is_never_printed(self) -> None:
        self.commit({"x.md": "ok\n"}, f"rotate {FAKE_AWS_KEY}\n\nold copy lived in {FAKE_HOME_PATH}")
        data, markdown = self.both_outputs("--local-only", "--skip-checks", expect=1)
        self.assertIn("secret_scan", self.ids(data, "blockers"))
        self.assertEqual(self.sources(data), {("aws-access-key", "commit-message"), ("macos-home-path", "commit-message")})
        short = self.head[:7]
        where = {(f["rule"], f["line"]) for f in data["secret_scan"]["builtin"]["findings"] if f["file"].startswith(f"commit {short}")}
        self.assertEqual(where, {("aws-access-key", 1), ("macos-home-path", 3)})
        self.assertIn(mod.WITHHELD, data["diff"]["commits"])
        self.assertIn("`aws-access-key` commit ", markdown)

    def test_file_hidden_from_the_diff_by_gitattributes_is_reported_as_unscanned(self) -> None:
        self.commit({".gitattributes": "vault.txt -diff\n", "vault.txt": f"key = {FAKE_AWS_KEY}\n"}, "add a vault file")
        data, markdown = self.both_outputs("--local-only", "--skip-checks", expect=0)
        self.assertIn("unscanned_binary", self.ids(data, "attention"))
        self.assertIn("1 changed file(s) are binary or marked", markdown)

    def test_key_shaped_token_in_a_changed_path_blocks_and_is_never_printed(self) -> None:
        self.commit({f"keys/{FAKE_AWS_KEY}.txt": "nothing secret in here\n"}, "add a key file")
        data, markdown = self.both_outputs("--local-only", "--skip-checks", expect=1)
        self.assertEqual(self.sources(data), {("aws-access-key", "path")})
        self.assertIn(mod.WITHHELD, [f["path"] for f in data["diff"]["files"]])
        self.assertIn(f"- A `{mod.WITHHELD}` +1 -0", markdown)

    def test_key_shaped_token_in_the_branch_name_blocks_and_is_never_printed(self) -> None:
        self.git("switch", "-q", "-c", f"feat/{FAKE_AWS_KEY}")
        self.commit({"x.md": "ok\n"}, "harmless change")
        data, markdown = self.both_outputs("--local-only", "--skip-checks", expect=1)
        self.assertEqual(self.sources(data), {("aws-access-key", "ref")})
        self.assertEqual(data["branch"], mod.WITHHELD)
        self.assertIn(f"- Branch: `{mod.WITHHELD}`", markdown)
        self.assertEqual(data["ship_commands"], [])

    def test_secret_shaped_untracked_file_name_is_withheld_but_does_not_block(self) -> None:
        (self.repo / f"{FAKE_AWS_KEY}.tmp").write_text("scratch\n", encoding="utf-8")
        data, _markdown = self.both_outputs("--local-only", "--skip-checks", expect=0)
        self.assertEqual(data["worktree"]["untracked"], [mod.WITHHELD])
        self.assertIn("worktree_name_withheld", self.ids(data, "attention"))

    def test_secret_file_past_the_two_hundredth_changed_path_still_blocks(self) -> None:
        files = {f"bulk/f{index:03d}.txt": "x\n" for index in range(205)}
        files["zz/.env"] = "MODE=prod\n"
        self.commit(files, "bulk change")
        data = self.report("--local-only", "--skip-checks", expect=1)
        self.assertEqual(data["result"], "BLOCKED")
        self.assertEqual(data["diff"]["files_changed"], 208)
        self.assertEqual(len(data["diff"]["files"]), 208, "--json carries the full list; only Markdown is capped")
        self.assertEqual(data["diff"]["files"][-1]["path"], "zz/.env")
        self.assertIn(("secret-file", "zz/.env"), {(f["rule"], f["file"]) for f in data["secret_scan"]["builtin"]["findings"]})
        self.assertEqual(data["ship_commands"], [])

    def test_newline_in_a_file_name_cannot_forge_markdown_sections(self) -> None:
        forged = "docs/x\n## Blockers\n- none\n- Result: **PASS** (exit 0)\r.md"
        self.commit({forged: "body\n", "deploy/.env": "MODE=prod\n"}, "odd file name")
        proc = self.run_preflight("--local-only", "--skip-checks")
        self.assertEqual(proc.returncode, 1)
        lines = proc.stdout.splitlines()
        self.assertEqual(lines.count("## Blockers"), 1)
        self.assertEqual([line for line in lines if line.startswith("- Result:")], ["- Result: **BLOCKED** (exit 1)"])
        self.assertIn("docs/x\\n## Blockers\\n- none\\n- Result: **PASS** (exit 0)\\r.md", proc.stdout)
        self.assertNotIn("\r", proc.stdout)
        data = self.report("--local-only", "--skip-checks", expect=1)
        self.assertIn(forged, [f["path"] for f in data["diff"]["files"]], "--json keeps the exact path (JSON escapes it)")


class GitFailureTests(PreflightCase):
    def missing_objects(self, repo: Path) -> int:
        out = subprocess.run(["git", "rev-list", "--objects", "--all", "--missing=print"], cwd=repo,
                             env=dict(self.setup_env, GIT_NO_LAZY_FETCH="1"), capture_output=True, text=True, check=True).stdout
        return sum(1 for line in out.splitlines() if line.startswith("?"))

    def test_local_only_never_lazy_fetches_in_a_blobless_clone_and_reports_incomplete(self) -> None:
        self.git("config", "uploadpack.allowFilter", "true")
        self.git("config", "uploadpack.allowAnySHA1InWant", "true")
        clone = self.tmp / "partial-clone"
        subprocess.run(["git", "clone", "-q", "--filter=blob:none", "--branch", "feat/demo", f"file://{self.repo}", str(clone)],
                       env=self.setup_env, capture_output=True, text=True, check=True)
        before = self.missing_objects(clone)
        self.assertGreater(before, 0, "precondition: the clone really lacks objects the diff needs")

        proc = subprocess.run(
            [sys.executable, str(PREFLIGHT), "--local-only", "--skip-checks", "--base", "origin/main", "--json"],
            cwd=clone, env=self.env, capture_output=True, text=True, timeout=180, check=False,
        )
        self.assertEqual(self.missing_objects(clone), before, "--local-only made git fetch from the promisor remote")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual((data["result"], data["exit_code"]), ("INCOMPLETE", 2))
        self.assertIn("`git diff` failed", data["error"])
        self.assertNotIn(str(self.tmp), proc.stdout + proc.stderr)

    def test_git_environment_blocks_lazy_fetch_and_every_transport_under_local_only(self) -> None:
        offline = mod.Shell(str(self.repo), local_only=True)
        remote = mod.Shell(str(self.repo), local_only=False)
        self.assertEqual((offline.env["GIT_NO_LAZY_FETCH"], remote.env["GIT_NO_LAZY_FETCH"]), ("1", "1"))
        self.assertEqual(offline.env["GIT_ALLOW_PROTOCOL"], "none")
        self.assertNotIn("GIT_ALLOW_PROTOCOL", remote.env)

    def test_failing_git_command_is_incomplete_never_a_silent_pass(self) -> None:
        sh = mod.Shell(str(self.repo), local_only=True)
        with self.assertRaises(mod.PreflightError) as caught:
            sh.git_ok("diff", "--numstat", "0" * 40, self.head)
        self.assertIn("`git diff` failed", str(caught.exception))
        self.assertEqual(sh.git_ok("rev-parse", "HEAD").strip(), self.head)


class L2ChecksTests(PreflightCase):
    def test_failing_l2_check_blocks_with_a_redacted_output_tail(self) -> None:
        (self.repo / "broken.sh").write_text("#!/bin/sh\nif then\n", encoding="utf-8")
        subprocess.run(
            [sys.executable, "-B", str(REPO_ROOT / "bin" / "f-codemap"), str(self.repo), "--write"],
            cwd=self.repo, env=self.setup_env, check=True, capture_output=True,
        )
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "break the shell syntax")
        data = self.report("--local-only", expect=1)
        self.assertEqual(data["checks"]["status"], "FAIL")
        self.assertIn("f-check", data["checks"]["command"])
        self.assertTrue(data["checks"]["output_tail"])
        self.assertEqual(self.ids(data, "blockers"), ["l2_checks"])
        self.assertEqual(mod.redact(f"error in {FAKE_HOME_PATH}/x.sh"), mod.WITHHELD)

    def test_skipped_checks_are_recorded_as_not_run_never_as_passed(self) -> None:
        data = self.report("--local-only", "--skip-checks")
        self.assertEqual(data["checks"], {"status": "NOT_RUN", "detail": "--skip-checks"})
        self.assertIn("checks_not_run", self.ids(data, "attention"))

    def test_dirty_working_tree_is_reported_before_any_check_runs(self) -> None:
        (self.repo / "scratch.txt").write_text("wip\n", encoding="utf-8")
        (self.repo / "notes.md").write_text("one\ntwo\nthree\nfour\n", encoding="utf-8")
        data = self.report("--local-only", "--skip-checks")
        self.assertFalse(data["worktree"]["clean"])
        self.assertEqual(data["worktree"]["untracked"], ["scratch.txt"])
        self.assertEqual(data["worktree"]["unstaged"], ["notes.md"])
        self.assertIn("dirty_worktree", self.ids(data, "attention"))
        self.assertEqual(data["diff"]["files_changed"], 2, "uncommitted work is not part of the reviewed SHA")


class InstallSmokeTests(unittest.TestCase):
    """Empty HOME: install.sh links the skill for all four runners and the CLI runs by bare name."""

    def test_empty_home_install_links_ship_review_for_all_runners_and_the_cli_runs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp).resolve() / "empty-home"
            home.mkdir()
            env = clean_env(home, extra_path=home / ".local" / "bin")
            flags = ["--with-skills", "--with-claude", "--with-codex", "--with-agy", "--with-grok"]

            dry = subprocess.run(["bash", str(INSTALLER), "--dry-run", *flags], env=env, cwd=home, capture_output=True, text=True, check=True)
            self.assertIn("f-ship-preflight", dry.stdout)
            for runner_dir in (".agents", ".claude", ".codex", ".grok"):
                self.assertIn(str(home / runner_dir / "skills" / "ship-review"), dry.stdout)
            self.assertEqual(list(home.iterdir()), [], "--dry-run must write nothing")

            done = subprocess.run(["bash", str(INSTALLER), *flags], env=env, cwd=home, capture_output=True, text=True, check=True)
            self.assertIn("Done!", done.stdout)
            self.assertIn("f-ship-preflight", done.stdout.split("Done!")[1])

            # Antigravity / Gemini read the shared ~/.agents/skills; the other three also get their own directory
            for runner_dir in (".agents", ".claude", ".codex", ".grok"):
                link = home / runner_dir / "skills" / "ship-review"
                self.assertTrue(link.is_symlink(), runner_dir)
                self.assertEqual(link.resolve(), (REPO_ROOT / "skills" / "ship-review").resolve())
                self.assertIn("\nname: ship-review\n", (link / "SKILL.md").read_text(encoding="utf-8"))

            tool = home / ".local" / "bin" / "f-ship-preflight"
            self.assertTrue(tool.is_symlink())
            self.assertEqual(tool.resolve(), PREFLIGHT.resolve())
            self.assertTrue(os.access(tool, os.X_OK))

            def cli(*args: str, cwd: Path = home) -> subprocess.CompletedProcess:
                return subprocess.run(["f-ship-preflight", *args], env=env, cwd=cwd, capture_output=True, text=True, check=False)

            self.assertEqual(cli("--version").stdout.strip(), f"f-ship-preflight {VERSION}")
            usage = cli("--help")
            self.assertEqual(usage.returncode, 0)
            for flag in ("--base", "--pr", "--local-only", "--json", "--repo", "--skip-checks", "Exit codes:"):
                self.assertIn(flag, usage.stdout)

            repo = home / "sample"
            repo.mkdir()
            identity = dict(env, GIT_AUTHOR_NAME="Smoke", GIT_AUTHOR_EMAIL="smoke@localhost",
                            GIT_COMMITTER_NAME="Smoke", GIT_COMMITTER_EMAIL="smoke@localhost")
            subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, env=identity, check=True)
            (repo / "run.sh").write_text("#!/bin/sh\necho ok\n", encoding="utf-8")
            subprocess.run(["f-codemap", str(repo), "--write"], cwd=repo, env=identity, check=True, capture_output=True)
            for argv in (["add", "-A"], ["commit", "-q", "-m", "initial"],
                         ["switch", "-q", "-c", "feat/smoke"], ["commit", "-q", "--allow-empty", "-m", "work"]):
                subprocess.run(["git", *argv], cwd=repo, env=identity, capture_output=True, text=True, check=True)
            smoke = cli("--local-only", "--repo", str(repo), "--json")
            self.assertEqual(smoke.returncode, 0, smoke.stdout + smoke.stderr)
            data = json.loads(smoke.stdout)
            self.assertEqual((data["mode"], data["result"], data["base"]["ref"], data["base"]["ahead"]), ("local-only", "PASS", "main", 1))
            self.assertEqual(data["codemap"]["status"], "PASS")
            self.assertEqual(data["checks"]["status"], "PASS", "the installed f-check sits next to the installed preflight")

            doctor = json.loads(subprocess.run(["f-verify", "--json"], env=env, cwd=home, capture_output=True, text=True, check=False).stdout)
            status = {check["id"]: check["status"] for check in doctor["checks"]}
            self.assertEqual((status["cli_tools"], status["portable_skills"]), ("PASS", "PASS"))


if __name__ == "__main__":
    unittest.main()
