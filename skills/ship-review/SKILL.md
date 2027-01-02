---
name: ship-review
description: Portable, runner-agnostic pull request review and safe-ship gate for Claude Code, Codex, Antigravity and Grok CLI. Runs the 0-token f-ship-preflight first, reviews one pinned 40-char HEAD SHA in an independent read-only session by C1/C2/C3 tier, answers VERDICT SHIP, NEEDS_WORK or BLOCKED (only HIGH findings, failed required CI, leaks or faked tests block; everything else is ADVISORY) and prints the exact same-SHA squash merge, merge verification and cleanup commands. Its --local-only mode keeps the preflight tool itself offline (zero git network, zero gh, zero push; not an OS sandbox for repo scripts). Use when asked to review a pull request or a local branch, to ship a change, or when a task reaches the review stage.
---

# Ship Review

One review procedure for every runner. It needs no runner-specific command: where Claude Code's built-in `/ship` is available it may be used instead, and on Codex, Antigravity and Grok CLI this skill is the review entry, at the same model tier.

Usage: `ship-review [<PR number>] [--local-only] [--base <ref>]`. Order, always: **preflight -> review by tier -> verdict -> ship commands**.

## 0. Contract

- **Independent and read-only.** Run in a session that did not write the change. The reviewer reads, runs checks and reports; it never edits, commits, pushes or merges on its own initiative. Fixes go back to the author, and a new commit means a new review.
- **Never a weaker reviewer.** The reviewer's model tier is at or above the author's. If that tier is out of quota, use the same tier on another runner or park the task; never send a smaller model to review a frontier model's work, and never downgrade silently.
- **One pinned SHA.** Everything you read, run and conclude refers to one 40-char `HEAD SHA`. If HEAD moves, the verdict is void.
- **Honest, accountable evidence.** A check counts as passed only if it ran in this session; treat every verdict and claim as one you personally guarantee with direct evidence (actual command output, `git diff`, or observed runtime behavior)—never guesses or indirect proxies (a bare exit code, cached results, "it compiles", or author self-report).
  Verify unconfirmed details first or mark them `unknown`, and list unexecuted or proxy-only checks as `NOT_RUN` with the reason; misreporting an unverified or proxy-only check as passed is a blocking `HIGH` finding.
- **Challenge first impressions.** On non-obvious changes, do not rubber-stamp the first plausible reading—probe blind spots, edge cases, proven root cause on bug fixes, and simpler alternatives before issuing a verdict (keep obvious C1 fixes lightweight).

| Mode | When | Base | Allowed remote actions |
|---|---|---|---|
| **Remote PR** (default) | The change is a pull request on a hosted repository | The pull request's base branch | Read-only `gh` during review; the merge commands of §5 after `SHIP` |
| **`--local-only`** | Confidential, no-push or local-main-only repository; no pull request exists or may exist | The local base branch (`main`) | None |

Unsure which mode applies (no remote, or project rules that forbid pushing)? Use `--local-only`: it fails closed.

## 1. Preflight First (0 tokens)

Before reading any diff, collect the facts deterministically:

```bash
f-ship-preflight --pr <N>          # remote PR mode; omit --pr to use the pull request of the current branch
f-ship-preflight --local-only      # local-only mode: tool-level offline (no gh, no fetch, no push)
```

> **Boundary of `--local-only`**: `f-ship-preflight --local-only` enforces tool-level offline guardrails inside the preflight tool itself (disables Git network protocols via `GIT_ALLOW_PROTOCOL=none` / `GIT_NO_LAZY_FETCH=1`, sets offline package-tool env vars, and blocks direct `gh` calls). It does **not** apply an OS-level network or filesystem sandbox to arbitrary repository scripts executed during checks (such as `f-check`, a repo-local `audit-public`, or a repo-local `bin/f-codemap`), and `--skip-checks` only skips L2 (`f-check`) while still executing `audit-public` and repo-local `f-codemap`. If policy forbids executing any repository scripts, do not run `f-ship-preflight` directly on an untrusted checkout; inspect it manually inside an external read-only, network-isolated environment.

One read-only pass prints: the pinned `HEAD SHA`, branch, base ref and merge-base; staged / unstaged / untracked files; the diff stat and changed files; a secret and personal-path scan of the added lines and of everything the report itself prints: commit messages, changed paths and ref names (private keys, common API key prefixes, hardcoded home-directory paths, secret file names, plus a repo-local `audit-public` script and `gitleaks` when present, otherwise `NOT_INSTALLED`); the dedicated `codemap` gate (`f-codemap --check --json`, run once and deduped in `f-check`, with explicit non-silent opt-out `FTEAM_SKIP_CODEMAP=1`); the L2 checks (`f-check`); and in remote PR mode the pull request state, URL, `headRefOid` against local HEAD, mergeability and the CI checks. Findings show a rule id and a location, never the matched text; a path, ref or subject that matches a rule is printed as `[withheld: …]`.

