#!/usr/bin/env python3
"""f-guard-safety.py — Cross-runtime PreToolUse safety & hygiene guard (F-Team).

Supports Claude Code, Antigravity (agy), Grok Build CLI, and Codex from ONE file.
Enforces Inverted Pyramid L2 hard red lines without false positives on legitimate
feature-branch pushes or everyday development:
1. Protected parent root hygiene (configured via FTEAM_PROTECTED_ROOTS)
2. Secret file read/dump protection (.env, *.pem, *.key, credentials.json, secrets/)
3. Destructive git / shared-.git corruption guards (direct push to main/master,
   force-push, git worktree prune, git gc --prune, git reflog expire, curl|sh,
   catastrophic rm -rf)

No environment variable can bypass these guards.
Emergency local owner override: touch ~/.config/f-team/DISABLED_SAFETY_GUARD
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import sys
from pathlib import Path

HOME = os.path.expanduser("~")
CONFIG_DIR = os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config")
DISABLE_FLAG = os.path.join(CONFIG_DIR, "f-team", "DISABLED_SAFETY_GUARD")

TEMP_DIR_PATTERNS = [
    re.compile(r".*-(bin|shots|logs|briefs|out|rerun|preview|handoff|drafts)$", re.IGNORECASE),
    re.compile(r"^(rv-|check-|tmp-|scratch-|_review-shots)", re.IGNORECASE),
]

SAFE_ENV_SUFFIXES = (".example", ".sample", ".template", ".dist", ".schema")
SECRET_BASENAMES = {
    ".env",
    "webhook.env",
    "config.prd.toml",
    "credentials.json",
    "id_rsa",
    "id_ed25519",
}
SECRET_EXTENSIONS = (".pem", ".key", ".p12", ".pfx")

DIRECT_READERS = {
    "cat", "head", "tail", "less", "more", "bat", "nl", "tac", "rev",
    "od", "hexdump", "xxd", "strings", "base64", "source", ".", "pbcopy",
}
GIT_GLOBAL_VAL_FLAGS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix"}


def _read_config_env() -> dict[str, str]:
    cfg_path = os.environ.get("FTEAM_CONFIG") or os.path.join(CONFIG_DIR, "f-team", "config.env")
    values: dict[str, str] = {}
    p = Path(cfg_path)
    if not p.is_file():
        return values
    try:
        for raw_line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip().strip("'\"")
            v = v.replace("${HOME}", HOME).replace("$HOME", HOME)
            if k:
                values[k] = v
    except OSError:
        return values
    return values


def _get_setting(key: str, cfg: dict[str, str], default: str = "") -> str:
    if key in os.environ:
        return os.environ[key]
    return cfg.get(key, default)


def load_protected_roots() -> tuple[list[str], str]:
    cfg = _read_config_env()
    raw_roots = _get_setting("FTEAM_PROTECTED_ROOTS", cfg, "")
    worktree_hint = _get_setting(
        "FTEAM_WORKTREE_ROOT",
        cfg,
        os.path.join(HOME, ".local", "share", "f-team", "worktrees"),
    )
    roots: list[str] = []
    for entry in raw_roots.split(":"):
        s = entry.strip()
        if not s:
            continue
        s = s.replace("${HOME}", HOME).replace("$HOME", HOME)
        if s == "~":
            s = HOME
        elif s.startswith("~/"):
            s = os.path.join(HOME, s[2:])
        roots.append(os.path.normpath(s))
    return roots, worktree_hint


PROTECTED_ROOTS, WORKTREE_HINT = load_protected_roots()


def detect_runtime(payload: dict, cli_runtime: str | None) -> str:
    if cli_runtime and cli_runtime != "auto":
        return cli_runtime
    if isinstance(payload.get("toolCall"), dict):
        return "agy"
    return "claude"


def emit(runtime: str, deny_reason: str | None = None) -> None:
    if runtime == "agy":
        if deny_reason:
            sys.stdout.write(
                json.dumps({"decision": "deny", "reason": deny_reason}, ensure_ascii=False) + "\n"
            )
        else:
            sys.stdout.write("{}\n")
        sys.exit(0)
    # Claude Code / Grok Build / Codex
    if deny_reason:
        out = {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": deny_reason,
            }
        }
        sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
    sys.exit(0)


def expand_path(raw: str, cwd: str) -> str:
    s = raw.strip().strip("'\"")
    if not s:
        return ""
    s = s.replace("${HOME}", HOME).replace("$HOME", HOME)
    if s == "~":
        s = HOME
    elif s.startswith("~/"):
        s = os.path.join(HOME, s[2:])
    if not os.path.isabs(s):
        s = os.path.join(cwd, s)
    return os.path.normpath(s)


def is_secret_path(raw_path: str, cwd: str) -> bool:
    if not raw_path or raw_path.startswith("-"):
        return False
    p = expand_path(raw_path, cwd)
    base = os.path.basename(p).lower()
    if any(base.endswith(sfx) for sfx in SAFE_ENV_SUFFIXES):
        return False
    if base in SECRET_BASENAMES:
        return True
    if base.startswith(".env."):
        return True
    if any(base.endswith(ext) for ext in SECRET_EXTENSIONS):
        return True
    parts = [part.lower() for part in Path(p).parts]
    if "secrets" in parts:
        return True
    return base == "auth.json" and any(x in parts for x in (".grok", ".claude", ".codex"))


def check_protected_root_write(
    raw_path: str,
    cwd: str,
    allow_existing_dir: bool = True,
    protected_roots: list[str] | None = None,
) -> str | None:
    roots = PROTECTED_ROOTS if protected_roots is None else protected_roots
    if not roots:
        return None
    resolved = expand_path(raw_path, cwd)
    if not resolved:
        return None
    for root in roots:
        if resolved == root:
            return f"Safety block: refusing to write directly to protected root {root}."
        prefix = root + os.sep
        if not resolved.startswith(prefix):
            continue
        rel = resolved[len(prefix) :]
        parts = rel.split(os.sep)
        top = parts[0]
        if not top or top in (".", ".."):
            continue
        top_abs = os.path.join(root, top)
        if any(pat.match(top) for pat in TEMP_DIR_PATTERNS):
            return (
                f"Safety block: refusing to create scratch/temp dir '{top}' under protected root "
                f"{root} (use ~/.cache/f-team-tmp/<task>/ or {WORKTREE_HINT})."
            )
        if len(parts) == 1:
            if not allow_existing_dir or not os.path.isdir(top_abs):
                return (
                    f"Safety block: refusing to create loose file or unapproved dir '{top}' "
                    f"under protected root {root} (use f-new-project for new repos)."
                )
        else:
            if not os.path.isdir(top_abs):
                return (
                    f"Safety block: refusing to create unapproved top-level dir '{top}' "
                    f"under protected root {root}."
                )
    return None


def split_shell_segments(cmd: str) -> list[list[str]]:
    """Split shell command string into simple command token lists across &&, ||, ;, |."""
    try:
        lexer = shlex.shlex(cmd, posix=True, punctuation_chars=";|&")
        lexer.whitespace_split = True
        lexer.commenters = "#"
        tokens = list(lexer)
    except ValueError:
        tokens = cmd.split()

    segments: list[list[str]] = []
    cur: list[str] = []
    for tok in tokens:
        if tok and all(ch in ";|&\n" for ch in tok):
            if cur:
                segments.append(cur)
                cur = []
            continue
        cur.append(tok)
    if cur:
        segments.append(cur)
    return segments


def strip_env_and_wrappers(seg: list[str]) -> tuple[str, list[str]]:
    i = 0
    while i < len(seg):
        tok = seg[i]
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", tok):
            i += 1
            continue
        if tok in ("env", "command", "nohup", "time", "nice", "sudo"):
            i += 1
            while i < len(seg) and seg[i].startswith("-"):
                i += 1
            continue
        break
    if i >= len(seg):
        return "", []
    exe = os.path.basename(seg[i])
    return exe, seg[i + 1 :]


def extract_git_subcmd(args: list[str]) -> tuple[str, list[str], str | None]:
    i = 0
    git_c_dir: str | None = None
    while i < len(args):
        tok = args[i]
        if tok in GIT_GLOBAL_VAL_FLAGS and i + 1 < len(args):
            if tok == "-C":
                git_c_dir = args[i + 1]
            i += 2
            continue
        if tok.startswith("-"):
            i += 1
            continue
        return tok, args[i + 1 :], git_c_dir
    return "", [], git_c_dir


def check_shell_command(cmd: str, cwd: str) -> str | None:
    # 1. Remote script pipe execution (curl/wget ... | sh/bash/zsh)
    if re.search(r"\b(curl|wget)\b[^|;\n]*\|\s*(sudo\s+)?(sh|bash|zsh|dash)\b", cmd):
        return "Safety block: piping remote curl/wget output directly to a shell is forbidden."

    # 2. Shell redirection into protected root top-level
    for m in re.finditer(r"(?:^|\s)(?:1|2|&)?>>?\s*([^\s;&|]+)", cmd):
        target = m.group(1)
        reason = check_protected_root_write(target, cwd, allow_existing_dir=False)
        if reason:
            return reason

    cur_cwd = cwd
    segments = split_shell_segments(cmd)

    for seg in segments:
        exe, args = strip_env_and_wrappers(seg)
        if not exe:
            continue

        # Track cd within command chain
        if exe == "cd" and args:
            target = args[0]
            if not target.startswith("-"):
                cur_cwd = expand_path(target, cur_cwd)
            continue

        # 3. Direct readers dumping secret files
        if exe in DIRECT_READERS:
            for tok in args:
                if tok.startswith("-"):
                    continue
                if is_secret_path(tok, cur_cwd):
                    return f"Safety block: refusing to read secret file via {exe} ({tok})."

        # 4. Protected root writes / mkdir / touch / tee / cp / mv / ln / chmod / go build -o
        if exe in ("mkdir", "touch", "tee"):
            for tok in args:
                if tok.startswith("-"):
                    continue
                reason = check_protected_root_write(tok, cur_cwd, allow_existing_dir=(exe == "mkdir"))
                if reason:
                    return reason
        elif exe in ("cp", "mv", "ln"):
            pos = [t for t in args if not t.startswith("-")]
            if len(pos) >= 2:
                reason = check_protected_root_write(pos[-1], cur_cwd, allow_existing_dir=True)
                if reason:
                    return reason
        elif exe == "chmod":
            for tok in args:
                if tok.startswith("-"):
                    continue
                if expand_path(tok, cur_cwd) in PROTECTED_ROOTS:
                    return f"Safety block: refusing to chmod protected root ({tok})."
        elif exe == "go" and args and args[0] == "build":
            for j, tok in enumerate(args[1:], start=1):
                if tok == "-o" and j + 1 < len(args):
                    reason = check_protected_root_write(args[j + 1], cur_cwd, allow_existing_dir=False)
                    if reason:
                        return reason
                elif tok.startswith("-o="):
                    reason = check_protected_root_write(tok[3:], cur_cwd, allow_existing_dir=False)
                    if reason:
                        return reason

        # 5. Catastrophic rm -rf guard
        elif exe == "rm":
            has_rf = any(
                a == "--recursive"
                or (a.startswith("-") and not a.startswith("--") and ("r" in a[1:] or "R" in a[1:]))
                for a in args
            )
            if has_rf:
                critical_roots = {"/", HOME, *PROTECTED_ROOTS}
                for tok in args:
                    if tok.startswith("-"):
                        continue
                    res = expand_path(tok, cur_cwd)
                    if res in critical_roots:
                        return f"Safety block: refusing recursive delete of critical directory ({res})."

        # 6. Git safety & shared-.git corruption guards
        elif exe == "git":
            sub, sub_args, git_c = extract_git_subcmd(args)
            eff_cwd = expand_path(git_c, cur_cwd) if git_c else cur_cwd

            if sub == "worktree":
                w_sub = next((a for a in sub_args if not a.startswith("-")), "")
                if w_sub == "prune":
                    return (
                        "Safety block: parallel worktrees share .git metadata; "
                        "git worktree prune is forbidden (use f-gc instead)."
                    )
                if w_sub == "add":
                    idx = sub_args.index("add") + 1
                    skip_next = False
                    for tok in sub_args[idx:]:
                        if skip_next:
                            skip_next = False
                            continue
                        if tok in ("-b", "-B", "--orphan", "--reason"):
                            skip_next = True
                            continue
                        if tok.startswith("-"):
                            continue
                        reason = check_protected_root_write(tok, eff_cwd, allow_existing_dir=False)
                        if reason:
                            return reason
                        break

            elif sub == "gc":
                if any(a.startswith("--prune") for a in sub_args):
                    return "Safety block: git gc --prune can corrupt parallel worktrees sharing .git."

            elif sub == "reflog":
                if any(a == "expire" for a in sub_args):
                    return "Safety block: git reflog expire can corrupt parallel worktrees sharing .git."

            elif sub == "push":
                is_force = any(
                    a in ("-f", "--force", "--force-with-lease", "--force-if-includes")
                    or a.startswith("--force-with-lease=")
                    for a in sub_args
                )
                if is_force:
                    return "Safety block: force-push (git push --force / -f / --force-with-lease) is forbidden."
                pos = [a for a in sub_args if not a.startswith("-")]
                for ref in pos[1:]:
                    dst = ref.split(":")[-1].replace("refs/heads/", "")
                    if dst in ("main", "master"):
                        return (
                            "Safety block: direct git push to main/master is forbidden "
                            "(push a feature branch and open a PR)."
                        )

    return None


def main() -> None:
    if os.path.exists(DISABLE_FLAG):
        sys.exit(0)

    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--runtime", default="auto")
    known, _ = ap.parse_known_args()

    try:
        raw = sys.stdin.read()
        if not raw or not raw.strip():
            emit(known.runtime if known.runtime != "auto" else "claude")
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            emit(known.runtime if known.runtime != "auto" else "claude")
    except (OSError, ValueError, TypeError):
        emit(known.runtime if known.runtime != "auto" else "claude")

    runtime = detect_runtime(payload, known.runtime)
    cwd = payload.get("cwd") or os.getcwd()

    if runtime == "agy":
        tc = payload.get("toolCall") or {}
        tname = tc.get("name") or ""
        targs = tc.get("args") or {}
        if tname == "run_command":
            cmd = targs.get("CommandLine") or ""
            if isinstance(cmd, str) and cmd.strip():
                reason = check_shell_command(cmd, cwd)
                if reason:
                    emit(runtime, reason)
        elif tname == "read_file":
            fp = targs.get("Path") or ""
            if isinstance(fp, str) and is_secret_path(fp, cwd):
                emit(runtime, f"Safety block: refusing read_file on secret file ({fp}).")
        elif tname in ("write_file", "edit_file"):
            fp = targs.get("Path") or ""
            if isinstance(fp, str):
                reason = check_protected_root_write(fp, cwd, allow_existing_dir=True)
                if reason:
                    emit(runtime, reason)
        emit(runtime)

    # Claude Code / Grok Build / Codex
    tname = (payload.get("tool_name") or "").strip()
    tinput = payload.get("tool_input") or {}
    tlow = tname.lower()

    if tlow in ("bash", "shell", "run_command", "exec_command"):
        cmd = tinput.get("command") or tinput.get("cmd") or ""
        if isinstance(cmd, str) and cmd.strip():
            reason = check_shell_command(cmd, cwd)
            if reason:
                emit(runtime, reason)
    elif tlow in ("read", "read_file", "view_file"):
        fp = tinput.get("file_path") or tinput.get("path") or ""
        if isinstance(fp, str) and is_secret_path(fp, cwd):
            emit(runtime, f"Safety block: refusing to read secret file ({fp}).")
    elif tlow in ("write", "edit", "multiedit", "notebookedit", "write_file", "edit_file"):
        fp = tinput.get("file_path") or tinput.get("notebook_path") or tinput.get("path") or ""
        if isinstance(fp, str):
            reason = check_protected_root_write(fp, cwd, allow_existing_dir=True)
            if reason:
                emit(runtime, reason)

    emit(runtime)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError, RuntimeError):
        sys.exit(0)
