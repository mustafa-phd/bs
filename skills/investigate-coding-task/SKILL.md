---
name: investigate-coding-task
description: Use when answering user questions about a coding task, GitHub Pull Request URL, or feature branch, debugging task failures, inspecting a task's session trace, or sending follow-up instructions to a task.
read_only: true
---

# Investigate coding task

Use this skill when the user asks questions about a coding task, GitHub Pull
Request URL, or feature branch (e.g. from "Chat with Build"), wants to know why
a task failed or succeeded, wants to inspect what actions the agent took during
a task session, or wants to send follow-up instructions to an existing task.

## 1. Identify the task ID (`task_id`)

If you already have the bare `task_id` UUID from the prompt context, proceed to
Section 2. If you have a resource name `workspaces/{workspace}/tasks/{task_id}`,
extract the trailing `{task_id}` segment first (Section 2 and 4 tools take the
bare `task_id`, not the full resource name).

If you do **not** know the `task_id`:

-   **From a feature branch name**: Feature branches encode the `task_id` as the
    trailing 36-character UUID at the end of the branch name.
    -   Example: For branch
        `stitch/fix-auth-timeout-js0-77c54dc3-b124-4775-a34e-437ec7b4f6bf`, the
        `task_id` is `77c54dc3-b124-4775-a34e-437ec7b4f6bf`.
-   **From a GitHub Pull Request URL or task title**:
    -   Call `list_tasks()` to list tasks in the workspace.
    -   Match the user's PR URL against `artifacts[].url` (for `pull_request`
        artifacts) or match by `title`.

## 2. Task status and activity log

Once you have the `task_id`:

1.  Call `get_task_result(task_id="<task_id>")` to retrieve the task's current
    `state` (`1`=`ACTIVE`, `2`=`FAILED`, `3`=`COMPLETED`, `4`=`BLOCKED`,
    `5`=`AWAITING_USER_INPUT`, `6`=`QUEUED`), description, and artifacts (Pull
    Request URL, feature branch name, failure summaries, or verification
    reports).
2.  Call `read_task_activity_log(task_id="<task_id>")` to read the high-level
    chronological activity log (user messages, status transitions, and agent
    summaries).
3.  Summarize the task status and high-level activity to address the user's
    initial question.

## 3. Session trace

The activity log provides high-level summaries, but the session trace contains
much more details. Inspect the session trace whenever you need to debug a task
failure, verify why code was changed, or examine detailed tool outputs.

1.  Fetch the task's session trace directly using `fetch_task_session_trace`:

    ```
    fetch_task_session_trace(
        name="<task_id>",
        output_path="/tmp/trace_<task_id>.json",
    )
    ```

    (You can pass either the bare `<task_id>` or the full resource name
    `workspaces/{workspace}/tasks/<task_id>` as `name`.)
2.  Consult the `investigate-session-trace` skill to inspect
    `/tmp/trace_<task_id>.json` in the sandbox without exhausting your context
    window (never dump the entire trace file; inspect event summaries and slice
    specific tool inputs/outputs).

## 4. Sending follow-up instructions or retrying a task

If the user wants to send follow-up instructions to a task (for example, to ask
a `FAILED` or `COMPLETED` task to retry or push additional changes to its
existing PR/branch):

-   Call `send_task_message(task_id="<task_id>", message="<instructions>")`.
-   This records a user message activity and resumes the task's orchestrator
    session on its existing GitHub repository and feature branch.

## 5. Synthesize findings for the user

-   Highlight the root cause of any build or test failures (e.g. exact compiler
    errors, failing test assertions, or missing dependencies).
-   When you finish your investigation summary, if appropriate offer to the user
    that you can send follow-up instructions to the task (via
    `send_task_message`). If the user wants to adjust or create skills, consult
    the `manage-skills` skill.
