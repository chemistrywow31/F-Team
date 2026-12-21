#!/usr/bin/env bash
# install.sh — Idempotent zero-to-one installer for F-Team.
# Symlinks every CLI under bin/ (f-ship-preflight included) into <prefix>/bin, optionally links every
# portable skill under skills/ (ship-review included) for Claude Code / Codex / Antigravity / Grok,
# creates ~/.config/f-team/config.env if missing, and (with --with-hooks) merges the safety
# guard + lifecycle hooks into each installed runner via `f-hooks install` — an idempotent,
# backup-first, append-only merge that never clobbers existing user hooks or rules.
set -euo pipefail

# Also sourced by f-bootstrap, which defers the receipt until its final install step.
record_version() {
  python3 -IB - "$1/VERSION" "$2/installed-version" <<'PY'
import os
import stat
import sys
import tempfile
from pathlib import Path

source, marker = map(Path, sys.argv[1:])
data = source.read_bytes()
if not marker.is_symlink() and marker.is_file() and marker.read_bytes() == data and stat.S_IMODE(marker.stat().st_mode) == 0o600:
    sys.exit(0)
with tempfile.NamedTemporaryFile(dir=marker.parent, delete=False) as out:
    try:
        out.write(data)
        out.close()
        os.replace(out.name, marker)
    finally:
        Path(out.name).unlink(missing_ok=True)
PY
}

if [ "${BASH_SOURCE[0]}" != "$0" ]; then
  return 0
fi

usage() {
  cat <<'EOF'
Usage: ./install.sh [OPTIONS]

Options:
  --dry-run       Show planned actions without modifying any files
  --prefix DIR    Install binaries into DIR/bin (default: $HOME/.local)
  --force         Replace existing symlinks pointing to a different target (prints previous target)
  --with-skills   Symlink portable skills into $HOME/.agents/skills/ (shared; read by Antigravity)
  --with-claude   Also link skills into $HOME/.claude/skills/ (and wire Claude Code with --with-hooks)
  --with-grok     Also link skills into $HOME/.grok/skills/ (and wire Grok CLI with --with-hooks)
  --with-codex    Also link skills into $HOME/.codex/skills/ (and wire Codex with --with-hooks)
  --with-agy      Force-wire Antigravity / Gemini with --with-hooks
  --with-hooks    Merge safety guard + lifecycle hooks + guardrail rules into every installed
                  runner (idempotent, non-destructive; see `f-hooks install --help`)
  -h, --help      Show this help message
EOF
}

DRY_RUN=0
FORCE=0
PREFIX="${HOME}/.local"
WITH_SKILLS=0
WITH_CLAUDE=0
WITH_GROK=0
WITH_CODEX=0
WITH_AGY=0
WITH_HOOKS=0
HOOKS_BY_CALLER=0
VERSION_BY_CALLER=0

while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) DRY_RUN=1; shift ;;
    --force) FORCE=1; shift ;;
    --prefix)
      [ $# -ge 2 ] || { echo "ERROR: --prefix requires a directory argument" >&2; exit 2; }
      PREFIX="$2"; shift 2
      ;;
    --with-skills) WITH_SKILLS=1; shift ;;
    --with-claude) WITH_CLAUDE=1; WITH_SKILLS=1; shift ;;
    --with-grok) WITH_GROK=1; WITH_SKILLS=1; shift ;;
    --with-codex) WITH_CODEX=1; WITH_SKILLS=1; shift ;;
    --with-agy) WITH_AGY=1; shift ;;
    --with-hooks) WITH_HOOKS=1; shift ;;
    --version-by-caller) VERSION_BY_CALLER=1; shift ;;
    --hooks-by-caller) HOOKS_BY_CALLER=1; shift ;;  # internal: f-bootstrap wires hooks in its own step
    -h|--help) usage; exit 0 ;;
    *) echo "ERROR: unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="${PREFIX}/bin"
CONFIG_DIR="${XDG_CONFIG_HOME:-${HOME}/.config}/f-team"
CONFIG_FILE="${CONFIG_DIR}/config.env"
SHARE_DIR="${XDG_DATA_HOME:-${HOME}/.local/share}/f-team"

run_step() {
  if [ "$DRY_RUN" = "1" ]; then
    echo "[dry-run] $*"
  else
    "$@"
  fi
}

link_item() {
  local src="$1"
  local dst="$2"
  if [ -L "$dst" ]; then
    local cur
    cur="$(readlink "$dst")"
    if [ "$cur" = "$src" ]; then
      echo "  [ok] $dst -> $src"
      return 0
    fi
    if [ "$FORCE" != "1" ]; then
      echo "  [skip] $dst already symlinks to '$cur' (refusing to replace foreign symlink; pass --force to replace)" >&2
      return 0
    fi
    if [ "$DRY_RUN" = "1" ]; then
      echo "  [dry-run] replace symlink $dst (was -> $cur) -> $src"
    else
      ln -sfn "$src" "$dst"
      echo "  [replaced] $dst (was -> $cur) -> $src"
    fi
  elif [ -e "$dst" ]; then
    echo "  [skip] $dst already exists as a regular file/dir (refusing to overwrite)" >&2
  else
    if [ "$DRY_RUN" = "1" ]; then
      echo "  [dry-run] ln -s $src $dst"
    else
      ln -s "$src" "$dst"
      echo "  [linked] $dst -> $src"
    fi
  fi
}

