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
        self.assertNotIn("rm -f", up_first.stdout + up_first.stderr)
        restores = [ln.removeprefix("Restore: ").strip() for ln in up_first.stdout.splitlines() if ln.startswith("Restore: ")]
        self.assertTrue(any(cmd.startswith("newly created ") and "AGENTS.md" in cmd for cmd in restores), restores)
        for cmd in restores:
            if cmd.startswith("cp "):
                subprocess.run(shlex.split(cmd), check=True)
        (wt2 / "AGENTS.md").unlink()
        self.assertFalse((wt2 / "AGENTS.md").exists())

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
            self.assertEqual(doc["excluded_count"], 1)  # .gitignore only (AGENTS.md ignored by git ls-files --exclude-standard)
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


def _build_557_file_mixed_bridge_repo(repo: Path) -> None:
    """Create a 100% generic 557-file / 103-source mixed-language repo matching Rev 4 §6."""
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.name", "OSS Tester")
    _git(repo, "config", "user.email", "tester@example.com")
    _git(repo, "config", "commit.gpgsign", "false")

    # --- 79 .gd files (including 2 runtime test_*.gd loaded transitively via res://) ---
    # proto/ (66 .gd): showcase -> test_desk (hop 1) -> test_cases (hop 2), plus curios.gd & 62 others
    _write(
        repo / "proto" / "showcase.gd",
        'extends Node2D\nconst Desk := preload("res://proto/test_desk.gd")\nfunc start():\n\treturn Desk.new()\n',
    )
    _write(
        repo / "proto" / "test_desk.gd",
        'extends RefCounted\nconst Cases := preload("res://proto/test_cases.gd")\nfunc build():\n\treturn Cases\n',
    )
    _write(
        repo / "proto" / "test_cases.gd",
        "extends RefCounted\nfunc all_cases():\n\treturn [1, 2, 3]\n",
    )
    _write(repo / "proto" / "curios.gd", "extends RefCounted\nfunc list_curios():\n\treturn []\n")
    for i in range(1, 46):
        _write(repo / "proto" / f"unit_{i:02d}.gd", f"extends Node\nfunc tick_{i:02d}():\n\tpass\n")
    for i in range(1, 16):
        _write(repo / "proto" / "architecture" / f"part_{i:02d}.gd", f"extends Node3D\nfunc mesh_{i:02d}():\n\tpass\n")
    _write(repo / "proto" / "cast" / "roster.gd", "extends RefCounted\nfunc members():\n\treturn []\n")
    _write(repo / "proto" / "panels" / "hud.gd", "extends Control\nfunc render_hud():\n\tpass\n")

    # 13 more .gd across campaign/, localization/, battle/, set/, cast/, threat/, audio/ -> total 79 .gd
    _write(
        repo / "campaign" / "main.gd",
        'extends Node\n'
        'const MISSIONS_PATH := "res://story/missions.json"\n'
        'const LICENSE_REF := "res://Godot-LICENSE.txt"\n'
        'const SPRITE_REF := "res://assets/sprite_001.png"\n'
        'func load_missions():\n\treturn FileAccess.open(MISSIONS_PATH, FileAccess.READ)\n',
    )
    for i in range(1, 6):
        _write(repo / "campaign" / f"chapter_{i:02d}.gd", f"extends Node\nfunc run_{i:02d}():\n\tpass\n")
    _write(
        repo / "localization" / "language.gd",
        'extends RefCounted\nfunc load_en():\n\treturn FileAccess.open("res://localization/story_en.json", FileAccess.READ)\n',
    )
    _write(repo / "localization" / "strings.gd", "extends RefCounted\nfunc lookup(k):\n\treturn k\n")
    _write(repo / "battle" / "arena.gd", "extends Node2D\nfunc begin():\n\tpass\n")
    _write(repo / "set" / "stage.gd", "extends Node3D\nfunc setup():\n\tpass\n")
    _write(repo / "cast" / "actor.gd", "extends Node\nfunc speak():\n\tpass\n")
    _write(repo / "threat" / "hazard.gd", "extends Node\nfunc trigger():\n\tpass\n")
    _write(repo / "audio" / "mixer.gd", "extends Node\nfunc play_cue():\n\tpass\n")

    # --- 10 .gdshader ---
    for i in range(1, 11):
        _write(repo / "shaders" / f"fx_{i:02d}.gdshader", f"shader_type canvas_item;\nuniform float p{i} = 1.0;\n")

    # --- 6 .tscn ---
    for sc_rel, script_rel in (
        ("campaign/main.tscn", "campaign/main.gd"),
        ("battle/arena.tscn", "battle/arena.gd"),
        ("battle/stage.tscn", "battle/arena.gd"),
        ("proto/showcase.tscn", "proto/showcase.gd"),
        ("proto/board.tscn", "proto/unit_01.gd"),
        ("office.tscn", "set/stage.gd"),
    ):
        _write(
            repo / sc_rel,
            '[gd_scene load_steps=2 format=3]\n'
            f'[ext_resource type="Script" path="res://{script_rel}" id="1"]\n'
            '[node name="Root" type="Node"]\n',
        )

    # --- 2 .res ---
    _write_bytes(repo / "assets" / "mesh_a.res", b"RSRC\x00\x00\x00\x01mesh-a")
    _write_bytes(repo / "assets" / "mesh_b.res", b"RSRC\x00\x00\x00\x01mesh-b")

    # --- 2 runtime .json (rescued via res:// from campaign/main.gd & localization/language.gd) ---
    _write(repo / "story" / "missions.json", json.dumps({"missions": [{"id": 1}, {"id": 2}]}) + "\n")
    _write(repo / "localization" / "story_en.json", json.dumps({"intro": "Welcome", "outro": "Done"}) + "\n")

    # --- 2 .py ---
    _write(repo / "tools" / "codemap.py", "def check_map():\n    return 0\n")
    _write(repo / "story" / "check.py", "def verify_story():\n    return True\n")

    # --- 1 project.godot + 1 export_presets.cfg ---
    _write(
        repo / "project.godot",
        'config_version=5\n\n[application]\nconfig/name="Sample Bridge Game"\nrun/main_scene="res://campaign/main.tscn"\n',
    )
    _write(
        repo / "export_presets.cfg",
        '[preset.0]\nname="Desktop"\n'
        'include_filter="story/missions.json,localization/story_en.json,Godot-LICENSE.txt,fonts/OFL.txt"\n',
    )

    # --- 228 Godot sidecars (.import / .uid) ---
    for i in range(1, 151):
        _write(repo / "assets" / f"sprite_{i:03d}.png.import", '[remap]\nimporter="texture"\n')
    for i in range(1, 79):
        _write(repo / "proto" / f"script_{i:03d}.gd.uid", f"uid://abc{i:06d}\n")

    # --- 216 media / fonts ---
    for i in range(1, 181):
        _write_bytes(repo / "assets" / f"sprite_{i:03d}.png", b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
    for i in range(1, 21):
        _write_bytes(repo / "audio" / f"track_{i:02d}.ogg", b"OggS\x00\x02\x00\x00audio")
    for i in range(1, 11):
        _write_bytes(repo / "audio" / f"sfx_{i:02d}.wav", b"RIFF\x00\x00\x00\x00WAVE")
    for i in range(1, 7):
        _write_bytes(repo / "fonts" / f"font_{i:02d}.ttf", b"\x00\x01\x00\x00font")

    # --- 10 docs / licenses / ignore (including pure MANUAL_NOTES docs/CODEMAP.md & sub-map) ---
    _write(repo / ".gitignore", ".godot/\n__pycache__/\n*.tmp\n")
    _write(
        repo / "AGENTS.md",
        "# Sample Bridge Game\n\n- Read `docs/CODEMAP.md` before editing.\n"
        "- Run `python3 tools/codemap.py --check` before committing.\n",
    )
    _write(repo / "Godot-LICENSE.txt", "MIT License\n")
    _write(repo / "fonts" / "OFL.txt", "SIL Open Font License\n")
    _write(repo / "README.md", "# Sample Bridge Game\n")
    _write(repo / "audio" / "README.md", "# Audio assets\n")
    _write(repo / "campaign" / "README.md", "# Campaign scripts\n")
    _write(repo / "story" / "README.md", "# Story scripts\n")
    _write(repo / "docs" / "codemap" / "index.md", "# Project Sub-Map\n<!-- AUTO_INDEX_START -->\n- 103 entries\n<!-- AUTO_INDEX_END -->\n")
    _write(
        repo / "docs" / "CODEMAP.md",
        "<!-- MANUAL_NOTES_START -->\n"
        "# Sample Bridge Game — Self-Managed Code Map\n"
        "- Entry: `project.godot` -> `campaign/main.tscn` -> `campaign/main.gd`\n"
        "- Deep index: `docs/codemap/index.md`\n"
        "<!-- MANUAL_NOTES_END -->\n",
    )

    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "initial 557-file / 103-source bridge fixture")