| Flag | Use |
|---|---|
| `f-ship-preflight --base <ref>` | Diff against another base than the detected one |
| `f-ship-preflight --repo <path>` | Inspect another checkout or worktree (default: the current directory) |
| `f-ship-preflight --json` | Machine-readable report instead of Markdown |
| `f-ship-preflight --skip-checks` | Fast look without the L2 checks; they are recorded as `NOT_RUN` and you must say so |
| `f-ship-preflight --check-timeout <seconds>` | Longer limit for slow L2 checks |

| Exit | Meaning | What you do |
|---|---|---|
| `0` | Collected, no hard blocker | Review. Read the `Attention` list (dirty tree, pending CI, `NOT_RUN` checks, binary or `-diff` files the scan could not read). |
| `1` | Hard blocker: secret or personal-path hit (added line, commit message, changed path or ref name), failed CODEMAP gate (missing, legacy v1, stale, uncovered, or broken markers), failed or timed-out scanner or L2 check, HEAD moved during the run, PR head != local HEAD, pull request not open, merge conflict, failed CI check | The verdict cannot be `SHIP`. Report the blocker; review the rest only if it helps the author. |
| `2` | Incomplete: not a git repository, no commit yet, base not resolved, a git command failed (for example a partial clone with missing objects), `gh` missing or the pull request unreadable | Fix the invocation (`--base`, `--pr`, `gh auth status`), fetch the missing objects yourself where the mode allows it, or switch to `--local-only`; if it stays incomplete the verdict is `BLOCKED`. |

- A fresh report for the same SHA that the caller already supplied may be reused; otherwise run it yourself.
- Not installed? Run `bin/f-ship-preflight` from an F-Team checkout. Without it, collect the same facts by hand with `git rev-parse HEAD`, `git status --porcelain` and `git diff --stat <merge-base>..HEAD`, and list every part you did not collect as `NOT_RUN`.
- The tool never fetches or pushes in any mode, so the base ref is read as it is locally. Git's on-demand fetch of a partial clone is switched off as well: missing objects end in exit `2`, never in a silent download.

## 2. Mode Red Lines

**Remote PR mode**

- Review the pull request diff against its base: `gh pr diff <N>`, or `git diff <merge-base>..<HEAD SHA>` once the preflight shows PR head == local HEAD.
- Required CI must be green on the reviewed SHA. Pending checks mean no `SHIP` yet; say so and stop.
- Check the change against its frozen scope contract or task description. Work outside the contract is a finding.
- No force-push, no direct push to the base branch, and no merge before the verdict.

**`--local-only` mode**

- **Zero network from the preflight & review workflow, zero `gh`, zero `git push`, zero `gh pr create`, zero `gh pr merge`.** Also no `git fetch` or `git pull`, no web lookups about the code, and no pasting of the diff into any external service. Note that `--local-only` constrains `f-ship-preflight` itself rather than OS-sandboxing arbitrary repository check/test scripts (`f-check` / `audit-public`); keep confidential or untrusted repos inside an external read-only / network-isolated environment.
- Review `git diff <merge-base>..<HEAD SHA>` against the local base branch only.
- The report must say `MODE: local-only` and `CI: LOCAL_ONLY_SKIPPED`. Local L2 checks and tests replace remote CI.
- Never switch to remote PR mode to "get CI"; if a check cannot run locally it is `NOT_RUN`.

## 3. Review by Tier

Take the tier from the task or contract; if none is recorded, classify the diff (any matching criterion upgrades; the matrix is in [`task-loop`](../task-loop/SKILL.md) §4). C0 needs no review. Each tier includes the one before it.

| Tier | You must check |
|---|---|
| **C1** | Correctness and clean craftsmanship of the changed logic (readable, solid, zero-hack code—not a fragile "just works" patch, and never over-engineered). Alignment with the frozen scope / contract (nothing missing, nothing extra). Verify `docs/CODEMAP.md` (`<=160` lines) covers any added/deleted/renamed modules with `0` uncovered sources (`f-codemap . --check`). A bug fix proves and fixes the exact root cause (not a symptom-masking patch) and has a regression test that fails without the fix. |
| **C2** | + Cross-file invariants: callers, schemas, shared constants, documented commands and flags still agree. Error and edge paths are handled and tested. New or modified UI was exercised in a real browser with 0 console errors (evidence in the report, otherwise `NOT_RUN`). Run the **Anti-Overengineering / Anti-Paranoia / Query & Ops Efficiency Check (R1–R5)** below on architecture, data-access, or cross-module changes. |
| **C3** | + Authentication and permissions, security (injection, unsafe shell, secret handling), PII, schema migrations (ordering, backfill, rollback), idempotency of retries and re-runs, cross-system contracts. Verify no **R1–R5** over-engineering, speculative defense, or query/storage/ops degradation was introduced in the name of hardening. An honest `NOT_RUN` audit: every skipped or unrun check is named, never hidden. An explicit escalation note for the final gate. |

