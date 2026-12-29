---
name: pipeline-builder
description: Cross-domain 5-question dynamic pipeline interviewer (3-8 stages) for F-Team and tracking-task (tt). Supports software engineering variants, content/video production, research analysis/case review, lightweight ops/marketing, and fully custom workflows with 100% bidirectional tt Schema v1 parity (~/.config/tt/pipelines.json or standalone ~/.config/f-team/pipelines/<id>.json), automatically disabling software sensing (worktree_roles=false, pr_ci=false) for non-software workflows.
---

# Pipeline Builder — Cross-Domain Dynamic Blueprint Interviewer (3–8 Stages)

`F-Team`'s default 7-stage software pipeline (`templates/pipelines/default-7stage.json` / `tt`'s built-in `software-factory`) is **only the out-of-the-box Default Preset, NOT a hardcoded limit**. Use this skill to design any **3-to-8 stage** workflow — software or non-software — while keeping the exact same anti-drop backlog, Decision Brain, model tiering, and tiered review discipline.

## 0. Execution Mode & Safety Red Lines

1. **Interactive mode (user present)**: Ask **one question at a time** (Q1 -> Q5), each with numbered choices and a recommended default. Check standing policies (`f-decide match --project "*" --topic "<workflow question>"`) and existing blueprints (`tt-sync pipelines` when paired) before asking.
2. **Headless / batch mode**: Derive Q1–Q5 from the prompt, label assumptions explicitly in the summary, and still validate, preview, and write the blueprint.
3. **Zero-leak & non-software red lines**:
   - Store blueprints **outside Git**: `~/.config/tt/pipelines.json` (or `TT_PIPELINES_PATH`) when paired with `tt`, or `~/.config/f-team/pipelines/<id>.json` (`chmod 600`) when running `F-Team` standalone.
   - Never put local filesystem paths, secrets, tokens, or personal data in blueprint IDs, labels, descriptions, or keywords.
   - Never overwrite the protected built-in `software-factory` baseline in `tt`; use a new `id` (e.g., `software-lite`, `video-studio`, `research-review`).
   - **Never force Git, PRs, CI, or Orca Bots on non-software workflows**: automatically set `sensing.worktree_roles = false` and `sensing.pr_ci = false`.

---

## 1. Five-Question Cross-Domain Design Interview

### Q1 — Domain Scenario & Deliverable
Identify the workflow domain first so Q2 can propose a tailored starter skeleton:

- **A. Software Engineering Variant** (e.g., 3-stage quick-fix, 4-stage prototype `spec -> dev -> review -> done`, 7-stage full factory, or 8-stage release with compliance/staging)
- **B. Content / Video Production** (e.g., 5–8 stages: `pitch -> script -> shoot/assets -> edit -> qa_review -> publish`, or full 8-stage AI video factory) — starter templates: [`templates/pipelines/content-studio-5stage.json`](../../templates/pipelines/content-studio-5stage.json), [`templates/pipelines/video-factory-8stage.json`](../../templates/pipelines/video-factory-8stage.json)
- **C. Research Analysis / Case Review** (e.g., 4 stages: `collect -> analyze -> peer_review -> finalized`) — starter template: [`templates/pipelines/research-analysis-4stage.json`](../../templates/pipelines/research-analysis-4stage.json)
- **D. Lightweight Ops & Marketing Workflows** (e.g., 3–5 stages: `intake -> execute -> archived`, or `brief -> produce -> approve -> launch`)
- **E. Fully Custom Workflow** (user states start trigger, key checkpoints, and terminal deliverable in one sentence)

### Q2 — Flexible Stage Design (3–8 Stages)
Propose a domain-specific draft immediately (**3 to 8 stages**), then confirm or adjust:

- Total stages MUST be between **3 and 8** (`3 <= len(stages) <= 8`).
- **Last stage** is strictly the terminal delivery gate (`staffing: "terminal"`, `state_hint: "closed"`, empty shelf labels).
- Every stage defines a unique lowercase `key` (`a-z`, `0-9`, `_`, `-`; 1–25 chars), full `label` (1–16 chars), compact `short_label` (1–6 chars), and optional `keywords` (up to 32 routing keywords/aliases used when a task has no explicit `--stage` tag).

### Q3 — Staffing, Visual Room Blocks & Theme
Assign each stage's role layout (used directly by `tt`'s live board and cleanly documented in standalone JSON):

