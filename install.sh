#!/usr/bin/env bash
# install.sh — Idempotent zero-to-one installer for F-Team.
# Symlinks CLI tools into <prefix>/bin, optionally links portable skills,
# creates ~/.config/f-team/config.env if missing, and NEVER overwrites user hook JSONs.
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: ./install.sh [OPTIONS]

Options:
  --dry-run       Show planned actions without modifying any files
  --prefix DIR    Install binaries into DIR/bin (default: $HOME/.local)
  --force         Replace existing symlinks pointing to a different target (prints previous target)
  --with-skills   Symlink portable skills into $HOME/.agents/skills/
  --with-claude   Also link skills into $HOME/.claude/skills/ and print Claude hook snippet
  --with-grok     Also link skills into $HOME/.grok/skills/ and print Grok hook/config snippets
  -h, --help      Show this help message
EOF
}

DRY_RUN=0
FORCE=0
PREFIX="${HOME}/.local"
WITH_SKILLS=0
WITH_CLAUDE=0
WITH_GROK=0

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
    cp "${SCRIPT_DIR}/config/f-team.env.example" "$CONFIG_FILE"
    echo "  [created] $CONFIG_FILE (edit FTEAM_PROTECTED_ROOTS / FTEAM_NOTIFY_CMD as needed)"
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
  done
else
  echo "  [skip] Re-run with --with-skills (plus optional --with-claude / --with-grok) to install skills."
fi
echo ""

echo "[4/4] Runner Safety Hooks (NEVER auto-overwritten)"
echo "Merge the snippet matching your runner(s) manually:"
echo "  - Claude Code : ${SCRIPT_DIR}/hooks/claude-settings.example.json -> ~/.claude/settings.json"
echo "  - Antigravity : ${SCRIPT_DIR}/hooks/antigravity-hooks.example.json -> ~/.gemini/config/hooks.json"
echo "  - Grok Build  : ${SCRIPT_DIR}/hooks/grok-hook.example.json + ${SCRIPT_DIR}/hooks/grok-config.example.toml"
echo "  - Codex       : ${SCRIPT_DIR}/hooks/codex-hooks.example.json + ${SCRIPT_DIR}/hooks/codex-safety.example.rules"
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

echo "Done! Next quick checks:"
echo "  f-verify"
echo "  f-check ."
echo "  f-task-sync board"