### Anti-Overengineering / Anti-Paranoia / Query & Ops Efficiency Check (R1–R5)

Evaluate C2/C3 changes (and any architecture, storage, query, or operations change) against five concrete red flags:

- **R1 Performance & Data-Access Suicide Anti-Patterns (Instant Veto)**: row-by-row encryption of an entire SQLite table that destroys indexed lookups and forces full-table scan decryption on every query; blocking synchronous calls on hot paths; or trading orders of magnitude of I/O and query latency for speculative edge cases.
- **R2 Over-Defense / Paranoia**: stacking redundant locks, replay ledgers, staging transactions, or multi-layer rollback loops for near-zero-probability speculative threats that inflate complexity and risk deadlocks or new bugs.
- **R3 YAGNI / Speculative Over-Abstraction**: building multi-layer plugin frameworks, abstract factories, or overly fragmented wrappers for a single concrete need.
- **R4 Ops & Operator Friction**: adding unnecessary always-on daemons, complex state files, or fragile state machines that require manual intervention to recover or make deployment, debugging, and backup materially harder.
- **R5 Simplicity Challenge**: actively ask whether 30%–50% of the design's complexity can be cut while achieving the same or better real-world outcome.

### Final Gate, Severity & Test Integrity

- **Final gate**: C3 needs the `Architect` final gate, and a major new page or visual redesign needs the `UI-Director` gate, on the same SHA. Write which gate is required and why; your `SHIP` does not replace it.
- **Severity**: `HIGH` = wrong behavior, data loss, a security or privacy hole, a broken frozen contract, a crossed red line, or a triggered **R1–R5** violation — introducing unnecessary complexity, stacking defensive loops for ultra-low-probability speculative threats, or introducing severe query/storage/ops degradation (such as row-by-row full-table SQLite encryption breaking index lookups, hot-path synchronous blocking, or unnecessary always-on daemons / fragile state machines) is **directly blocking `HIGH` (`NEEDS_WORK`)** and **MUST NOT be downgraded to `ADVISORY`**. `MEDIUM` and `LOW` = everything else worth saying.
- **Dishonest tests** are blocking: tests deleted, skipped or marked expected-failure to get green, assertions that cannot fail, mocks that replace the thing under test, or a check reported as passed that never ran.

## 4. Verdict

Only these block a merge: a `HIGH` finding (including triggered **R1–R5** violations: introducing unnecessary complexity, stacking defensive loops for ultra-low-probability speculative threats, or severe query/storage/ops degradation such as row-by-row full-table SQLite encryption breaking index lookups, hot-path synchronous blocking, or unnecessary always-on daemons / fragile state machines — these are **directly blocking `HIGH` (`NEEDS_WORK`)** and **MUST NOT be downgraded to `ADVISORY`**), a failed required CI check, a secret or PII leak, or faked / skipped tests. Every `MEDIUM` and `LOW` finding is listed as non-blocking `ADVISORY`.

| Verdict | When |
|---|---|
| `SHIP` | No blocking item, preflight exit `0`, required CI green (remote PR) or local checks green (local-only). |
| `NEEDS_WORK` | A blocking item the author can fix. List each one with the required change. |
| `BLOCKED` | The review cannot be completed or decided by the author alone: incomplete preflight, missing access or evidence, or a red-line decision that belongs to the Owner. |

Answer in exactly this shape, verdict line first:

```text
VERDICT: SHIP | NEEDS_WORK | BLOCKED @ <40-char HEAD SHA>
MODE: remote-pr #<N> | local-only
TIER: C1 | C2 | C3
REVIEWER: <runner> / <model> / <effort>; author model: <model>; independent read-only session: yes
PREFLIGHT: PASS | BLOCKED | INCOMPLETE (exit <code>)
CI: PASS | FAIL | PENDING | NO_CHECKS | LOCAL_ONLY_SKIPPED
HIGH (blocking):
- H1 <file:line> <finding> -> <required change>
ADVISORY (non-blocking):
- M1 <file:line> <finding>
- L1 <file:line> <finding>
NOT_RUN:
- <check> (<reason>)
FINAL GATE: none | Architect required (<trigger>) | UI-Director required (<trigger>)
NEXT:
<the commands of section 5, or the fix list going back to the author>
```

Write `none` under an empty heading. The first line carries exactly one of the three verdicts and the full 40-char SHA.

