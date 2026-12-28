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
import shutil
import stat
import subprocess
import sys
import tempfile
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
        # Generate a real v2 map, then expand MANUAL_NOTES past 160 lines:
        # auto_sha256 remains valid (guard_state == ok), and over-budget refuses truncation byte-for-byte.
        subprocess.run([sys.executable, "-B", str(CODEMAP), str(self.repo), "--write"], check=True, capture_output=True)
        valid_text = self.cmap.read_text(encoding="utf-8")
        long_notes = "\n".join(f"- Architecture rule {i}" for i in range(1, 165))
        s = valid_text.index("<!-- MANUAL_NOTES_START -->")
        e = valid_text.index("<!-- MANUAL_NOTES_END -->") + len("<!-- MANUAL_NOTES_END -->")
        body = (
            valid_text[:s]
            + "<!-- MANUAL_NOTES_START -->\n"
            + f"{long_notes}\n"
            + "<!-- MANUAL_NOTES_END -->"
            + valid_text[e:]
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

    def test_h1_strict_outside_grammar_and_decoy_meta_inside_manual_notes(self) -> None:
        # Generate a genuine v2 map with Entrypoints + Module Index
        subprocess.run([sys.executable, "-B", str(CODEMAP), str(self.repo), "--write"], check=True, capture_output=True)
        valid_text = self.cmap.read_text(encoding="utf-8")
        meta_line = valid_text.splitlines()[-1]
        self.assertTrue(meta_line.startswith("<!-- CODEMAP_META schema=2"))

        # 1. Trailing prose added to Entrypoints line
        ep_tampered = valid_text.replace("- `app.py`", "- `app.py` — custom entrypoint note")
        self.assert_refused_byte_identical(ep_tampered, "project-managed")

        # 2. Hand-written row inserted into Module Index
        idx_tampered = valid_text.replace(
            "|---|---:|---|\n",
            "|---|---:|---|\n| Team | Keep this hand-written row | Always |\n",
        )
        self.assert_refused_byte_identical(idx_tampered, "project-managed")

        # 3. Customized Purpose line
        purpose_tampered = valid_text.replace(
            "> **Purpose**: Read this map before editing to locate modules and reusable helpers in one pass.",
            "> **Purpose**: Custom team architecture handbook.",
        )
        self.assert_refused_byte_identical(purpose_tampered, "project-managed")

        # 3b. Round 2 H1: Similar-looking hand-written notes in Module Index & Coverage MUST be rejected
        second_paren = valid_text.replace("`app.py` (run)", "`app.py` (run) (owner review required)")
        self.assert_refused_byte_identical(second_paren, "project-managed")

        prose_in_paren = valid_text.replace(
            "|---|---:|---|\n",
            "|---|---:|---|\n| `Team` | 1 | `app.py` (Do not remove this manual note) |\n",
        )
        self.assert_refused_byte_identical(prose_in_paren, "project-managed")

        cov_prose = valid_text.replace("0 excluded,", "0 excluded [Keep this local note],")
        self.assert_refused_byte_identical(cov_prose, "project-managed")

        # 4. Decoy CODEMAP_META inside MANUAL_NOTES of a legacy v1 map MUST be legacy-v1, NEVER v2-fresh
        legacy_v1_decoy = (
            "# guard-repo — Architecture & Helper Map (CODEMAP)\n\n"
            "> **Purpose**: Read this map before editing to locate modules and reusable helpers in one pass.\n"
            "> **Refresh**: `f-codemap . --write` (run only when adding/moving modules or helpers; strict <=160 lines).\n\n"
            "## 1. Manual Architecture Notes\n"
            "<!-- MANUAL_NOTES_START -->\n"
            f"{meta_line}\n"
            "<!-- MANUAL_NOTES_END -->\n\n"
            "## 4. Module Index (Directory -> Representative Files & Symbols)\n"
            "| Area | Files | Key Files & Symbols |\n"
            "|---|---:|---|\n"
            "| `(root)` | 1 | `app.py` (run) |\n"
        )
        _write(self.cmap, legacy_v1_decoy)
        chk = subprocess.run(
            [sys.executable, "-B", str(CODEMAP), str(self.repo), "--check", "--json"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(chk.returncode, 1)
        self.assertEqual(json.loads(chk.stdout)["state"], "legacy-v1")

        # 5. Stripping CODEMAP_META or auto_sha256 from a v2 map MUST fail closed (project-managed, bytes preserved)
        no_footer_v2 = "\n".join(valid_text.splitlines()[:-1]) + "\n"
        self.assert_refused_byte_identical(no_footer_v2, "project-managed")
        no_auto_sha = valid_text.replace(" auto_sha256=", " removed_sha=")
        self.assert_refused_byte_identical(no_auto_sha, "project-managed")

    def test_h2_preserves_crlf_and_raw_non_utf8_bytes_in_manual_notes_and_agents(self) -> None:
        subprocess.run([sys.executable, "-B", str(CODEMAP), str(self.repo), "--write"], check=True, capture_output=True)
        base_bytes = self.cmap.read_bytes()
        s_pos = base_bytes.index(b"<!-- MANUAL_NOTES_START -->")
        e_pos = base_bytes.index(b"<!-- MANUAL_NOTES_END -->") + len(b"<!-- MANUAL_NOTES_END -->")

        # 1. CRLF manual block + raw non-UTF-8 bytes survive --write and --upgrade verbatim
        crlf_raw_block = (
            b"<!-- MANUAL_NOTES_START -->\r\n"
            b"- CRLF line 1\r\n"
            b"- raw bytes \x80\xff kept\r\n"
            b"<!-- MANUAL_NOTES_END -->"
        )
        self.cmap.write_bytes(base_bytes[:s_pos] + crlf_raw_block + base_bytes[e_pos:])
        _write(self.repo / "extra.py", "def added():\n    return 2\n")

        for mode in (["--write"], ["--upgrade"]):
            res = subprocess.run(
                [sys.executable, "-B", str(CODEMAP), str(self.repo), *mode],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(res.returncode, 0, f"{mode}: {res.stderr}")
            updated = self.cmap.read_bytes()
            self.assertIn(crlf_raw_block, updated, f"{mode} altered CRLF or raw non-UTF-8 bytes in MANUAL_NOTES")
        self.assertEqual(
            subprocess.run([sys.executable, "-B", str(CODEMAP), str(self.repo), "--check"],
                           capture_output=True, check=False).returncode,
            0,
        )

        # 2. Existing CRLF AGENTS.md keeps exact original prefix bytes on --upgrade --with-agents
        crlf_agents = b"# guard-repo\r\n\r\n- Keep pure.\r\n"
        (self.repo / "AGENTS.md").write_bytes(crlf_agents)
        up = subprocess.run(
            [sys.executable, "-B", str(CODEMAP), str(self.repo), "--upgrade", "--with-agents"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(up.returncode, 0, up.stderr)
        new_agents = (self.repo / "AGENTS.md").read_bytes()
        self.assertTrue(new_agents.startswith(crlf_agents), "AGENTS.md original CRLF prefix must stay byte-identical")

        # 3. Non-UTF-8 bytes outside MANUAL_NOTES fail closed without touching file
        bad_outside = b"# bad \xff title\n" + base_bytes
        self.cmap.write_bytes(bad_outside)
        r_bad = subprocess.run(
            [sys.executable, "-B", str(CODEMAP), str(self.repo), "--write"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(r_bad.returncode, 1)
        self.assertEqual(self.cmap.read_bytes(), bad_outside)

    def test_h3_refuses_symlinks_on_codemap_parent_and_agents(self) -> None:
        # 1. Symlink docs/CODEMAP.md -> codemap/index.md (holding valid map) must NOT overwrite sub-map
        subprocess.run([sys.executable, "-B", str(CODEMAP), str(self.repo), "--write"], check=True, capture_output=True)
        submap = self.repo / "docs" / "codemap" / "index.md"
        submap.parent.mkdir(parents=True, exist_ok=True)
        submap.write_bytes(self.cmap.read_bytes())
        sub_orig = submap.read_bytes()
        self.cmap.unlink()
        self.cmap.symlink_to(Path("codemap") / "index.md")
        _write(self.repo / "second.py", "def two():\n    return 2\n")

        for mode in (["--write"], ["--upgrade"], ["--check", "--json"]):
            proc = subprocess.run(
                [sys.executable, "-B", str(CODEMAP), str(self.repo), *mode],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc.returncode, 1, f"{mode} must refuse symlink target")
            self.assertEqual(submap.read_bytes(), sub_orig, f"{mode} mutated protected sub-map via symlink!")

        # 2. Symlink AGENTS.md -> external file must fail closed on --upgrade --with-agents
        self.cmap.unlink()
        subprocess.run([sys.executable, "-B", str(CODEMAP), str(self.repo), "--write"], check=True, capture_output=True)
        outside = self.repo.parent / "outside-agents.md"
        outside.write_bytes(b"# Outside file\n")
        (self.repo / "AGENTS.md").symlink_to(outside)
        up = subprocess.run(
            [sys.executable, "-B", str(CODEMAP), str(self.repo), "--upgrade", "--with-agents"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(up.returncode, 1)
        self.assertEqual(outside.read_bytes(), b"# Outside file\n")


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

    def test_h4_pre_commit_verifies_exact_git_index_and_h5_large_godot_and_missing_tool(self) -> None:
        # 1. git rm --cached (file stays on disk!) MUST block commit
        _git(self.repo, "rm", "--cached", "-q", "proto/a.gd")
        r_cached_rm = _git(self.repo, "commit", "-m", "cached rm without codemap", env=self.env, check=False)
        self.assertNotEqual(r_cached_rm.returncode, 0, "git rm --cached must NOT pass with stale map")
        self.assertIn("[codemap]", r_cached_rm.stderr)
        _git(self.repo, "reset", "-q", "HEAD", "--", "proto/a.gd")

        # 2. Stage new.gd, delete from disk (still in index!) -> MUST block commit
        _write(self.repo / "proto" / "ghost.gd", "class_name Ghost\nextends Node\n")
        _git(self.repo, "add", "proto/ghost.gd")
        (self.repo / "proto" / "ghost.gd").unlink()
        r_ghost = _git(self.repo, "commit", "-m", "staged-only ghost.gd", env=self.env, check=False)
        self.assertNotEqual(r_ghost.returncode, 0, "staged file deleted on disk must still be checked in index")
        _git(self.repo, "reset", "-q", "HEAD", "--", "proto/ghost.gd")

        # 3. Stage real.gd + matching CODEMAP, then leave unrelated untracked .gd on disk -> MUST PASS
        _write(self.repo / "proto" / "real.gd", "class_name Real\nextends Node\n")
        subprocess.run([sys.executable, "-B", str(CODEMAP), str(self.repo), "--write"], check=True, capture_output=True)
        _git(self.repo, "add", "proto/real.gd", "docs/CODEMAP.md")
        _write(self.repo / "proto" / "unrelated.gd", "class_name Unrelated\nextends Node\n")
        r_with_untracked = _git(self.repo, "commit", "-m", "stage real+map with unrelated untracked", env=self.env, check=False)
        self.assertEqual(r_with_untracked.returncode, 0, r_with_untracked.stderr)

        # 4. Bake untracked unrelated.gd into docs/CODEMAP.md and stage ONLY docs/CODEMAP.md -> MUST BLOCK (stale vs index)
        subprocess.run([sys.executable, "-B", str(CODEMAP), str(self.repo), "--write"], check=True, capture_output=True)
        _git(self.repo, "add", "docs/CODEMAP.md")
        r_polluted = _git(self.repo, "commit", "-m", "map includes unstaged unrelated.gd", env=self.env, check=False)
        self.assertNotEqual(r_polluted.returncode, 0, "map reflecting unstaged file must fail --staged check")
        (self.repo / "proto" / "unrelated.gd").unlink()
        _git(self.repo, "checkout", "-q", "HEAD", "--", "docs/CODEMAP.md")

        # 5. Ignored untracked docs/CODEMAP.md -> MUST BLOCK (missing-from-index)
        _git(self.repo, "rm", "--cached", "-q", "docs/CODEMAP.md")
        _write(self.repo / ".gitignore", "docs/CODEMAP.md\n")
        _git(self.repo, "add", ".gitignore")
        r_ignored = _git(self.repo, "commit", "-m", "ignore codemap", env=self.env, check=False)
        self.assertNotEqual(r_ignored.returncode, 0, "ignored docs/CODEMAP.md absent from index must block")
        self.assertIn("missing-from-index", r_ignored.stderr)
        _git(self.repo, "reset", "-q", "HEAD")
        (self.repo / ".gitignore").unlink()
        _git(self.repo, "checkout", "-q", "HEAD", "--", "docs/CODEMAP.md")

        # 6. Repo with .codemap.json staging ONLY an excluded file must NOT falsely trigger CODEMAP failure
        _write(self.repo / ".codemap.json", json.dumps({"max_lines": 160}))
        _git(self.repo, "add", ".codemap.json")
        self.assertEqual(_git(self.repo, "commit", "-m", "add codemap json", env=self.env, check=False).returncode, 0)
        # Actually corrupt docs/CODEMAP.md on disk (unstaged) and stage ONLY an excluded .txt file -> should NOT trigger
        saved_map = (self.repo / "docs" / "CODEMAP.md").read_bytes()
        _write(self.repo / "docs" / "CODEMAP.md", "broken unstaged disk map\n")
        _write(self.repo / "notes.txt", "plain excluded note\n")
        _git(self.repo, "add", "notes.txt")
        self.assertEqual(_git(self.repo, "commit", "-m", "excluded txt only", env=self.env, check=False).returncode, 0)
        (self.repo / "docs" / "CODEMAP.md").write_bytes(saved_map)

        # 6b. Round 2 H4: diff.renames=copies (copied source file) AND filename containing LF MUST both block stale map!
        _git(self.repo, "config", "diff.renames", "copies")
        (self.repo / "proto" / "b_copy.gd").write_bytes((self.repo / "proto" / "b.gd").read_bytes())
        _write(self.repo / "proto" / "b.gd", "class_name Beta\nextends Node\nfunc go():\n\treturn 2\n")
        _git(self.repo, "add", "proto/b.gd", "proto/b_copy.gd")
        r_copy = _git(self.repo, "commit", "-m", "copied source under diff.renames=copies", env=self.env, check=False)
        self.assertNotEqual(r_copy.returncode, 0, "copied source file under diff.renames=copies must trigger CODEMAP check")
        _git(self.repo, "reset", "-q", "HEAD")
        (self.repo / "proto" / "b_copy.gd").unlink()
        _git(self.repo, "checkout", "-q", "HEAD", "--", "proto/b.gd")
        _git(self.repo, "config", "--unset", "diff.renames")

        lf_file = self.repo / "proto" / "z\nnew.gd"
        _write(lf_file, "class_name LfScript\nextends Node\n")
        _git(self.repo, "add", "proto/z\nnew.gd")
        r_lf_stale = _git(self.repo, "commit", "-m", "lf filename without map update", env=self.env, check=False)
        self.assertNotEqual(r_lf_stale.returncode, 0, "LF filename must NEVER be silently skipped as submodule")
        # Refreshing map with LF filename escapes control chars cleanly and passes round-trip + staged check
        self.assertEqual(
            subprocess.run([sys.executable, "-B", str(CODEMAP), str(self.repo), "--write"], capture_output=True, check=False).returncode,
            0,
        )
        _git(self.repo, "add", "docs/CODEMAP.md")
        self.assertEqual(_git(self.repo, "commit", "-m", "lf filename with updated map", env=self.env, check=False).returncode, 0)

        # 7. H5: Large Godot-only repo (1,031 .gd files, >120KB actual ls-files output) without CODEMAP MUST FAIL f-check (no SIGPIPE!)
        big_repo = self.base / "big-godot-1031"
        big_repo.mkdir()
        _git(big_repo, "init", "-q", "-b", "main")
        _write(big_repo / "project.godot", '[application]\nrun/main_scene="res://main.tscn"\n')
        _write(big_repo / "main.tscn", '[node name="Root" type="Node2D"]\n')
        for i in range(1031):
            _write(
                big_repo / "modules" / "gameplay_domain_area" / f"category_segment_long_dir_{i // 50:02d}" / f"subsystem_component_long_script_module_name_{i:04d}_gameplay_handler.gd",
                "extends Node\n",
            )
        _git(big_repo, "add", "-A")
        _git(big_repo, "commit", "-q", "-m", "1031 gd files")
        ls_out = _git(big_repo, "ls-files", "--cached").stdout.encode("utf-8")
        self.assertGreater(len(ls_out), 120_000, f"expected >120KB ls-files output, got {len(ls_out)}")
        big_fail = subprocess.run(["bash", str(F_CHECK), str(big_repo)], env=self.env, capture_output=True, text=True, check=False)
        self.assertNotEqual(big_fail.returncode, 0, "1,031-file Godot repo missing CODEMAP must NEVER false-green on f-check!")
        subprocess.run([sys.executable, "-B", str(CODEMAP), str(big_repo), "--write"], check=True, capture_output=True)
        big_pass = subprocess.run(["bash", str(F_CHECK), str(big_repo)], env=self.env, capture_output=True, text=True, check=False)
        self.assertEqual(big_pass.returncode, 0, big_pass.stdout + big_pass.stderr)

        # 8. M2: f-check with FTEAM_PREFLIGHT_CODEMAP_DONE=1 prints visible skip notice
        dedup_chk = subprocess.run(
            ["bash", str(F_CHECK), str(big_repo)],
            env=dict(self.env, FTEAM_PREFLIGHT_CODEMAP_DONE="1"),
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(dedup_chk.returncode, 0)
        self.assertIn("FTEAM_PREFLIGHT_CODEMAP_DONE=1", dedup_chk.stdout)

        # 9. H5: Missing OR bogus (exit 0 empty / invalid JSON) f-codemap MUST fail closed across all 3 gates
        partial = self.base / "partial-bin"
        partial.mkdir()
        for tool_name in ("f-check", "f-pre-commit", "f-ship-preflight"):
            dst_tool = partial / tool_name
            shutil.copy2(REPO_ROOT / "bin" / tool_name, dst_tool)
        (self.base / "VERSION").write_text((REPO_ROOT / "VERSION").read_text(encoding="utf-8"), encoding="utf-8")
        no_cm_env = clean_env(self.home)  # PATH has no f-codemap
        chk_missing = subprocess.run(["bash", str(partial / "f-check"), str(self.repo)], env=no_cm_env, capture_output=True, text=True, check=False)
        self.assertEqual(chk_missing.returncode, 1, "f-check must fail closed when f-codemap is missing")
        self.assertIn("f-codemap not found", chk_missing.stderr)

        pre_missing = subprocess.run(
            [sys.executable, "-B", str(partial / "f-ship-preflight"), "--local-only", "--skip-checks", "--repo", str(self.repo), "--json"],
            env=no_cm_env, capture_output=True, text=True, check=False,
        )
        self.assertEqual(pre_missing.returncode, 1, "f-ship-preflight must fail closed when f-codemap is missing")
        self.assertEqual(json.loads(pre_missing.stdout)["codemap"]["status"], "FAIL")

        # Hook without f-codemap must fail closed on staged source add
        (self.repo / ".git" / "hooks" / "pre-commit").unlink()
        (self.repo / ".git" / "hooks" / "pre-commit").symlink_to(partial / "f-pre-commit")
        _write(self.repo / "proto" / "need_tool.gd", "extends Node\n")
        _git(self.repo, "add", "proto/need_tool.gd")
        hook_missing = _git(self.repo, "commit", "-m", "missing f-codemap", env=no_cm_env, check=False)
        self.assertNotEqual(hook_missing.returncode, 0, "f-pre-commit must fail closed when f-codemap is missing")
        self.assertIn("f-codemap not found", hook_missing.stderr)

        # Bogus f-codemap exiting 0 with empty stdout or garbage text MUST fail closed in f-check & f-pre-commit
        for label, body in (("empty", "#!/bin/sh\nexit 0\n"), ("garbage", "#!/bin/sh\necho invalid result\nexit 0\n")):
            bogus_cm = partial / "f-codemap"
            bogus_cm.write_text(body, encoding="utf-8")
            bogus_cm.chmod(0o755)
            b_chk = subprocess.run(["bash", str(partial / "f-check"), str(self.repo)], env=no_cm_env, capture_output=True, text=True, check=False)
            self.assertEqual(b_chk.returncode, 1, f"f-check must reject {label} f-codemap exit-0 stub")
            b_hook = _git(self.repo, "commit", "-m", f"bogus {label}", env=no_cm_env, check=False)
            self.assertNotEqual(b_hook.returncode, 0, f"f-pre-commit must reject {label} f-codemap exit-0 stub")
        (partial / "f-codemap").unlink()
        (self.repo / ".git" / "hooks" / "pre-commit").unlink()
        (self.repo / ".git" / "hooks" / "pre-commit").symlink_to(PRE_COMMIT)

        # 10. H5: Failed git ls-files, git diff --cached, or git status --porcelain MUST fail closed (no || true swallowing!)
        real_git = shutil.which("git")
        bad_git_dir = self.base / "bad-git-bin"
        bad_git_dir.mkdir()
        shim = bad_git_dir / "git"
        shim.write_text(
            f'#!/bin/sh\ncase " $* " in *" ls-files "*) echo "fatal: broken index" >&2; exit 128 ;; esac\nexec "{real_git}" "$@"\n',
            encoding="utf-8",
        )
        shim.chmod(0o755)
        git_err = subprocess.run(
            [sys.executable, "-B", str(CODEMAP), str(self.repo), "--check", "--json"],
            env=clean_env(self.home, extra_path=bad_git_dir),
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(git_err.returncode, 1)
        self.assertEqual(json.loads(git_err.stdout)["state"], "git-error")

        # Direct pre-commit run on a valid staged commit with git diff --cached exiting 128 MUST exit 1 (not 0!)
        _git(self.repo, "reset", "-q", "HEAD", "--", "proto/need_tool.gd")
        (self.repo / "proto" / "need_tool.gd").unlink()
        _write(self.repo / "proto" / "status_err.gd", "extends Node\n")
        subprocess.run([sys.executable, "-B", str(CODEMAP), str(self.repo), "--write"], check=True, capture_output=True)
        _git(self.repo, "add", "proto/status_err.gd", "docs/CODEMAP.md")

        diff_fail_dir = self.base / "diff-fail-git"
        diff_fail_dir.mkdir()
        (diff_fail_dir / "git").write_text(
            f'#!/bin/sh\ncase " $* " in *" diff --cached "*) echo "fatal: diff fail" >&2; exit 128 ;; esac\nexec "{real_git}" "$@"\n',
            encoding="utf-8",
        )
        (diff_fail_dir / "git").chmod(0o755)
        hook_diff_err = subprocess.run(
            ["bash", str(PRE_COMMIT)], cwd=self.repo,
            env=clean_env(self.home, extra_path=diff_fail_dir),
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(hook_diff_err.returncode, 1, "f-pre-commit must NOT swallow git diff --cached exit 128")
        self.assertIn("git diff --cached failed", hook_diff_err.stderr)

        # Direct pre-commit run with git status --porcelain exiting 128 MUST exit 1
        status_fail_dir = self.base / "status-fail-git"
        status_fail_dir.mkdir()
        (status_fail_dir / "git").write_text(
            f'#!/bin/sh\ncase " $* " in *" status --porcelain "*) echo "fatal: status fail" >&2; exit 128 ;; esac\nexec "{real_git}" "$@"\n',
            encoding="utf-8",
        )
        (status_fail_dir / "git").chmod(0o755)
        hook_st_err = subprocess.run(
            ["bash", str(PRE_COMMIT)], cwd=self.repo,
            env=clean_env(self.home, extra_path=status_fail_dir),
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(hook_st_err.returncode, 1, "f-pre-commit must NOT swallow git status --porcelain exit 128")
        self.assertIn("git status --porcelain failed", hook_st_err.stderr)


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

        # 6. Non-git directory upgrade with XDG_STATE_HOME inside repo MUST keep backup out-of-tree (H6)
        plain = self.base / "plain-dir"
        plain.mkdir()
        _write(plain / "main.py", "def hi():\n    pass\n")
        _write(plain / "docs" / "CODEMAP.md", legacy_v1.replace("legacy-proj", "plain-dir"))
        in_tree_state = plain / ".state"
        up_plain = subprocess.run(
            [sys.executable, "-B", str(CODEMAP), str(plain), "--upgrade"],
            env=dict(self.env, XDG_STATE_HOME=str(in_tree_state)),
            capture_output=True, text=True, check=True,
        )
        self.assertFalse(in_tree_state.exists(), "backup must NEVER be written inside the repo working tree")
        self.assertIn("outside working tree", up_plain.stdout)

        # 7. H6: --upgrade --with-agents when AGENTS.md did NOT exist -> immediately idempotent + full rm restore
        no_agents_repo = self.base / "no-agents-legacy"
        no_agents_repo.mkdir()
        _git(no_agents_repo, "init", "-q", "-b", "main")
        _write(no_agents_repo / "app.py", "def run():\n    return 1\n")
        _write(no_agents_repo / "docs" / "CODEMAP.md", legacy_v1.replace("legacy-proj", "no-agents-legacy"))
        _git(no_agents_repo, "add", "-A")
        _git(no_agents_repo, "commit", "-q", "-m", "v1 without agents")
        wt2 = self.base / "no-agents-wt"
        _git(no_agents_repo, "worktree", "add", "-q", "-b", "feat/up2", str(wt2))

        up_first = subprocess.run(
            [sys.executable, "-B", str(CODEMAP), str(wt2), "--upgrade", "--with-agents"],
            capture_output=True, text=True, check=True,
        )
        self.assertTrue((wt2 / "AGENTS.md").is_file())
        self.assertEqual(
            subprocess.run([sys.executable, "-B", str(CODEMAP), str(wt2), "--check"], capture_output=True, check=False).returncode,
            0,
        )
        up_second = subprocess.run(
            [sys.executable, "-B", str(CODEMAP), str(wt2), "--upgrade", "--with-agents"],
            capture_output=True, text=True, check=True,
        )
        self.assertIn("0 diff", up_second.stdout, "second --upgrade --with-agents must be 0 diff immediately")
        restores = [ln.removeprefix("Restore: ").strip() for ln in up_first.stdout.splitlines() if ln.startswith("Restore: ")]
        self.assertTrue(any(cmd.startswith("rm -f -- ") and "AGENTS.md" in cmd for cmd in restores), restores)
        for cmd in restores:
            subprocess.run(shlex.split(cmd), check=True)
        self.assertFalse((wt2 / "AGENTS.md").exists(), "restore commands must remove newly created AGENTS.md")

        # 8. H6: --upgrade MUST fail closed before writing when uncovered_count > 0 (e.g. corrupt UTF-8 bad.py)
        _write_bytes(wt2 / "bad.py", b"\xff\xfe bad utf8")
        up_unc = subprocess.run(
            [sys.executable, "-B", str(CODEMAP), str(wt2), "--upgrade"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(up_unc.returncode, 1)
        self.assertIn("uncovered", up_unc.stderr)
        self.assertNotIn("CODEMAP_META schema=2", (wt2 / "docs" / "CODEMAP.md").read_text(encoding="utf-8"))
        (wt2 / "bad.py").unlink()

        # 9. Round 2 H6a: Symlinked .git/codemap-backups AND symlinked $XDG_STATE_HOME/f-team -> docs/codemap MUST NOT write into sub-map!
        sub_protected = wt2 / "docs" / "codemap"
        sub_protected.mkdir(parents=True, exist_ok=True)
        wt2_gitdir = Path(_git(wt2, "rev-parse", "--git-dir").stdout.strip())
        if not wt2_gitdir.is_absolute():
            wt2_gitdir = (wt2 / wt2_gitdir).resolve()
        b_link = wt2_gitdir / "codemap-backups"
        if b_link.exists():
            shutil.rmtree(b_link)
        b_link.symlink_to(sub_protected)
        up_sym_git = subprocess.run(
            [sys.executable, "-B", str(CODEMAP), str(wt2), "--upgrade"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(up_sym_git.returncode, 1, "symlinked .git/codemap-backups into docs/codemap must fail closed")
        self.assertEqual(list(sub_protected.iterdir()), [], "protected docs/codemap/ must remain empty")
        b_link.unlink()

        plain2 = self.base / "plain-symlink-state"
        plain2.mkdir()
        _write(plain2 / "main.py", "def ok():\n    return 1\n")
        _write(plain2 / "docs" / "CODEMAP.md", legacy_v1.replace("legacy-proj", "plain-symlink-state"))
        p2_sub = plain2 / "docs" / "codemap"
        p2_sub.mkdir(parents=True, exist_ok=True)
        ext_state = self.base / "ext-state"
        ext_state.mkdir()
        (ext_state / "f-team").symlink_to(p2_sub)
        up_sym_nongit = subprocess.run(
            [sys.executable, "-B", str(CODEMAP), str(plain2), "--upgrade"],
            env=dict(self.env, XDG_STATE_HOME=str(ext_state)),
            capture_output=True, text=True, check=True,
        )
        self.assertEqual(list(p2_sub.iterdir()), [], "symlinked XDG_STATE_HOME/f-team must NEVER write backup into docs/codemap/")
        self.assertIn("outside working tree", up_sym_nongit.stdout)

        # 10. Round 2 H6b: 0-source repo with HEAD, gitignored AGENTS.md idempotency, and AGENTS.md existing as directory
        zero_src = self.base / "zero-src-head"
        zero_src.mkdir()
        _git(zero_src, "init", "-q", "-b", "main")
        _write(zero_src / "README.md", "# Docs only\n")
        _write(zero_src / "docs" / "CODEMAP.md", legacy_v1.replace("legacy-proj", "zero-src-head"))
        _git(zero_src, "add", "-A")
        _git(zero_src, "commit", "-q", "-m", "readme + v1 only")
        up_zero = subprocess.run(
            [sys.executable, "-B", str(CODEMAP), str(zero_src), "--upgrade"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(up_zero.returncode, 1, "--upgrade on 0-source repo without --allow-empty must fail closed")
        self.assertIn("empty-source-tree", up_zero.stderr)

        ign_agents = self.base / "ignored-agents"
        ign_agents.mkdir()
        _git(ign_agents, "init", "-q", "-b", "main")
        _write(ign_agents / ".gitignore", "AGENTS.md\n")
        _write(ign_agents / "app.py", "def run():\n    return 1\n")
        _write(ign_agents / "docs" / "CODEMAP.md", legacy_v1.replace("legacy-proj", "ignored-agents"))
        _git(ign_agents, "add", "-A")
        _git(ign_agents, "commit", "-q", "-m", "init with gitignored AGENTS.md")
        subprocess.run(
            [sys.executable, "-B", str(CODEMAP), str(ign_agents), "--upgrade", "--with-agents"],
            capture_output=True, text=True, check=True,
        )
        up_ign_2 = subprocess.run(
            [sys.executable, "-B", str(CODEMAP), str(ign_agents), "--upgrade", "--with-agents"],
            capture_output=True, text=True, check=True,
        )
        self.assertIn("0 diff", up_ign_2.stdout, "gitignored newly created AGENTS.md must be 0 diff on 2nd run")

        dir_agents = self.base / "dir-agents"
        dir_agents.mkdir()
        _git(dir_agents, "init", "-q", "-b", "main")
        _write(dir_agents / "app.py", "def run():\n    return 1\n")
        _write(dir_agents / "docs" / "CODEMAP.md", legacy_v1.replace("legacy-proj", "dir-agents"))
        (dir_agents / "AGENTS.md").mkdir()
        orig_v1 = (dir_agents / "docs" / "CODEMAP.md").read_bytes()
        up_dir_agents = subprocess.run(
            [sys.executable, "-B", str(CODEMAP), str(dir_agents), "--upgrade", "--with-agents"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(up_dir_agents.returncode, 1, "existing AGENTS.md/ directory must fail before modifying CODEMAP.md")
        self.assertEqual((dir_agents / "docs" / "CODEMAP.md").read_bytes(), orig_v1)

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
            # H7: Initial staging of the fresh 0-source scaffold MUST succeed through f-pre-commit!
            _git(proj, "add", "-A")
            init_commit = _git(proj, "commit", "-m", "initial scaffold", env=self.env, check=False)
            self.assertEqual(init_commit.returncode, 0, init_commit.stderr)
            # Once first source file is added without updating CODEMAP, f-pre-commit immediately blocks
            _write(proj / "main.gd", "class_name Main\nextends Node2D\nfunc boot():\n\tpass\n")
            _git(proj, "add", "main.gd")
            blocked_first_src = _git(proj, "commit", "-m", "add main without codemap", env=self.env, check=False)
            self.assertNotEqual(blocked_first_src.returncode, 0)

        # H7 reverse test: existing repo with staged .gd deleted from disk -> re-running f-new-project must NOT overwrite as 0-source!
        rev_proj = ws / "existing-staged"
        rev_proj.mkdir(parents=True)
        _git(rev_proj, "init", "-q", "-b", "main")
        _write(rev_proj / "only.gd", "extends Node\n")
        _git(rev_proj, "add", "only.gd")
        (rev_proj / "only.gd").unlink()
        rev_run = subprocess.run(
            ["bash", str(NEW_PROJECT), "existing-staged", "--root", str(ws), "--stack", "godot"],
            env=env, capture_output=True, text=True, check=False,
        )
        self.assertNotEqual(rev_run.returncode, 0, "f-new-project must not --allow-empty an existing repo with staged source")
        self.assertTrue((rev_run.stdout + rev_run.stderr).strip(), "f-new-project failure must retain diagnostic output")

        # Round 2 H5: f-new-project in partial install WITHOUT f-codemap MUST fail closed (never claim CODEMAP created!)
        partial_np = self.base / "partial-np-bin"
        partial_np.mkdir()
        shutil.copy2(NEW_PROJECT, partial_np / "f-new-project")
        np_missing = subprocess.run(
            ["bash", str(partial_np / "f-new-project"), "missing-cm-proj", "--root", str(ws), "--stack", "godot"],
            env=dict(clean_env(self.home), FTEAM_ACTIVE_DIR=str(active), FTEAM_CONFIG=str(self.base / "none.env")),
            capture_output=True, text=True, check=False,
        )
        self.assertNotEqual(np_missing.returncode, 0, "f-new-project must fail when f-codemap is missing")
        self.assertIn("f-codemap not found", np_missing.stderr)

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

    def test_h8_fallback_visibility_in_large_dir_and_space_ext_roundtrip_and_l1_extends(self) -> None:
        repo = self.base / "h8-repo"
        repo.mkdir()
        _git(repo, "init", "-q", "-b", "main")
        for i in range(1, 59):
            _write(
                repo / "proto" / f"unit_{i:02d}.gd",
                f"class_name Unit{i:02d}\nextends CharacterBody2D\nfunc step_{i:02d}():\n\tpass\n",
            )
        # Unknown languages inside same 58-.gd proto/ dir (3+ files!) + file with space in extension
        _write(repo / "proto" / "alpha.zig", "pub fn alpha() void {}\n")
        _write(repo / "proto" / "beta.zig", "pub fn beta() void {}\n")
        _write(repo / "proto" / "motion.zig", "pub fn step() void {}\n")
        _write(repo / "notes" / "note.weird ext", "custom dsl content\n")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "h8 fixture")

        w = subprocess.run([sys.executable, "-B", str(CODEMAP), str(repo), "--write"], capture_output=True, text=True, check=False)
        self.assertEqual(w.returncode, 0, w.stderr)
        text = (repo / "docs" / "CODEMAP.md").read_text(encoding="utf-8")
        # H8: ALL 3 unknown-language files in proto/ + space-ext file MUST be visible in dedicated fallback section!
        self.assertIn("## 5. Unknown-Language Files (Filename Fallback)", text)
        self.assertIn("`proto/alpha.zig`", text)
        self.assertIn("`proto/beta.zig`", text)
        self.assertIn("`proto/motion.zig`", text)
        self.assertIn("`notes/note.weird ext`", text)
        self.assertIn("unknown:.weird%20ext", text)
        # L1: extends info preserved alongside class_name
        self.assertIn("extends:CharacterBody2D", text)
        # Round-trip --check passes cleanly
        chk = subprocess.run([sys.executable, "-B", str(CODEMAP), str(repo), "--check", "--json"], capture_output=True, text=True, check=False)
        self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)
        self.assertEqual(json.loads(chk.stdout)["state"], "v2-fresh")

    def test_hook_lifecycle_session_start_o1_tail_read_and_decoy_rejection(self) -> None:
        # M1 + L1: Deterministic O(1) verification (1 file open, <=8192 bytes read, 0 subprocesses) on >70KB valid map
        lc = load_script("f_hook_lifecycle_codemap_test", LIFECYCLE)
        repo = self.base / "o1-repo"
        (repo / ".git").mkdir(parents=True)

        with mock.patch.object(lc.subprocess, "run", side_effect=AssertionError("session-start MUST NOT call subprocess")):
            # 1. missing
            self.assertIn("missing", lc.codemap_session_hint(str(repo)))

            # 2. Decoy CODEMAP_META inside MANUAL_NOTES with no real footer -> MUST report legacy-v1
            _write(
                repo / "docs" / "CODEMAP.md",
                "# o1-repo\n<!-- MANUAL_NOTES_START -->\n"
                "<!-- CODEMAP_META schema=2 source_count=99 parsed_count=99 fallback_count=0 "
                "excluded_count=0 uncovered_count=0 tree_sha256=0123456789abcdef auto_sha256=fedcba9876543210 langs=py -->\n"
                "<!-- MANUAL_NOTES_END -->\n| `(root)` | 1 | `a.py` |\n",
            )
            self.assertIn("legacy-v1", lc.codemap_session_hint(str(repo)))

            # 3. >70 KB valid v2 map (with auto_sha256) -> single open, <=8192 bytes read, accurately reports v2!
            big_notes = "\n".join(f"- line {i}: " + ("x" * 600) for i in range(120))
            big_map = (
                "# o1-repo — Architecture & Helper Map (CODEMAP)\n"
                "<!-- MANUAL_NOTES_START -->\n"
                f"{big_notes}\n"
                "<!-- MANUAL_NOTES_END -->\n"
                "<!-- CODEMAP_META schema=2 source_count=89 parsed_count=88 fallback_count=1 "
                "excluded_count=10 uncovered_count=0 tree_sha256=0123456789abcdef auto_sha256=fedcba9876543210 langs=gd,py -->\n"
            )
            _write(repo / "docs" / "CODEMAP.md", big_map)
            self.assertGreater((repo / "docs" / "CODEMAP.md").stat().st_size, 70_000)

            opened_count = 0
            bytes_read = 0
            real_open = Path.open

            class CountingFile:
                def __init__(self, inner):
                    self._inner = inner

                def __enter__(self):
                    return self

                def __exit__(self, *exc):
                    return self._inner.__exit__(*exc)

                def seek(self, *a, **kw):
                    return self._inner.seek(*a, **kw)

                def tell(self):
                    return self._inner.tell()

                def read(self, n=-1):
                    nonlocal bytes_read
                    chunk = self._inner.read(n)
                    bytes_read += len(chunk)
                    return chunk

            def spy_open(self_path, *a, **kw):
                nonlocal opened_count
                opened_count += 1
                return CountingFile(real_open(self_path, *a, **kw))

            with mock.patch.object(Path, "open", spy_open):
                h_v2 = lc.codemap_session_hint(str(repo))

            self.assertIn("v2 (89 sources, langs=gd,py)", h_v2)
            self.assertIn("f-codemap . --check", h_v2)
            self.assertEqual(opened_count, 1, "must open exactly 1 file")
            self.assertLessEqual(bytes_read, 8192, f"must read <=8192 tail bytes, read {bytes_read}")

        # End-to-end CLI invocation check
        proc = subprocess.run(
            [sys.executable, "-B", str(LIFECYCLE), "--runtime", "claude", "--event", "session-start"],
            input=json.dumps({"cwd": str(repo), "session_id": "s-o1"}),
            env=self.env, capture_output=True, text=True, check=True,
        )
        ctx = json.loads(proc.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("v2 (89 sources, langs=gd,py)", ctx)

    def test_round3_h1_unicode_godot_spaced_legacy_and_tilde_ext(self) -> None:
        # H1b: Godot scenes/presets with spaces, parentheses, apostrophes, Unicode + Python combining marks + app.py~
        repo = self.base / "r3-h1-repo"
        repo.mkdir()
        _git(repo, "init", "-q", "-b", "main")
        _write(repo / "project.godot", '[application]\nrun/main_scene="res://Main Menu (2).tscn"\n')
        _write(repo / "Main Menu (2).tscn", '[gd_scene format=3]\n[node name="Main" type="Node2D"]\n')
        _write(repo / "ui" / "start.tscn", '[gd_scene format=3]\n[node name="主選單" type="Control"]\n')
        _write(repo / "rooms" / "player_room.tscn", "[gd_scene format=3]\n[node name=\"Player's Room\" type=\"Control\"]\n")
        _write(repo / "export_presets.cfg", '[preset.0]\nname="Windows (Debug) x64"\n')
        _write(repo / "lib" / "tool.py", "def खोज():\n    return 1\n\ndef 查詢():\n    return 2\n")
        _write(repo / "app.py", "def start():\n    return 0\n")
        _write(repo / "app.py~", "# editor backup\n")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "unicode, combining marks, spaced/quoted godot, tilde backup")

        w = subprocess.run([sys.executable, "-B", str(CODEMAP), str(repo), "--write"], capture_output=True, text=True, check=False)
        self.assertEqual(w.returncode, 0, w.stderr)
        text = (repo / "docs" / "CODEMAP.md").read_text(encoding="utf-8")
        self.assertIn("main:Main Menu (2).tscn", text)
        self.assertIn("root:主選單(Control)", text)
        self.assertIn("root:Player's Room(Control)", text)
        self.assertIn("preset:Windows (Debug) x64", text)
        self.assertIn("`lib/tool.py` | `खोज, 查詢`", text)
        self.assertIn("unknown:.py%7E", text)
        self.assertIn("`app.py~`", text)
        self.assertIn("auto_sha256=", text)
        chk = subprocess.run([sys.executable, "-B", str(CODEMAP), str(repo), "--check", "--json"], capture_output=True, text=True, check=False)
        self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)
        self.assertEqual(json.loads(chk.stdout)["state"], "v2-fresh")

        # Editing freely INSIDE MANUAL_NOTES MUST keep auto_sha256 valid and pass --check!
        edited_manual = text.replace(
            "<!-- MANUAL_NOTES_END -->",
            "- Freeform user note: 請勿刪除此備註! (owner review required)\n<!-- MANUAL_NOTES_END -->",
        )
        _write(repo / "docs" / "CODEMAP.md", edited_manual)
        chk_manual = subprocess.run([sys.executable, "-B", str(CODEMAP), str(repo), "--check", "--json"], capture_output=True, text=True, check=False)
        self.assertEqual(chk_manual.returncode, 0, chk_manual.stdout + chk_manual.stderr)
        self.assertEqual(json.loads(chk_manual.stdout)["state"], "v2-fresh")

        # H1a: ANY tamper outside MANUAL_NOTES (including inside CODEMAP_META or trailing EOF bytes!) MUST fail closed
        tamper_cases = [
            ("scene-tail-note", edited_manual.replace("main:Main Menu (2).tscn", "main:Main Menu (2).tscn owner review required")),
            ("py-main-prefix-note", edited_manual.replace("`app.py` (start)", "`app.py` (start, main:owner review required)")),
            ("shared-zh-bang", edited_manual.replace("`खोज, 查詢`", "`खोज, 查詢, 請勿刪除此備註!`")),
            ("index-team-zh-bang", edited_manual.replace("|---|---:|---|\n", "|---|---:|---|\n| `Team` | 1 | `app.py` (請勿刪除此備註!) |\n", 1)),
            ("coverage-bracket-note", edited_manual.replace("0 excluded,", "0 excluded [Keep this local note],")),
            ("meta-langs-zh-bang", edited_manual.replace(" -->\n", ",請勿刪除此備註! -->\n")),
            ("meta-parsed-count-tamper", edited_manual.replace("parsed_count=7", "parsed_count=9")),
            ("meta-trailing-space", edited_manual.replace(" -->\n", " --> \n")),
            ("meta-trailing-newline", edited_manual + "\n"),
        ]
        for label, tampered in tamper_cases:
            with self.subTest(h1a_tamper=label):
                _write(repo / "docs" / "CODEMAP.md", tampered)
                orig_bytes = (repo / "docs" / "CODEMAP.md").read_bytes()
                for args in (["--check", "--json"], ["--write"], ["--upgrade"]):
                    proc = subprocess.run(
                        [sys.executable, "-B", str(CODEMAP), str(repo), *args],
                        capture_output=True, text=True, check=False,
                    )
                    self.assertEqual(proc.returncode, 1, f"{label} ({args}) must fail closed")
                    self.assertEqual((repo / "docs" / "CODEMAP.md").read_bytes(), orig_bytes, f"{label} ({args}) mutated bytes!")
                    if args[0] == "--check":
                        self.assertEqual(json.loads(proc.stdout)["state"], "project-managed")

        # H1b: Genuine legacy v1 map with spaced Entrypoints + Unicode combining marks (खोज) + CJK (查詢) MUST upgrade cleanly
        legacy_v1_unicode = (
            "# r3-h1-repo — Architecture & Helper Map (CODEMAP)\n\n"
            "> **Purpose**: Read this map before editing to locate modules and reusable helpers in one pass.\n"
            "> **Refresh**: `f-codemap . --write` (run only when adding/moving modules or helpers; strict <=160 lines).\n\n"
            "## 1. Manual Architecture Notes\n"
            "<!-- MANUAL_NOTES_START -->\n"
            "- Keep this manual note\n"
            "<!-- MANUAL_NOTES_END -->\n\n"
            "## 2. Entrypoints\n"
            "- `install.sh`\n"
            "- `my stuff/app.py`\n\n"
            "## 3. Shared Modules & Reusable Helpers (Check Before Writing New Helpers)\n"
            "| Module | Exported Symbols |\n"
            "|---|---|\n"
            "| `lib/tool.py` | `खोज, 查詢` |\n\n"
            "## 4. Module Index (Directory -> Representative Files & Symbols)\n"
            "| Area | Files | Key Files & Symbols |\n"
            "|---|---:|---|\n"
            "| `lib` | 1 | `tool.py` (खोज, 查詢) |\n"
        )
        # H1a on legacy v1: Entrypoints prose, Shared Helpers prose, Index prose MUST fail closed byte-for-byte
        for v1_label, bad_v1 in (
            ("v1-ep-added-zh-bang", legacy_v1_unicode.replace("- `install.sh`\n", "- `install.sh`\n- `請勿刪除此備註!`\n")),
            ("v1-ep-inline-zh-bang", legacy_v1_unicode.replace("- `install.sh`\n", "- `install.sh 請勿刪除此備註!`\n")),
            ("v1-shared-zh-bang", legacy_v1_unicode.replace("`खोज, 查詢`", "`खोज, 請勿刪除此備註!`")),
            ("v1-index-zh-bang", legacy_v1_unicode.replace("| `lib` | 1 | `tool.py` (खोज, 查詢) |", "| `Team` | 1 | `app.py` (請勿刪除此備註!) |")),
        ):
            with self.subTest(h1a_v1=v1_label):
                _write(repo / "docs" / "CODEMAP.md", bad_v1)
                bad_v1_bytes = (repo / "docs" / "CODEMAP.md").read_bytes()
                for args in (["--check", "--json"], ["--write"], ["--upgrade"]):
                    rej = subprocess.run(
                        [sys.executable, "-B", str(CODEMAP), str(repo), *args],
                        capture_output=True, text=True, check=False,
                    )
                    self.assertEqual(rej.returncode, 1, f"{v1_label} ({args}) must fail closed")
                    self.assertEqual((repo / "docs" / "CODEMAP.md").read_bytes(), bad_v1_bytes)
                    if args[0] == "--check":
                        self.assertEqual(json.loads(rej.stdout)["state"], "project-managed")

        # Clean legacy v1 with combining-mark Unicode upgrades to v2 cleanly and preserves MANUAL_NOTES
        _write(repo / "docs" / "CODEMAP.md", legacy_v1_unicode)
        up_v1 = subprocess.run(
            [sys.executable, "-B", str(CODEMAP), str(repo), "--upgrade"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(up_v1.returncode, 0, up_v1.stderr)
        upgraded = (repo / "docs" / "CODEMAP.md").read_text(encoding="utf-8")
        self.assertIn("- Keep this manual note", upgraded)
        self.assertIn("auto_sha256=", upgraded)
        self.assertEqual(
            subprocess.run([sys.executable, "-B", str(CODEMAP), str(repo), "--check"], capture_output=True, check=False).returncode,
            0,
        )

    def test_round3_h5_preflight_rejects_staged_or_stale_stubs_and_new_project_zero_byte_stub(self) -> None:
        # 1. f-ship-preflight MUST reject exit-0 f-codemap stubs returning skipped-irrelevant/staged or stale
        repo = self.base / "r3-h5-preflight"
        repo.mkdir()
        _git(repo, "init", "-q", "-b", "main")
        _write(repo / "main.gd", "extends Node\nfunc ready():\n\tpass\n")
        subprocess.run([sys.executable, "-B", str(CODEMAP), str(repo), "--write"], check=True, capture_output=True)
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "initial")
        _git(repo, "checkout", "-q", "-b", "feat/r3-h5")
        _write(repo / "new.gd", "extends Node\n")

        stub_path = repo / "bin" / "f-codemap"
        for payload in (
            '{"ok": true, "state": "skipped-irrelevant", "staged": true}',
            '{"ok": true, "state": "stale"}',
        ):
            count_log = self.base / f"stub_count_{abs(hash(payload))}.log"
            _write(
                stub_path,
                "#!/usr/bin/env python3\n"
                "import os\n"
                "with open(os.environ['STUB_LOG'], 'a', encoding='utf-8') as fh:\n"
                "    fh.write('1\\n')\n"
                f"print({payload!r})\n",
            )
            stub_path.chmod(0o755)
            pf = subprocess.run(
                [sys.executable, "-B", str(PREFLIGHT), "--repo", str(repo), "--local-only", "--base", "main", "--json"],
                env=dict(self.env, STUB_LOG=str(count_log)),
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(pf.returncode, 1, f"preflight must reject stub payload {payload}: {pf.stdout}")
            data = json.loads(pf.stdout)
            self.assertEqual(data["codemap"]["status"], "FAIL")
            self.assertTrue(any(b["id"] == "codemap" for b in data["blockers"]))
            self.assertEqual(len(count_log.read_text(encoding="utf-8").splitlines()), 1, "must run codemap once")

        # 2. f-new-project with 0-byte or blank exit-0 f-codemap stub MUST fail closed and never claim Bootstrapped
        ws = self.base / "r3-h5-ws"
        active = self.base / "r3-h5-active"
        for label, stub_content in (("zero-byte", b""), ("blank-exit0", b"#!/bin/sh\nexit 0\n")):
            partial = self.base / f"partial-{label}"
            partial.mkdir()
            shutil.copy2(NEW_PROJECT, partial / "f-new-project")
            shutil.copy2(PRE_COMMIT, partial / "f-pre-commit")
            cm_stub = partial / "f-codemap"
            cm_stub.write_bytes(stub_content)
            cm_stub.chmod(0o755)
            res = subprocess.run(
                ["bash", str(partial / "f-new-project"), f"proj-{label}", "--root", str(ws), "--stack", "godot"],
                env=dict(clean_env(self.home), FTEAM_ACTIVE_DIR=str(active), FTEAM_CONFIG=str(self.base / "none.env")),
                capture_output=True, text=True, check=False,
            )
            self.assertNotEqual(res.returncode, 0, f"f-new-project must fail closed on {label} f-codemap stub")
            self.assertNotIn("Bootstrapped", res.stdout)
            self.assertFalse((ws / f"proj-{label}" / "docs" / "CODEMAP.md").exists())

    def test_round3_h6b_unborn_head_gitignored_agents_upgrade_idempotent_and_overflow_hint(self) -> None:
        # 1. Unborn HEAD (fresh git init, 0 commits) with .gitignore containing AGENTS.md -> 0 diff on 2nd run
        for mode in ("no-map", "legacy-v1"):
            repo = self.base / f"r3-unborn-{mode}"
            repo.mkdir()
            _git(repo, "init", "-q", "-b", "main")
            _write(repo / ".gitignore", "AGENTS.md\n")
            _write(repo / "main.gd", "extends Node2D\nfunc boot():\n\tpass\n")
            if mode == "legacy-v1":
                _write(
                    repo / "docs" / "CODEMAP.md",
                    f"# r3-unborn-{mode} — Architecture & Helper Map (CODEMAP)\n\n"
                    "> **Purpose**: Read this map before editing to locate modules and reusable helpers in one pass.\n"
                    "> **Refresh**: `f-codemap . --write` (run only when adding/moving modules or helpers; strict <=160 lines).\n\n"
                    "## 1. Manual Architecture Notes\n"
                    "<!-- MANUAL_NOTES_START -->\n"
                    "- Unborn note\n"
                    "<!-- MANUAL_NOTES_END -->\n\n"
                    "## 4. Module Index (Directory -> Representative Files & Symbols)\n"
                    "| Area | Files | Key Files & Symbols |\n"
                    "|---|---:|---|\n"
                    "| `(root)` | 1 | `main.gd` |\n",
                )
            up1 = subprocess.run(
                [sys.executable, "-B", str(CODEMAP), str(repo), "--upgrade", "--with-agents"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(up1.returncode, 0, up1.stderr)
            doc = json.loads(
                subprocess.run([sys.executable, "-B", str(CODEMAP), str(repo), "--doctor", "--json"],
                               capture_output=True, text=True, check=True).stdout
            )
            self.assertTrue(doc["ok"])
            self.assertEqual(doc["excluded_count"], 2)  # .gitignore + AGENTS.md (os.walk)
            up2 = subprocess.run(
                [sys.executable, "-B", str(CODEMAP), str(repo), "--upgrade", "--with-agents"],
                capture_output=True, text=True, check=True,
            )
            self.assertIn("0 diff", up2.stdout, f"unborn HEAD ({mode}) must be immediately 0 diff on 2nd upgrade")

        # 2. Advisory: §5 fallback overflow row points to max_lines in .codemap.json and passes --check
        ov = self.base / "r3-overflow"
        ov.mkdir()
        _write(ov / ".codemap.json", json.dumps({"max_lines": 23}) + "\n")
        for i in range(1, 14):
            _write(ov / "proto" / f"f{i:02d}.zig", f"pub fn f{i:02d}() void {{}}\n")
        w = subprocess.run([sys.executable, "-B", str(CODEMAP), str(ov), "--write"], capture_output=True, text=True, check=False)
        self.assertEqual(w.returncode, 0, w.stderr)
        ov_text = (ov / "docs" / "CODEMAP.md").read_text(encoding="utf-8")
        self.assertIn("Raise `max_lines` in `.codemap.json` to list all", ov_text)
        self.assertNotIn("Inspect with `f-codemap . --doctor --json`", ov_text)
        chk = subprocess.run([sys.executable, "-B", str(CODEMAP), str(ov), "--check"], capture_output=True, text=True, check=False)
        self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)


if __name__ == "__main__":
    unittest.main()
