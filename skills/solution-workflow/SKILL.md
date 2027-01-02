---
name: solution-workflow
description: Use when orchestrating or authoring proposed technical solutions for qualifying active insights.
---

# Solution workflow

## Roles and delegation

-   Orchestrator: Coordinates solution generation and tracks `/tmp/todo.md`.
    Delegates each qualifying active insight to a separate `self` subagent in
    parallel via `invoke_subagent` instead of writing solution files itself.
-   Solution architects: One `self` subagent per qualifying active insight owns
    that insight's research and solution set. Subagents write validated drafts
    under `/tmp/solutions/<insight_slug>/` and do not call mutating
    `assessment_api:*` tools; only the main agent persists changes to the
    database through API tool calls.
-   General subagents: Solution architects delegate focused codebase or context
    checks to subagents in parallel. All agents share the same sandbox, tools,
    and skills.

## Orchestrator phases

### Phase 1: Enumerate qualifying active insights

Find all active insights (`state == "ACTIVE"`) in `/tmp/new-insights/` and
`/tmp/existing-insights/` that qualify for solution generation:

-   New active insights in `/tmp/new-insights/`, or
-   Existing active insights in `/tmp/existing-insights/` with
    `insight_update_details.substantive` set to `true`.

Add a subagent delegation task to `/tmp/todo.md` for each qualifying active
insight. If no insights qualify, skip Phase 2 and Phase 3.

### Phase 2: Delegate to solution architects

Invoke one `self` subagent (`invoke_subagent`) per qualifying insight in
parallel, passing the single insight path it owns and asking it to read
`solution-workflow`, `solution-protocol`, and `solution-guidelines`.

### Phase 3: Review solution sets

Have fresh subagents verify that every qualifying insight from Phase 1 has a
complete, schema-valid solution set in `/tmp/solutions/<insight_slug>/`.

Do not call mutating `assessment_api:*` tools here inside `system-workflow`; the
main agent persists assessments in Phase 5 of `system-workflow` (or runs Harvest
from `solution-protocol` when running standalone).

## Solution architect phases

Any phase can add, revise, or drop candidate options as you learn more from the
code.

### Phase 1: Orient

Understand your assigned qualifying active insight and the product context. Read
the relevant system, solution, and domain skills in `/tmp/skills/` (for example,
`system-overview`, `solution-guidelines`, `solution-protocol`, and domain skills
such as `web-accessibility`, `performance-optimization`, or `code-health`).

### Phase 2: Investigation and solution design

Explore the codebase (cloned repositories or unpacked codebase ZIPs under
`/tmp/repos/<repo_name>/`) and product context (starting from the insight, its
evidence in `/tmp/insight-evidence/<insight_slug>.json`, its references, and
`/tmp/investigation-reports/<insight_slug>.md`) and delegate targeted code
checks to subagents in parallel to design candidate solutions. Match the number
and scope of options to the insight's altitude (`LOW` localized issues often
need only one option, while `MEDIUM` or `HIGH` systemic or strategic issues may
have multiple options).

If a candidate solution includes changes to user-visible UI, also explore the
running app (reuse the server if it is already up; otherwise follow
`run-web-app`) and capture the affected routes. Use what you see to ground
proposed designs for each solution option in the real UI. After drafting each
option's markdown spec, follow the `stitch-design` skill to write
`design_triad.md`, mock up each UI-facing option, and record the result in
`solution.json` per `solution-protocol`.

Skip mockups if the `stitch` provider is unavailable; a failed mockup never
blocks the creation of a solution option.

### Phase 3: Solution evaluation

Evaluate each candidate option across three axes:

-   Value: Who benefits and how?
-   Scope: What is the technical footprint and complexity?
-   Risk: What are the technical unknowns and failure modes?

Rank the options (unique 1-based rank), or evaluate the single option if only
one is viable, following `solution-protocol` and `solution.schema.json`.