## 5. Ship Commands (only after `SHIP`, same SHA)

Print them; the session that owns the task (or the Owner) runs them once the same SHA also has green CI and any required final gate. The preflight prints the same commands with the real values filled in and shell-quoted. It withholds them, with the reason, while the result is not `PASS`, CI is still pending, the pull request is a draft, its merge state is `BLOCKED` or a reviewer requested changes.

Remote PR mode:

```bash
gh pr merge <N> --squash --match-head-commit <HEAD_SHA> --delete-branch
MERGE_SHA="$(gh pr view <N> --json mergeCommit --jq .mergeCommit.oid)"
f-verify-merge . "$MERGE_SHA" --ref origin/<base> --require-clean   # paired tracker: tt-verify-merge, or the repository's own merge-verify helper
f-gc . --pr <N>                                   # paired tracker: tt-gc
```

`--match-head-commit` makes the host refuse the merge if the branch moved after the review. Close the task afterwards (`f-task-sync update <id> done --sha <merge_sha>`).

`--local-only` mode (fast-forward keeps the reviewed commit itself):

```bash
git switch <base>                                 # in the checkout that holds the base branch
git merge --ff-only <HEAD_SHA>
f-verify-merge . <HEAD_SHA> --ref <base> --no-fetch --require-clean
git branch -d <branch>
```

Squash variant, when the project wants one commit per change:

```bash
git switch <base>
git merge --squash <HEAD_SHA>
git commit -m "<title>"
git diff --quiet <HEAD_SHA> HEAD                  # exit 0 proves the new commit has exactly the reviewed tree
git branch -D <branch>                            # only after the line above exits 0
```

- If `--ff-only` refuses or `git diff --quiet` exits `1`, the base moved: the author rebases and the new SHA is reviewed again.
- A branch with its own clean worktree: `git worktree remove <path>` before deleting the branch. Never `git worktree prune`.
- Local-only cleanup uses plain `git` on purpose: `f-gc` may ask the hosting service which branches are merged.

On `NEEDS_WORK`, return the `HIGH` list to the author. After the fix, start again at §1 with the new SHA; after two fix rounds without `SHIP`, escalate instead of looping.

## 6. Direct Invocation on Each Runner

The skill is linked into `~/.agents/skills/ship-review/` (read by Antigravity and shared by all runners) and, when the installer is given the runner flags, into `~/.claude/skills/`, `~/.codex/skills/` and `~/.grok/skills/`.

In an interactive session, open a **new** session in the repository (not the one that wrote the change), in the runner's plan / read-only mode, and say: `Use the ship-review skill on PR 12` or `Use the ship-review skill in --local-only mode against main`. Claude Code also accepts `/ship-review 12` and `/ship-review --local-only`.

Headless, run the preflight in your own shell first (it costs no tokens and is the only step of remote PR mode that needs the network), then start a read-only reviewer on each runner the same way:

```bash
PREFLIGHT="$(mktemp)"
f-ship-preflight --pr 12 > "$PREFLIGHT"           # remote PR mode (prints the report even when it exits 1 or 2)
f-ship-preflight --local-only > "$PREFLIGHT"      # local-only mode: use this line instead
ASK="Use the ship-review skill on PR 12. The preflight report for this SHA is in $PREFLIGHT."
# local-only: ASK="Use the ship-review skill in --local-only mode against main. The preflight report is in $PREFLIGHT."

claude --permission-mode plan -p "$ASK"           # Claude Code
codex exec --sandbox read-only "$ASK"             # Codex
agy --mode plan -p "$ASK"                         # Antigravity
grok --permission-mode plan -p "$ASK"             # Grok CLI
```

- Add the runner's model option so the reviewer is at or above the author's tier, and put both models on the `REVIEWER` line.
- A sandbox that blocks the network is fine for the review itself: local HEAD equals the PR head, so `git diff <merge-base>..<HEAD SHA>` is the pull request diff. Whatever the mode refuses to run is `NOT_RUN`, not passed.
- A fresh subagent or orchestrated worker that receives only the PR number (or branch) and the preflight report is also an independent session, as long as it did not write the change and does not edit.

## Red Lines

- Never review your own change, and never review with a model below the author's tier.
- Never edit, commit, push or merge while reviewing; never merge a SHA other than the reviewed one.
- In `--local-only` mode never touch the network, `gh` or `git push`.
- Never block on `MEDIUM` / `LOW` findings, never downgrade triggered **R1–R5** complexity, speculative paranoia, or query/storage/ops degradation findings to `ADVISORY`, and never wave through a `HIGH` finding, a leak, a failed required check or a faked test.
- Never report a check as passed unless it ran in this session; write `NOT_RUN`.
