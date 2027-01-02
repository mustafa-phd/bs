---
name: insight-protocol
description: Use when creating, updating, validating, or harvesting insight and evidence JSON files and investigation reports in the sandbox.
read_only: true
---

# Insight protocol

## Insight lifecycle

Each insight has a `state`:

-   `ACTIVE`: Ongoing problem. All new insights start as `ACTIVE`.
-   `RESOLVED`: Fixed, mitigated, or otherwise addressed.
-   `DISMISSED`: False positive, invalid, not actionable, or no longer relevant.

Phase 0 seeds active insights, their evidence files, and recently dismissed
insights under `/tmp/existing-insights/`, `/tmp/insight-evidence/`, and
`/tmp/dismissed-insights/`. In Phase 2, subagents edit existing files in place
and write new drafts under `/tmp/new-insights/` and `/tmp/insight-evidence/`. In
Phase 5, the main agent persists all changes via `context_api` and
`insight_api`.

## File locations

-   Existing active insights: `/tmp/existing-insights/<insight_slug>.json`
-   Recently dismissed insights: `/tmp/dismissed-insights/<insight_slug>.json`
-   Newly discovered insights: `/tmp/new-insights/<insight_slug>.json`
-   Insight evidence: `/tmp/insight-evidence/<insight_slug>.json`
-   Investigation reports: `/tmp/investigation-reports/<insight_slug>.md`
-   Persisted ID map (written in Phase 5): `/tmp/insight-id-map.json`

## Schema and validation

Insight JSON files must match
`/tmp/skills/insight-protocol/references/insight.schema.json`, and evidence JSON
files must match `/tmp/skills/insight-protocol/references/evidence.schema.json`.
Validate before finishing:

```bash
find /tmp/new-insights /tmp/existing-insights -maxdepth 1 -name '*.json' \
  -exec check-jsonschema \
  --schemafile /tmp/skills/insight-protocol/references/insight.schema.json \
  {} +
find /tmp/insight-evidence -maxdepth 1 -name '*.json' \
  -exec check-jsonschema \
  --schemafile /tmp/skills/insight-protocol/references/evidence.schema.json \
  {} +
```

Use `jq` to inspect and edit JSON files from the command line.

### Creating vs. updating rules

-   New insight (`/tmp/new-insights/<slug>.json`): Set `state` to `"ACTIVE"` and
    omit `name`, `etag`, `close_reason`, and `insight_update_details`. Cite new
    evidence items via their `e-<id>` `temp_id` from
    `/tmp/insight-evidence/<slug>.json`.
-   Existing insight (`/tmp/existing-insights/<slug>.json`): Keep `name` and
    `etag` unchanged. Check history with `insight_api:list_insight_updates` (and
    `insight_api:get_insight` if needed).
    -   If `state` stays `"ACTIVE"`, include `insight_update_details`.
    -   If `state` changes to `"RESOLVED"` or `"DISMISSED"`, include
        `close_reason` (1-2 sentences) and omit `insight_update_details`.

## Evidence (`/tmp/insight-evidence/<insight_slug>.json`)

Each evidence file is `{"evidence": [...]}` matching `evidence.schema.json`:

-   Immutability: Evidence items are add-or-remove only. Add new items without
    `name`, or soft-delete seeded items by setting `deleted: true` (edits to
    seeded items without `deleted: true` are ignored).
-   Temporary IDs: Set `temp_id` (`e-<id>`, for example `e-1`) on a new item
    when citing it from `insight.description` or
    `insight_update_details.description`. Phase 5 rewrites `e-*` to
    server-assigned resource names after `insight_api:create_insight_evidence`.
-   New artifacts: Write reproducible UTF-8 text files (scripts, logs, CSV,
    JSON, SQL, diffs; serialized upload request ≤ 10 MiB) under
    `/tmp/artifacts/` and attach them as
    `{"sandbox_path": "/tmp/artifacts/..."}`.
    `context_api:create_file_system_entry` accepts UTF-8 text only; omit binary
    files (such as PNG screenshots under `/tmp/artifacts/screens/`) from
    `artifacts` and keep them local for inspection or `stitch_upload`.
