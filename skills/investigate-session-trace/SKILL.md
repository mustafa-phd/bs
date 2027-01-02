---
name: investigate-session-trace
description: Use when fetching and inspecting the session trace of an insight or coding task run to answer user questions about why an agent took an action, verify tool execution evidence, or debug errors.
read_only: true
---

# Investigate session trace

Use this skill to fetch, read, and inspect the session trace of an agent
session.

## 1. Understanding session traces

A session trace is the chronological record of an autonomous agent run (such as
insights). It captures the complete event stream from start to completion:

-   **Model Thoughts (`THOUGHT`)**: Internal reasoning and chain of thought
    where the agent planned its steps, evaluated results, or decided on
    conclusions.
-   **Tool Invocations (`TOOL_CALL`)**: The exact tool names called and input
    arguments passed.
-   **Tool Outputs (`TOOL_RESULT`)**: The raw data, API responses, or errors
    returned by tools.
-   **Messages (`MESSAGE`)**: Communication between subagents or user inputs.

### Why inspect traces?

-   **Root-cause analysis**: Understand *why* an agent reached a specific
    recommendation or took a certain action.
-   **Verify evidence**: Check whether the agent's reported findings are
    supported by actual tool outputs or if data was misinterpreted.
-   **Diagnose failures**: Locate tool errors, permission denials, timeouts, or
    repetitive tool loops.
-   **Compare evolution**: Compare traces across different insight updates or
    task runs to see how evidence changed over time.

## 2. Fetch the trace

Fetch the session trace into `/tmp/` before inspection.

-   **Insights**: Call `fetch_insight_session_trace`.
-   **Tasks**: Call `fetch_task_session_trace`.

## 3. Inspect the trace

Trace files can be several megabytes in size. Printing large payloads or entire
event lists will quickly exhaust your context window:

-   **Never dump the full file or print unbounded event lists.**
-   **Always slice or truncate outputs** (e.g. first 1,000–2,000 characters of
    payloads, responses, or thoughts).

Inspect the trace incrementally using shell commands or a short Python script in
the sandbox:

1.  **Check the structure**: Inspect the top-level keys of the JSON file and a
    sample event to see what fields are available.
2.  **Find relevant events**: Scan the events to view the tool sequence or
    locate errors, noting the event indices you want to investigate.
3.  **Inspect the details**: Extract only the specific fields (such as inputs,
    outputs, or thoughts) for those events. Always truncate large text to avoid
    context bloat.

## 4. Synthesize findings for the user

-   Summarize the concrete steps the agent took.
-   Highlight specific tool outputs or data that led to the agent's conclusions.
-   If investigating an issue, report the exact error message or unexpected tool
    result.
