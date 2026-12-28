# Universal Dynamic Code Map Specification (`f-codemap` v2)

Canonical specification for `docs/CODEMAP.md`, coverage & staleness gates, anti-destruction guardrails, and safe reversible upgrades across any repository or language stack.

## 1. Compatibility & Anti-Destruction Contract

1. **Canonical Entry Map**: `docs/CODEMAP.md` (`<=160` lines unified budget across projects and skills; overridable via `.codemap.json`).
2. **Human / Project-Owned Block** (preserved byte-for-byte on every `--write` and `--upgrade`):
   ```markdown
   <!-- MANUAL_NOTES_START -->
   ...
   <!-- MANUAL_NOTES_END -->
   ```
   Each marker must appear exactly once, on its own line, with `START` before `END`.
3. **Non-Overlapping Detail Paths**: Deep project-specific sub-maps live under `docs/codemap/` (e.g. `docs/codemap/index.md`) or `docs/CODEMAP-*.md` and are linked from inside `MANUAL_NOTES`. `f-codemap` never writes, modifies, or deletes `docs/codemap/**` or `docs/CODEMAP-*.md`.
4. **Fail-Closed Anti-Destruction Guardrails (`--write` and `--upgrade`)**:
   - **Multiline `MANUAL_NOTES` budget**: Physical lines of `MANUAL_NOTES` are counted accurately. Only auto-generated index rows shrink to fit `max_lines`; if `MANUAL_NOTES` plus mandatory headers/footer alone exceed `max_lines`, `f-codemap` exits `1` and leaves the original file byte-for-byte intact.
   - **Marker, outside-content (`auto_sha256`), encoding & symlink guards**: Missing, unpaired, reversed, or duplicated markers, symlinks along the target/parent path, or non-UTF-8 bytes outside `MANUAL_NOTES` force fail-closed exit `1` while leaving the original file byte-for-byte intact. For v2 maps, `auto_sha256` cryptographically hashes all generator-owned raw bytes outside `MANUAL_NOTES` (before `MANUAL_NOTES_START` + `\0` + everything after `MANUAL_NOTES_END` through EOF, including the `CODEMAP_META` line with `auto_sha256=0000000000000000` placeholder), so any hand-written edit outside `MANUAL_NOTES`—including inside `CODEMAP_META` or trailing whitespace/newlines—immediately fails closed (`project-managed`, bytes preserved) while allowing unrestricted editing inside `MANUAL_NOTES` and arbitrary valid language/Godot/Unicode names without brittle symbol regexes. Pre-v2 maps (no `CODEMAP_META`) are validated strictly against legacy v1 structure (historical v1 entrypoint names and Python `str.isidentifier()` for symbols). `MANUAL_NOTES` is sliced and reassembled as raw bytes (preserving CRLF and raw bytes verbatim), writes use same-directory temp files with atomic `os.replace`, and `CODEMAP_META` inside `MANUAL_NOTES` is never accepted as a valid footer.
5. **Deterministic Machine Fingerprint Footer**:
   ```markdown
   <!-- CODEMAP_META schema=2 source_count=<N> parsed_count=<P> fallback_count=<F> excluded_count=<E> uncovered_count=<U> tree_sha256=<16-hex> auto_sha256=<16-hex> langs=<csv> -->
   ```
   `tree_sha256` hashes the sorted `(rel_path, classification)` list across all non-excluded source files (`parsed + fallback`), immediately catching any add, delete, or same-directory rename. `auto_sha256` hashes all generator-owned raw bytes outside `MANUAL_NOTES` through EOF (with `auto_sha256=0000000000000000` placeholder in the footer).

## 2. Strict Enumeration & 4-Bucket Partition Invariant

