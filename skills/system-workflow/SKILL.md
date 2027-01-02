---
name: system-workflow
description: "Use when coordinating an end-to-end Loop research run: seeding sandbox context and repos, measuring priority metrics, discovering insights, designing solutions, and saving results via the Loop APIs."
read_only: true
---

# Workflow

Run these phases sequentially while waiting on reactive subagent wakeups (avoid
polling `manage_subagents`). Subagents write validated drafts under `/tmp/` and
do not call mutating `insight_api:*`, `assessment_api:*`, `goal_api:*`, or
`context_api:*` tools, or run lifecycle tools; only the main agent persists
changes and reports run status.

## Phases

### Phase 0: Bootstrap workspace

On the main agent, identify the workspace and product priority, then spawn
bootstrap subagent(s) to seed the sandbox and return a compact summary (codebase
paths, insight counts):

-   Codebases (`/tmp/repos/<name>/`):
    -   Git repositories: Clone relevant repositories once with
        `clone_repository` (skip if none exist).
    -   Uploaded codebase ZIPs: Call `list_uploaded_files(category="codebase")`
        (paginate via `page_token` when `next_page_token` is present; skip if
        none exist). For each file with `is_codebase_zip: true`, derive a short
        `<slug>` from `display_name` and unpack it once with
        `download_uploaded_file(file_id=..., target_dir="/tmp/repos/<slug>")`
        (`unpack` defaults to `true`; passing `target_dir` keeps it under
        `/tmp/repos/` instead of the default `/home/stitch/<slug>` so downstream
        skills find it). Unpacking fails on a non-empty destination, so skip if
        already unpacked or pick a distinct `<slug>` under `/tmp/repos/`.
-   Working dirs: Create `/tmp/` subdirectories (`leads`, `existing-insights`,
    `dismissed-insights`, `new-insights`, `insight-evidence`,
    `investigation-reports`, `solutions`, `artifacts`).
-   Context files (including, but not limited to):
    -   `/tmp/priority.md`: Target product priority (goal details).
    -   `/tmp/product.md`: `product/product_overview.md` via
        `context_api:get_file_system_entry` (or `context_query_data`), if
        present.
    -   `/tmp/existing-insights/<slug>.json` and
        `/tmp/dismissed-insights/<slug>.json`: Goal's active
        (`state = ACTIVE AND goal_ids:"<goal_id>"`) and recently dismissed
        (`state = DISMISSED AND goal_ids:"<goal_id>"` with recent `update_time`
        lookback) insights from `insight_api:list_insights` (paginate via
        `next_page_token`), matching
        `/tmp/skills/insight-protocol/references/insight.schema.json`.
    -   `/tmp/insight-evidence/<slug>.json`: For each seeded active insight,
        call `insight_api:list_insight_evidence` (paginate via
        `next_page_token`) and write `{"evidence": [...]}` matching
        `/tmp/skills/insight-protocol/references/evidence.schema.json`.
-   Schema validation: Run `check-jsonschema` on `/tmp/existing-insights/` and
    `/tmp/dismissed-insights/` against
    `/tmp/skills/insight-protocol/references/insight.schema.json`, and on
    `/tmp/insight-evidence/` against
    `/tmp/skills/insight-protocol/references/evidence.schema.json`.

### Phase 1: Measure product priority metrics

Read the `priority-metrics` skill. Define metrics if none exist, or reevaluate
existing ones, then record a point for each metric on the main agent.

### Phase 2: Insight updates and discovery

Read `insight-workflow` and `insight-protocol`, update existing insights, and
find new ones. Write validated drafts under `/tmp/existing-insights/`,
`/tmp/new-insights/`, and `/tmp/insight-evidence/` without persisting yet.

### Phase 3: Record product priority health

On the main agent, call `goal_api:update_goal` (with `update_mask` limited to
`health` and `health_reason`) to record health and an 8-12 word tooltip reason
based on the metrics and drafted insights.

### Phase 4: Solution generation

Read `solution-workflow` and `solution-protocol`, then draft validated solutions
under `/tmp/solutions/<insight_slug>/` for new active and substantively updated
insights without persisting yet.

### Phase 5: Harvest and persist (main agent only)

Validate all drafts, then persist insights before solutions so new insights get
server-assigned names first:

1.  Validate drafts: Run `check-jsonschema` on `/tmp/existing-insights/` and
    `/tmp/new-insights/` against
    `/tmp/skills/insight-protocol/references/insight.schema.json`, on
    `/tmp/insight-evidence/` against
    `/tmp/skills/insight-protocol/references/evidence.schema.json`, and on
    `/tmp/solutions/*/solution.json` against
    `/tmp/skills/solution-protocol/references/solution.schema.json`.
2.  Insights and reports: Follow the Harvest section of `insight-protocol`, then
    write `/tmp/insight-id-map.json` after insight writes succeed.
3.  Solutions: Follow the Harvest section of `solution-protocol` using
    `/tmp/insight-id-map.json`.
4.  Finalize (`tasks/loop/` sessions): Call `complete_insight_run` once
    harvesting finishes.

## Run lifecycle (`tasks/loop/` sessions, main agent only)

When running under a `tasks/loop/<loop_id>/<execution_id>` tag:

-   `emit_status_update`: Post brief progress updates as phases advance.
-   `complete_insight_run`: Finalize the run after Phase 5 persists results (use
    `incomplete_reason` when coverage is partial).
-   `emit_failure`: Report unrecoverable blockers only when no insights were
    created; otherwise finalize with `complete_insight_run`.

## Task list

Track your work in `/tmp/todo.md` throughout all phases:

-   Break work into small nested tasks and subtasks.
-   Mark a task in progress as `- [/]` when you start it.
-   Mark each task complete as `- [x]` as soon as it finishes.
-   Finish every task in `/tmp/todo.md` before ending the run.