-   Existing artifacts: Keep seeded `{"file_system_entry": "..."}` entries
    unchanged; read them via
    `context_api:get_file_system_entry(name=artifact.file_system_entry)`.

## Investigation reports

Write `/tmp/investigation-reports/<insight_slug>.md` matching each insight's
base filename for every new and existing insight (substantive or not):

-   For existing insights, note what new evidence was checked, what changed, and
    why the insight was updated or kept as is.
-   Keep reports on disk for Phase 4 solution design, then attach each report in
    Phase 5 via `save_insight_investigation_report`.

## Citations and references

Both `description` and `insight_update_details.description` use `CitedText`, and
`references` is a ProtoJSON map object keyed by reference ID:

```json
{
  "description": {
    "segments": [
      {
        "text": "Observed p99 latency spike on checkout API.",
        "reference_ids": ["1"]
      }
    ]
  },
  "references": {
    "1": {
      "id": "1",
      "evidence": {
        "evidence": "e-1"
      }
    }
  }
}
```

-   Keep `segments[].text` plain (no literal `[ref:1]` tags) and match every
    `reference_ids` entry to a key in `references`.
-   Cite structured evidence through `references[id].evidence.evidence` using
    `e-<id>` for new items in `/tmp/insight-evidence/<slug>.json` or the full
    resource name for seeded items. Do not add new `source` or `note`
    references; preserve existing ones only on untouched legacy insights.
-   Attach references in `insight_update_details.references` on every update.

## Harvesting to `insight_api` (main agent only)

Subagents do not call mutating `insight_api:*` or `context_api:*` tools. In
Phase 5, after `check-jsonschema` passes for both schemas, the main agent
persists drafts in this order:

1.  Enforce scope and headroom caps before writing:

    -   Drop new drafts whose `altitude.value` is outside `${altitudes}`
        (default `LOW, MEDIUM, HIGH`, case-insensitive).
    -   If `${max_active_insights}` is set (and not `None`), compute
        `headroom = max(0, max_active_insights - remaining_active_existing)`. If
        new drafts exceed `headroom`, sort by `priority.value` (`P0` before
        `P1`, `P2`, `P3`) and keep the top `headroom`.

2.  Upload referenced local UTF-8 text artifacts via
    `context_api:create_file_system_entry(request_file_path=...)`:

    -   Generate one 32-hex `<run_hash>` per harvest run to prevent
        `ALREADY_EXISTS` collisions across runs.
    -   URL-only evidence skips this step. Collect unique `sandbox_path` entries
        under `/tmp/artifacts/` referenced by new evidence on existing insights
        (including closed ones) and qualifying new insights.
    -   For each existing UTF-8 text file (relative path `rel_path` under
        `/tmp/artifacts/` with no `..` or `#`), write
        `/tmp/harvest-requests/fse-<idx>.json`: `{"parent":
        "workspaces/<workspace_id>", "file_system_entry": {"path":
        "artifacts/<run_hash>/<rel_path>", "content": "<UTF-8 contents>"}}`.
        Verify the serialized JSON request file is ≤ 10 MiB and call
        `context_api:create_file_system_entry(request_file_path=...)`.
    -   Map `sandbox_path -> response.name`
        (`workspaces/<ws>/fileSystemEntries/artifacts/<run_hash>/<rel_path>`).
        Drop any artifact whose file is missing, non-UTF-8, produces a request
        file > 10 MiB, or fails upload; keep only seeded or newly uploaded
        `file_system_entry` values.

