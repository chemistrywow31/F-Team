"""Comprehensive tests for Universal Dynamic Code Map v2, anti-destruction guards, gates & upgrades.

Covers Rev 3 §5 end-to-end with 100% generic OSS fixtures (zero private names/paths):
1. Real `git init` mixed-language repo: 79 .gd (58 under proto/ + subdirs), .tscn, .tres, .res,
   .gdshader, .gdshaderinc, project.godot (main_scene + [autoload]), export_presets.cfg,
   Godot 4 .import/.uid sidecars, Python story/check.py, Makefile, unknown .zig fallback,
   dotfiles/LICENSE/media, excluded tests, linked child worktree, and empty-HEAD root.
2. Strict 4-bucket partition invariant, uncovered_count == 0, .import/.uid in excluded_breakdown
   (0 in fallback), deterministic byte-identical rebuilds, and .codemap.json config + exit 2.
3. All anti-destruction counterexamples: over-budget MANUAL_NOTES (>160 lines), missing/unpaired/
   reversed/duplicated markers, outside-marker user prose & project-managed map (INDEX_START),
   and untouched docs/codemap/ & docs/CODEMAP-*.md.
4. Drift detection & mechanical gates: untracked .gd, equal-count same-dir rename, pure `git rm`,
   unstaged docs/CODEMAP.md after `--write`, Godot-only f-check (zero false green), single-scan
   f-ship-preflight dedup, and explicit non-silent FTEAM_SKIP_CODEMAP=1.
5. Legacy v1 -> --doctor -> --upgrade --dry-run -> --upgrade (primary & linked worktree out-of-tree
   backups, 0 working-tree .bak, reversible restore command, custom AGENTS.md preserved, idempotent).
6. f-new-project (--stack auto / godot), f-hook-lifecycle session-start O(1) single-file read
   (<5ms, zero git ls-files), and f-verify --repo read-only doctor.
"""

from __future__ import annotations

import json
import shlex
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from helpers import REPO_ROOT, clean_env, load_script

CODEMAP = REPO_ROOT / "bin" / "f-codemap"
PRE_COMMIT = REPO_ROOT / "bin" / "f-pre-commit"
F_CHECK = REPO_ROOT / "bin" / "f-check"
PREFLIGHT = REPO_ROOT / "bin" / "f-ship-preflight"
NEW_PROJECT = REPO_ROOT / "bin" / "f-new-project"
LIFECYCLE = REPO_ROOT / "bin" / "f-hook-lifecycle"
VERIFY = REPO_ROOT / "bin" / "f-verify"

GIT_ID = [
    "-c", "user.name=OSS Tester",
    "-c", "user.email=tester@example.com",
    "-c", "commit.gpgsign=false",
]


