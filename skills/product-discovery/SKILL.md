---
name: product-discovery
description: Lean Flow B market research and product planning for personal software projects (topic -> Decision-Before-Ask check -> competitor/pain-point scan -> 1-page opportunity brief -> MVP PR roadmap -> f-new-project bootstrap).
---

# Product Discovery (Lean Flow B)

Token-budgeted zero-to-one discovery designed for solo builders and small teams (disciplined quota usage without tying you to any single AI subscription plan). Produces concrete engineering decisions rather than bloated slide decks.

## Steps

1. **Frame the Problem & Check Standing Policies (<=5 min)**
   - Restate the topic as: Target User, Core Job-to-be-Done, and Hypothesis.
   - Check standing stack/architecture preferences per [`skills/task-loop/SKILL.md`](../task-loop/SKILL.md#2-decision-before-ask-loop-0-token-decision-brain) §2 (standalone `f-decide match --project "*" --topic "<stack or scope question>"`; paired `tt-mem match "<stack or scope question>" --project "*" --json`) so settled preferences are reused without re-asking.
   - Do NOT invent enterprise committees or sprawling requirements; optimize for shipping a focused, usable MVP quickly.

2. **Focused Market & Feasibility Scan (3–5 competitors max)**
   - Inspect 3–5 closest existing tools or workflows:
     - What users love and where they hit friction (pricing, UX complexity, missing integrations).
     - Where a focused niche product can win (the **MVP wedge**).
     - Technical feasibility (APIs, auth, local-first vs. hosted, low/zero-cost infrastructure).

3. **Write 1-Page `opportunity-brief.md` (<=100 lines)**
   Save to `${FTEAM_ACTIVE_DIR:-~/.local/share/f-team/active}/<project-slug>/opportunity-brief.md`:
   - `Goal & Target User` (3 lines max)
     - *Optional success signal*: who can complete what, and how to observe it.
     - *Optional falsification signal*: what cheap observation would overturn a `GO` decision.
   - `Market Findings` (3–5 bullets with sources/links)
   - `Differentiated MVP Wedge` (why this is worth building)
   - `In-Scope (MVP)` (3–5 concrete user flows)
   - `Explicitly Out-of-Scope (v2+)` (anti-over-engineering fence)
   - `Recommended Stack & Complexity` (pick the simplest maintainable stack; note external dependencies/costs)
   - `MVP Vertical PR Roadmap` (3–5 ordered slices: PR-1 walking skeleton + CI -> PR-2..N core flows -> ship)
   - `Recommendation`: `GO | PIVOT | KILL` + top 2–3 open decisions formatted as conversational, full-context Decision Cards (5 self-contained blocks, zero bare internal IDs/SHAs/jargon — see [`skills/task-loop/SKILL.md`](../task-loop/SKILL.md#2-decision-before-ask-loop-0-token-decision-brain)).

4. **Single Decision Gate -> Bootstrap -> 7-Stage Flow A**
   - Present the 1-page brief for the Owner to approve scope once (`GO` / MVP boundary).
   - Save only Owner-confirmed durable architectural preferences in the active store per [`task-loop`](../task-loop/SKILL.md#2-decision-before-ask-loop-0-token-decision-brain) §2 (match-before-write: standalone `f-decide put` / `supersede` with concrete `--keywords` for Chinese queries; paired `tt-mem put` / `supersede`; re-query with `match` after saving).
   - Once approved:
     1. Bootstrap a Pattern B portable repo locally via `f-new-project <project-slug> --stack <python|node|go|auto|godot|mixed>` (only `python`, `node`, and `go` generate language CI templates; `auto`, `godot`, and `mixed` omit language-specific CI templates). If the remote GitHub repository already exists, optionally append `--gh-repo <owner>/<slug>` to enable auto-delete-branch-on-merge via `gh` (it does not create the remote repo).
     2. Freeze the <=60-line active contract (`active/<project-slug>/mvp.md`).
     3. Register the vertical PR slices via `f-task-sync add <project-slug> "<title>" --stage spec --complexity <C1|C2|C3>` (chain later slices with `--after <previous_id>`; refine an already-registered unstarted slice with `f-task-sync update <id> --append-note "..."` instead of adding a duplicate).
     4. Hand off to `<project-slug>-Lead` to run `spec -> dev -> test -> review -> deploy -> done` autonomously.

## Red Lines
- Never spin up heavy multi-agent presentation teams unless the Owner explicitly requests a formal deck.
- Never write production code or incur paid cloud/API spend before the single GO/Scope gate is approved.
