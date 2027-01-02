---
name: solution-protocol
description: Use when creating, validating, or harvesting solution JSON files and markdown specs in /tmp/solutions/.
read_only: true
---

# Solution protocol

## File locations

For each qualifying insight (for example,
`/tmp/new-insights/slow-api-latency.json`), write under
`/tmp/solutions/<insight_slug>/`:

-   Solution metadata: `/tmp/solutions/<insight_slug>/solution.json`
-   Option specs: `/tmp/solutions/<insight_slug>/specs/<option_id>.md`

## Schema and validation

All `solution.json` files must match
`/tmp/skills/solution-protocol/references/solution.schema.json`. Validate your
insight's file before finishing:

```bash
check-jsonschema \
  --schemafile /tmp/skills/solution-protocol/references/solution.schema.json \
  /tmp/solutions/<insight_slug>/solution.json
```

Use `jq` to inspect and edit JSON files from the command line.

### Creating a solution set

Write each option's markdown spec to
`/tmp/solutions/<insight_slug>/specs/<option_id>.md`, then write
`/tmp/solutions/<insight_slug>/solution.json`:

-   Omit `name` and `id` (server-assigned).
-   Ensure every option's `file_path` exists on disk and is non-empty.
-   Format each spec with
    `/tmp/skills/solution-protocol/references/implementation-plan-template.md`
    (`LOW` altitude) or
    `/tmp/skills/solution-protocol/references/spec-template.md` (`MEDIUM` or
    `HIGH` altitude).
-   Include a plain-text `## Evidence Sources` section in each spec (avoid raw
    HTML, images, or clickable Markdown URLs because backend sanitization strips
    them).

## Harvesting to `assessment_api` (main agent only)

Subagents do not call mutating `assessment_api:*` tools. In Phase 5, after
insights are persisted, the main agent persists each qualifying insight's
solution set through `assessment_api` tool calls:

1.  Resolve target insight name: Look up
    `workspaces/<workspace_id>/insights/<insight_id>` in
    `/tmp/insight-id-map.json` (or fall back to `name` in
    `/tmp/existing-insights/<insight_slug>.json` if running standalone without
    `/tmp/insight-id-map.json`). Skip slugs trimmed or not persisted in Phase 5.

2.  Inspect existing assessments (existing insights only):

    -   Call `assessment_api:list_assessments` with a per-insight filter
        (`filter: 'insights:"workspaces/<ws>/insights/<insight_id>"'`),
        paginating via `next_page_token` until empty. Never list workspace-wide.
    -   Record the `name` of every assessment where `task_created` is absent or
        `false` (proto3 omits `false`) as `old_unstarted_names`.
    -   Never delete or modify assessments with `task_created == true`.

3.  Create all new assessments first (create-before-delete):

    -   For each option in `/tmp/solutions/<insight_slug>/solution.json`, read
        `file_path` and call `assessment_api:create_assessment` with
        `spec: {"summary", "spec_markdown"}`, `insights`, `title`,
        `solution_set_info`, `comparison_data`, and optional `artifacts`.
    -   If `artifacts` is absent and `stitch_design.status` is `"ok"` or
        `"timeout_recovered"`, convert it to
        `[{"stitch_design_ref": {"project_id", "node_ids"}}]`; omit `artifacts`
        otherwise.
    -   Omit draft-only fields (`option_id`, `file_path`, `stitch_design`,
        `overall_solution_set_summary`, `option_count_justification`).

4.  Delete superseded unstarted assessments only after all creates succeed:

    -   Once every option for `<insight_id>` succeeds, call
        `assessment_api:delete_assessment` on each `old_unstarted_names` entry.
    -   Verify created assessments from the `create_assessment` response instead
        of running a trailing `list_assessments`.

5.  Partial-failure handling:

    -   Track which options succeeded per insight. On failure, fix and retry
        only the failed option; do not re-create succeeded options or delete
        `old_unstarted_names` until all options for that insight succeed.