def _git(repo: Path, *args: str, env: dict[str, str] | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *GIT_ID, *args],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        check=check,
    )


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _build_mixed_godot_repo(repo: Path) -> None:
    """Create a realistic mixed-language repo matching Rev 3 §5 (79 .gd + Godot + Python + Make + .zig)."""
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-q", "-b", "main")

    # 58 .gd files under proto/ (flat + subdirs)
    for i in range(1, 41):
        _write(
            repo / "proto" / f"actor_{i:02d}.gd",
            f"class_name ProtoActor{i:02d}\nextends Node2D\nsignal triggered\nfunc run_step_{i:02d}():\n\tpass\n",
        )
    for i in range(41, 51):
        _write(
            repo / "proto" / "combat" / f"skill_{i:02d}.gd",
            f"class_name Skill{i:02d}\nextends RefCounted\nfunc cast_{i:02d}():\n\tpass\n",
        )
    for i in range(51, 59):
        _write(
            repo / "proto" / "ui" / f"panel_{i:02d}.gd",
            f"class_name Panel{i:02d}\nextends Control\nfunc refresh_{i:02d}():\n\tpass\n",
        )
    # 21 more .gd files across gameplay/, autoload/, scripts/ -> total 79 .gd files
    for i in range(1, 16):
        _write(
            repo / "gameplay" / f"system_{i:02d}.gd",
            f"class_name System{i:02d}\nextends Node\nstatic func compute_{i:02d}():\n\tpass\n",
        )
    for i in range(1, 5):
        _write(
            repo / "scripts" / f"tool_{i:02d}.gd",
            f"extends Node\nfunc helper_{i:02d}():\n\tpass\n",
        )
    _write(repo / "autoload" / "event_bus.gd", "extends Node\nsignal state_changed\nfunc emit_event():\n\tpass\n")
    _write(repo / "autoload" / "save_store.gd", "extends Node\nfunc save_slot():\n\tpass\n")

    # Godot scenes, resources, binary .res, shaders, project.godot, export_presets.cfg
    _write(
        repo / "scenes" / "main.tscn",
        '[gd_scene load_steps=2 format=3]\n'
        '[ext_resource type="Script" path="res://gameplay/system_01.gd" id="1"]\n'
        '[node name="MainRoot" type="Node2D"]\n'
        '[node name="Camera" type="Camera2D" parent="."]\n',
    )
    _write(
        repo / "data" / "hero_stats.tres",
        '[gd_resource type="Resource" script_class="UnitStats" format=3]\n[resource]\nhp = 100\n',
    )
    _write_bytes(repo / "assets" / "tiles.res", b"RSRC\x00\x00\x00\x00\x01\x02\x03\x04binary-mesh-lib")
    _write(
        repo / "shaders" / "outline.gdshader",
        "shader_type canvas_item;\nuniform float width = 1.0;\nvoid fragment() {}\n",
    )
    _write(
        repo / "shaders" / "common.gdshaderinc",
        "vec4 tint_color(vec4 c) { return c; }\n",
    )
    _write(
        repo / "project.godot",
        'config_version=5\n\n[application]\nconfig/name="Sample Arena"\nrun/main_scene="res://scenes/main.tscn"\n\n'
        '[autoload]\nEventBus="*res://autoload/event_bus.gd"\nSaveStore="*res://autoload/save_store.gd"\n',
    )
    _write(
        repo / "export_presets.cfg",
        '[preset.0]\nname="Desktop-Release"\nplatform="Linux"\n',
    )

    # Godot 4 sidecar files (MUST land in excluded_breakdown['godot_sidecars'], 0 in fallback!)
    _write(repo / "assets" / "hero.png.import", '[remap]\nimporter="texture"\n')
    _write(repo / "proto" / "actor_01.gd.uid", "uid://c0ffee123456\n")
    _write(repo / "scenes" / "main.tscn.uid", "uid://beef98765432\n")

    # Non-Godot languages: Python, Makefile, unknown-language .zig
    _write(repo / "story" / "check.py", "def validate_dialogue(lines):\n    return bool(lines)\n")
    _write(repo / "Makefile", ".PHONY: check build\ncheck:\n\tpython3 story/check.py\nbuild:\n\techo ok\n")
    _write(repo / "native" / "math.zig", "pub fn dot(a: f32, b: f32) f32 { return a * b; }\n")

    # Excluded dotfiles, metadata, binary media, tests, and non-overlapping detail sub-maps
    _write(repo / ".gitignore", ".godot/\n*.tmp\n")
    _write(repo / "LICENSE", "MIT License\n")
    _write_bytes(repo / "assets" / "hero.png", b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
    _write_bytes(repo / "assets" / "bgm.ogg", b"OggS\x00\x02\x00\x00binary")
    _write(repo / "tests" / "test_story.py", "def test_ok():\n    assert True\n")
    _write(repo / "tests" / "combat_test.gd", "extends Node\nfunc test_hit():\n\tpass\n")
    _write(repo / "docs" / "codemap" / "index.md", "# Project Domain Sub-Map\nKeep untouched.\n")
    _write(repo / "docs" / "CODEMAP-custom.md", "# Custom Flow Map\nKeep untouched.\n")

    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "initial mixed-language project")