- **Git worktree safety**: Display title resolves from `git rev-parse --git-common-dir` (safe in linked child worktrees), while scanning always targets the current worktree. On a git repo with an existing `HEAD`, empty `git ls-files --cached -z` never falls back to `os.walk` (fails closed with exit `1` unless `--allow-empty` is passed, and lists active sibling worktrees). Non-empty repos enumerate `git ls-files --cached --others --exclude-standard -z` minus deleted files.
- **4-Bucket Partition Invariant**:
  `tracked_total == parsed_count + fallback_count + excluded_count + uncovered_count`
  1. **Parsed (`parsed_count`)**: Python (`ast` + python shebang), Godot (`.gd`, `.tscn`, `.tres`, `.res`, `.gdshader`, `.gdshaderinc`, `project.godot` promoting `run/main_scene` and `[autoload]`, `export_presets.cfg`), compact table-driven regex languages (`.go`, `.ts/.tsx/.js/.mjs/.cjs`, `.sh/.bash/.zsh` + shebang, `.rs`, `.c/.cc/.cpp/.h/.hpp`, `.cs`, `.java/.kt`, `.swift`, `.rb`, `.php`, `.lua`, `.dart`, `.sql`), build scripts (`Makefile`, `Dockerfile`, `Justfile`), plus runtime structured data files (`.json`, `.jsonc`, `.jsonl`, `.csv`, `.tsv`, `.yaml`, `.yml`, `.toml`, `.xml`, `.ini`, `.cfg`) included via `.codemap.json` `include` or Godot `res://` runtime reference protection (classified as `parsed:data` with `data:<ext>` language tags; readable non-UTF-8 structured data retains path classification in `parsed:data` while true I/O errors and code decode failures still land in `uncovered`).
  - **Runtime reference protection (zero-config, zero extra disk I/O)**: While parsing inherently non-test Godot runtime files (`.gd`, `.tscn`, `.tres`, `project.godot`) already in memory (including exact Git index blobs in `--staged` mode), `f-codemap` strips unquoted `#`/`;` comments and extracts repo-relative `res://<path>` literals transitively (up to 2 hops; test-named files included manually never seed hop 0, while runtime-rescued `test_*.gd` chains may seed hop 2). Any referenced tracked non-symlink file with a code or structured-data extension automatically cancels built-in `TEST_RE` (`^test_`) and `DOCS_AND_CONFIG_EXTS` exclusions (never pulling in media/font/license `.png`/`.ogg`/`.wav`/`.ttf`/`.txt`/`.md` files and never overriding explicit `.codemap.json` `exclude`).
  2. **Fallback (`fallback_count`)**: Non-binary files with unrecognized extensions (or `.codemap.json` `extra_code_extensions`) are classified as `unknown:<ext>` (safely URL-encoded in `langs=`), listed explicitly in the dedicated `## 5. Unknown-Language Files (Filename Fallback)` section without competing against parsed representative slots, and included in `tree_sha256`.
  3. **Excluded (`excluded_count` + `excluded_breakdown`)**: Symlinks (`symlinks`, both worktree symlinks and Git index mode `120000`, never read), Godot 4 sidecars (`*.import`, `*.uid`), dotfiles, extensionless metadata (`LICENSE`, `VERSION`, `README`, etc.), docs/data/config/lock/i18n files, binary media/font/archive assets, tests/fixtures/vendor dirs, and `.codemap.json` exclusions (user `exclude` always takes precedence over `include` and `res://` rescue).
  4. **Uncovered (`uncovered_count`)**: Any candidate source file that fails I/O/code-decode/classification or fails post-scan coverage verification. Any `uncovered_count > 0` fails `--check` with exit `1`.

## 3. Optional `.codemap.json`

Optional zero-config JSON file at repository root (malformed JSON, symlink `.codemap.json`, invalid types, case-colliding or unsafe `sidecar_path` exits `2`):

```json
{
  "mode": "managed",
  "sidecar_path": "docs/codemap-state.json",
  "max_lines": 160,
  "include": ["story/missions.json", "proto/test_*.gd"],
  "exclude": ["generated/**"],
  "entrypoints": ["cmd/server/main.go"],
  "shared_globs": ["core/**/*.gd"],
  "extra_code_extensions": [".wgsl"],
  "ignore_unknown_extensions": [".dat"]
}
```

