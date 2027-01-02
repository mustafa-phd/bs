---
name: insight-workflow
description: Use when running an investigation to update existing insights and discover new ones.
---

# Workflow

## Roles and delegation

-   Orchestrator: Coordinates the investigation and tracks `/tmp/todo.md`.
    Delegate focused research tasks to subagents in parallel.
-   Subagents: Share the sandbox, tools, and skills. Delegate per-insight
    updates, lead investigations, codebase surveys, and reviews. Subagents write
    validated drafts under `/tmp/` and do not call mutating `insight_api:*` or
    `context_api:*` tools; only the main agent persists changes to the database
    through API tool calls.
-   Ask each insight subagent to read `insight-protocol` and
    `insight-guidelines` and update `/tmp/investigation-reports/<slug>.md`.

## Leads

A lead is an unvalidated hypothesis or observation worth checking. Store each
lead in `/tmp/leads/<id>.md`, where `<id>` is a short title slug (for example,
`some-short-slug-like-this`).

Each lead file uses this format:

```
---
id: <id>
altitude: <LOW | MEDIUM | HIGH>
---

# Lead: <Title>

<Short description of the lead>

## Evidence

<How the lead was discovered and what supports it>

## Product priority relevance

<Why this lead matters to the product priority>

## Investigation direction

<What to dig into to validate or invalidate this lead>
```

### Lead rules

-   Use the same altitude definitions (`LOW`, `MEDIUM`, `HIGH`) as insights.
-   Check existing leads and `/tmp/existing-insights/` before adding a new lead
    to avoid duplicates.
-   Skip leads that match recently dismissed insights in
    `/tmp/dismissed-insights/`.
-   Rank leads by their impact on the product priority and investigate the
    highest-impact leads first.

## Phases

Work through these phases while updating `/tmp/todo.md`. Any phase can add or
update insights, create new leads, or drop invalid ones as new evidence turns
up.

### Phase 1: Orient

Ensure Phase 0 from `system-workflow` has finished, then read
`/tmp/priority.md`, `/tmp/product.md` (if present), `/tmp/existing-insights/`,
`/tmp/dismissed-insights/`, and relevant skills. You can also bring up the
product's web app with the `run-web-app` skill to explore it further.

### Phase 2: Update existing insights

Skip if `/tmp/existing-insights/` is empty. Otherwise, assign one `self`
subagent per active insight in parallel: read `insight-protocol` and
`insight-guidelines`, check `insight_api:list_insight_updates` (and
`get_insight` if needed), and update `/tmp/existing-insights/<slug>.json`,
`/tmp/insight-evidence/<slug>.json`, and `/tmp/investigation-reports/<slug>.md`
in place.

### Phase 3: Discover leads

Explore the product context to find new leads that affect the product priority.

### Phase 4: Discover new insights

Investigate top-priority leads in parallel (one subagent per lead). Write each
confirmed draft to `/tmp/new-insights/<slug>.json`, its evidence to
`/tmp/insight-evidence/<slug>.json`, and its report to
`/tmp/investigation-reports/<slug>.md`.

### Phase 5: Review insights

Have fresh subagents review all updated and new insights and validate them with
`check-jsonschema` against
`/tmp/skills/insight-protocol/references/insight.schema.json` and
`/tmp/skills/insight-protocol/references/evidence.schema.json`. Do not set
`insight_update_details.substantive` to `true` on unchanged existing insights
just to trigger solutions; zero qualifying insights on a follow-up run is normal
when nothing materially changed.

Do not call mutating `insight_api:*` or `context_api:*` tools here inside
`system-workflow`; the main agent persists drafts in Phase 5 of
`system-workflow` (or runs Harvest from `insight-protocol` when running
standalone).

## Initial vs. follow-up runs

-   Initial run: `/tmp/existing-insights/` and `/tmp/dismissed-insights/` are
    empty. Discover insights from scratch.
-   Follow-up run: `/tmp/existing-insights/` holds active insights from past
    runs and `/tmp/dismissed-insights/` holds recently dismissed insights.
    Update existing insights and discover new ones from new evidence without
    re-creating dismissed insights.

Use these timestamps to see what changed since the last run:

-   Current time: `${current_time}` (or `date -u` if not substituted)
-   Last run timestamp: `${last_run_timestamp}` (or latest `update_time` across
    `/tmp/existing-insights/*.json` if not substituted)

## Constraints

-   Scope your investigation to these altitudes: `${altitudes}` (default
    `LOW, MEDIUM, HIGH` if not substituted)
-   Cap total active insights (existing + new) at: `${max_active_insights}`
    (None means no limit; for example, 8 existing with a limit of 10 leaves room
    for 2 new).