class TestBridgeRefinementsIncludeSidecarAndAdoptManual(unittest.TestCase):
    """Rev 4 §6 regression tests: 557-file/103-item res:// rescue, include, sidecar mode & --adopt-manual."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name).resolve()
        self.home = self.base / "home"
        self.home.mkdir()
        self.env = clean_env(self.home)

    def run_codemap(self, target: Path, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-B", str(CODEMAP), str(target), *args],
            env=env or self.env,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_557_file_103_source_res_rescue_sidecar_coexistence_and_adopt_manual(self) -> None:
        repo = self.base / "bridge-557"
        _build_557_file_mixed_bridge_repo(repo)
        (repo / ".git" / "hooks" / "pre-commit").symlink_to(PRE_COMMIT)

        tracked_files = [p for p in _git(repo, "ls-files", "-z").stdout.split("\0") if p]
        self.assertEqual(len(tracked_files), 557, f"fixture must contain exactly 557 tracked files, got {len(tracked_files)}")

        orig_map_bytes = (repo / "docs" / "CODEMAP.md").read_bytes()
        orig_submap_bytes = (repo / "docs" / "codemap" / "index.md").read_bytes()

        # (a) Default fail-closed on pure MANUAL_NOTES project-managed map: exact 103 sources, zero false green
        chk_default = self.run_codemap(repo, "--check", "--json")
        self.assertEqual(chk_default.returncode, 1)
        rep = json.loads(chk_default.stdout)
        self.assertFalse(rep["ok"])
        self.assertEqual(rep["state"], "project-managed")
        self.assertEqual(rep["tracked_total"], 556)
        self.assertEqual(rep["source_count"], 103)
        self.assertEqual(rep["parsed_count"], 103)
        self.assertEqual(rep["fallback_count"], 0)
        self.assertEqual(rep["excluded_count"], 453)
        self.assertEqual(rep["uncovered_count"], 0)
        self.assertEqual(rep["excluded_breakdown"].get("godot_sidecars"), 228)
        self.assertEqual(rep["excluded_breakdown"].get("media_and_binary"), 216)
        self.assertNotIn("tests", rep["excluded_breakdown"])  # both test_desk.gd & test_cases.gd rescued!
        self.assertIn("data:json", rep["langs"])
        # Accurate diagnostic message (points to --adopt-manual / sidecar, NOT "move custom notes inside MANUAL_NOTES")
        self.assertIn("--adopt-manual", rep["reason"])
        self.assertIn("sidecar", rep["reason"])
        self.assertNotIn("move custom notes inside MANUAL_NOTES", rep["reason"])

        # Staged check uses identical Git index blobs & transitive res:// rescue -> exact same 103 & tree_sha256
        chk_staged_default = self.run_codemap(repo, "--check", "--staged", "--json")
        self.assertEqual(chk_staged_default.returncode, 1)
        rep_staged = json.loads(chk_staged_default.stdout)
        self.assertEqual(rep_staged["state"], "project-managed")
        self.assertEqual(rep_staged["source_count"], 103)
        self.assertEqual(rep_staged["tree_sha256"], rep["tree_sha256"])

        # --doctor reports configured-custom for AGENTS.md (not missing-codemap-rule)
        doc = json.loads(self.run_codemap(repo, "--doctor", "--json").stdout)
        self.assertEqual(doc["wiring"]["agents_md"], "configured-custom")
        self.assertFalse(any("--with-agents" in r for r in doc["recommendations"]))

        # Default --upgrade and --write refuse and preserve bytes verbatim
        for mode in (["--write"], ["--upgrade", "--dry-run"], ["--upgrade"]):
            res = self.run_codemap(repo, *mode)
            self.assertEqual(res.returncode, 1, f"default {mode} must fail closed on pure MANUAL_NOTES map")
            self.assertEqual((repo / "docs" / "CODEMAP.md").read_bytes(), orig_map_bytes)
            self.assertEqual((repo / "docs" / "codemap" / "index.md").read_bytes(), orig_submap_bytes)

        # Verify rescued runtime files & excluded license/media directly via scan_repo (live + staged) + stdout render
        import importlib.machinery
        import importlib.util

        mod_name = "_f_codemap_bridge_inspect"
        loader = importlib.machinery.SourceFileLoader(mod_name, str(CODEMAP))
        spec = importlib.util.spec_from_loader(mod_name, loader)
        assert spec is not None
        cm_mod = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = cm_mod
        try:
            loader.exec_module(cm_mod)
            live_scan = cm_mod.scan_repo(repo, cm_mod.CodemapConfig())
            staged_scan = cm_mod.scan_repo(repo, cm_mod.CodemapConfig(), staged=True)
        finally:
            sys.modules.pop(mod_name, None)
        parsed_rels = {it.rel for it in live_scan.parsed}
        staged_rels = {it.rel for it in staged_scan.parsed}
        self.assertEqual(parsed_rels, staged_rels)
        for must_have in ("proto/test_desk.gd", "proto/test_cases.gd", "story/missions.json", "localization/story_en.json"):
            self.assertIn(must_have, parsed_rels)
        for must_not_have in ("Godot-LICENSE.txt", "fonts/OFL.txt", "assets/sprite_001.png", "README.md"):
            self.assertNotIn(must_not_have, parsed_rels)
        stdout_map = self.run_codemap(repo).stdout
        self.assertIn("| `proto` | 51 (49 .gd, 2 .tscn) |", stdout_map)
        self.assertIn("missions.json", stdout_map)
        self.assertIn("story_en.json", stdout_map)
        self.assertNotIn("Godot-LICENSE.txt", stdout_map)
        self.assertNotIn("OFL.txt", stdout_map)

        # (b) Option A: mode="sidecar" non-destructive coexistence
        # First validate bad mode / bad sidecar_path / bad include -> exit 2
        for bad_cfg in (
            {"mode": "invalid-mode"},
            {"mode": "sidecar", "sidecar_path": "docs/CODEMAP.md"},
            {"mode": "sidecar", "sidecar_path": "docs/codemap/index.md"},
            {"mode": "sidecar", "sidecar_path": "../escape.json"},
            {"include": "not-a-list"},
        ):
            _write(repo / ".codemap.json", json.dumps(bad_cfg) + "\n")
            self.assertEqual(self.run_codemap(repo, "--check").returncode, 2, f"bad config must exit 2: {bad_cfg}")

        # Symlink sidecar_path -> exit 2
        sym_target = self.base / "outside-sidecar.json"
        sym_target.write_text("{}\n", encoding="utf-8")
        sym_sc = repo / "docs" / "link-state.json"
        sym_sc.symlink_to(sym_target)
        _write(repo / ".codemap.json", json.dumps({"mode": "sidecar", "sidecar_path": "docs/link-state.json"}) + "\n")
        self.assertEqual(self.run_codemap(repo, "--check").returncode, 2)
        sym_sc.unlink()

        # Enable valid sidecar mode (default sidecar_path = docs/codemap-state.json)
        _write(repo / ".codemap.json", json.dumps({"mode": "sidecar"}) + "\n")
        # --adopt-manual rejected in sidecar mode (exit 2)
        self.assertEqual(self.run_codemap(repo, "--upgrade", "--adopt-manual").returncode, 2)

        # --upgrade --dry-run previews sidecar without writing; --write creates sidecar without touching CODEMAP.md
        dry_sc = self.run_codemap(repo, "--upgrade", "--dry-run")
        self.assertEqual(dry_sc.returncode, 0, dry_sc.stderr)
        self.assertIn("b/docs/codemap-state.json", dry_sc.stdout)
        self.assertFalse((repo / "docs" / "codemap-state.json").exists())

        w_sc = self.run_codemap(repo, "--write")
        self.assertEqual(w_sc.returncode, 0, w_sc.stderr)
        self.assertEqual((repo / "docs" / "CODEMAP.md").read_bytes(), orig_map_bytes)
        self.assertEqual((repo / "docs" / "codemap" / "index.md").read_bytes(), orig_submap_bytes)

        sc_json = json.loads((repo / "docs" / "codemap-state.json").read_text(encoding="utf-8"))
        self.assertEqual(sc_json["schema"], 2)
        self.assertEqual(sc_json["mode"], "sidecar")
        self.assertEqual(sc_json["source_count"], 103)
        self.assertEqual(sc_json["parsed_count"], 103)
        self.assertEqual(sc_json["fallback_count"], 0)
        self.assertEqual(sc_json["uncovered_count"], 0)
        self.assertEqual(sc_json["tree_sha256"], rep["tree_sha256"])

        # Re-running --upgrade in sidecar mode is 0-diff idempotent
        up_sc_idem = self.run_codemap(repo, "--upgrade")
        self.assertEqual(up_sc_idem.returncode, 0, up_sc_idem.stderr)
        self.assertIn("0 diff", up_sc_idem.stdout)

        # Commit sidecar config + state on a feature branch; verify ALL mechanical gates pass!
        _git(repo, "switch", "-q", "-c", "feat/sidecar")
        _git(repo, "add", ".codemap.json", "docs/codemap-state.json")
        c_sc = _git(repo, "commit", "-m", "enable sidecar codemap state", env=self.env, check=False)
        self.assertEqual(c_sc.returncode, 0, c_sc.stderr)

        chk_sc = json.loads(self.run_codemap(repo, "--check", "--json").stdout)
        self.assertTrue(chk_sc["ok"])
        self.assertEqual(chk_sc["state"], "v2-sidecar-fresh")
        chk_sc_staged = json.loads(self.run_codemap(repo, "--check", "--staged", "--json").stdout)
        self.assertTrue(chk_sc_staged["ok"])
        self.assertEqual(chk_sc_staged["state"], "v2-sidecar-fresh")

        fchk_sc = subprocess.run(["bash", str(F_CHECK), str(repo)], env=self.env, capture_output=True, text=True, check=False)
        self.assertEqual(fchk_sc.returncode, 0, fchk_sc.stdout + fchk_sc.stderr)
        self.assertIn("v2-sidecar-fresh", fchk_sc.stdout)

        pref_sc = subprocess.run(
            [sys.executable, "-B", str(PREFLIGHT), "--local-only", "--base", "main", "--repo", str(repo), "--json"],
            env=self.env, capture_output=True, text=True, check=False,
        )
        self.assertEqual(pref_sc.returncode, 0, pref_sc.stdout + pref_sc.stderr)
        pref_data = json.loads(pref_sc.stdout)
        self.assertEqual(pref_data["codemap"]["status"], "PASS")
        self.assertEqual(pref_data["codemap"]["state"], "v2-sidecar-fresh")

        # Drift 1: equal-count rename proto/curios.gd -> proto/curios_renamed.gd -> stale exit 1
        _git(repo, "mv", "proto/curios.gd", "proto/curios_renamed.gd")
        for check_args in (["--check", "--json"], ["--check", "--staged", "--json"], ["--check", "--staged", "--if-needed", "--json"]):
            dr = self.run_codemap(repo, *check_args)
            self.assertEqual(dr.returncode, 1, f"rename must fail {check_args}")
            self.assertEqual(json.loads(dr.stdout)["state"], "stale")
        self.assertNotEqual(_git(repo, "commit", "-m", "stale rename", env=self.env, check=False).returncode, 0)
        _git(repo, "mv", "proto/curios_renamed.gd", "proto/curios.gd")
        self.assertEqual(self.run_codemap(repo, "--check").returncode, 0)

        # Drift 2: delete hop-2 res://-rescued proto/test_cases.gd -> stale exit 1
        _git(repo, "rm", "-q", "proto/test_cases.gd")
        dr_del = self.run_codemap(repo, "--check", "--staged", "--if-needed", "--json")
        self.assertEqual(dr_del.returncode, 1, "deleting res://-rescued proto/test_cases.gd must trigger stale")
        self.assertEqual(json.loads(dr_del.stdout)["state"], "stale")
        self.assertNotEqual(_git(repo, "commit", "-m", "delete test_cases", env=self.env, check=False).returncode, 0)
        _git(repo, "reset", "-q", "HEAD", "--", "proto/test_cases.gd")
        _git(repo, "checkout", "-q", "HEAD", "--", "proto/test_cases.gd")
        self.assertEqual(self.run_codemap(repo, "--check").returncode, 0)

        # Drift 3: rename res://-rescued story/missions.json -> stale exit 1
        _git(repo, "mv", "story/missions.json", "story/missions_renamed.json")
        dr_json = self.run_codemap(repo, "--check", "--staged", "--if-needed", "--json")
        self.assertEqual(dr_json.returncode, 1, "renaming res://-rescued story/missions.json must trigger stale")
        self.assertEqual(json.loads(dr_json.stdout)["state"], "stale")
        self.assertNotEqual(_git(repo, "commit", "-m", "rename missions.json", env=self.env, check=False).returncode, 0)
        _git(repo, "mv", "story/missions_renamed.json", "story/missions.json")
        self.assertEqual(self.run_codemap(repo, "--check").returncode, 0)

        # Unstaged sidecar guard in f-pre-commit: update sidecar on disk without `git add` -> blocks!
        _write(repo / "proto" / "bonus.gd", "extends Node\nfunc extra():\n\tpass\n")
        _git(repo, "add", "proto/bonus.gd")
        self.assertEqual(self.run_codemap(repo, "--write").returncode, 0)
        unstaged_sc = _git(repo, "commit", "-m", "forgot git add sidecar", env=self.env, check=False)
        self.assertNotEqual(unstaged_sc.returncode, 0)
        self.assertIn("docs/codemap-state.json", unstaged_sc.stderr)
        _git(repo, "reset", "-q", "HEAD", "--", "proto/bonus.gd")
        (repo / "proto" / "bonus.gd").unlink()
        _git(repo, "checkout", "-q", "HEAD", "--", "docs/codemap-state.json")

        # (d) f-hook-lifecycle session-start O(1) sidecar read with 0 subprocesses
        lc = load_script("f_hook_lifecycle_sidecar_test", LIFECYCLE)
        with mock.patch.object(lc.subprocess, "run", side_effect=AssertionError("session-start MUST NOT call subprocess")):
            hint = lc.codemap_session_hint(str(repo))
        self.assertIn("v2-sidecar (103 sources,", hint)
        self.assertIn("data:json", hint)
        lc_proc = subprocess.run(
            [sys.executable, "-B", str(LIFECYCLE), "--runtime", "claude", "--event", "session-start"],
            input=json.dumps({"cwd": str(repo), "session_id": "s-sidecar"}),
            env=self.env, capture_output=True, text=True, check=True,
        )
        self.assertIn("v2-sidecar (103 sources,", json.loads(lc_proc.stdout)["hookSpecificOutput"]["additionalContext"])

        # (c) Option B: --upgrade --adopt-manual on pure MANUAL_NOTES-wrapped docs/CODEMAP.md
        _git(repo, "switch", "-q", "main")
        # Include CRLF + raw non-UTF-8 bytes inside MANUAL_NOTES to verify byte-exact preservation!
        raw_manual = (
            b"<!-- MANUAL_NOTES_START -->\r\n"
            b"# Self-Managed Map\r\n"
            b"- Exact bytes \x80\xff kept verbatim\r\n"
            b"<!-- MANUAL_NOTES_END -->\r\n"
        )
        # Counterexample: non-blank outside prose MUST fail closed even with --adopt-manual!
        outside_prose = raw_manual + b"Outside prose must still block --adopt-manual!\n"
        (repo / "docs" / "CODEMAP.md").write_bytes(outside_prose)
        rej_adopt = self.run_codemap(repo, "--upgrade", "--adopt-manual")
        self.assertEqual(rej_adopt.returncode, 1)
        self.assertEqual((repo / "docs" / "CODEMAP.md").read_bytes(), outside_prose)

        # Pure MANUAL_NOTES-wrapped file (0 non-blank outside bytes) -> --dry-run preview then --upgrade --adopt-manual
        (repo / "docs" / "CODEMAP.md").write_bytes(raw_manual)
        dry_adopt = self.run_codemap(repo, "--upgrade", "--adopt-manual", "--dry-run")
        self.assertEqual(dry_adopt.returncode, 0, dry_adopt.stderr)
        self.assertIn("CODEMAP_META schema=2", dry_adopt.stdout)
        self.assertEqual((repo / "docs" / "CODEMAP.md").read_bytes(), raw_manual)

        up_adopt = self.run_codemap(repo, "--upgrade", "--adopt-manual")
        self.assertEqual(up_adopt.returncode, 0, up_adopt.stderr)
        adopted_bytes = (repo / "docs" / "CODEMAP.md").read_bytes()
        self.assertIn(raw_manual, adopted_bytes, "MANUAL_NOTES raw bytes must be preserved verbatim")
        self.assertEqual((repo / "docs" / "codemap" / "index.md").read_bytes(), orig_submap_bytes)
        self.assertIn("codemap-backups", up_adopt.stdout)

        chk_adopted = json.loads(self.run_codemap(repo, "--check", "--json").stdout)
        self.assertTrue(chk_adopted["ok"])
        self.assertEqual(chk_adopted["state"], "v2-fresh")
        self.assertEqual(chk_adopted["source_count"], 103)

        # Re-running --upgrade is immediately 0-diff idempotent
        up_again = self.run_codemap(repo, "--upgrade")
        self.assertEqual(up_again.returncode, 0, up_again.stderr)
        self.assertIn("0 diff", up_again.stdout)

        # Restore command reverses adopt-manual cleanly byte-for-byte
        restore_cmds = [ln.removeprefix("Restore: ").strip() for ln in up_adopt.stdout.splitlines() if ln.startswith("Restore: ")]
        self.assertEqual(len(restore_cmds), 1)
        subprocess.run(shlex.split(restore_cmds[0]), check=True)
        self.assertEqual((repo / "docs" / "CODEMAP.md").read_bytes(), raw_manual)

    def test_include_globs_structured_data_and_user_exclude_precedence(self) -> None:
        repo = self.base / "include-precedence"
        repo.mkdir()
        _git(repo, "init", "-q", "-b", "main")
        _git(repo, "config", "user.name", "OSS Tester")
        _git(repo, "config", "user.email", "tester@example.com")
        _git(repo, "config", "commit.gpgsign", "false")

        _write(repo / "src" / "app.py", "def main():\n    return 0\n")
        _write(repo / "src" / "test_runtime.py", "def run_check():\n    return True\n")
        _write(repo / "src" / "test_blocked.py", "def skip_me():\n    return False\n")
        _write(repo / "data" / "rules.json", json.dumps({"version": 1, "rules": []}) + "\n")
        _write(repo / "data" / "table.csv", "id,name\n1,alpha\n")
        _write(repo / "data" / "config.yaml", "mode: fast\n")
        # Also verify user exclude beats Godot res:// rescue
        _write(repo / "game" / "entry.gd", 'extends Node\nconst T := preload("res://game/test_excluded.gd")\n')
        _write(repo / "game" / "test_excluded.gd", "extends RefCounted\n")
        _write(
            repo / ".codemap.json",
            json.dumps({
                "include": ["src/test_*.py", "data/*.json", "data/*.csv", "data/*.yaml"],
                "exclude": ["src/test_blocked.py", "game/test_excluded.gd"],
            }) + "\n",
        )
        self.assertEqual(self.run_codemap(repo, "--write").returncode, 0)
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "include + exclude precedence")

        chk = json.loads(self.run_codemap(repo, "--check", "--json").stdout)
        self.assertTrue(chk["ok"])
        self.assertEqual(chk["state"], "v2-fresh")
        # 6 parsed sources: src/app.py, src/test_runtime.py, data/rules.json, data/table.csv, data/config.yaml, game/entry.gd
        self.assertEqual(chk["parsed_count"], 6)
        self.assertEqual(chk["fallback_count"], 0)
        self.assertEqual(chk["source_count"], 6)
        self.assertEqual(chk["excluded_breakdown"].get("config_excluded"), 2)
        for lang in ("py", "gd", "data:json", "data:csv", "data:yaml"):
            self.assertIn(lang, chk["langs"])

        # Renaming included data/rules.json triggers --check --staged --if-needed -> stale exit 1
        _git(repo, "mv", "data/rules.json", "data/rules_v2.json")
        dr = self.run_codemap(repo, "--check", "--staged", "--if-needed", "--json")
        self.assertEqual(dr.returncode, 1)
        self.assertEqual(json.loads(dr.stdout)["state"], "stale")

    def test_h1_case_insensitive_protected_paths_case_collision_and_non_sidecar_clobber(self) -> None:
        repo = self.base / "h1-protect"
        repo.mkdir()
        _git(repo, "init", "-q", "-b", "main")
        _git(repo, "config", "user.name", "OSS Tester")
        _git(repo, "config", "user.email", "tester@example.com")
        _git(repo, "config", "commit.gpgsign", "false")

        _write(repo / "main.gd", "extends Node\nfunc go():\n\tpass\n")
        _write(repo / "README.md", "# Keep me\n")
        _write(repo / "AGENTS.md", "# Custom agents\n")
        _write(repo / "CLAUDE.md", "@AGENTS.md\n")
        _write(repo / "docs" / "CODEMAP.md", "# Hand-maintained map\n")
        _write(repo / "docs" / "codemap" / "index.md", "# Sub-map\n")
        _write(repo / "docs" / "CODEMAP-extra.md", "# Extra map\n")
        _write(repo / "meta" / "state.json", '{"keep": true}\n')
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "init h1")

        # 1. Case-insensitive protected paths & .git segments MUST exit 2 and never clobber
        protected_before = {
            p: (repo / p).read_bytes()
            for p in ("docs/CODEMAP.md", "docs/codemap/index.md", "docs/CODEMAP-extra.md", "AGENTS.md", "CLAUDE.md")
        }
        for bad_sp in (
            "docs/codemap.md",
            "docs/CODEMAP/index.md",
            "docs/codemap-extra.md",
            ".CODEMAP.json",
            "AGENTS.md",
            "agents.md",
            "CLAUDE.md",
            ".GIT/hooks/pre-commit",
            "sub/.git/state.json",
        ):
            _write(repo / ".codemap.json", json.dumps({"mode": "sidecar", "sidecar_path": bad_sp}) + "\n")
            res = self.run_codemap(repo, "--write")
            self.assertEqual(res.returncode, 2, f"sidecar_path={bad_sp!r} must exit 2")
        for p, orig in protected_before.items():
            self.assertEqual((repo / p).read_bytes(), orig, f"{p} was modified!")

        # 2. Case-colliding Git path (meta/state.json vs meta/STATE.json) -> exit 2 in live & staged
        _write(
            repo / ".codemap.json",
            json.dumps({"mode": "sidecar", "sidecar_path": "meta/STATE.json", "include": ["meta/*.json"]}) + "\n",
        )
        _git(repo, "add", ".codemap.json")
        self.assertEqual(self.run_codemap(repo, "--check").returncode, 2)
        self.assertEqual(self.run_codemap(repo, "--check", "--staged").returncode, 2)
        self.assertEqual(self.run_codemap(repo, "--write").returncode, 2)

        # 3. Existing non-sidecar file (main.gd, README.md, arbitrary JSON) -> refuse overwrite (exit 1, bytes preserved)
        for existing_target in ("main.gd", "README.md", "meta/state.json"):
            orig_bytes = (repo / existing_target).read_bytes()
            _write(repo / ".codemap.json", json.dumps({"mode": "sidecar", "sidecar_path": existing_target}) + "\n")
            for mode in (["--write"], ["--upgrade"]):
                r = self.run_codemap(repo, *mode)
                self.assertEqual(r.returncode, 1, f"{mode} must refuse clobbering {existing_target}")
                self.assertEqual((repo / existing_target).read_bytes(), orig_bytes)

    def test_h2_symlinks_typechange_and_front_door_blocking(self) -> None:
        repo = self.base / "h2-symlink"
        repo.mkdir()
        _git(repo, "init", "-q", "-b", "main")
        _git(repo, "config", "user.name", "OSS Tester")
        _git(repo, "config", "user.email", "tester@example.com")
        _git(repo, "config", "commit.gpgsign", "false")
        (repo / ".git" / "hooks" / "pre-commit").symlink_to(PRE_COMMIT)

        _write(repo / ".gitignore", "__pycache__/\n")
        _write(repo / "docs" / "CODEMAP.md", "# Self-managed\n")
        _write(repo / "main.gd", 'extends Node\nconst D := "res://data.json"\nfunc ok():\n\tpass\n')
        _write(repo / ".codemap.json", json.dumps({"mode": "sidecar"}) + "\n")
        self.assertEqual(self.run_codemap(repo, "--write").returncode, 0)
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "base sidecar", env=self.env)

        # 1. Replace tracked sidecar with symlink to in-repo JSON (git status T) -> pre-commit MUST block!
        _write(repo / "docs" / "real.json", (repo / "docs" / "codemap-state.json").read_text(encoding="utf-8"))
        (repo / "docs" / "codemap-state.json").unlink()
        (repo / "docs" / "codemap-state.json").symlink_to("real.json")
        _git(repo, "add", "docs/codemap-state.json")
        self.assertEqual(self.run_codemap(repo, "--check", "--staged", "--if-needed").returncode, 2)
        pc_t = _git(repo, "commit", "-m", "typechange sidecar to symlink", env=self.env, check=False)
        self.assertNotEqual(pc_t.returncode, 0, "pre-commit must NOT pass on symlink typechange T")
        (repo / "docs" / "codemap-state.json").unlink()
        (repo / "docs" / "real.json").unlink()
        _git(repo, "reset", "-q", "HEAD")
        _git(repo, "checkout", "-q", "HEAD", "--", "docs/codemap-state.json")

        # 2. Staged symlink linked.json pointing to out-of-repo invalid JSON -> pre-commit must NOT read target
        outside_bad_json = self.base / "outside-bad.json"
        outside_bad_json.write_text("{not valid json!!!", encoding="utf-8")
        (repo / "docs" / "linked.json").symlink_to(outside_bad_json)
        _write(repo / ".codemap.json", json.dumps({"mode": "sidecar", "sidecar_path": "docs/linked.json"}) + "\n")
        _git(repo, "add", ".codemap.json", "docs/linked.json")
        pc_ext = _git(repo, "commit", "-m", "symlink sidecar to outside bad json", env=self.env, check=False)
        self.assertNotEqual(pc_ext.returncode, 0)
        self.assertNotIn("[json]", pc_ext.stderr, "pre-commit must skip symlink before json.tool reads outside target!")
        (repo / "docs" / "linked.json").unlink()
        _git(repo, "reset", "-q", "HEAD")
        _git(repo, "checkout", "-q", "HEAD", "--", ".codemap.json")

        # 3. Symlink .codemap.json pointing outside repo -> exit 2 before reading external config
        outside_cfg = self.base / "outside-cfg.json"
        outside_cfg.write_text(json.dumps({"mode": "sidecar", "sidecar_path": "docs/evil.json"}) + "\n", encoding="utf-8")
        (repo / ".codemap.json").unlink()
        (repo / ".codemap.json").symlink_to(outside_cfg)
        self.assertEqual(self.run_codemap(repo, "--write").returncode, 2)
        self.assertFalse((repo / "docs" / "evil.json").exists())
        (repo / ".codemap.json").unlink()
        _git(repo, "checkout", "-q", "HEAD", "--", ".codemap.json")

        # 4. Symlink data.json referenced by res://data.json pointing to out-of-repo 0xff bytes -> excluded:symlinks in live & staged
        outside_bin = self.base / "outside-bytes.bin"
        outside_bin.write_bytes(b"\xff\xfe\xfd")
        (repo / "data.json").symlink_to(outside_bin)
        _git(repo, "add", "data.json")
        self.assertEqual(self.run_codemap(repo, "--write").returncode, 0)
        _git(repo, "add", "docs/codemap-state.json")
        live_rep = json.loads(self.run_codemap(repo, "--check", "--json").stdout)
        staged_rep = json.loads(self.run_codemap(repo, "--check", "--staged", "--json").stdout)
        self.assertTrue(live_rep["ok"])
        self.assertTrue(staged_rep["ok"])
        self.assertEqual(live_rep["uncovered_count"], 0)
        self.assertEqual(staged_rep["uncovered_count"], 0)
        self.assertEqual(live_rep["source_count"], 1)
        self.assertEqual(staged_rep["source_count"], 1)
        self.assertEqual(live_rep["excluded_breakdown"].get("symlinks"), 1)
        self.assertEqual(staged_rep["excluded_breakdown"].get("symlinks"), 1)
        self.assertEqual(live_rep["tree_sha256"], staged_rep["tree_sha256"])

    def test_h3_live_sidecar_git_tracking_and_h4_strict_sidecar_schema(self) -> None:
        repo = self.base / "h3-h4-sidecar"
        repo.mkdir()
        _git(repo, "init", "-q", "-b", "main")
        _git(repo, "config", "user.name", "OSS Tester")
        _git(repo, "config", "user.email", "tester@example.com")
        _git(repo, "config", "commit.gpgsign", "false")
        _write(repo / ".gitignore", "__pycache__/\n")
        _write(repo / "docs" / "CODEMAP.md", "# Self-managed\n")
        _write(repo / "main.gd", "extends Node\nfunc go():\n\tpass\n")
        _write(repo / ".codemap.json", json.dumps({"mode": "sidecar"}) + "\n")
        self.assertEqual(self.run_codemap(repo, "--write").returncode, 0)
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "base")
        _git(repo, "switch", "-q", "-c", "feat/h3-h4")

        # H3a: Stage bonus.gd, run --write, forget `git add docs/codemap-state.json` -> live --check, f-check, preflight ALL fail!
        _write(repo / "bonus.gd", "extends Node\n")
        _git(repo, "add", "bonus.gd")
        self.assertEqual(self.run_codemap(repo, "--write").returncode, 0)
        c_unstaged = self.run_codemap(repo, "--check", "--json")
        self.assertEqual(c_unstaged.returncode, 1)
        self.assertEqual(json.loads(c_unstaged.stdout)["state"], "unstaged-sidecar")
        self.assertNotEqual(
            subprocess.run(["bash", str(F_CHECK), str(repo)], env=self.env, capture_output=True, check=False).returncode, 0
        )
        self.assertEqual(
            subprocess.run(
                [sys.executable, "-B", str(PREFLIGHT), "--local-only", "--base", "main", "--skip-checks", "--repo", str(repo)],
                env=self.env, capture_output=True, check=False,
            ).returncode,
            1,
        )
        _git(repo, "add", "docs/codemap-state.json")
        self.assertEqual(self.run_codemap(repo, "--check").returncode, 0)
        _git(repo, "commit", "-q", "-m", "add bonus with sidecar")

        # H3b: `git rm --cached docs/codemap-state.json` (valid file stays on disk) -> live --check, f-check, preflight ALL fail!
        _git(repo, "rm", "--cached", "-q", "docs/codemap-state.json")
        c_untracked = self.run_codemap(repo, "--check", "--json")
        self.assertEqual(c_untracked.returncode, 1)
        self.assertEqual(json.loads(c_untracked.stdout)["state"], "untracked-sidecar")
        self.assertNotEqual(
            subprocess.run(["bash", str(F_CHECK), str(repo)], env=self.env, capture_output=True, check=False).returncode, 0
        )
        _git(repo, "add", "docs/codemap-state.json")
        self.assertEqual(self.run_codemap(repo, "--check").returncode, 0)

        # H3 non-git directory stays disk-only and passes!
        plain = self.base / "h3-nongit"
        plain.mkdir()
        _write(plain / "docs" / "CODEMAP.md", "# Plain map\n")
        _write(plain / "main.gd", "extends Node\n")
        _write(plain / ".codemap.json", json.dumps({"mode": "sidecar"}) + "\n")
        self.assertEqual(self.run_codemap(plain, "--write").returncode, 0)
        self.assertEqual(self.run_codemap(plain, "--check").returncode, 0)

        # H4: Strict sidecar schema & invariants (negatives, unknown keys, contradictory counts, drifted breakdown)
        valid_sc = json.loads((repo / "docs" / "codemap-state.json").read_text(encoding="utf-8"))
        for label, mutated, expected_state in (
            ("negative-counts", {**valid_sc, "tracked_total": -1, "excluded_count": -5, "excluded_breakdown": {"tests": -4}}, "invalid-sidecar"),
            ("unknown-staged-key", {**valid_sc, "staged": True}, "invalid-sidecar"),
            ("bool-count", {**valid_sc, "uncovered_count": False}, "invalid-sidecar"),
            ("sum-mismatch", {**valid_sc, "excluded_breakdown": {"docs_and_config": 99}}, "invalid-sidecar"),
            ("drifted-breakdown", {**valid_sc, "tracked_total": valid_sc["source_count"] + 1, "excluded_count": 1, "excluded_breakdown": {"docs_and_config": 1}}, "stale"),
        ):
            with self.subTest(h4_case=label):
                _write(repo / "docs" / "codemap-state.json", json.dumps(mutated, indent=2) + "\n")
                _git(repo, "add", "docs/codemap-state.json")
                r_live = self.run_codemap(repo, "--check", "--json")
                r_idx = self.run_codemap(repo, "--check", "--staged", "--json")
                self.assertEqual(r_live.returncode, 1)
                self.assertEqual(r_idx.returncode, 1)
                self.assertEqual(json.loads(r_live.stdout)["state"], expected_state)
                self.assertEqual(json.loads(r_idx.stdout)["state"], expected_state)

    def test_h5_godot_carrier_modification_triggers_staged_and_pre_commit(self) -> None:
        repo = self.base / "h5-carrier-m"
        repo.mkdir()
        _git(repo, "init", "-q", "-b", "main")
        _git(repo, "config", "user.name", "OSS Tester")
        _git(repo, "config", "user.email", "tester@example.com")
        _git(repo, "config", "commit.gpgsign", "false")
        (repo / ".git" / "hooks" / "pre-commit").symlink_to(PRE_COMMIT)

        _write(repo / ".gitignore", "__pycache__/\n")
        _write(repo / "docs" / "CODEMAP.md", "# Self-managed\n")
        _write(repo / ".codemap.json", json.dumps({"mode": "sidecar"}) + "\n")
        _write(repo / "campaign" / "main.gd", 'extends Node\nconst M := "res://story/missions.json"\n')
        _write(repo / "story" / "missions.json", '{"missions": [1]}\n')
        _write(repo / "tools" / "check.py", "def ok():\n    return True\n")
        self.assertEqual(self.run_codemap(repo, "--write").returncode, 0)
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "base", env=self.env)

        # Modify ONLY campaign/main.gd to drop res://story/missions.json -> MUST fail --if-needed AND pre-commit!
        _write(repo / "campaign" / "main.gd", "extends Node\nfunc idle():\n\tpass\n")
        _git(repo, "add", "campaign/main.gd")
        r_if = self.run_codemap(repo, "--check", "--staged", "--if-needed", "--json")
        self.assertEqual(r_if.returncode, 1)
        self.assertEqual(json.loads(r_if.stdout)["state"], "stale")
        self.assertNotEqual(_git(repo, "commit", "-m", "drop res ref without sidecar update", env=self.env, check=False).returncode, 0)
        _git(repo, "reset", "-q", "HEAD")
        _git(repo, "checkout", "-q", "HEAD", "--", "campaign/main.gd")

        # Pure M on non-Godot .py still skips cleanly under --if-needed
        _write(repo / "tools" / "check.py", "def ok():\n    return 2\n")
        _git(repo, "add", "tools/check.py")
        r_py = self.run_codemap(repo, "--check", "--staged", "--if-needed", "--json")
        self.assertEqual(r_py.returncode, 0)
        self.assertEqual(json.loads(r_py.stdout)["state"], "skipped-irrelevant")

    def test_h6_res_comments_test_seeds_bounded_include_and_non_utf8_data(self) -> None:
        repo = self.base / "h6-res-rules"
        repo.mkdir()
        _git(repo, "init", "-q", "-b", "main")
        _git(repo, "config", "user.name", "OSS Tester")
        _git(repo, "config", "user.email", "tester@example.com")
        _git(repo, "config", "commit.gpgsign", "false")

        # Inline # comment must NOT rescue unused.json; quoted # inside string MUST work; valid bad.json (non-UTF-8) -> parsed:data
        _write(
            repo / "app.gd",
            'extends Node\n'
            'var n = 0 # var unused = "res://unused.json"\n'
            'const REAL := "res://data/real#1.json" # "res://unused.json"\n'
            'const BAD := "res://data/bad.json"\n',
        )
        _write_bytes(repo / "unused.json", b"\xff\xfe invalid")
        _write(repo / "data" / "real#1.json", '{"ok": 1}\n')
        _write_bytes(repo / "data" / "bad.json", b"\xff\xfe non-utf8-json")
        # Manually included test files MUST NOT act as hop-0 res:// seeds
        _write(repo / "tests" / "check.gd", 'extends Node\nconst X := "res://tests/data.json"\n')
        _write(repo / "test_origin.gd", 'extends Node\nconst Y := "res://only.json"\nconst Z := preload("res://test_ghost.gd")\n')
        _write(repo / "tests" / "data.json", '{"nope": 1}\n')
        _write(repo / "only.json", '{"nope": 2}\n')
        _write(repo / "test_ghost.gd", "extends Node\n")
        # Broad include: ["*.txt", "*.md", "LICENSE", "package-lock.json"] must NEVER pull them into fallback or source_count
        _write(repo / "license.txt", "MIT\n")
        _write(repo / "info.md", "# Docs\n")
        _write(repo / "LICENSE", "MIT\n")
        _write(repo / "package-lock.json", '{"lockfileVersion": 3}\n')
        _write(
            repo / ".codemap.json",
            json.dumps({"include": ["tests/check.gd", "test_origin.gd", "*.txt", "*.md", "LICENSE", "package-lock.json"]}) + "\n",
        )
        self.assertEqual(self.run_codemap(repo, "--write").returncode, 0)
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "h6 fixture")

        for args in (["--check", "--json"], ["--check", "--staged", "--json"]):
            rep = json.loads(self.run_codemap(repo, *args).stdout)
            self.assertTrue(rep["ok"], rep)
            self.assertEqual(rep["uncovered_count"], 0)
            self.assertEqual(rep["fallback_count"], 0, "broad include must NEVER put .txt/.md/LICENSE into fallback")
            # Exactly 5 parsed: app.gd, data/real#1.json, data/bad.json, tests/check.gd, test_origin.gd
            self.assertEqual(rep["parsed_count"], 5, rep)
            self.assertEqual(rep["source_count"], 5, rep)

        # Also verify literal broad glob include: ["*"] still excludes .txt, .md, LICENSE, package-lock.json
        _write(repo / ".codemap.json", json.dumps({"include": ["*"]}) + "\n")
        broad_rep = json.loads(self.run_codemap(repo, "--check", "--json").stdout)
        self.assertEqual(broad_rep["fallback_count"], 0, "include=['*'] must NEVER pull .txt/.md/LICENSE into fallback")
        self.assertEqual(broad_rep["uncovered_count"], 0)

        # R6-H1: Bidirectional `;` comment stripping for BOTH .tscn and .tres (no false rescue & commenting out triggers stale)
        for kind, fname, head_lines, body_lines in (
            ("tscn", "main.tscn", '[gd_scene format=3]\n', '[node name="Root" type="Node"]\n'),
            ("tres", "main.tres", '[gd_resource type="Resource" format=3]\n', '[resource]\n'),
        ):
            with self.subTest(godot_comment_kind=kind):
                sub_repo = self.base / f"r6-h1-{kind}"
                sub_repo.mkdir()
                _git(sub_repo, "init", "-q", "-b", "main")
                _git(sub_repo, "config", "user.name", "OSS Tester")
                _git(sub_repo, "config", "user.email", "tester@example.com")
                _git(sub_repo, "config", "commit.gpgsign", "false")
                (sub_repo / ".git" / "hooks" / "pre-commit").symlink_to(PRE_COMMIT)
                _write(sub_repo / "docs" / "CODEMAP.md", "# Self-managed\n")
                _write(sub_repo / ".codemap.json", json.dumps({"mode": "sidecar"}) + "\n")
                _write(sub_repo / "test_actor.gd", "extends Node\nfunc act():\n\tpass\n")
                _write(sub_repo / fname, head_lines + "\n" + body_lines)
                self.assertEqual(self.run_codemap(sub_repo, "--write").returncode, 0)
                _git(sub_repo, "add", "-A")
                self.assertEqual(_git(sub_repo, "commit", "-m", "base no ref", env=self.env, check=False).returncode, 0)
                base_d = json.loads(self.run_codemap(sub_repo, "--check", "--json").stdout)
                self.assertEqual(base_d["source_count"], 1)

                # (a) Adding `; documentation only: "res://test_actor.gd"` MUST NOT rescue or change tree_sha256!
                _write(sub_repo / fname, head_lines + '; documentation only: "res://test_actor.gd"\n' + body_lines)
                _git(sub_repo, "add", fname)
                for cargs in (["--check", "--json"], ["--check", "--staged", "--json"], ["--check", "--staged", "--if-needed", "--json"]):
                    p = self.run_codemap(sub_repo, *cargs)
                    self.assertEqual(p.returncode, 0, f"{kind} comment-only must not fail {cargs}: {p.stdout}{p.stderr}")
                    d = json.loads(p.stdout)
                    self.assertEqual(d["source_count"], 1)
                    self.assertEqual(d["tree_sha256"], base_d["tree_sha256"])
                self.assertEqual(_git(sub_repo, "commit", "-m", "add comment only", env=self.env, check=False).returncode, 0)

                # (b) Active ext_resource rescues test_actor.gd (source_count -> 2); commenting it out with `;` drops back to 1 (stale exit 1)!
                active_content = (
                    head_lines
                    + '[ext_resource type="Script" path="res://test_actor.gd" id="1"]\n'
                    + body_lines
                    + 'script = ExtResource("1")\n'
                )
                _write(sub_repo / fname, active_content)
                self.assertEqual(self.run_codemap(sub_repo, "--write").returncode, 0)
                _git(sub_repo, "add", "--", fname, "docs/codemap-state.json")
                self.assertEqual(_git(sub_repo, "commit", "-m", "activate ext_resource", env=self.env, check=False).returncode, 0)
                act_d = json.loads(self.run_codemap(sub_repo, "--check", "--json").stdout)
                self.assertEqual(act_d["source_count"], 2)

                commented_out = (
                    head_lines
                    + '; [ext_resource type="Script" path="res://test_actor.gd" id="1"]\n'
                    + body_lines
                    + '; script = ExtResource("1")\n'
                )
                _write(sub_repo / fname, commented_out)
                _git(sub_repo, "add", fname)
                for cargs in (["--check", "--json"], ["--check", "--staged", "--json"], ["--check", "--staged", "--if-needed", "--json"]):
                    p = self.run_codemap(sub_repo, *cargs)
                    self.assertEqual(p.returncode, 1, f"{kind} commenting out ref must fail stale {cargs}")
                    d = json.loads(p.stdout)
                    self.assertEqual(d["state"], "stale")
                    self.assertEqual(d["source_count"], 1)
                self.assertNotEqual(_git(sub_repo, "commit", "-m", "comment out ref without sidecar update", env=self.env, check=False).returncode, 0)

    def test_h7_adopt_manual_strict_preconditions(self) -> None:
        repo = self.base / "h7-adopt"
        repo.mkdir()
        _git(repo, "init", "-q", "-b", "main")
        _git(repo, "config", "user.name", "OSS Tester")
        _git(repo, "config", "user.email", "tester@example.com")
        _git(repo, "config", "commit.gpgsign", "false")
        _write(repo / "app.py", "def run():\n    return 1\n")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "init")

        # 1. Missing docs/CODEMAP.md -> exit 1, must NOT create file
        r_miss = self.run_codemap(repo, "--upgrade", "--adopt-manual")
        self.assertEqual(r_miss.returncode, 1)
        self.assertFalse((repo / "docs" / "CODEMAP.md").exists())

        # 2. Existing legacy v1 map -> exit 1, bytes untouched
        legacy_v1 = (
            "# h7-adopt — Architecture & Helper Map (CODEMAP)\n\n"
            "> **Purpose**: Read this map before editing to locate modules and reusable helpers in one pass.\n"
            "> **Refresh**: `f-codemap . --write` (run only when adding/moving modules or helpers; strict <=160 lines).\n\n"
            "## 1. Manual Architecture Notes\n"
            "<!-- MANUAL_NOTES_START -->\n- Note\n<!-- MANUAL_NOTES_END -->\n\n"
            "## 4. Module Index (Directory -> Representative Files & Symbols)\n"
            "| Area | Files | Key Files & Symbols |\n|---|---:|---|\n| `(root)` | 1 | `app.py` (run) |\n"
        )
        _write(repo / "docs" / "CODEMAP.md", legacy_v1)
        orig_v1 = (repo / "docs" / "CODEMAP.md").read_bytes()
        self.assertEqual(self.run_codemap(repo, "--upgrade", "--adopt-manual").returncode, 1)
        self.assertEqual((repo / "docs" / "CODEMAP.md").read_bytes(), orig_v1)

        # 3. Existing v2 map: 0-diff rerun -> exit 0; with new source pending -> exit 1, bytes untouched
        self.assertEqual(self.run_codemap(repo, "--upgrade").returncode, 0)
        v2_bytes = (repo / "docs" / "CODEMAP.md").read_bytes()
        r_idem = self.run_codemap(repo, "--upgrade", "--adopt-manual")
        self.assertEqual(r_idem.returncode, 0, r_idem.stderr)
        self.assertIn("0 diff", r_idem.stdout)

        _write(repo / "extra.py", "def two():\n    return 2\n")
        r_stale_v2 = self.run_codemap(repo, "--upgrade", "--adopt-manual")
        self.assertEqual(r_stale_v2.returncode, 1)
        self.assertEqual((repo / "docs" / "CODEMAP.md").read_bytes(), v2_bytes)

    def test_h8_bounded_lifecycle_recursion_guard_and_m1_index_reuse(self) -> None:
        repo = self.base / "h8-m1-repo"
        repo.mkdir()
        _git(repo, "init", "-q", "-b", "main")
        _git(repo, "config", "user.name", "OSS Tester")
        _git(repo, "config", "user.email", "tester@example.com")
        _git(repo, "config", "commit.gpgsign", "false")
        _write(repo / "app.py", "def run():\n    return 1\n")
        _write(repo / "docs" / "CODEMAP.md", "# Map\n")
        _write(repo / ".codemap.json", json.dumps({"mode": "sidecar"}) + "\n")
        self.assertEqual(self.run_codemap(repo, "--write").returncode, 0)
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "base")

        lc = load_script("f_hook_lifecycle_h8_test", LIFECYCLE)
        # 1. Oversized padded JSON (>65,536 bytes + trailing garbage) -> rejected cleanly
        valid_sc_str = (repo / "docs" / "codemap-state.json").read_text(encoding="utf-8")
        _write(repo / "docs" / "codemap-state.json", valid_sc_str + (" " * 66000) + "TRAILING_GARBAGE")
        h_over = lc.codemap_session_hint(str(repo))
        self.assertIn("invalid", h_over)
        self.assertNotIn("(1 sources", h_over)

        # 2. Negative source_count and newline-injected langs -> rejected without echoing newlines
        bad_sc = json.loads(valid_sc_str)
        bad_sc["source_count"] = -1
        bad_sc["langs"] = ["py\nINJECTED"]
        _write(repo / "docs" / "codemap-state.json", json.dumps(bad_sc))
        h_neg = lc.codemap_session_hint(str(repo))
        self.assertNotIn("-1 sources", h_neg)
        self.assertNotIn("INJECTED", h_neg)

        # 3. Invalid sidecar_path with newline -> NEVER echoed into additionalContext
        _write(repo / ".codemap.json", json.dumps({"mode": "sidecar", "sidecar_path": "../evil\nINJECT"}) + "\n")
        h_bad_sp = lc.codemap_session_hint(str(repo))
        self.assertNotIn("evil", h_bad_sp)
        self.assertNotIn("INJECT", h_bad_sp)

        # 4. M2: Whitespace-only docs/CODEMAP.md in sidecar mode -> explicit missing/empty sidecar hint
        _write(repo / ".codemap.json", json.dumps({"mode": "sidecar"}) + "\n")
        _write(repo / "docs" / "codemap-state.json", valid_sc_str)
        _write(repo / "docs" / "CODEMAP.md", "   \n\t\n")
        h_empty = lc.codemap_session_hint(str(repo))
        self.assertIn("missing or empty", h_empty)
        self.assertIn("informational", h_empty)
        _write(repo / "docs" / "CODEMAP.md", "# Map\n")

        # 5. Deeply nested 40KB JSON (RecursionError) -> hook keeps full reminder (exit 0), CLI exits 2/1 with zero traceback!
        deep_json = ("[" * 20000) + ("]" * 20000)
        _write(repo / "docs" / "codemap-state.json", deep_json)
        proc_sc = subprocess.run(
            [sys.executable, "-B", str(LIFECYCLE), "--runtime", "claude", "--event", "session-start"],
            input=json.dumps({"cwd": str(repo), "session_id": "s-deep-sc"}),
            env=self.env, capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc_sc.returncode, 0)
        ctx_sc = json.loads(proc_sc.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("[F-Team factory guardrails]", ctx_sc)
        self.assertIn("invalid", ctx_sc)

        cli_deep_sc = self.run_codemap(repo, "--check", "--json")
        self.assertEqual(cli_deep_sc.returncode, 1)
        self.assertNotIn("Traceback", cli_deep_sc.stderr)
        self.assertEqual(json.loads(cli_deep_sc.stdout)["state"], "invalid-sidecar")

        _write(repo / ".codemap.json", deep_json)
        proc_cfg = subprocess.run(
            [sys.executable, "-B", str(LIFECYCLE), "--runtime", "claude", "--event", "session-start"],
            input=json.dumps({"cwd": str(repo), "session_id": "s-deep-cfg"}),
            env=self.env, capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc_cfg.returncode, 0)
        self.assertIn("[F-Team factory guardrails]", json.loads(proc_cfg.stdout)["hookSpecificOutput"]["additionalContext"])

        cli_deep_cfg = self.run_codemap(repo, "--check")
        self.assertEqual(cli_deep_cfg.returncode, 2)
        self.assertNotIn("Traceback", cli_deep_cfg.stderr)

        # 6. M1: `--check --staged` reuses a SINGLE `git ls-files --stage` call (not 4!)
        _git(repo, "checkout", "-q", "HEAD", "--", ".codemap.json", "docs/codemap-state.json")
        import importlib.machinery
        import importlib.util

        mod_name = "_f_codemap_m1_spy"
        loader = importlib.machinery.SourceFileLoader(mod_name, str(CODEMAP))
        spec = importlib.util.spec_from_loader(mod_name, loader)
        assert spec is not None
        cm_mod = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = cm_mod
        ls_stage_calls = 0
        try:
            loader.exec_module(cm_mod)
            real_run_git = cm_mod._run_git

            def spy_git(r, *a, **kw):
                nonlocal ls_stage_calls
                if len(a) >= 2 and a[0] == "ls-files" and "--stage" in a:
                    ls_stage_calls += 1
                return real_run_git(r, *a, **kw)

            import contextlib
            import io

            with mock.patch.object(cm_mod, "_run_git", side_effect=spy_git), contextlib.redirect_stdout(io.StringIO()):
                rc = cm_mod.main([str(repo), "--check", "--staged", "--json"])
            self.assertEqual(rc, 0)
            self.assertEqual(ls_stage_calls, 1, f"expected 1 ls-files --stage call, got {ls_stage_calls}")
        finally:
            sys.modules.pop(mod_name, None)

    def test_r2_h1_h2_h3_unreadable_empty_schema3_quoted_remediation_and_uncovered_lockout(self) -> None:
        repo = self.base / "r2-h1-h2-h3"
        repo.mkdir()
        _git(repo, "init", "-q", "-b", "main")
        _git(repo, "config", "user.name", "OSS Tester")
        _git(repo, "config", "user.email", "tester@example.com")
        _git(repo, "config", "commit.gpgsign", "false")
        (repo / ".git" / "hooks" / "pre-commit").symlink_to(PRE_COMMIT)

        _write(repo / ".gitignore", "__pycache__/\n")
        _write(repo / "docs" / "CODEMAP.md", "# Self-managed\n")
        _write(repo / "other.gd", "extends Node\nfunc ok():\n\tpass\n")
        orig_main = b"extends Node\n# precious source code\nfunc keep_me():\n\treturn 42\n"
        _write_bytes(repo / "main.gd", orig_main)
        _write(repo / ".codemap.json", json.dumps({"mode": "sidecar", "sidecar_path": "main.gd"}) + "\n")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "init r2", env=dict(self.env, FTEAM_SKIP_CODEMAP="1"))

        # R2-H2a: Check, doctor, f-check, preflight MUST NEVER suggest `rm -f` on existing non-sidecar main.gd!
        for args in (["--check", "--json"], ["--check", "--staged", "--json"], ["--doctor", "--json"]):
            proc = self.run_codemap(repo, *args)
            self.assertNotIn("rm -f", proc.stdout + proc.stderr)
            self.assertIn("sidecar_path", proc.stdout)
        pf_bad = subprocess.run(
            [sys.executable, "-B", str(PREFLIGHT), "--local-only", "--base", "main", "--skip-checks", "--repo", str(repo)],
            env=self.env, capture_output=True, text=True, check=False,
        )
        self.assertEqual(pf_bad.returncode, 1)
        self.assertNotIn("rm -f", pf_bad.stdout + pf_bad.stderr)

        # R2-H1a: chmod 000 unreadable existing main.gd -> --write & --upgrade MUST fail closed (exit 1) & keep bytes intact!
        (repo / "main.gd").chmod(0o000)
        try:
            for mode in (["--write"], ["--upgrade"]):
                r_unr = self.run_codemap(repo, *mode)
                self.assertEqual(r_unr.returncode, 1, f"{mode} must fail closed on unreadable existing file")
                self.assertNotIn("rm -f", r_unr.stdout + r_unr.stderr)
        finally:
            (repo / "main.gd").chmod(0o644)
        self.assertEqual((repo / "main.gd").read_bytes(), orig_main, "unreadable main.gd must stay byte-identical!")

        # R2-H1b: Existing 0-byte empty file and whitespace-only file MUST NOT be overwritten!
        for label, payload in (("empty", b""), ("whitespace", b"   \n\t\n")):
            target = f"state_{label}.json"
            _write_bytes(repo / target, payload)
            _write(repo / ".codemap.json", json.dumps({"mode": "sidecar", "sidecar_path": target}) + "\n")
            for mode in (["--write"], ["--upgrade"]):
                r_emp = self.run_codemap(repo, *mode)
                self.assertEqual(r_emp.returncode, 1, f"{mode} must refuse overwriting existing {label} file")
                self.assertEqual((repo / target).read_bytes(), payload)
            (repo / target).unlink()

        # R2-H2b: Spaced sidecar_path -> git add remediation uses `git add -- 'map metadata/generated state.json'`
        spaced = "map metadata/generated state.json"
        _write(repo / ".codemap.json", json.dumps({"mode": "sidecar", "sidecar_path": spaced}) + "\n")
        self.assertEqual(self.run_codemap(repo, "--write").returncode, 0)
        chk_untracked = json.loads(self.run_codemap(repo, "--check", "--json").stdout)
        self.assertEqual(chk_untracked["state"], "untracked-sidecar")
        self.assertEqual(chk_untracked["remediation"], f"git add -- {shlex.quote(spaced)}")

        # Pre-commit unstaged sidecar reminder also quotes spaced path with `--`
        _git(repo, "add", ".codemap.json")
        pc_sp = _git(repo, "commit", "-m", "stage cfg without spaced sidecar", env=self.env, check=False)
        self.assertNotEqual(pc_sp.returncode, 0)
        self.assertIn(f"git add -- {shlex.quote(spaced)}", pc_sp.stderr)

        _git(repo, "add", "--", ".codemap.json", spaced)
        self.assertEqual(_git(repo, "commit", "-m", "commit spaced sidecar", env=self.env, check=False).returncode, 0)
        self.assertEqual(self.run_codemap(repo, "--check").returncode, 0)

        # M1: schema=3 sidecar rejected as invalid-sidecar by CLI & hook (never silently downgraded!)
        valid_spaced_bytes = (repo / spaced).read_bytes()
        sc3 = json.loads(valid_spaced_bytes.decode("utf-8"))
        sc3["schema"] = 3
        sc3_bytes = (json.dumps(sc3, indent=2) + "\n").encode("utf-8")
        (repo / spaced).write_bytes(sc3_bytes)
        self.assertEqual(json.loads(self.run_codemap(repo, "--check", "--json").stdout)["state"], "invalid-sidecar")
        self.assertEqual(self.run_codemap(repo, "--write").returncode, 1)
        self.assertEqual((repo / spaced).read_bytes(), sc3_bytes, "--write must not silently downgrade schema=3")
        lc = load_script("f_hook_lifecycle_m1_test", LIFECYCLE)
        self.assertIn("invalid", lc.codemap_session_hint(str(repo)))
        (repo / spaced).write_bytes(valid_spaced_bytes)

        # R2-H3: uncovered_count > 0 in sidecar mode refuses --write & --upgrade without corrupting valid sidecar!
        _write_bytes(repo / "broken.gd", b"\xff\xfe bad utf8")
        for mode in (["--write"], ["--upgrade"]):
            r_unc = self.run_codemap(repo, *mode)
            self.assertEqual(r_unc.returncode, 1, f"{mode} must fail closed on uncovered in sidecar mode")
            self.assertEqual((repo / spaced).read_bytes(), valid_spaced_bytes, "valid sidecar must stay untouched on uncovered!")
        # Fixing broken.gd allows normal --write & --check to recover immediately (zero self-lockout!)
        _write(repo / "broken.gd", "extends Node\nfunc fixed():\n\tpass\n")
        self.assertEqual(self.run_codemap(repo, "--write").returncode, 0)
        _git(repo, "add", "--", "broken.gd", spaced)
        self.assertEqual(self.run_codemap(repo, "--check").returncode, 0)

    def test_r2_h4_h5_h6_sidecar_excluded_triggers_deep_data_and_docs_symlink_hook(self) -> None:
        repo = self.base / "r2-h4-h5-h6"
        repo.mkdir()
        _git(repo, "init", "-q", "-b", "main")
        _git(repo, "config", "user.name", "OSS Tester")
        _git(repo, "config", "user.email", "tester@example.com")
        _git(repo, "config", "commit.gpgsign", "false")
        (repo / ".git" / "hooks" / "pre-commit").symlink_to(PRE_COMMIT)

        _write(repo / ".gitignore", "__pycache__/\n")
        _write(repo / "docs" / "CODEMAP.md", "# Self-managed\n")
        _write(repo / "app.py", "def ok():\n    return 1\n")
        _write(repo / "main.gd", 'extends Node\nconst R := "res://runtime.json"\n')
        _write(repo / "runtime.json", '{"ok": true}\n')
        _write(repo / ".codemap.json", json.dumps({"mode": "sidecar", "sidecar_path": "state.json"}) + "\n")
        self.assertEqual(self.run_codemap(repo, "--write").returncode, 0)
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "base sidecar", env=self.env)

        # R2-H5: 40KB deeply nested JSON in validly referenced runtime.json -> parsed:data, zero RecursionError!
        _write(repo / "runtime.json", ("[" * 20000) + ("]" * 20000))
        w_deep = self.run_codemap(repo, "--write")
        self.assertEqual(w_deep.returncode, 0, w_deep.stderr)
        self.assertNotIn("Traceback", w_deep.stderr)
        _git(repo, "add", "runtime.json", "state.json")
        for args in (["--check", "--json"], ["--check", "--staged", "--json"]):
            proc = self.run_codemap(repo, *args)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)
            rep = json.loads(proc.stdout)
            self.assertTrue(rep["ok"], rep)
            self.assertEqual(rep["source_count"], 3)  # app.py, main.gd, runtime.json
            self.assertEqual(rep["uncovered_count"], 0)
            self.assertIn("data:json", rep["langs"])
        _git(repo, "reset", "-q", "HEAD")
        _git(repo, "checkout", "-q", "HEAD", "--", "runtime.json", "state.json")

        # R2-H4: In sidecar mode, adding & staging excluded files (notes.md, docs/test.txt, a.png) MUST trigger stale + block pre-commit!
        for rel_excl, content in (
            ("notes.md", b"# note\n"),
            ("docs/test.txt", b"text\n"),
            ("a.png", b"\x89PNG\r\n\x1a\n\x00\x00"),
        ):
            _write_bytes(repo / rel_excl, content)
            _git(repo, "add", rel_excl)
            r_if = self.run_codemap(repo, "--check", "--staged", "--if-needed", "--json")
            self.assertEqual(r_if.returncode, 1, f"adding {rel_excl} in sidecar mode must trigger stale")
            self.assertEqual(json.loads(r_if.stdout)["state"], "stale")
            self.assertNotEqual(_git(repo, "commit", "-m", f"add {rel_excl} without sidecar update", env=self.env, check=False).returncode, 0)
            _git(repo, "reset", "-q", "HEAD", "--", rel_excl)
            (repo / rel_excl).unlink()

        # Pure M on app.py still skips cleanly under --if-needed & passes pre-commit
        _write(repo / "app.py", "def ok():\n    return 2\n")
        _git(repo, "add", "app.py")
        r_m = self.run_codemap(repo, "--check", "--staged", "--if-needed", "--json")
        self.assertEqual(r_m.returncode, 0)
        self.assertEqual(json.loads(r_m.stdout)["state"], "skipped-irrelevant")
        self.assertEqual(_git(repo, "commit", "-m", "modify app.py only", env=self.env, check=False).returncode, 0)

        # R2-H6: Parent directory `docs` replaced with symlink outside repo -> hook NEVER opens outside CODEMAP.md!
        lc = load_script("f_hook_lifecycle_r2_h6_test", LIFECYCLE)
        outside_docs = self.base / "outside-docs"
        outside_docs.mkdir()
        _write(outside_docs / "CODEMAP.md", "# Outside Secret Map\n")
        shutil.rmtree(repo / "docs")
        (repo / "docs").symlink_to(outside_docs)

        opened_paths: list[str] = []
        real_open = Path.open

        def spy_open(self_path, *a, **kw):
            opened_paths.append(str(self_path))
            return real_open(self_path, *a, **kw)

        with mock.patch.object(Path, "open", spy_open):
            h_sym = lc.codemap_session_hint(str(repo))
        self.assertIn("symlink", h_sym)
        self.assertFalse(any("CODEMAP.md" in p for p in opened_paths), f"hook must NEVER open symlinked docs/CODEMAP.md: {opened_paths}")

        # Restore real docs/ dir for M2 checks
        (repo / "docs").unlink()
        _write(repo / "docs" / "CODEMAP.md", ("\n" * 9000) + "# Real content after 9KB whitespace\n")
        h_indet = lc.codemap_session_hint(str(repo))
        self.assertIn("could not be confirmed", h_indet)
        self.assertNotIn("missing or empty", h_indet)

        # M2: Malformed / deep .codemap.json must NOT fall back to legacy-v1 on a self-managed map
        _write(repo / "docs" / "CODEMAP.md", "# Self-managed map\n")
        _write(repo / ".codemap.json", ("[" * 20000) + ("]" * 20000))
        h_bad_cfg = lc.codemap_session_hint(str(repo))
        self.assertIn(".codemap.json", h_bad_cfg)
        self.assertNotIn("legacy-v1", h_bad_cfg)

    def test_r3_h1_h2_h3_apostrophe_res_dash_sidecar_bash32_quote_zero_rm_and_m2(self) -> None:
        repo = self.base / "r3-fixes"
        repo.mkdir()
        _git(repo, "init", "-q", "-b", "main")
        _git(repo, "config", "user.name", "OSS Tester")
        _git(repo, "config", "user.email", "tester@example.com")
        _git(repo, "config", "commit.gpgsign", "false")
        (repo / ".git" / "hooks" / "pre-commit").symlink_to(PRE_COMMIT)

        _write(repo / ".gitignore", "__pycache__/\n")
        _write(repo / "docs" / "CODEMAP.md", "# Self-managed\n")
        _write(repo / "main.gd", "extends Node\nfunc boot():\n\tpass\n")
        _write(repo / "test_hero's.gd", "extends RefCounted\nfunc greet():\n\treturn 'hi'\n")
        _write(repo / "hero's.json", '{"hero": true}\n')
        _write(repo / ".codemap.json", json.dumps({"mode": "sidecar", "sidecar_path": "-state.json"}) + "\n")

        # R3-H3: --upgrade creating brand-new sidecar & AGENTS.md MUST emit zero `rm -f`
        up_new = self.run_codemap(repo, "--upgrade", "--with-agents")
        self.assertEqual(up_new.returncode, 0, up_new.stderr)
        self.assertNotIn("rm -f", up_new.stdout + up_new.stderr)
        self.assertIn("newly created", up_new.stdout)
        (repo / "AGENTS.md").unlink()
        self.assertEqual(self.run_codemap(repo, "--write").returncode, 0)

        # R3-H2a: `-state.json` commits cleanly through real /bin/bash f-pre-commit (exit 0!)
        _git(repo, "add", "-A")
        c_dash = _git(repo, "commit", "-m", "commit dash-leading sidecar", env=self.env, check=False)
        self.assertEqual(c_dash.returncode, 0, c_dash.stdout + c_dash.stderr)
        # Also invoke /bin/bash directly on f-pre-commit when modifying -state.json
        self.assertEqual(self.run_codemap(repo, "--check").returncode, 0)
        self.assertEqual(self.run_codemap(repo, "--check", "--staged").returncode, 0)

        # R3-H1: Adding apostrophe res:// refs in main.gd rescues test_hero's.gd & hero's.json (live + staged!)
        base_rep = json.loads(self.run_codemap(repo, "--check", "--json").stdout)
        self.assertEqual(base_rep["source_count"], 1)  # only main.gd before refs
        _write(
            repo / "main.gd",
            'extends Node\n'
            'const HERO = preload("res://test_hero\'s.gd")\n'
            'const DATA = "res://hero\'s.json"\n',
        )
        _git(repo, "add", "main.gd")
        for check_args in (["--check", "--json"], ["--check", "--staged", "--json"], ["--check", "--staged", "--if-needed", "--json"]):
            dr = self.run_codemap(repo, *check_args)
            self.assertEqual(dr.returncode, 1, f"apostrophe res:// ref must trigger stale for {check_args}")
            dr_data = json.loads(dr.stdout)
            self.assertEqual(dr_data["state"], "stale")
            self.assertEqual(dr_data["source_count"], 3, dr_data)
            self.assertNotEqual(dr_data["tree_sha256"], base_rep["tree_sha256"])
        self.assertEqual(self.run_codemap(repo, "--write").returncode, 0)
        _git(repo, "add", "--", "-state.json")
        self.assertEqual(_git(repo, "commit", "-m", "rescue apostrophe res refs", env=self.env, check=False).returncode, 0)
        self.assertEqual(self.run_codemap(repo, "--check").returncode, 0)

        # R3-H2b: Apostrophe + space path `map metadata/owner's state.json` under macOS /bin/bash 3.2
        ap_path = "map metadata/owner's state.json"
        _git(repo, "rm", "-q", "--", "-state.json")
        _write(repo / ".codemap.json", json.dumps({"mode": "sidecar", "sidecar_path": ap_path}) + "\n")
        self.assertEqual(self.run_codemap(repo, "--write").returncode, 0)
        _git(repo, "add", "--", ".codemap.json", ap_path)
        self.assertEqual(_git(repo, "commit", "-m", "switch to apostrophe sidecar", env=self.env, check=False).returncode, 0)
        # Add trailing newline (unstaged) and trigger f-pre-commit via /bin/bash directly
        _write(repo / "extra.gd", "extends Node\n")
        _git(repo, "add", "extra.gd")
        self.assertEqual(self.run_codemap(repo, "--write").returncode, 0)
        _git(repo, "add", "--", ap_path)
        (repo / ap_path).write_bytes((repo / ap_path).read_bytes() + b"\n")
        pc_ap = subprocess.run(
            ["/bin/bash", str(PRE_COMMIT)], cwd=repo, env=self.env, capture_output=True, text=True, check=False
        )
        self.assertEqual(pc_ap.returncode, 1, pc_ap.stdout + pc_ap.stderr)
        run_line = next((ln.split("Run: ", 1)[1].strip() for ln in pc_ap.stderr.splitlines() if "Run: git add -- " in ln), "")
        self.assertTrue(run_line, f"missing quoted git add hint in:\n{pc_ap.stderr}")
        self.assertEqual(
            subprocess.run(["/bin/bash", "-n"], input=run_line + "\n", text=True, capture_output=True, check=False).returncode,
            0,
            f"/bin/bash -n rejected quoted hint: {run_line!r}",
        )
        self.assertEqual(shlex.split(run_line), ["git", "add", "--", ap_path])

        # M2: Semantically invalid .codemap.json in hook MUST point to .codemap.json & --doctor, NEVER legacy-v1
        lc = load_script("f_hook_lifecycle_r3_m2_test", LIFECYCLE)
        for bad_cfg in ({"mode": "other"}, {"mode": False}, {"include": 1}, {"max_lines": True}):
            _write(repo / ".codemap.json", json.dumps(bad_cfg) + "\n")
            hint = lc.codemap_session_hint(str(repo))
            self.assertIn(".codemap.json", hint, f"bad_cfg={bad_cfg!r}: {hint}")
            self.assertIn("--doctor", hint, f"bad_cfg={bad_cfg!r}: {hint}")
            self.assertNotIn("legacy-v1", hint, f"bad_cfg={bad_cfg!r}: {hint}")

    def test_r4_h1_sidecar_gitlink_submodule_live_and_staged_parity(self) -> None:
        # Local offline gitlink fixture (mode 160000 + .gitmodules, zero network): empty dir AND populated dir
        sub = self.base / "r4-sub-origin"
        sub.mkdir()
        _git(sub, "init", "-q", "-b", "main")
        _write(sub / "lib.gd", "extends Node\n")
        _git(sub, "add", "lib.gd")
        _git(sub, "commit", "-q", "-m", "sub init")
        sub_sha = _git(sub, "rev-parse", "HEAD").stdout.strip()

        repo = self.base / "r4-gitlink-repo"
        repo.mkdir()
        _git(repo, "init", "-q", "-b", "main")
        _git(repo, "config", "user.name", "OSS Tester")
        _git(repo, "config", "user.email", "tester@example.com")
        _git(repo, "config", "commit.gpgsign", "false")
        (repo / ".git" / "hooks" / "pre-commit").symlink_to(PRE_COMMIT)

        _write(repo / ".gitignore", "__pycache__/\nbuild.log\n")
        _write(repo / "docs" / "CODEMAP.md", "# Self-managed\n")
        _write(repo / "main.gd", "extends Node\nfunc go():\n\tpass\n")
        _write(repo / ".codemap.json", json.dumps({"mode": "sidecar"}) + "\n")
        _write(repo / ".gitmodules", '[submodule "addon"]\n\tpath = addon\n\turl = ../r4-sub-origin\n')

        # R5-H1: Unborn HEAD (BEFORE initial commit!) with populated submodule checkout, gitignored file, and dir symlink!
        shutil.copytree(sub, repo / "addon")
        _write(repo / "build.log", "ignored build output\n")
        (repo / "alias").symlink_to("docs")
        _git(repo, "add", "--", ".gitignore", "docs/CODEMAP.md", "main.gd", ".codemap.json", ".gitmodules", "addon", "alias")
        self.assertTrue(_git(repo, "ls-files", "--stage", "--", "addon").stdout.startswith(f"160000 {sub_sha}"))
        self.assertEqual(self.run_codemap(repo, "--write").returncode, 0)
        _git(repo, "add", "--", "docs/codemap-state.json")

        for check_args in (["--check", "--json"], ["--check", "--staged", "--json"], ["--check", "--staged", "--if-needed", "--json"]):
            p = self.run_codemap(repo, *check_args)
            self.assertEqual(p.returncode, 0, f"unborn HEAD {check_args}: {p.stdout}{p.stderr}")
            d = json.loads(p.stdout)
            self.assertEqual(d["state"], "v2-sidecar-fresh")
            self.assertEqual(d["source_count"], 1)  # only main.gd (NOT addon/lib.gd!)
            self.assertEqual(d["excluded_breakdown"].get("symlinks"), 1)  # alias -> docs
            self.assertNotIn("docs_and_config", d["excluded_breakdown"])  # build.log ignored by .gitignore!

        unborn_live = json.loads(self.run_codemap(repo, "--check", "--json").stdout)
        unborn_staged = json.loads(self.run_codemap(repo, "--check", "--staged", "--json").stdout)
        self.assertEqual(unborn_live["tracked_total"], unborn_staged["tracked_total"])
        self.assertEqual(unborn_live["excluded_count"], unborn_staged["excluded_count"])
        self.assertEqual(unborn_live["excluded_breakdown"], unborn_staged["excluded_breakdown"])
        self.assertEqual(unborn_live["tree_sha256"], unborn_staged["tree_sha256"])

        pc_unborn = subprocess.run(["/bin/bash", str(PRE_COMMIT)], cwd=repo, env=self.env, capture_output=True, text=True, check=False)
        self.assertEqual(pc_unborn.returncode, 0, pc_unborn.stdout + pc_unborn.stderr)
        fc_unborn = subprocess.run(["bash", str(F_CHECK), str(repo)], env=self.env, capture_output=True, text=True, check=False)
        self.assertEqual(fc_unborn.returncode, 0, fc_unborn.stdout + fc_unborn.stderr)

        # Complete initial commit cleanly through f-pre-commit!
        c_init = _git(repo, "commit", "-m", "init with populated gitlink, gitignore, and dir symlink", env=self.env, check=False)
        self.assertEqual(c_init.returncode, 0, c_init.stdout + c_init.stderr)

        # Now also verify with HEAD present: both empty-dir and populated-dir gitlink checkouts
        _git(repo, "switch", "-q", "-c", "feat/gitlink-check")
        for label, populate in (("empty-dir", False), ("populated-dir", True)):
            with self.subTest(gitlink_dir=label):
                if not populate:
                    shutil.rmtree(repo / "addon")
                    (repo / "addon").mkdir()
                else:
                    shutil.copytree(sub, repo / "addon", dirs_exist_ok=True)
                self.assertEqual(self.run_codemap(repo, "--write").returncode, 0)
                # Stage a real edit so /bin/bash f-pre-commit runs the full staged CODEMAP gate (not early-exit 0)
                _write(repo / "main.gd", f"extends Node\nfunc go():\n\treturn {1 if populate else 0}\n")
                _git(repo, "add", "--", "main.gd", "docs/codemap-state.json")
                live_p = self.run_codemap(repo, "--check", "--json")
                staged_p = self.run_codemap(repo, "--check", "--staged", "--json")
                ifn_p = self.run_codemap(repo, "--check", "--staged", "--if-needed", "--json")
                self.assertEqual(live_p.returncode, 0, live_p.stdout + live_p.stderr)
                self.assertEqual(staged_p.returncode, 0, staged_p.stdout + staged_p.stderr)
                self.assertEqual(ifn_p.returncode, 0, ifn_p.stdout + ifn_p.stderr)
                live_d = json.loads(live_p.stdout)
                staged_d = json.loads(staged_p.stdout)
                self.assertEqual(live_d["state"], "v2-sidecar-fresh")
                self.assertEqual(staged_d["state"], "v2-sidecar-fresh")
                self.assertEqual(json.loads(ifn_p.stdout)["state"], "v2-sidecar-fresh")
                self.assertEqual(live_d["tracked_total"], staged_d["tracked_total"])
                self.assertEqual(live_d["excluded_count"], staged_d["excluded_count"])
                self.assertEqual(live_d["excluded_breakdown"], staged_d["excluded_breakdown"])

                pc = subprocess.run(["/bin/bash", str(PRE_COMMIT)], cwd=repo, env=self.env, capture_output=True, text=True, check=False)
                self.assertEqual(pc.returncode, 0, pc.stdout + pc.stderr)
                fc = subprocess.run(["bash", str(F_CHECK), str(repo)], env=self.env, capture_output=True, text=True, check=False)
                self.assertEqual(fc.returncode, 0, fc.stdout + fc.stderr)
                pf = subprocess.run(
                    [sys.executable, "-B", str(PREFLIGHT), "--local-only", "--base", "main", "--repo", str(repo), "--json"],
                    env=self.env, capture_output=True, text=True, check=False,
                )
                self.assertEqual(pf.returncode, 0, pf.stdout + pf.stderr)
                self.assertEqual(json.loads(pf.stdout)["codemap"]["state"], "v2-sidecar-fresh")


if __name__ == "__main__":
    unittest.main()