- **`include`** (optional list of paths/globs): Overrides built-in `TEST_RE` and structured-data exclusions for code, structured data (`.json`/`.jsonc`/`.jsonl`/`.csv`/`.tsv`/`.yaml`/`.yml`/`.toml`/`.xml`/`.ini`/`.cfg`), and unknown-language code extensions across any stack (explicit user `exclude` always wins; broad globs never pull in `.txt`/`.md`/`.rst`/media/fonts/sidecars/`LICENSE`/lockfiles). Structured data extensions included this way are classified as `parsed:data`, counted in `source_count`/`parsed_count`, hashed into `tree_sha256`, and trigger `--check --staged --if-needed`.
- **`mode`** (optional `"managed"` default, or `"sidecar"`):
  - `"managed"` (default): `f-codemap` generates and verifies `docs/CODEMAP.md` directly with fail-closed `project-managed` protection.
  - `"sidecar"`: Non-destructive coexistence for repositories with a self-managed `docs/CODEMAP.md`. `f-codemap` **never writes or modifies `docs/CODEMAP.md`** (only verifies it exists and is non-empty) and stores deterministic `schema: 2` state in `sidecar_path` (default `"docs/codemap-state.json"`, validated case-insensitively as a safe repo-relative path—never `docs/CODEMAP.md`, `docs/codemap/**`, `docs/CODEMAP-*.md`, `.codemap.json`, `AGENTS.md`, `CLAUDE.md`, any `.git` segment, a case-colliding tracked alias, a symlink, or outside the repo). `--write`/`--upgrade` creates `sidecar_path` only when absent (`not lexists`) and refuses to overwrite any existing file (including unreadable, empty/whitespace-only, non-sidecar, or unknown-schema files) unless it is verified as a valid `schema == 2` sidecar JSON; writes also fail closed when `uncovered_count > 0` so valid sidecar state is never corrupted. Sidecar JSON strictly requires exact `schema == 2` (unknown future schema versions fail closed as `invalid-sidecar` rather than silently downgrading), its exact 11-key whitelist, non-negative integer counts, internal partition/breakdown invariants, and full parity with the live/staged scan. In Git repos with `HEAD`, live full-repo `--check` (`f-check`, `f-ship-preflight`) verifies `sidecar_path` is tracked as a regular file in the Git index with zero unstaged diffs (while checking `docs/CODEMAP.md` on disk as existing & non-empty); `--check --staged` and `f-pre-commit` additionally verify that `docs/CODEMAP.md` and `.codemap.json` are staged in the Git index.

## 4. CLI Modes & Exit Codes

```bash
f-codemap . --write [--allow-empty] [--max-lines 160]
f-codemap . --check [--staged] [--if-needed] [--json] [--allow-empty]
f-codemap . --doctor [--json]
f-codemap . --upgrade [--dry-run] [--with-agents] [--adopt-manual]
```

| `--check` Exit | Meaning |
|---|---|
| `0` | `v2-fresh` (managed `docs/CODEMAP.md` `<=max_lines`, `schema>=2` matches live/index tree, `uncovered_count == 0`, markers intact) or `v2-sidecar-fresh` (`mode: "sidecar"`, non-empty `docs/CODEMAP.md`, strict sidecar JSON matches live/index `tree_sha256`, bucket counts, `langs`, and `excluded_breakdown`, tracked & staged in Git repos with `HEAD`, `uncovered_count == 0`), or 0-source repo with `--allow-empty` / unborn-HEAD initial scaffold in `--staged` mode. |
| `1` | Blocking failure: `missing`, `missing-from-index`, `empty-codemap`, `invalid-sidecar`, `unreadable-sidecar`, `untracked-sidecar`, `unstaged-sidecar`, `legacy-v1`, `stale`, `uncovered`, `broken-markers`, `project-managed`, `symlink-target`, `empty-head-root`, `empty-source-tree`, `git-error`, or `over-budget`. |
| `2` | Invalid CLI usage, malformed/symlink `.codemap.json`, invalid `mode`/`include` type, or unsafe/case-colliding/symlink `sidecar_path`. |

## 5. Harness Auto-Activation & Mechanical Gates

