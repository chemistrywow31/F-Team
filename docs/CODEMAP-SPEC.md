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
  1. **Parsed (`parsed_count`)**: Python (`ast` + python shebang), Godot (`.gd`, `.tscn`, `.tres`, `.res`, `.gdshader`, `.gdshaderinc`, `project.godot` promoting `run/main_scene` and `[autoload]`, `export_presets.cfg`), compact table-driven regex languages (`.go`, `.ts/.tsx/.js/.mjs/.cjs`, `.sh/.bash/.zsh` + shebang, `.rs`, `.c/.cc/.cpp/.h/.hpp`, `.cs`, `.java/.kt`, `.swift`, `.rb`, `.php`, `.lua`, `.dart`, `.sql`), and build scripts (`Makefile`, `Dockerfile`, `Justfile`).
  2. **Fallback (`fallback_count`)**: Non-binary files with unrecognized extensions (or `.codemap.json` `extra_code_extensions`) are classified as `unknown:<ext>` (safely URL-encoded in `langs=`), listed explicitly in the dedicated `## 5. Unknown-Language Files (Filename Fallback)` section without competing against parsed representative slots, and included in `tree_sha256`.
  3. **Excluded (`excluded_count` + `excluded_breakdown`)**: Godot 4 sidecars (`*.import`, `*.uid`), dotfiles, extensionless metadata (`LICENSE`, `VERSION`, `README`, etc.), docs/data/config/lock/i18n files, binary media/font/archive assets, tests/fixtures/vendor dirs, and `.codemap.json` exclusions.
  4. **Uncovered (`uncovered_count`)**: Any candidate file that fails I/O/decode/classification or fails post-scan coverage verification. Any `uncovered_count > 0` fails `--check` with exit `1`.

## 3. Optional `.codemap.json`

Optional zero-config JSON file at repository root (malformed JSON or invalid schema exits `2`):

```json
{
  "max_lines": 160,
  "exclude": ["generated/**"],
  "entrypoints": ["cmd/server/main.go"],
  "shared_globs": ["core/**/*.gd"],
  "extra_code_extensions": [".wgsl"],
  "ignore_unknown_extensions": [".dat"]
}
```

## 4. CLI Modes & Exit Codes

```bash
f-codemap . --write [--allow-empty] [--max-lines 160]
f-codemap . --check [--staged] [--if-needed] [--json] [--allow-empty]
f-codemap . --doctor [--json]
f-codemap . --upgrade [--dry-run] [--with-agents]
```

| `--check` Exit | Meaning |
|---|---|
| `0` | `docs/CODEMAP.md` exists, `<=max_lines`, `schema>=2` matches source tree (or Git index with `--staged`), `uncovered_count == 0`, markers intact (or 0-source repo with `--allow-empty` / unborn-HEAD initial scaffold in `--staged` mode). |
| `1` | Blocking failure: `missing`, `missing-from-index`, `legacy-v1`, `stale`, `uncovered`, `broken-markers`, `project-managed`, `symlink-target`, `empty-head-root`, `empty-source-tree`, `git-error`, or `over-budget`. |
| `2` | Invalid CLI usage or malformed `.codemap.json`. |

## 5. Harness Auto-Activation & Mechanical Gates

- **`f-hook-lifecycle` (`session-start`)**: O(1) single-file tail read (last 8 KB, zero repo scan / zero subprocesses) inspecting the last non-blank line of `docs/CODEMAP.md` for `CODEMAP_META` to inject map status (`missing`, `legacy-v1`, or `v2`) and read/check hints.
- **`f-pre-commit`**: Queries staged diffs with `--diff-filter=ACDMR -z` and invokes `f-codemap . --check --staged --if-needed` (verifying exact Git index contents, `.codemap.json`, and staged `docs/CODEMAP.md` via the same classifier, catching pure `git rm`, `git rm --cached`, renames, ignored/missing index maps, and unstaged worktree `docs/CODEMAP.md`). Fails closed if `f-codemap` is missing.
- **`f-check`**: Runs `f-codemap . --check` directly in one pass (no duplicate pre-scan, zero SIGPIPE false green on large non-standard repos); fails closed if `f-codemap` is missing; prints a visible notice when skipped via `FTEAM_PREFLIGHT_CODEMAP_DONE=1`.
- **`f-ship-preflight`**: Runs a dedicated fail-closed `codemap` gate (`f-codemap --check --json`) once before `f-check`, exporting `FTEAM_PREFLIGHT_CODEMAP_DONE=1` to avoid duplicate scans.
- **`f-new-project`**: Supports `--stack auto|python|node|go|godot|mixed` (default `auto`), writes `AGENTS.md`, attaches `f-pre-commit`, generates v2 `docs/CODEMAP.md`, and uses `--allow-empty` only for genuinely fresh 0-source scaffolds (unborn `HEAD` and empty Git index).
- **`f-verify --repo <path>`**: Read-only workstation check plus `f-codemap --doctor` summary for the target repository.
- **Explicit non-silent opt-out**: Set `FTEAM_SKIP_CODEMAP=1` to bypass the CODEMAP gate in `f-pre-commit`, `f-check`, or `f-ship-preflight` (always prints a visible `SKIPPED (FTEAM_SKIP_CODEMAP=1)` notice).

## 6. Safe Reversible Upgrade for Existing Projects

```bash
f-codemap . --doctor
f-codemap . --upgrade --dry-run
f-codemap . --upgrade                  # add --with-agents to append the 2-line rule to AGENTS.md if missing
f-codemap . --check
```

- Backups are stored strictly **outside the working tree**: `<gitdir>/codemap-backups/<UTC-ts>/` in git repos (resolving the full path to reject symlinks escaping `<gitdir>`, leaving `git status` clean) or `${XDG_STATE_HOME:-$HOME/.local/state}/f-team/codemap-backups/<repo-hash>/<UTC-ts>/` in non-git dirs (falling back outside the repo if resolved path lies in-tree), with exact `cp` and `rm -f --` restore commands printed.
- Re-running `f-codemap . --upgrade` and `f-codemap . --check` after upgrade is idempotent (`0` diff, exit `0`).