class TestMixedLanguageAndInvariants(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name).resolve()
        self.repo = self.base / "sample-arena"
        _build_mixed_godot_repo(self.repo)

    def run_codemap(self, target: Path, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-B", str(CODEMAP), str(target), *args],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_mixed_repo_partition_invariant_coverage_budget_and_determinism(self) -> None:
        submap_before = (self.repo / "docs" / "codemap" / "index.md").read_bytes()
        custom_before = (self.repo / "docs" / "CODEMAP-custom.md").read_bytes()

        w1 = self.run_codemap(self.repo, "--write")
        self.assertEqual(w1.returncode, 0, w1.stderr)
        cmap = self.repo / "docs" / "CODEMAP.md"
        bytes1 = cmap.read_bytes()
        text1 = bytes1.decode("utf-8")

        # Line budget <= 160 even with 58 proto .gd files
        self.assertLessEqual(len(text1.splitlines()), 160)
        # Deterministic byte-identical rebuild
        w2 = self.run_codemap(self.repo, "--write")
        self.assertEqual(w2.returncode, 0, w2.stderr)
        self.assertEqual(cmap.read_bytes(), bytes1, "two consecutive rebuilds must be byte-identical")

        # Non-overlapping detail docs untouched
        self.assertEqual((self.repo / "docs" / "codemap" / "index.md").read_bytes(), submap_before)
        self.assertEqual((self.repo / "docs" / "CODEMAP-custom.md").read_bytes(), custom_before)

        # Godot promotions & fallback visibility
        self.assertIn("`project.godot`", text1)
        self.assertIn("`scenes/main.tscn`", text1)
        self.assertIn("`export_presets.cfg`", text1)
        self.assertIn("`autoload/event_bus.gd`", text1)
        self.assertIn("autoload:EventBus", text1)
        self.assertIn("`autoload/save_store.gd`", text1)
        self.assertIn("`math.zig`", text1)
        self.assertIn("CODEMAP_META schema=2", text1)

        # Strict --check --json assertions
        chk = self.run_codemap(self.repo, "--check", "--json")
        self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)
        data = json.loads(chk.stdout)
        self.assertTrue(data["ok"])
        self.assertEqual(data["state"], "v2-fresh")
        self.assertEqual(data["uncovered_count"], 0)
        # 79 .gd + 1 .tscn + 1 .tres + 1 .res + 2 shader + project.godot + export_presets.cfg + check.py + Makefile = 88 parsed
        self.assertEqual(data["parsed_count"], 88)
        # Only native/math.zig in fallback (ZERO .import or .uid leakage!)
        self.assertEqual(data["fallback_count"], 1)
        self.assertEqual(data["source_count"], 89)
        self.assertEqual(data["excluded_breakdown"].get("godot_sidecars"), 3)
        self.assertEqual(
            data["tracked_total"],
            data["parsed_count"] + data["fallback_count"] + data["excluded_count"] + data["uncovered_count"],
        )
        for lang in ("gd", "tscn", "tres", "res", "gdshader", "godot", "py", "make", "unknown:.zig"):
            self.assertIn(lang, data["langs"])

    def test_linked_worktree_title_and_empty_head_root_fail_closed(self) -> None:
        # 1. Linked child worktree keeps primary repo title while scanning its own tree
        wt = self.base / "scratch-child-wt"
        _git(self.repo, "worktree", "add", "-q", "-b", "feat/child", str(wt))
        self.assertEqual(self.run_codemap(wt, "--write").returncode, 0)
        wt_text = (wt / "docs" / "CODEMAP.md").read_text(encoding="utf-8")
        self.assertEqual(wt_text.splitlines()[0], "# sample-arena — Architecture & Helper Map (CODEMAP)")
        self.assertNotIn("scratch-child-wt", wt_text)
        self.assertEqual(self.run_codemap(wt, "--check").returncode, 0)

        # Adding an untracked file only in child worktree makes child stale without affecting primary
        _write(wt / "gameplay" / "child_only.gd", "extends Node\nfunc only_child():\n\tpass\n")
        stale = json.loads(self.run_codemap(wt, "--check", "--json").stdout)
        self.assertFalse(stale["ok"])
        self.assertEqual(stale["state"], "stale")

        # 2. Empty-HEAD primary root with an active sibling worktree MUST fail closed (no os.walk fallback!)
        empty_root = self.base / "empty-primary"
        empty_root.mkdir()
        _git(empty_root, "init", "-q", "-b", "main")
        _git(empty_root, "commit", "-q", "--allow-empty", "-m", "empty root head")
        active_wt = self.base / "active-dev-wt"
        _git(empty_root, "worktree", "add", "-q", "-b", "dev", str(active_wt))
        _write(active_wt / "main.gd", "extends Node\nfunc boot():\n\tpass\n")
        _git(active_wt, "add", "main.gd")
        _git(active_wt, "commit", "-q", "-m", "work in child")
        # Drop an untracked file in empty_root to prove os.walk is NEVER used on empty HEAD!
        _write(empty_root / "stray.gd", "extends Node\n")

        chk_empty = self.run_codemap(empty_root, "--check", "--json")
        self.assertEqual(chk_empty.returncode, 1)
        rep = json.loads(chk_empty.stdout)
        self.assertEqual(rep["state"], "empty-head-root")
        self.assertTrue(rep["empty_head_root"])
        self.assertEqual(rep["tracked_total"], 0)
        self.assertTrue(any(w["name"] == "active-dev-wt" for w in rep["sibling_worktrees"]), rep)
        self.assertIn("active-dev-wt", rep["reason"])

        # Writing & checking empty root explicitly requires --allow-empty
        self.assertEqual(self.run_codemap(empty_root, "--write").returncode, 1)
        self.assertEqual(self.run_codemap(empty_root, "--write", "--allow-empty").returncode, 0)
        self.assertEqual(self.run_codemap(empty_root, "--check").returncode, 1)
        self.assertEqual(self.run_codemap(empty_root, "--check", "--allow-empty").returncode, 0)

    def test_codemap_json_config_and_uncovered_bucket(self) -> None:
        # Malformed .codemap.json exits 2
        _write(self.repo / ".codemap.json", "{broken json")
        bad = self.run_codemap(self.repo, "--check")
        self.assertEqual(bad.returncode, 2)

        # Valid .codemap.json customizing extensions & excludes
        _write(self.repo / "shaders" / "extra.wgsl", "@vertex fn main() {}\n")
        _write(self.repo / "assets" / "blob.customdat", "plain text ignored ext\n")
        _write(
            self.repo / ".codemap.json",
            json.dumps({
                "max_lines": 160,
                "exclude": ["proto/ui/**"],
                "extra_code_extensions": [".wgsl"],
                "ignore_unknown_extensions": [".customdat"],
            }),
        )
        self.assertEqual(self.run_codemap(self.repo, "--write").returncode, 0)
        chk = json.loads(self.run_codemap(self.repo, "--check", "--json").stdout)
        self.assertTrue(chk["ok"])
        self.assertEqual(chk["excluded_breakdown"].get("config_excluded"), 8)
        self.assertEqual(chk["excluded_breakdown"].get("config_ignored_ext"), 1)
        self.assertIn("unknown:.wgsl", chk["langs"])

        # Corrupt UTF-8 Python source triggers Bucket 4 uncovered_count > 0 -> fail closed (exit 1)
        _write_bytes(self.repo / "story" / "corrupt.py", b"\xff\xfe\xfd invalid utf-8")
        self.run_codemap(self.repo, "--write")
        unc = self.run_codemap(self.repo, "--check", "--json")
        self.assertEqual(unc.returncode, 1)
        unc_data = json.loads(unc.stdout)
        self.assertEqual(unc_data["state"], "uncovered")
        self.assertEqual(unc_data["uncovered_count"], 1)
        self.assertEqual(unc_data["uncovered"][0]["path"], "story/corrupt.py")