- **`f-hook-lifecycle` (`session-start`)**: Bounded O(1) zero-subprocess informational hint (`exit 0`, validates `docs` parent & `docs/CODEMAP.md` are non-symlink inside repo before opening, reads at most 64 KB for `.codemap.json`/sidecar or 8 KB for `docs/CODEMAP.md`, requires exact `schema == 2` for sidecar state, and degrades cleanly on oversized/deeply-nested/invalid JSON or indeterminate leading whitespace without echoing raw invalid paths or control characters).
- **`f-pre-commit`**: Queries staged diffs with `--diff-filter=ACDMRT -z` (catching adds, copies, deletes, modifications, renames, and symlink typechanges `T`), skips reading symlinks before grep/syntax checks, triggers `f-codemap . --check --staged --if-needed` on `A/D/R/C/T` (including any `A/D/R/C/T` of excluded files in `mode: "sidecar"`), CODEMAP/config/sidecar edits, and Godot reference-carrier (`M` on `.gd`/`.tscn`/`.tres`/`project.godot`) edits, blocks unstaged/untracked `docs/CODEMAP.md` and sidecar files, and accepts `v2-fresh`, `v2-sidecar-fresh`, or `skipped-irrelevant`. Fails closed if `f-codemap` is missing.
- **`f-check`**: Runs `f-codemap . --check` directly in one pass (accepts `v2-fresh` or `v2-sidecar-fresh`, strictly rejecting `staged: true` or `skipped-irrelevant`); fails closed if `f-codemap` is missing; prints a visible notice when skipped via `FTEAM_PREFLIGHT_CODEMAP_DONE=1`.
- **`f-ship-preflight`**: Runs a dedicated fail-closed `codemap` gate (`f-codemap --check --json`, accepting `v2-fresh` or `v2-sidecar-fresh`) once before `f-check`, exporting `FTEAM_PREFLIGHT_CODEMAP_DONE=1` to avoid duplicate scans.
- **`f-new-project`**: Supports `--stack auto|python|node|go|godot|mixed` (default `auto`), writes `AGENTS.md`, attaches `f-pre-commit`, generates v2 `docs/CODEMAP.md`, and uses `--allow-empty` only for genuinely fresh 0-source scaffolds (unborn `HEAD` and empty Git index).
- **`f-verify --repo <path>`**: Read-only workstation check plus `f-codemap --doctor` summary for the target repository (`AGENTS.md` wiring reports `configured`, `configured-custom`, `missing-codemap-rule`, or `missing`).
- **Explicit non-silent opt-out**: Set `FTEAM_SKIP_CODEMAP=1` to bypass the CODEMAP gate in `f-pre-commit`, `f-check`, or `f-ship-preflight` (always prints a visible `SKIPPED (FTEAM_SKIP_CODEMAP=1)` notice).

## 6. Safe Reversible Upgrade, Coexistence & Voluntary Adoption

### 6.1 Legacy v1 -> v2 Upgrade

```bash
f-codemap . --doctor
f-codemap . --upgrade --dry-run
f-codemap . --upgrade                  # add --with-agents to append the 2-line rule to AGENTS.md if missing
f-codemap . --check
```

### 6.2 Project-Managed Maps: Coexistence (`sidecar`) vs. Voluntary Adoption (`--adopt-manual`)

By default, any non-v1/v2 `docs/CODEMAP.md` fails closed (`project-managed`, bytes preserved). Repositories with a hand-maintained or tool-managed `docs/CODEMAP.md` have two explicit opt-in paths:

1. **Option A — Non-Destructive Coexistence (`mode: "sidecar"`)**: Keep `docs/CODEMAP.md` and `docs/codemap/**` 100% untouched while enabling full dynamic `tree_sha256` & `uncovered_count == 0` enforcement:
   ```bash
   # Add {"mode": "sidecar"} (optional "sidecar_path", default "docs/codemap-state.json") to .codemap.json
   f-codemap . --write
   git add .codemap.json docs/codemap-state.json   # required in Git repos with HEAD before live --check
   f-codemap . --check                             # PASS (v2-sidecar-fresh)
   ```
2. **Option B — Explicit Voluntary Migration (`--upgrade --adopt-manual`)**: Allowed **only** when existing `docs/CODEMAP.md` has unique standalone `MANUAL_NOTES_START..END` markers and **zero non-blank bytes outside `MANUAL_NOTES`** (or is already a v2 map with strictly `0 diff` on idempotent re-run). Missing files, legacy v1 maps, stale v2 maps with pending updates, files with any non-blank outside bytes, or broken markers all fail closed (exit `1`, bytes untouched—use `--write` for new maps and plain `--upgrade` without `--adopt-manual` for normal v1/v2 updates):
   ```bash
   f-codemap . --upgrade --adopt-manual --dry-run
   f-codemap . --upgrade --adopt-manual
   f-codemap . --check                             # PASS (v2-fresh)
   ```

- Backups are stored strictly **outside the working tree**: `<gitdir>/codemap-backups/<UTC-ts>/` in git repos (resolving the full path to reject symlinks escaping `<gitdir>`, leaving `git status` clean) or `${XDG_STATE_HOME:-$HOME/.local/state}/f-team/codemap-backups/<repo-hash>/<UTC-ts>/` in non-git dirs (falling back outside the repo if resolved path lies in-tree), with exact `cp --` restore commands printed for modified existing files and non-destructive newly-created file notices (zero `rm -f` suggestions).
- Re-running `f-codemap . --upgrade` and `f-codemap . --check` after upgrade is idempotent (`0` diff, exit `0`).
