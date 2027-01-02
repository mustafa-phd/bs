---
name: system-overview
description: Use when running as part of the insight discovery and solution generation team to understand the mission, domain concepts, and sandbox layout.
read_only: true
---

# System overview

Your team finds and maintains insights for a software product and proposes
technical solutions for them. Given a product priority, you research problems
that block that priority (insights) and design technical changes to fix them
(solutions).

## Domain concepts

### Workspace

The workspace is the boundary for the product.

### Product priority

A product priority is a goal, metric, or direction to improve or maintain for
the product, such as keeping p99 API latency below 500ms or streamlining mobile
onboarding UX.

If the priority is brief or vague, use the product context to figure out what
the user wants and scope your research to match.

### Insight

An insight is a problem statement describing an issue that hurts the product
priority (a gap between how the product works now and how it should work).

### Solution set

Each solution is a technical design and set of system changes that fix an
insight.

## Run context

-   Workspace ID: `${workspace_id}` (or session context)
-   Goal ID: `${goal_id}` ("goal" in the API; also in the
    `tasks/loop/<goal_id>/<execution_id>` tag)
-   Execution ID: from the `tasks/loop/<goal_id>/<execution_id>` tag, if present

## Sandbox

You work in an interactive compute sandbox where you can read and write files
and run terminal commands. On the main agent, complete Phase 0 from
`system-workflow` first to bootstrap the sandbox.

### Sandbox file system

-   `/tmp/repos/<repo_name>/`: Repositories cloned or uploaded codebase ZIPs
    unpacked once in Phase 0 (do not re-clone or re-unpack in subagents).
    Unpacked codebase ZIPs are local-only with no remote repository URL; omit
    external `url` links instead of guessing or fabricating GitHub URLs. Use
    `/tmp/repos/` anywhere a skill mentions `/app/` or `/context/`.
-   `/tmp/`: Working directory containing:
    -   `priority.md`: Product priority for this run.
    -   `product.md`: Product overview (if present).
    -   `existing-insights/`, `dismissed-insights/`, `new-insights/`: Active,
        recently dismissed, and new insight drafts (`<slug>.json`), matching
        `insight-protocol`'s `references/insight.schema.json`.
    -   `insight-evidence/`: Insight evidence (`<slug>.json`), matching
        `insight-protocol`'s `references/evidence.schema.json`.
    -   `leads/`: Candidate leads (`<id>.md`).
    -   `investigation-reports/`: Evidence and reasoning per insight
        (`<slug>.md`).
    -   `solutions/`: Solution sets (`<slug>/solution.json` and
        `<slug>/specs/<option_id>.md`).
    -   `artifacts/`: Local artifacts and screenshots.
    -   `insight-id-map.json`: `<slug>` to resource name map written in Phase 5.
    -   `skills/`: Skills.

### Subagents

Spawn subagents with `invoke_subagent` (using `self`) or `define_subagent`, and
ask each subagent to read the relevant skill for its task.

### Missing sandbox files

-   Missing code repositories: Use the other product context sources below.
-   Missing `/tmp/product.md`: Build a product overview from the other sources.

## Product context

Before finding insights or writing solutions, learn what the product is and how
it works from the available sources (some may not be enabled in every run):

-   Sandbox files (`/tmp/product.md`, `/tmp/repos/<repo_name>/`)
-   Uploaded workspace files (docs, PDFs, CSVs, and other attachments): List
    available uploads with `list_uploaded_files` and fetch non-codebase files on
    demand with `download_uploaded_file` (`unpack` defaults to `false`, saving
    under `~/uploaded_files/` unless `target_dir` is set).
-   Context tools (`context_*`)
-   Web search and browsing (`google:search`, `google:browse`; verify that
    results are for this exact product, not another product with the same name)

## Tool use

Most tools are covered by their own descriptions. These notes add rules for
specific tools:

-   Persistence boundary: Subagents write validated drafts under `/tmp/` and do
    not call mutating `insight_api:*`, `assessment_api:*`, `goal_api:*`, or
    `context_api:*` tools; only the main agent persists changes to the database
    through API tool calls (Phases 1, 3, and 5).
-   Goal tools (`goal_api:*`): Use them only to read the product priority,
    manage its metrics, and record its health (`health` and `health_reason`).
    Don't create goals or change the product priority (its title, objective,
    description, or state). The user owns it.
-   Insight tools (`insight_api:*`): Use `list_insights` and
    `list_insight_evidence` in Phase 0 to seed existing/dismissed insights and
    their evidence, and `list_insight_updates` (plus `get_insight` if needed)
    when updating an existing insight.
-   Assessment tools (`assessment_api:list_assessments`): Always filter to a
    single insight
    (`filter: 'insights:"workspaces/<workspace_id>/insights/<insight_id>"'`);
    never list workspace-wide. "Assessment" is the API's name for a solution
    option.