class TestAntiDestructionGuardrails(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = Path(self._tmp.name).resolve() / "guard-repo"
        self.repo.mkdir()
        _git(self.repo, "init", "-q", "-b", "main")
        _write(self.repo / "app.py", "def run():\n    return 1\n")
        _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-q", "-m", "init")
        self.cmap = self.repo / "docs" / "CODEMAP.md"

    def assert_refused_byte_identical(self, content: str, expected_state: str) -> None:
        _write(self.cmap, content)
        original_bytes = self.cmap.read_bytes()
        for mode in (["--write"], ["--upgrade"]):
            proc = subprocess.run(
                [sys.executable, "-B", str(CODEMAP), str(self.repo), *mode],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc.returncode, 1, f"{mode} should fail closed on {expected_state}: {proc.stdout}{proc.stderr}")
            self.assertEqual(self.cmap.read_bytes(), original_bytes, f"{mode} modified file on {expected_state}")
        chk = subprocess.run(
            [sys.executable, "-B", str(CODEMAP), str(self.repo), "--check", "--json"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(chk.returncode, 1)
        self.assertEqual(json.loads(chk.stdout)["state"], expected_state)

    def test_refuses_to_truncate_over_budget_manual_notes(self) -> None:
        long_notes = "\n".join(f"- Architecture rule {i}" for i in range(1, 165))
        body = (
            "# guard-repo — Architecture & Helper Map (CODEMAP)\n\n"
            "> **Purpose**: Read this map before editing.\n"
            "> **Refresh**: `f-codemap . --write`\n\n"
            "## 1. Manual Architecture Notes\n"
            "<!-- MANUAL_NOTES_START -->\n"
            f"{long_notes}\n"
            "<!-- MANUAL_NOTES_END -->\n"
        )
        self.assert_refused_byte_identical(body, "over-budget")

    def test_refuses_missing_unpaired_reversed_and_duplicated_markers(self) -> None:
        base_head = "# guard-repo — Architecture & Helper Map (CODEMAP)\n\n"
        cases = [
            ("missing", "Plain notes without markers\n", "broken-markers"),
            ("unpaired-start", base_head + "<!-- MANUAL_NOTES_START -->\n- note\n", "broken-markers"),
            ("unpaired-end", base_head + "- note\n<!-- MANUAL_NOTES_END -->\n", "broken-markers"),
            ("reversed", base_head + "<!-- MANUAL_NOTES_END -->\n- note\n<!-- MANUAL_NOTES_START -->\n", "broken-markers"),
            (
                "duplicated",
                base_head
                + "<!-- MANUAL_NOTES_START -->\n- a\n<!-- MANUAL_NOTES_END -->\n"
                + "<!-- MANUAL_NOTES_START -->\n- b\n<!-- MANUAL_NOTES_END -->\n",
                "broken-markers",
            ),
        ]
        for label, text, state in cases:
            with self.subTest(case=label):
                self.assert_refused_byte_identical(text, state)

    def test_refuses_outside_marker_user_prose_and_project_managed_index(self) -> None:
        outside_prose = (
            "# guard-repo — Architecture & Helper Map (CODEMAP)\n\n"
            "> **Purpose**: Read this map before editing.\n"
            "> **Refresh**: `f-codemap . --write`\n\n"
            "## 1. Manual Architecture Notes\n"
            "<!-- MANUAL_NOTES_START -->\n"
            "- inside\n"
            "<!-- MANUAL_NOTES_END -->\n"
            "Important custom paragraph outside markers that must never be clobbered!\n"
        )
        self.assert_refused_byte_identical(outside_prose, "project-managed")

        project_managed = (
            "# Custom Hand-Maintained Map\n\n"
            "<!-- INDEX_START -->\n"
            "- core/engine.gd\n"
            "<!-- INDEX_END -->\n"
        )
        self.assert_refused_byte_identical(project_managed, "project-managed")


class TestDriftGatesAndPreflightDedup(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name).resolve()
        self.home = self.base / "home"
        self.home.mkdir()
        self.repo = self.base / "godot-only-game"
        self.repo.mkdir()
        _git(self.repo, "init", "-q", "-b", "main")
        _git(self.repo, "config", "user.name", "OSS Tester")
        _git(self.repo, "config", "user.email", "tester@example.com")
        _git(self.repo, "config", "commit.gpgsign", "false")
        (self.repo / ".git" / "hooks" / "pre-commit").symlink_to(PRE_COMMIT)

        _write(self.repo / "project.godot", '[application]\nrun/main_scene="res://main.tscn"\n')
        _write(self.repo / "main.tscn", '[node name="Root" type="Node2D"]\n')
        _write(self.repo / "proto" / "a.gd", "class_name Alpha\nextends Node\nfunc go():\n\tpass\n")
        _write(self.repo / "proto" / "b.gd", "class_name Beta\nextends Node\nfunc go():\n\tpass\n")
        subprocess.run([sys.executable, "-B", str(CODEMAP), str(self.repo), "--write"], check=True, capture_output=True)
        _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-q", "-m", "base godot repo")
        _git(self.repo, "switch", "-q", "-c", "feat/check-gates")
        self.env = clean_env(self.home)

    def test_godot_only_f_check_zero_false_green_and_drift_blocks_all_gates(self) -> None:
        # Clean Godot-only repo passes f-check (NOT skipping!)
        ok_chk = subprocess.run(["bash", str(F_CHECK), str(self.repo)], env=self.env, capture_output=True, text=True, check=False)
        self.assertEqual(ok_chk.returncode, 0, ok_chk.stdout + ok_chk.stderr)
        self.assertIn("[L2/Codemap]", ok_chk.stdout)
        self.assertNotIn("skipping.", ok_chk.stdout)

        # 1. Untracked new .gd file fails --check, f-check, and f-ship-preflight
        _write(self.repo / "proto" / "c.gd", "class_name Gamma\nextends Node\n")
        self.assertEqual(
            subprocess.run([sys.executable, "-B", str(CODEMAP), str(self.repo), "--check"],
                           capture_output=True, check=False).returncode, 1
        )
        bad_chk = subprocess.run(["bash", str(F_CHECK), str(self.repo)], env=self.env, capture_output=True, text=True, check=False)
        self.assertNotEqual(bad_chk.returncode, 0)
        bad_pre = subprocess.run(
            [sys.executable, "-B", str(PREFLIGHT), "--local-only", "--repo", str(self.repo), "--json"],
            env=self.env, capture_output=True, text=True, check=False,
        )
        self.assertEqual(bad_pre.returncode, 1)
        pre_data = json.loads(bad_pre.stdout)
        self.assertEqual(pre_data["codemap"]["status"], "FAIL")
        self.assertIn("codemap", [b["id"] for b in pre_data["blockers"]])

        # Explicit non-silent opt-out FTEAM_SKIP_CODEMAP=1
        skip_env = dict(self.env, FTEAM_SKIP_CODEMAP="1")
        skip_chk = subprocess.run(["bash", str(F_CHECK), str(self.repo)], env=skip_env, capture_output=True, text=True, check=False)
        self.assertEqual(skip_chk.returncode, 0, skip_chk.stdout + skip_chk.stderr)
        self.assertIn("SKIPPED (FTEAM_SKIP_CODEMAP=1)", skip_chk.stdout)
        skip_pre = subprocess.run(
            [sys.executable, "-B", str(PREFLIGHT), "--local-only", "--repo", str(self.repo), "--json"],
            env=skip_env, capture_output=True, text=True, check=False,
        )
        self.assertEqual(skip_pre.returncode, 0, skip_pre.stdout + skip_pre.stderr)
        self.assertEqual(json.loads(skip_pre.stdout)["codemap"]["status"], "SKIPPED")

        # 2. Pre-commit blocks when user ran --write for new file but forgot `git add docs/CODEMAP.md`
        _git(self.repo, "add", "proto/c.gd")
        subprocess.run([sys.executable, "-B", str(CODEMAP), str(self.repo), "--write"], check=True, capture_output=True)
        forgot_add = _git(self.repo, "commit", "-m", "add c without staging codemap", env=self.env, check=False)
        self.assertNotEqual(forgot_add.returncode, 0)
        self.assertIn("unstaged or untracked", forgot_add.stderr)

        # Staging docs/CODEMAP.md allows commit
        _git(self.repo, "add", "docs/CODEMAP.md")
        self.assertEqual(_git(self.repo, "commit", "-m", "add c with codemap", env=self.env, check=False).returncode, 0)

        # 3. Equal-count same-directory rename fails pre-commit & --check
        _git(self.repo, "mv", "proto/b.gd", "proto/b_renamed.gd")
        rename_commit = _git(self.repo, "commit", "-m", "rename b without codemap", env=self.env, check=False)
        self.assertNotEqual(rename_commit.returncode, 0)
        self.assertIn("[codemap]", rename_commit.stderr)
        subprocess.run([sys.executable, "-B", str(CODEMAP), str(self.repo), "--write"], check=True, capture_output=True)
        _git(self.repo, "add", "docs/CODEMAP.md")
        self.assertEqual(_git(self.repo, "commit", "-m", "rename b with codemap", env=self.env, check=False).returncode, 0)

        # 4. Pure `git rm` deletion (NO other files staged!) MUST trigger pre-commit and block
        _git(self.repo, "rm", "-q", "proto/c.gd")
        rm_commit = _git(self.repo, "commit", "-m", "pure git rm without codemap", env=self.env, check=False)
        self.assertNotEqual(rm_commit.returncode, 0, "pure git rm must NOT bypass f-pre-commit!")
        self.assertIn("[codemap]", rm_commit.stderr)
        # Explicit opt-out on pre-commit prints visible SKIPPED notice
        rm_skip = _git(self.repo, "commit", "-m", "pure git rm with opt-out", env=skip_env, check=False)
        self.assertEqual(rm_skip.returncode, 0, rm_skip.stderr)
        self.assertIn("SKIPPED (FTEAM_SKIP_CODEMAP=1)", rm_skip.stderr)

    def test_ship_preflight_runs_codemap_scan_exactly_once(self) -> None:
        # Install a counting wrapper as repo-local bin/f-codemap to prove f-ship-preflight deduplicates f-check
        count_file = self.base / "codemap-calls.log"
        wrapper = self.repo / "bin" / "f-codemap"
        wrapper.parent.mkdir(parents=True, exist_ok=True)
        wrapper.write_text(
            "#!/usr/bin/env python3\nimport os, subprocess, sys\n"
            "with open(os.environ['CODEMAP_COUNT_LOG'], 'a', encoding='utf-8') as fh:\n"
            "    fh.write('call\\n')\n"
            "raise SystemExit(subprocess.call([sys.executable, '-B', os.environ['REAL_CODEMAP'], *sys.argv[1:]]))\n",
            encoding="utf-8",
        )
        wrapper.chmod(wrapper.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        subprocess.run([sys.executable, "-B", str(CODEMAP), str(self.repo), "--write"], check=True, capture_output=True)
        _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-q", "-m", "add counting wrapper", env=dict(self.env, FTEAM_SKIP_CODEMAP="1"))
        if count_file.exists():
            count_file.unlink()

        run_env = dict(self.env, CODEMAP_COUNT_LOG=str(count_file), REAL_CODEMAP=str(CODEMAP))
        proc = subprocess.run(
            [sys.executable, "-B", str(PREFLIGHT), "--local-only", "--repo", str(self.repo), "--json"],
            env=run_env, capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["codemap"]["status"], "PASS")
        self.assertEqual(data["checks"]["status"], "PASS")
        self.assertEqual(count_file.read_text(encoding="utf-8").splitlines(), ["call"], "f-codemap must run ONCE, not twice")


class TestUpgradeNewProjectLifecycleAndVerify(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name).resolve()
        self.home = self.base / "home"
        self.home.mkdir()
        self.env = clean_env(self.home)

    def test_v1_to_v2_upgrade_out_of_tree_backup_restore_and_linked_worktree(self) -> None:
        repo = self.base / "legacy-proj"
        repo.mkdir()
        _git(repo, "init", "-q", "-b", "main")
        _write(repo / "app.py", "def start():\n    return 0\n")
        custom_agents = "# legacy-proj custom rules\n\n- Keep handlers pure.\n"
        _write(repo / "AGENTS.md", custom_agents)
        legacy_v1 = (
            "# legacy-proj — Architecture & Helper Map (CODEMAP)\n\n"
            "> **Purpose**: Read this map before editing to locate modules and reusable helpers in one pass.\n"
            "> **Refresh**: `f-codemap . --write` (run only when adding/moving modules or helpers; strict <=160 lines).\n\n"
            "## 1. Manual Architecture Notes\n"
            "<!-- MANUAL_NOTES_START -->\n"
            "- Hand-crafted architecture note line 1\n"
            "- Hand-crafted architecture note line 2\n"
            "<!-- MANUAL_NOTES_END -->\n\n"
            "## 4. Module Index (Directory -> Representative Files & Symbols)\n"
            "| Area | Files | Key Files & Symbols |\n"
            "|---|---:|---|\n"
            "| `(root)` | 1 | `app.py` (start) |\n"
        )
        _write(repo / "docs" / "CODEMAP.md", legacy_v1)
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "legacy v1")

        # Create a linked child worktree and run full upgrade flow inside it
        wt = self.base / "legacy-child-wt"
        _git(repo, "worktree", "add", "-q", "-b", "feat/upgrade", str(wt))

        # 1. --doctor detects legacy-v1
        doc_before = json.loads(
            subprocess.run([sys.executable, "-B", str(CODEMAP), str(wt), "--doctor", "--json"],
                           capture_output=True, text=True, check=True).stdout
        )
        self.assertEqual(doc_before["state"], "legacy-v1")
        self.assertEqual(doc_before["wiring"]["agents_md"], "missing-codemap-rule")

        # 2. --upgrade --dry-run shows diff and writes ZERO bytes
        orig_map_bytes = (wt / "docs" / "CODEMAP.md").read_bytes()
        orig_agents_bytes = (wt / "AGENTS.md").read_bytes()
        dry = subprocess.run(
            [sys.executable, "-B", str(CODEMAP), str(wt), "--upgrade", "--dry-run", "--with-agents"],
            capture_output=True, text=True, check=True,
        )
        self.assertIn("CODEMAP_META schema=2", dry.stdout)
        self.assertIn("b/AGENTS.md", dry.stdout)
        self.assertEqual((wt / "docs" / "CODEMAP.md").read_bytes(), orig_map_bytes)
        self.assertEqual((wt / "AGENTS.md").read_bytes(), orig_agents_bytes)

        # 3. Real --upgrade --with-agents backs up strictly under <gitdir>/codemap-backups/...
        up = subprocess.run(
            [sys.executable, "-B", str(CODEMAP), str(wt), "--upgrade", "--with-agents"],
            capture_output=True, text=True, check=True,
        )
        gitdir = Path(_git(wt, "rev-parse", "--git-dir").stdout.strip())
        if not gitdir.is_absolute():
            gitdir = (wt / gitdir).resolve()
        self.assertIn(str(gitdir / "codemap-backups"), up.stdout)

        # Zero .bak files in working tree!
        status = _git(wt, "status", "--porcelain").stdout
        self.assertNotIn(".bak", status)
        self.assertNotIn("codemap-backups", status)

        # Preserves MANUAL_NOTES byte-for-byte & custom AGENTS.md rules 100%
        new_map = (wt / "docs" / "CODEMAP.md").read_text(encoding="utf-8")
        self.assertIn("- Hand-crafted architecture note line 1\n- Hand-crafted architecture note line 2", new_map)
        self.assertIn("CODEMAP_META schema=2", new_map)
        new_agents = (wt / "AGENTS.md").read_text(encoding="utf-8")
        self.assertTrue(new_agents.startswith(custom_agents))
        self.assertIn("f-codemap . --check", new_agents)

        # 4. Idempotent re-run: 0 diff, exit 0
        self.assertEqual(
            subprocess.run([sys.executable, "-B", str(CODEMAP), str(wt), "--check"],
                           capture_output=True, check=False).returncode, 0
        )
        doc_after = json.loads(
            subprocess.run([sys.executable, "-B", str(CODEMAP), str(wt), "--doctor", "--json"],
                           capture_output=True, text=True, check=True).stdout
        )
        self.assertTrue(doc_after["ok"])
        self.assertEqual(doc_after["state"], "v2-fresh")
        self.assertEqual(doc_after["wiring"]["agents_md"], "configured")
        up2 = subprocess.run(
            [sys.executable, "-B", str(CODEMAP), str(wt), "--upgrade", "--with-agents"],
            capture_output=True, text=True, check=True,
        )
        self.assertIn("0 diff", up2.stdout)

        # 5. Printed restore commands reverse cleanly byte-for-byte
        restore_lines = [ln.removeprefix("Restore: ").strip() for ln in up.stdout.splitlines() if ln.startswith("Restore: ")]
        self.assertEqual(len(restore_lines), 2)
        for cmd in restore_lines:
            subprocess.run(shlex.split(cmd), check=True)
        self.assertEqual((wt / "docs" / "CODEMAP.md").read_bytes(), orig_map_bytes)
        self.assertEqual((wt / "AGENTS.md").read_bytes(), orig_agents_bytes)

        # 6. Non-git directory upgrade backs up to XDG_STATE_HOME/f-team/codemap-backups/...
        plain = self.base / "plain-dir"
        plain.mkdir()
        _write(plain / "main.py", "def hi():\n    pass\n")
        _write(plain / "docs" / "CODEMAP.md", legacy_v1.replace("legacy-proj", "plain-dir"))
        up_plain = subprocess.run(
            [sys.executable, "-B", str(CODEMAP), str(plain), "--upgrade"],
            env=self.env, capture_output=True, text=True, check=True,
        )
        self.assertIn(str(self.home / ".local" / "state" / "f-team" / "codemap-backups"), up_plain.stdout)

    def test_new_project_auto_and_godot_and_verify_repo(self) -> None:
        ws = self.base / "ws"
        active = self.base / "active"
        env = dict(self.env, FTEAM_ACTIVE_DIR=str(active), FTEAM_CONFIG=str(self.base / "none.env"))

        for stack in ("auto", "godot"):
            slug = f"demo-{stack}"
            proc = subprocess.run(
                ["bash", str(NEW_PROJECT), slug, "--root", str(ws), "--stack", stack],
                env=env, capture_output=True, text=True, check=True,
            )
            self.assertIn("--allow-empty", proc.stdout)
            proj = ws / slug
            self.assertTrue((proj / "docs" / "CODEMAP.md").is_file())
            self.assertIn("CODEMAP_META schema=2", (proj / "docs" / "CODEMAP.md").read_text(encoding="utf-8"))
            self.assertIn("f-codemap . --check", (proj / "AGENTS.md").read_text(encoding="utf-8"))
            self.assertTrue((proj / ".git" / "hooks" / "pre-commit").is_symlink())
            # Verified empty scaffold passes with --allow-empty and fails closed without it
            self.assertEqual(
                subprocess.run([sys.executable, "-B", str(CODEMAP), str(proj), "--check", "--allow-empty"],
                               capture_output=True, check=False).returncode, 0
            )
            self.assertEqual(
                subprocess.run([sys.executable, "-B", str(CODEMAP), str(proj), "--check"],
                               capture_output=True, check=False).returncode, 1
            )

        # f-verify --repo read-only check on fresh repo vs missing-codemap repo
        repo_ok = self.base / "verify-ok"
        repo_ok.mkdir()
        _git(repo_ok, "init", "-q", "-b", "main")
        _write(repo_ok / "main.py", "def ok():\n    return 1\n")
        subprocess.run([sys.executable, "-B", str(CODEMAP), str(repo_ok), "--write"], check=True, capture_output=True)
        v_ok = json.loads(
            subprocess.run([sys.executable, "-B", str(VERIFY), "--prefix", str(self.home / ".local"),
                            "--repo", str(repo_ok), "--json"], env=self.env, capture_output=True, text=True, check=False).stdout
        )
        by_id = {c["id"]: c for c in v_ok["checks"]}
        self.assertEqual(by_id["repo_codemap"]["status"], "PASS")

        (repo_ok / "docs" / "CODEMAP.md").unlink()
        v_warn = json.loads(
            subprocess.run([sys.executable, "-B", str(VERIFY), "--prefix", str(self.home / ".local"),
                            "--repo", str(repo_ok), "--json"], env=self.env, capture_output=True, text=True, check=False).stdout
        )
        by_id_warn = {c["id"]: c for c in v_warn["checks"]}
        self.assertEqual(by_id_warn["repo_codemap"]["status"], "WARN")
        self.assertIn("missing", by_id_warn["repo_codemap"]["detail"])

    def test_hook_lifecycle_session_start_o1_single_file_read(self) -> None:
        # Load f-hook-lifecycle directly to assert ZERO subprocess calls & <5ms latency
        lc = load_script("f_hook_lifecycle_codemap_test", LIFECYCLE)
        repo = self.base / "o1-repo"
        (repo / ".git").mkdir(parents=True)

        with mock.patch.object(lc.subprocess, "run", side_effect=AssertionError("session-start MUST NOT call subprocess")):
            # 1. missing
            h_missing = lc.codemap_session_hint(str(repo))
            self.assertIn("missing", h_missing)

            # 2. legacy-v1
            _write(repo / "docs" / "CODEMAP.md", "# o1-repo\n<!-- MANUAL_NOTES_START -->\n<!-- MANUAL_NOTES_END -->\n")
            h_v1 = lc.codemap_session_hint(str(repo))
            self.assertIn("legacy-v1", h_v1)

            # 3. v2 + measure latency (<5ms)
            _write(
                repo / "docs" / "CODEMAP.md",
                "# o1-repo — Architecture & Helper Map (CODEMAP)\n"
                "<!-- CODEMAP_META schema=2 source_count=89 parsed_count=88 fallback_count=1 "
                "excluded_count=10 uncovered_count=0 tree_sha256=0123456789abcdef langs=gd,py -->\n",
            )
            t0 = time.perf_counter()
            h_v2 = lc.codemap_session_hint(str(repo))
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            self.assertIn("v2 (89 sources, langs=gd,py)", h_v2)
            self.assertIn("f-codemap . --check", h_v2)
            self.assertLess(elapsed_ms, 5.0, f"O(1) read took {elapsed_ms:.2f}ms (expected <5ms)")

        # End-to-end CLI invocation check
        proc = subprocess.run(
            [sys.executable, "-B", str(LIFECYCLE), "--runtime", "claude", "--event", "session-start"],
            input=json.dumps({"cwd": str(repo), "session_id": "s-o1"}),
            env=self.env, capture_output=True, text=True, check=True,
        )
        ctx = json.loads(proc.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("v2 (89 sources, langs=gd,py)", ctx)


if __name__ == "__main__":
    unittest.main()
