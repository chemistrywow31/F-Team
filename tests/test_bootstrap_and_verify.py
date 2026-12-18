"""Integration tests for bin/f-bootstrap, bin/f-verify (100% read-only), and SRE webhook kit."""

from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BOOTSTRAP = REPO_ROOT / "bin" / "f-bootstrap"
VERIFY = REPO_ROOT / "bin" / "f-verify"
SRE_PUSHER = REPO_ROOT / "templates" / "sre-webhook" / "sre-webhook-pusher.py.example"
SRE_ENQUEUE = REPO_ROOT / "templates" / "sre-webhook" / "sre-mailbox-enqueue.py.example"


def _load_module(name: str, path: Path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec is not None
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class TestBootstrapAndVerify(unittest.TestCase):
    def _make_env(self, fake_home: Path) -> dict[str, str]:
        env = os.environ.copy()
        env["HOME"] = str(fake_home)
        env["XDG_CONFIG_HOME"] = str(fake_home / ".config")
        env["XDG_DATA_HOME"] = str(fake_home / ".local" / "share")
        env.pop("FTEAM_CONFIG", None)
        env.pop("FTEAM_PROTECTED_ROOTS", None)
        env.pop("FTEAM_WEBHOOK_ENV", None)
        return env

    def test_verify_is_strictly_read_only_on_empty_home(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = Path(tmp) / "empty-home"
            fake_home.mkdir()
            env = self._make_env(fake_home)

            proc = subprocess.run(
                [sys.executable, str(VERIFY), "--prefix", str(fake_home / ".local"), "--json"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 1)
            report = json.loads(proc.stdout)
            self.assertTrue(report["read_only"])
            self.assertGreater(report["summary"]["fail"], 0)
            # CRITICAL: f-verify must create ZERO files or directories
            self.assertEqual(list(fake_home.iterdir()), [], "f-verify MUST be 100% read-only")

    def test_bootstrap_dry_run_then_apply_graceful_fallback_and_verify_zero_fail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = Path(tmp) / "home"
            fake_home.mkdir()
            prefix = fake_home / ".local"
            env = self._make_env(fake_home)

            # Simulate only Claude Code installed (Codex / AGY / Grok absent -> graceful fallback SKIP)
            claude_dir = fake_home / ".claude"
            claude_dir.mkdir()
            (claude_dir / "settings.json").write_text(
                (REPO_ROOT / "hooks" / "claude-settings.example.json").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            pointer_src = fake_home / ".config" / "f-team" / "LOCAL-FACTORY-POINTER.md"
            pointer_src.parent.mkdir(parents=True)
            pointer_src.write_text("# Local Pointer\n", encoding="utf-8")

            # 1. Dry-run creates no bin dir or skills
            dry = subprocess.run(
                [
                    "bash",
                    str(BOOTSTRAP),
                    "--dry-run",
                    "--prefix",
                    str(prefix),
                    "--with-skills",
                    "--init-decisions",
                    "--link-rules",
                    str(pointer_src),
                ],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("dry-run", dry.stdout)
            self.assertFalse((prefix / "bin").exists())
            self.assertFalse((claude_dir / "CLAUDE.md").exists())

            # 2. Apply bootstrap + --verify
            res = subprocess.run(
                [
                    "bash",
                    str(BOOTSTRAP),
                    "--prefix",
                    str(prefix),
                    "--with-skills",
                    "--init-decisions",
                    "--link-rules",
                    str(pointer_src),
                    "--verify",
                ],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("0 FAIL", res.stdout)
            self.assertTrue((claude_dir / "CLAUDE.md").is_symlink())
            self.assertFalse((fake_home / ".codex").exists(), "uninstalled runner must be skipped gracefully")

            # 3. Run standalone f-verify --json and check statuses
            vproc = subprocess.run(
                [sys.executable, str(VERIFY), "--prefix", str(prefix), "--json"],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            rep = json.loads(vproc.stdout)
            self.assertTrue(rep["ok"])
            self.assertEqual(rep["summary"]["fail"], 0)
            by_id = {c["id"]: c["status"] for c in rep["checks"]}
            self.assertEqual(by_id["cli_tools"], "PASS")
            self.assertEqual(by_id["portable_skills"], "PASS")
            self.assertEqual(by_id["safety_guard_smoke"], "PASS")
            self.assertEqual(by_id["runner_claude"], "PASS")
            self.assertEqual(by_id["runner_codex"], "SKIP")
            self.assertEqual(by_id["decision_db_ro"], "PASS")

            # 4. Open permissions on webhook.env -> FAIL; chmod 0600 -> PASS
            wh = fake_home / ".config" / "f-team" / "webhook.env"
            wh.write_text('SRE_WEBHOOK_URL="https://deploy.example.com/hook"\n', encoding="utf-8")
            wh.chmod(0o644)
            v_bad = subprocess.run(
                [sys.executable, str(VERIFY), "--prefix", str(prefix), "--json"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(v_bad.returncode, 1)
            bad_by_id = {c["id"]: c["status"] for c in json.loads(v_bad.stdout)["checks"]}
            self.assertEqual(bad_by_id["webhook_env_perms"], "FAIL")

            wh.chmod(0o600)
            v_ok = subprocess.run(
                [sys.executable, str(VERIFY), "--prefix", str(prefix), "--json"],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            ok_by_id = {c["id"]: c["status"] for c in json.loads(v_ok.stdout)["checks"]}
            self.assertEqual(ok_by_id["webhook_env_perms"], "PASS")

            # 5. Corrupt runner hook JSON -> FAIL
            (claude_dir / "settings.json").write_text("{broken json", encoding="utf-8")
            v_corrupt = subprocess.run(
                [sys.executable, str(VERIFY), "--prefix", str(prefix), "--json"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(v_corrupt.returncode, 1)
            c_by_id = {c["id"]: c["status"] for c in json.loads(v_corrupt.stdout)["checks"]}
            self.assertEqual(c_by_id["runner_claude"], "FAIL")

    def test_bootstrap_protects_foreign_symlinks_resolves_relative_and_verify_flags_broken_links(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            fake_home = base / "home"
            fake_home.mkdir()
            prefix = fake_home / ".local"
            env = self._make_env(fake_home)

            claude_dir = fake_home / ".claude"
            claude_dir.mkdir()
            (claude_dir / "settings.json").write_text(
                (REPO_ROOT / "hooks" / "claude-settings.example.json").read_text(encoding="utf-8"),
                encoding="utf-8",
            )

            # Create a user's pre-existing symlink pointing to their own dotfiles
            personal_rules = base / "personal-rules.md"
            personal_rules.write_text("# Personal Rules\n", encoding="utf-8")
            claude_link = claude_dir / "CLAUDE.md"
            claude_link.symlink_to(personal_rules)

            pointer_src = fake_home / ".config" / "f-team" / "LOCAL-FACTORY-POINTER.md"
            pointer_src.parent.mkdir(parents=True)
            pointer_src.write_text("# Factory Pointer\n", encoding="utf-8")

            # 1. Without --force: foreign symlink MUST be preserved and warning emitted with old target
            r1 = subprocess.run(
                [
                    "bash",
                    str(BOOTSTRAP),
                    "--prefix",
                    str(prefix),
                    "--with-skills",
                    "--link-rules",
                    str(pointer_src),
                ],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(Path(os.readlink(claude_link)), personal_rules)
            self.assertIn(str(personal_rules), r1.stderr)
            self.assertIn("--force", r1.stderr)

            # 2. With --force and a RELATIVE --link-rules path: replaces with absolute path and prints previous target
            r2 = subprocess.run(
                [
                    "bash",
                    str(BOOTSTRAP),
                    "--prefix",
                    str(prefix),
                    "--link-rules",
                    "LOCAL-FACTORY-POINTER.md",
                    "--force",
                ],
                cwd=pointer_src.parent,
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            new_target = os.readlink(claude_link)
            self.assertTrue(os.path.isabs(new_target), f"symlink target must be absolute, got: {new_target}")
            self.assertEqual(Path(new_target).resolve(), pointer_src.resolve())
            self.assertIn(str(personal_rules), r2.stdout)

            # 3. Broken symlink at ~/.claude/CLAUDE.md MUST cause f-verify to emit FAIL (not WARN)
            claude_link.unlink()
            claude_link.symlink_to(base / "does-not-exist.md")
            v_broken = subprocess.run(
                [sys.executable, str(VERIFY), "--prefix", str(prefix), "--json"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(v_broken.returncode, 1)
            by_id = {c["id"]: c["status"] for c in json.loads(v_broken.stdout)["checks"]}
            self.assertEqual(by_id["runner_claude"], "FAIL")

    def test_install_sh_and_bootstrap_preserve_foreign_bin_and_skill_symlinks_unless_force(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            fake_home = base / "home"
            fake_home.mkdir()
            prefix = fake_home / ".local"
            bin_dir = prefix / "bin"
            skills_dir = fake_home / ".agents" / "skills"
            bin_dir.mkdir(parents=True)
            skills_dir.mkdir(parents=True)
            env = self._make_env(fake_home)

            # Simulate a foreign tracking-task pipeline-builder skill and a user-owned f-check binary symlink
            foreign_pb = base / "tt-repo" / "skills" / "pipeline-builder"
            foreign_pb.mkdir(parents=True)
            (foreign_pb / "SKILL.md").write_text("# tt pipeline-builder\n", encoding="utf-8")
            pb_link = skills_dir / "pipeline-builder"
            pb_link.symlink_to(foreign_pb)

            foreign_bin = base / "custom-bin" / "f-check"
            foreign_bin.parent.mkdir(parents=True)
            foreign_bin.write_text("#!/usr/bin/env bash\necho custom\n", encoding="utf-8")
            foreign_bin.chmod(0o755)
            fcheck_link = bin_dir / "f-check"
            fcheck_link.symlink_to(foreign_bin)

            # 1. Without --force: f-bootstrap --with-skills MUST preserve both foreign symlinks
            r_keep = subprocess.run(
                ["bash", str(BOOTSTRAP), "--prefix", str(prefix), "--with-skills"],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(Path(os.readlink(pb_link)), foreign_pb)
            self.assertEqual(Path(os.readlink(fcheck_link)), foreign_bin)
            self.assertIn(str(foreign_pb), r_keep.stderr)
            self.assertIn(str(foreign_bin), r_keep.stderr)
            # Other F-Team skills and CLIs were still installed normally
            self.assertEqual(Path(os.readlink(skills_dir / "task-loop")).resolve(), (REPO_ROOT / "skills" / "task-loop").resolve())
            self.assertEqual(Path(os.readlink(bin_dir / "f-decide")).resolve(), (REPO_ROOT / "bin" / "f-decide").resolve())

            # 2. With --force: replaces both foreign symlinks and prints previous targets
            r_force = subprocess.run(
                ["bash", str(BOOTSTRAP), "--prefix", str(prefix), "--with-skills", "--force"],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(Path(os.readlink(pb_link)).resolve(), (REPO_ROOT / "skills" / "pipeline-builder").resolve())
            self.assertEqual(Path(os.readlink(fcheck_link)).resolve(), (REPO_ROOT / "bin" / "f-check").resolve())
            self.assertIn(str(foreign_pb), r_force.stdout)
            self.assertIn(str(foreign_bin), r_force.stdout)

    def test_sre_webhook_pusher_redline_batching_empty_secret_and_missing_db(self) -> None:
        pusher = _load_module("sre_webhook_pusher", SRE_PUSHER)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            env_f = base / "webhook.env"
            db_f = base / "mailbox.sqlite3"
            state_f = base / "state.json"

            # 1. Permissions > 0600 refused
            env_f.write_text('SRE_WEBHOOK_URL="https://deploy.example.com/hook"\n', encoding="utf-8")
            env_f.chmod(0o644)
            with self.assertRaises(PermissionError):
                pusher.load_secure_env(env_f)

            env_f.chmod(0o600)
            loaded = pusher.load_secure_env(env_f)
            self.assertEqual(loaded["SRE_WEBHOOK_URL"], "https://deploy.example.com/hook")

            # 2. Empty HMAC secret refused on live send and when WEBHOOK_ENABLED=1
            with self.assertRaises(ValueError):
                pusher.send_signed_webhook("https://deploy.example.com/hook", "", [{"id": 1}], dry_run=False)

            env_f.write_text(
                f'WEBHOOK_ENABLED="1"\n'
                f'SRE_WEBHOOK_URL="https://deploy.example.com/hook"\n'
                f'WEBHOOK_HMAC_SECRET=""\n'
                f'SRE_MAILBOX_DB="{db_f}"\n'
                f'SRE_PUSHER_STATE="{state_f}"\n'
                f'SRE_COALESCE_SECONDS="0"\n',
                encoding="utf-8",
            )
            run_env = os.environ.copy()
            run_env["FTEAM_WEBHOOK_ENV"] = str(env_f)
            p_empty_secret = subprocess.run(
                [sys.executable, str(SRE_PUSHER), "--dry-run"],
                env=run_env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(p_empty_secret.returncode, 0)
            self.assertIn("WEBHOOK_HMAC_SECRET", p_empty_secret.stderr)

            # 3. Missing mailbox DB MUST fail explicitly (non-zero), NOT silently exit 0
            env_f.write_text(
                f'WEBHOOK_ENABLED="1"\n'
                f'SRE_WEBHOOK_URL="https://deploy.example.com/hook"\n'
                f'WEBHOOK_HMAC_SECRET="test-signing-key-for-unit-test"\n'
                f'SRE_MAILBOX_DB="{db_f}"\n'
                f'SRE_PUSHER_STATE="{state_f}"\n'
                f'SRE_COALESCE_SECONDS="0"\n',
                encoding="utf-8",
            )
            p_missing_db = subprocess.run(
                [sys.executable, str(SRE_PUSHER), "--dry-run"],
                env=run_env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(p_missing_db.returncode, 0)
            self.assertIn("Mailbox DB not found", p_missing_db.stderr)

            # 4. Layer-1 redline MUST block .env lines, indented/inline env, JSON secret keys, multi-line values, and tokens after newline
            fake_pat = "ghp" + "_" + ("a" * 24)
            cases = [
                ("confidential", {"project": "vault-repo", "subject": "deploy"}, {"vault-repo"}),
                ("env-in-subject", {"project": "acme-shop", "subject": "note\nDB_PASSWORD=supersecret"}, set()),
                ("indented-env-line", {"project": "acme-shop", "subject": "cfg:\n  DB_PASSWORD=s3cr3t"}, set()),
                ("inline-env-assignment", {"project": "acme-shop", "subject": "run with DB_PASSWORD=s3cr3t"}, set()),
                (
                    "json-kv-secret",
                    {"project": "acme-shop", "payload_json": json.dumps({"DB_PASSWORD": "s3cr3t"})},
                    set(),
                ),
                (
                    "nested-json-kv-secret",
                    {"project": "acme-shop", "payload_json": json.dumps({"cfg": {"api_key": "abc123"}})},
                    set(),
                ),
                (
                    "env-in-payload-json",
                    {"project": "acme-shop", "payload_json": json.dumps({"note": "line1\nDB_PASSWORD=supersecret\nline3"})},
                    set(),
                ),
                (
                    "token-after-newline",
                    {"project": "acme-shop", "payload_json": json.dumps({"log": f"header\n{fake_pat}"})},
                    set(),
                ),
            ]
            for name, ev, conf in cases:
                v = pusher.check_redline(ev, conf, [])
                self.assertIsNotNone(v, f"redline case '{name}' MUST be blocked")

            # Clean event passes
            self.assertIsNone(
                pusher.check_redline(
                    {"project": "acme-shop", "subject": "deploy merge_sha 8f3c21a9", "payload_json": '{"sha":"8f3c21a9"}'},
                    {"vault-repo"},
                    [],
                )
            )

            # 5. Standalone mailbox enqueue helper + distinct deploy events BOTH survive batching (HIGH-5)
            subprocess.run(
                [sys.executable, str(SRE_ENQUEUE), "--db", str(db_f), "--init-db"],
                capture_output=True,
                text=True,
                check=True,
            )
            # Layer-2 hub guard rejects secrets (token after newline, JSON KV secret, inline env) on enqueue
            for bad_payload in (
                json.dumps({"leak": f"line\n{fake_pat}"}),
                json.dumps({"DB_PASSWORD": "s3cr3t"}),
                json.dumps({"cmd": "run with DB_PASSWORD=s3cr3t"}),
            ):
                bad_enq = subprocess.run(
                    [
                        sys.executable,
                        str(SRE_ENQUEUE),
                        "--db",
                        str(db_f),
                        "--project",
                        "acme-shop",
                        "--subject",
                        "bad",
                        "--payload-json",
                        bad_payload,
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertNotEqual(bad_enq.returncode, 0, f"Layer-2 enqueue MUST reject: {bad_payload}")

            # Enqueue TWO distinct deploys for the SAME project + ONE exact duplicate of deploy #1
            for task_id, sha in (("t-1", "aaaa1111"), ("t-1", "aaaa1111"), ("t-2", "bbbb2222")):
                subprocess.run(
                    [
                        sys.executable,
                        str(SRE_ENQUEUE),
                        "--db",
                        str(db_f),
                        "--project",
                        "acme-shop",
                        "--kind",
                        "deploy",
                        "--task-id",
                        task_id,
                        "--subject",
                        f"Deploy {sha}",
                        "--payload-json",
                        json.dumps({"merge_sha": sha}),
                    ],
                    capture_output=True,
                    text=True,
                    check=True,
                )

            # Pusher dry-run must preserve BOTH distinct deploys and drop only the exact duplicate -> sent=2
            p_batch = subprocess.run(
                [sys.executable, str(SRE_PUSHER), "--dry-run"],
                env=run_env,
                capture_output=True,
                text=True,
                check=True,
            )
            lines = [json.loads(ln) for ln in p_batch.stdout.strip().splitlines() if ln.strip()]
            self.assertEqual(lines[0]["count"], 2, "both distinct deploys for same project must be batched")
            self.assertEqual(lines[1]["sent"], 2)
            self.assertEqual(lines[1]["blocked_redline"], 0)


if __name__ == "__main__":
    unittest.main()
