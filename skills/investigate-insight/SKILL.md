---
name: investigate-insight
description: Use when answering user questions about an insight, checking how an insight changed across updates, or verifying its investigation report and session trace.
read_only: true
---

# Investigate insight

Note: All `insight_api:*` tools require resource names scoped to your current
workspace (`workspaces/{workspace_id}`, where `{workspace_id}` is provided in
your `<workspace_context>`).

## 1. Investigation report

When the user asks a question about an insight and you have the `insight_id`:

1.  Call `insight_api:get_insight_investigation_report` with `name` set to
    `workspaces/{workspace_id}/insights/{insight_id}/investigationReport` to get
    the latest report.
2.  Read the report and answer the user's questions with the key findings.

## 2. Insight updates

If the user asks how an insight changed over time, or asks about a past report:

1.  Call `insight_api:list_insight_updates` with `parent` set to
    `workspaces/{workspace_id}/insights/{insight_id}` to get the list of
    updates.
2.  Call `insight_api:get_insight_investigation_report` with `name` set to
    `.../insights/{insight_id}/insightUpdates/{update_id}/investigationReport`
    for the target update to get its report.

## 3. Find unknown insights

If you do not know the `insight_id`:

-   Call `insight_api:list_insights` to list active insights with only resource
    names and titles:

    ```
    insight_api:list_insights(
        parent="workspaces/{workspace_id}",
        filter='state="ACTIVE"',
        read_mask={"paths": ["name", "title"]},
    )
    ```

-   Find the insight by its title to get its resource name, then drill down
    using Section 1.

## 4. Session trace

The investigation report provides a high-level summary, but the session trace
contains much deeper context and raw evidence — including the agent's
chain-of-thought reasoning, exact tool invocations, and raw tool outputs that
led to its conclusions. Inspect the trace when you need more information or need
to verify the evidence.

1.  Fetch the insight's session trace using `fetch_insight_session_trace`:

    ```
    fetch_insight_session_trace(
        name="<insight_resource_name>",
        output_path="/tmp/trace_<insight_id>.json",
    )
    ```
2.  Consult the `investigate-session-trace` skill to inspect the trace.

## 5. System improvement from user's feedback

When you finish your investigation summary, offer to the user that you can
create or update workspace skills to customize future insight runs based on
their preferences or feedback. If the user wants to adjust/create skills, you
first consult the `manage-skills` skill.