- **`staffing`**: `singleton` (one dedicated coordinator/reviewer seat), `per_project` (one seat per bound project/track), or `terminal` (last stage ONLY).
- **`room`** (5 composable blocks): `exec_suite` (planning/intake), `multi_desk` (parallel work tracks), `studio_lab` (editing/analysis/testing/ops), `review_gallery` (editorial/peer/code review), `publish_gate` (terminal delivery).
- **`state_hint`**: `running` (active work), `review` (human/peer/independent review gate), or `closed` (terminal stage).
- **`theme`**: `"factory"` (default) or `"office"`.

### Q4 — Fast Tracks & Software Sensing Switches
1. **`fast_tracks`**: Optional array (up to 8 tokens, e.g., `["C0", "C1"]` or `[]`) naming low-risk tiers that may skip a `state_hint: "review"` station.
2. **`sensing`**: `{ "worktree_roles": <bool>, "pr_ci": <bool> }`:
   - **Non-software scenarios (B, C, D, or non-code E)**: **ALWAYS default both to `false`** (`"worktree_roles": false, "pr_ci": false`) so no Git worktree, PR, or CI check is expected.
   - **Software variants (A)**: Set `true` only if the workflow uses local Git worktrees and GitHub PR/CI sensing.

### Q5 — Preview, Validate & Apply (Standalone & Paired with `tt`)
Before writing anything, show:
1. **Plain-text ASCII stage flow** (`[01 key / label] (staffing / room / state_hint) -> ...`).
2. **Full Schema v1 JSON preview** and ask which project slugs to bind (if paired with `tt`).

---

## 2. Bidirectional `tt` Schema v1 Contract

Custom blueprints emitted by this skill conform strictly to **`tt` Schema v1** so the exact same JSON works standalone in `F-Team` AND validates/hot-reloads directly in `tracking-task` (`~/.config/tt/pipelines.json`):

### Blueprint Top-Level Fields
| Field | Type | Required | Rules |
|---|---|---|---|
| `id` | `string` | Yes | `^[a-z0-9][a-z0-9_-]{0,39}$`; cannot be a reserved ID (`all`, `none`, `null`, `new`, `api`, `static`, `undefined`, `default`, `custom`, `builtin`, `system`) or overwrite `software-factory` |
| `name` | `string` | Yes | 1..40 chars; no control characters or filesystem paths |
| `description` | `string` | No | 0..160 chars; no paths or sensitive data |
| `theme` | `string` | No | `"factory"` (default) or `"office"` |
| `sensing` | `object` | No | `{ "worktree_roles": bool, "pr_ci": bool }` (both `false` by default and for all non-software workflows) |
| `fast_tracks` | `string[]` | No | Up to 8 items, 1..16 chars each (default `[]`) |
| `stages` | `Stage[]` | Yes | **3 to 8 stages**; last stage MUST have `staffing: "terminal"`, earlier stages MUST NOT |

### Stage Object Fields
| Field | Type | Required | Rules |
|---|---|---|---|
| `key` | `string` | Yes | Unique `^[a-z0-9][a-z0-9_-]{0,24}$` (stage slug passed to `--stage <key>`) |
| `label` | `string` | Yes | 1..16 chars (station title) |
| `short_label` | `string` | Yes | 1..6 chars (compact progress badge) |
| `room` | `string` | Yes | `exec_suite` \| `multi_desk` \| `studio_lab` \| `review_gallery` \| `publish_gate` |
| `staffing` | `string` | Yes | `singleton` \| `per_project` \| `terminal` (last stage only) |
| `state_hint` | `string` | Yes | `running` \| `review` \| `closed` |
| `shelf_label` | `string` | No | 0..16 chars (auto-emptied on terminal stage) |
| `short_shelf_label` | `string` | No | 0..6 chars (auto-emptied on terminal stage) |
| `keywords` | `string[]` | No | Up to 32 items, 1..32 chars each (domain keywords / routing aliases when `--stage` is omitted) |
| `weight` | `number` | No | Optional visual width weight (`0.7`..`2.2`) |

> **Compatibility note**: `templates/pipelines/default-7stage.json` preserves `F-Team`'s original standalone reference schema (`schema_version`, `entry_stages`, `stages[*].id` + `aliases`) for backward compatibility. All newly generated custom blueprints use the unified `tt` Schema v1 fields above (exact allowed key sets, zero unknown keys) so they pass `tt-sync pipelines validate` without modification.

---

## 3. Validation & Storage Commands

### Path A — Paired with `tracking-task` (`tt` -> `~/.config/tt/pipelines.json`, SSE hot-reload)

