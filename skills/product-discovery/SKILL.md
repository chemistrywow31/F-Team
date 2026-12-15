---
name: product-discovery
description: Lean Flow B market research and product planning for personal software projects (topic -> competitor/pain-point scan -> 1-page opportunity brief -> MVP PR roadmap). Use when proposing a new theme or zero-to-one product idea and wanting focused research and planning before coding.
---

# Product Discovery (Lean Flow B)

Token-budgeted zero-to-one discovery designed for solo builders and small teams (fits a ~$200/month single-account AI budget). Produces concrete engineering decisions rather than bloated slide decks.

## Steps

1. **Frame the Problem (<=5 min)**
   - Restate the topic as: Target User, Core Job-to-be-Done, and Hypothesis.
   - Do NOT invent enterprise committees or sprawling requirements; optimize for shipping a focused, usable MVP quickly.

2. **Focused Market & Feasibility Scan (3–5 competitors max)**
   - Inspect 3–5 closest existing tools or workflows:
     - What users love and where they hit friction (pricing, UX complexity, missing integrations).
     - Where a focused niche product can win (the **MVP wedge**).
     - Technical feasibility (APIs, auth, local-first vs hosted, low/zero-cost infrastructure).

3. **Write 1-Page `opportunity-brief.md` (<=100 lines)**
   Save to `${FTEAM_ACTIVE_DIR:-~/.local/share/f-team/active}/<project-slug>/opportunity-brief.md` with these exact sections:
   - `Goal & Target User` (3 lines max)
   - `Market Findings` (3–5 bullets with sources/links)
   - `Differentiated MVP Wedge` (why this is worth building)
   - `In-Scope (MVP)` (3–5 concrete user flows)
   - `Explicitly Out-of-Scope (v2+)` (anti-over-engineering fence)
   - `Recommended Stack & Complexity` (pick the simplest maintainable stack; list external dependencies/costs)
   - `MVP Vertical PR Roadmap` (3–5 ordered slices: PR-1 walking skeleton + CI -> PR-2..N core flows -> ship)
   - `Recommendation`: `GO | PIVOT | KILL` + top 2–3 open decisions for the Owner.

4. **Single Decision Gate**
   - Present the 1-page brief for the Owner to approve scope once (`GO` / MVP boundary).
   - Once approved:
     1. Bootstrap the repository with `f-new-project <project-slug> --stack <python|node|go>`.
     2. Freeze the <=60-line active contract (`active/<project-slug>/mvp.md`).
     3. Register the vertical PR slices via `f-task-sync add`.
     4. Enter Flow A (`task-loop`) autonomously through CI, review, squash merge, `f-verify-merge`, and `f-gc`.

## Red Lines
- Never spin up heavy multi-agent presentation teams unless the Owner explicitly requests a formal deck.
- Never write production code before the single Go/Scope gate is approved.
