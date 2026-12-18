---
name: pipeline-builder
description: Design and validate custom 3-to-7 stage delivery pipeline blueprints (Schema v1 JSON) aligned with F-Team's 7-stage Personal Software Factory model (dispatch -> spec -> dev -> test -> review -> deploy -> done), including stage aliases, role ownership, C0-C3 gates, and backward-compatible entry points.
---

# Pipeline Builder (Schema v1 JSON Blueprints)

Use this skill when customizing `F-Team`'s default 7-stage delivery pipeline (`templates/pipelines/default-7stage.json`) for a specific project or workflow while preserving role separation and `f-task-sync` compatibility.

## 1. Canonical Default Blueprint
Start from `templates/pipelines/default-7stage.json`:
```text
dispatch (aliases: triage, assign) -> spec -> dev -> test -> review -> deploy (aliases: sre, ship) -> done
```
- **Backward-compatible entry points**: Tasks may enter at `dispatch`, `spec`, or `dev` without breaking downstream tracking.
- **Role separation invariant**: `dispatch` belongs to `Dispatcher` (intake/routing only; never writes code); `spec -> dev -> test -> review -> done` belong to `Project-Lead`; `deploy` belongs to `SRE`.

## 2. Structured 5-Question Design Interview
Before emitting JSON, resolve these 5 decisions (check `f-decide match` first; skip settled items):
1. **Pipeline Scope & Stage Count (3–7 stages)**: Which stages from the 7-stage model apply (e.g., omit `deploy` for pure libraries/CLIs, or keep all 7 for production services)?
2. **Entry Points**: Can tasks skip `dispatch` and enter directly at `spec` or `dev`?
3. **Role Ownership & Escalation**: Which Orca bot owns each stage, and what triggers `Architect` (C3) or `UI-Director` (major UI)?
4. **Aliases & Tracker Mapping**: Which stage aliases (`triage`, `assign`, `sre`, `ship`, etc.) map cleanly to `f-task-sync` states (`ready`, `running`, `review`, `closed`)?
5. **Repo Confidentiality & Review Mode**: Is this repo standard GitHub PR (`/ship`) or local-only/confidential (mandatory local read-only `/code-review`, NEVER remote push/PR)?

## 3. Schema v1 Output & Validation
Write the blueprint JSON (e.g., `~/.config/f-team/pipelines/<project>.json` or repo-local `.f-team/pipeline.json`) with required keys:
- `schema_version`: `"1"`
- `id`, `name`, `description`
- `entry_stages`: subset of defined stage IDs (must include at least one valid stage)
- `stages`: ordered array (3–7 entries), each containing `id`, `label`, `aliases` (list), `owner_role`, `task_sync_state` (`ready|running|review|closed`), and `purpose`.

Validate before finishing:
```bash
python3 -c '
import json, sys
p = json.load(open(sys.argv[1], encoding="utf-8"))
assert p["schema_version"] == "1"
ids = [s["id"] for s in p["stages"]]
assert 3 <= len(ids) <= 7 and len(ids) == len(set(ids))
assert all(e in ids for e in p["entry_stages"])
print("PIPELINE SCHEMA OK:", p["id"], "->", " -> ".join(ids))
' <path-to-pipeline.json>
```