```bash
TMP_BP="$(mktemp "${TMPDIR:-/tmp}/tt-blueprint.XXXXXX.json")"
trap 'rm -f "$TMP_BP"' EXIT
cat <<'EOF' > "$TMP_BP"
{ "...validated Schema v1 blueprint JSON..." }
EOF

# 1. Strict Schema v1 validation (must print "ok": true)
tt-sync pipelines validate "$TMP_BP"

# 2. Write atomically (0600) to ~/.config/tt/pipelines.json and optionally bind projects
tt-sync pipelines apply "$TMP_BP" --bind proj-a,proj-b

# 3. Inspect active blueprints and bindings (live UI updates in <250ms via SSE)
tt-sync pipelines list
```

> Equivalent module invocation when `tt` is on `PYTHONPATH`: `python3 -m tt.ui.pipelines validate|apply|list`. Move tasks across custom stages with `tt-sync update <task_id> running --stage <stage_key>` (use `review` for review gates and `done` for the terminal stage).
>
> For multi-specialist teams where a single lead runs `tt-sync` while stage specialists stay zero-command, configure optional `[projects.<slug>.collab_bots]` passive sensing per [`docs/PAIRING-WITH-TRACKING-TASK.md`](../../docs/PAIRING-WITH-TRACKING-TASK.md) §6.

### Path B — Standalone `F-Team` (Zero `tt` Installed -> `~/.config/f-team/pipelines/<id>.json`)

Save the blueprint to `~/.config/f-team/pipelines/<id>.json` (`chmod 600`) and validate with pure Python 3 stdlib (zero external dependencies):

```bash
mkdir -p "$HOME/.config/f-team/pipelines" && chmod 700 "$HOME/.config/f-team/pipelines"
python3 -c '
import json, re, sys
p = json.load(open(sys.argv[1], encoding="utf-8"))
reserved = {"all","none","null","new","api","static","undefined","default","custom","builtin","system"}
rooms = {"exec_suite","multi_desk","studio_lab","review_gallery","publish_gate"}
assert set(p) <= {"id","name","description","theme","stages","sensing","fast_tracks","builtin"}
assert re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,39}", p["id"]) and p["id"] not in reserved
assert 1 <= len(p["name"].strip()) <= 40
assert p.get("theme", "factory") in {"factory", "office"}
s = p.get("sensing", {"worktree_roles": False, "pr_ci": False})
assert set(s) <= {"worktree_roles", "pr_ci"} and all(type(v) is bool for v in s.values())
stages = p["stages"]
assert 3 <= len(stages) <= 8
keys = [st["key"] for st in stages]
assert len(keys) == len(set(keys))
for idx, st in enumerate(stages):
    assert set(st) <= {"key","label","short_label","room","staffing","state_hint","shelf_label","short_shelf_label","keywords","weight"}
    assert re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,24}", st["key"])
    assert 1 <= len(st["label"].strip()) <= 16 and 1 <= len(st["short_label"].strip()) <= 6
    assert st["room"] in rooms and st["state_hint"] in {"running","review","closed"}
    assert (st["staffing"] == "terminal") == (idx == len(stages) - 1)
print("SCHEMA v1 OK:", p["id"], "->", " -> ".join(keys), "sensing:", s)
' "$HOME/.config/f-team/pipelines/<id>.json"
chmod 600 "$HOME/.config/f-team/pipelines/<id>.json"
```

Track tasks in standalone mode using `f-task-sync` (`f-task-sync board <project>`, `f-task-sync add <project> "<title>" --complexity C1 --note "pipeline:<id> stage:<key>"`, and edit unstarted `waiting`/`ready`/`todo` tasks in place with `f-task-sync update <id> --append-note "stage:<next_key>"`).

---

## 4. Built-in Generic Non-Software Starter Templates

- **5-stage Content & Media Studio**: [`templates/pipelines/content-studio-5stage.json`](../../templates/pipelines/content-studio-5stage.json) (`pitch -> script -> produce -> qa_review -> publish`, `sensing: {worktree_roles: false, pr_ci: false}`)
- **8-stage AI Video Production Studio**: [`templates/pipelines/video-factory-8stage.json`](../../templates/pipelines/video-factory-8stage.json) (`brief -> lookdev -> storyboard -> render -> gate -> audio -> finish -> publish`, research brief, lookdev cleanup, script & prompts, motion render, independent QC gate, 3-mode optional audio, `sensing: {worktree_roles: false, pr_ci: false}`)
- **4-stage Research & Case Review**: [`templates/pipelines/research-analysis-4stage.json`](../../templates/pipelines/research-analysis-4stage.json) (`collect -> analyze -> peer_review -> finalized`, `sensing: {worktree_roles: false, pr_ci: false}`)
- **7-stage Default Software Preset**: [`templates/pipelines/default-7stage.json`](../../templates/pipelines/default-7stage.json)