3.  Close resolved and dismissed existing insights (and persist their evidence
    changes):

    -   `state == "RESOLVED"` -> call `insight_api:resolve_insight` with `name`,
        `etag`, and `reason` (from `close_reason`).
    -   `state == "DISMISSED"` -> call `insight_api:dismiss_insight` with `name`,
        `etag`, and `dismiss_reason` (from `close_reason`).
    -   `state` is `OUTPUT_ONLY`; omit it from `insight_api:update_insight`.
    -   Also persist any new or `deleted: true` items in
        `/tmp/insight-evidence/<slug>.json` for closed insights via
        `insight_api:create_insight_evidence` / `delete_insight_evidence`
        (without calling `update_insight`).

4.  Persist remaining `ACTIVE` existing insights and their evidence:

    -   Soft-delete seeded items with `deleted: true` via
        `insight_api:delete_insight_evidence(name=...)`; ignore edits to other
        seeded items.
    -   Create new items (without `name`) via
        `insight_api:create_insight_evidence(parent=insight.name,
        insight_evidence={display_name, description, domain, url, artifacts:
        [{file_system_entry}]})`, stripping draft/output-only fields (`temp_id`,
        `deleted`, `create_time`, `update_time`, deprecated `path`). Map
        `temp_id -> response.name`.
    -   Rewrite `e-*` entries in `insight.references` and
        `insight_update_details.references` using the `temp_id` map. Drop any
        unresolved `e-*` entry (missing or failed) and remove its key from
        `description.segments[].reference_ids` and
        `insight_update_details.description.segments[].reference_ids`.
    -   Call `insight_api:update_insight` once (via `request_file_path` if
        large) with `insight={name, etag, ...changed fields}`,
        `update_mask={"paths": [...]}` (omit `update_mask` for details-only
        re-verification; never put `name`, `state`, or `etag` in `update_mask`),
        and `insight_update_details`.

5.  Persist qualifying new insights and their evidence:

    -   `insight_api:create_insight` rejects `evidence` references. Strip any
        `e-*` `evidence` references (and their `reference_ids` from
        `description.segments`), include full goal names in `goals`
        (`["workspaces/<workspace_id>/goals/<goal_id>"]`), omit `OUTPUT_ONLY`
        and draft-only fields, and call `insight_api:create_insight` (via
        `request_file_path`) to obtain server-assigned `name` and `etag`.
    -   Create each new item in `/tmp/insight-evidence/<slug>.json` via
        `insight_api:create_insight_evidence(parent=created.name,
        insight_evidence=...)` and map `temp_id -> response.name`.
    -   If the draft cited any `e-*` IDs, rewrite resolved entries to server
        names and drop any unresolved `e-*` entries (missing or failed) plus
        their `reference_ids` from `description.segments`. If any resolved
        evidence citations remain, call `insight_api:update_insight` (via
        `request_file_path` if large) with `insight={name: created.name, etag:
        created.etag, description, references}`,
        `update_mask={"paths": ["description", "references"]}`, and no
        `insight_update_details` (keeps the follow-up citation link
        non-substantive with no update description).

6.  Attach investigation reports via `save_insight_investigation_report`:

    -   Attach each `/tmp/investigation-reports/<insight_slug>.md` to its
        created or updated insight `name`.

7.  Write `/tmp/insight-id-map.json`:

    -   Map every qualifying `<insight_slug>` (newly created insights and
        substantively updated existing insights) to its authoritative `name`
        (`workspaces/<workspace_id>/insights/<insight_id>`).

8.  Error handling and idempotency:

    -   Each `create_insight` and `update_insight` call is independent, so a
        validation failure on one insight does not affect siblings.
    -   On `ABORTED` or `FAILED_PRECONDITION` (stale `etag`) from
        `insight_api:update_insight`, call `insight_api:get_insight`, drop it if
        live `state != "ACTIVE"`, refresh `etag`, and retry.
    -   On `INVALID_ARGUMENT` from `insight_api:create_insight`, fix that
        insight's payload and retry. Never re-call `create_insight` for an
        insight that already succeeded (not idempotent).
