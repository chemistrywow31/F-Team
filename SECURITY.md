# Security Policy

## Supported Scope

`F-Team` ships local developer safety hooks (`bin/f-guard-safety.py`, `bin/f-pre-commit`), workspace hygiene tools (`bin/f-gc`, `bin/f-verify-merge`), and multi-runner hook templates.

## Security Model & Boundaries

- **Defense in depth, not an OS sandbox**: `f-guard-safety.py` and runner permission configs (`hooks/codex-safety.example.rules`, `hooks/grok-config.example.toml`) catch accidental destructive commands, secret-file reads, and workspace root pollution before tool execution. They complement—and do not replace—OS permissions, GitHub branch protection, and secret scanning.
- **No env-var permission overrides**: Security blocks are never relaxed via environment variables. Emergency local override of `f-guard-safety.py` requires the local user to explicitly create `~/.config/f-team/DISABLED_SAFETY_GUARD`.
- **Hook installer never clobbers user config**: `f-hooks install` merges append-only into runner settings (existing keys, hooks and rules text are preserved byte-for-byte outside the managed entries), writes a timestamped backup before any change, refuses to touch a file it cannot parse, and never edits a user-defined permission table. The lifecycle hook (`f-hook-lifecycle`) only emits reminders and heartbeats: it always exits `0`, never blocks a tool call, and its opt-out (`~/.config/f-team/DISABLED_LIFECYCLE_HOOKS`) does not affect the safety guard. `f-verify` / `f-hooks verify` are read-only.
- **Safe command execution**: Pluggable notification hooks (`FTEAM_NOTIFY_CMD`) execute with `shell=False` and pass alert data via environment variables and stdin JSON to prevent shell injection.
- **Zero-leak public release guard**: `tests/test_oss_sanitization.py` runs in CI on every commit and PR to prevent accidental commits of personal paths, keys, or private identifiers.

## Reporting a Vulnerability

If you discover a hook bypass, command injection, or secret-handling flaw in `F-Team`:

1. **Do NOT open a public issue** with exploit details.
2. Report it privately through GitHub Security Advisories (**Security -> Advisories -> Report a vulnerability**) on this repository.
3. Include the affected file, reproduction payload/command, and suggested remediation.

We aim to acknowledge reports within 72 hours and ship a tested fix promptly.