echo "=== F-Team Installer (mode: $([ "$DRY_RUN" = "1" ] && echo "dry-run" || echo "apply")) ==="
echo "Repo root : $SCRIPT_DIR"
echo "Bin target: $BIN_DIR"
echo "Config    : $CONFIG_FILE"
echo ""

echo "[1/4] Linking CLI tools into $BIN_DIR"
run_step mkdir -p "$BIN_DIR"
for tool in "${SCRIPT_DIR}"/bin/*; do
  [ -f "$tool" ] || continue
  base="$(basename "$tool")"
  if [ "$DRY_RUN" = "0" ] && [ ! -x "$tool" ]; then
    chmod +x "$tool"
  fi
  link_item "$tool" "${BIN_DIR}/${base}"
done
echo ""

echo "[2/4] Initializing user config & state directories (non-destructive)"
run_step mkdir -p "$CONFIG_DIR" "${SHARE_DIR}/active" "${SHARE_DIR}/alerts" "${SHARE_DIR}/worktrees" "${HOME}/.cache/factory-tmp"
if [ -f "$CONFIG_FILE" ]; then
  echo "  [keep] $CONFIG_FILE already exists (not overwritten)"
else
  if [ "$DRY_RUN" = "1" ]; then
    echo "  [dry-run] cp ${SCRIPT_DIR}/config/f-team.env.example $CONFIG_FILE"
  else
    (umask 077 && cp "${SCRIPT_DIR}/config/f-team.env.example" "$CONFIG_FILE")
    chmod 600 "$CONFIG_FILE"
    echo "  [created] $CONFIG_FILE (0600; edit FTEAM_PROTECTED_ROOTS / FTEAM_NOTIFY_CMD as needed)"
  fi
fi
echo ""

echo "[3/4] Portable Skills"
if [ "$WITH_SKILLS" = "1" ]; then
  run_step mkdir -p "${HOME}/.agents/skills"
  for sdir in "${SCRIPT_DIR}"/skills/*; do
    [ -d "$sdir" ] || continue
    sname="$(basename "$sdir")"
    link_item "$sdir" "${HOME}/.agents/skills/${sname}"
    if [ "$WITH_CLAUDE" = "1" ]; then
      run_step mkdir -p "${HOME}/.claude/skills"
      link_item "$sdir" "${HOME}/.claude/skills/${sname}"
    fi
    if [ "$WITH_GROK" = "1" ]; then
      run_step mkdir -p "${HOME}/.grok/skills"
      link_item "$sdir" "${HOME}/.grok/skills/${sname}"
    fi
    if [ "$WITH_CODEX" = "1" ]; then
      run_step mkdir -p "${HOME}/.codex/skills"
      link_item "$sdir" "${HOME}/.codex/skills/${sname}"
    fi
  done
else
  echo "  [skip] Re-run with --with-skills (plus optional --with-claude / --with-codex / --with-grok) to install skills."
fi
echo ""

echo "[4/4] Runner hooks & guardrail rules (idempotent merge; existing user hooks are preserved)"
if [ "$WITH_HOOKS" = "1" ]; then
  HOOK_RUNNERS="auto"
  [ "$WITH_CLAUDE" = "1" ] && HOOK_RUNNERS="${HOOK_RUNNERS},claude"
  [ "$WITH_CODEX" = "1" ] && HOOK_RUNNERS="${HOOK_RUNNERS},codex"
  [ "$WITH_AGY" = "1" ] && HOOK_RUNNERS="${HOOK_RUNNERS},agy"
  [ "$WITH_GROK" = "1" ] && HOOK_RUNNERS="${HOOK_RUNNERS},grok"
  HOOK_ARGS=(install --prefix "$PREFIX" --runners "$HOOK_RUNNERS")
  [ "$DRY_RUN" = "1" ] && HOOK_ARGS+=(--dry-run)
  python3 "${SCRIPT_DIR}/bin/f-hooks" "${HOOK_ARGS[@]}"
elif [ "$HOOKS_BY_CALLER" = "1" ]; then
  echo "  [later] Runner hooks are wired by f-bootstrap right after the rule mounts."
else
  echo "  [skip] Re-run with --with-hooks (or run 'f-hooks install') to wire the safety guard,"
  echo "         lifecycle hooks and guardrail rules into Claude Code / Codex / Antigravity / Grok."
fi
echo ""

case ":${PATH}:" in
  *":${BIN_DIR}:"*) ;;
  *)
    echo "NOTE: ${BIN_DIR} is not in your current PATH."
    echo "Add this line to ~/.zshrc or ~/.bashrc:"
    echo "  export PATH=\"${BIN_DIR}:\$PATH\""
    echo ""
    ;;
esac

if [ "$VERSION_BY_CALLER" = "0" ] && [ "$DRY_RUN" = "0" ]; then
  record_version "$SCRIPT_DIR" "$CONFIG_DIR"
fi

echo "Done! Next quick checks:"
echo "  f-verify          # full read-only workstation doctor"
echo "  f-hooks verify    # hook wiring doctor only"
echo "  f-check ."
echo "  f-ship-preflight --local-only   # 0-token review preflight (ship-review skill)"
echo "  f-task-sync board"
