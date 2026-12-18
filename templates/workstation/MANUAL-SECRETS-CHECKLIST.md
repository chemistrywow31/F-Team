# Zero-Secret Manual Rebuild Checklist

Use this checklist whenever setting up a fresh workstation or recovering from hardware failure.
**NEVER write actual secret values, tokens, private keys, or live webhook URLs into this file.**

## 1. Local Secret Files (`chmod 0600` — Strictly Outside Git)
Create each file manually from your password manager / secret vault, then immediately lock permissions:

- [ ] `~/.ssh/id_ed25519` (GitHub & `<DEPLOY_HOST>` SSH key) -> `chmod 0600 ~/.ssh/id_ed25519`
- [ ] `~/.config/f-team/config.env` (set `FTEAM_PROTECTED_ROOTS`, `FTEAM_REPO_MAP`, optional `FTEAM_NOTIFY_CMD`) -> `chmod 0600 ~/.config/f-team/config.env`
- [ ] `~/.config/f-team/webhook.env` (only if using cross-machine SRE webhook wakeup; copy from `templates/sre-webhook/webhook.env.example`) -> `chmod 0600 ~/.config/f-team/webhook.env`
- [ ] Per-project `.env` files (copy from each repo's `.env.example`, never committed) -> `chmod 0600 .env`

## 2. Interactive CLI & App Logins (No Credentials Stored in Backup Repo)
- [ ] **Orca Desktop / CLI**: sign in and verify `orca --version`
- [ ] **GitHub CLI**: `gh auth login` (verify with `gh auth status`)
- [ ] **Installed AI Runners** (sign in only to the runners you use):
  - [ ] Claude Code (`claude` OAuth / login)
  - [ ] Codex (`codex login`)
  - [ ] Antigravity / Gemini CLI login
  - [ ] Grok CLI login

## 3. Final Read-Only Readiness Verification
Run the 100% read-only verifier and confirm `0 FAIL`:
```bash
f-verify
f-verify --json
```
- Confirm `webhook_env_perms` is `PASS` (or `SKIP` if not using remote SRE webhooks).
- Confirm `safety_guard_smoke` is `PASS`.
- Confirm `cli_tools` and `portable_skills` are `PASS`.
