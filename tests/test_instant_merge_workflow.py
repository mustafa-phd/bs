"""Tests for .github/workflows/instant-merge.yml structure, syntax, and runtime."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

_TESTS_DIR = str(Path(__file__).resolve().parent)
if _TESTS_DIR not in sys.path:
    sys.path.insert(0, _TESTS_DIR)

from instant_merge_helpers import (  # noqa: E402
    _extract_embedded_scripts,
    _get_instant_merge_script,
    _load_workflow,
    _run_workflow_script,
)


def test_workflow_yaml_structure_and_security_guardrails() -> None:
    raw, workflow = _load_workflow()

    assert workflow["name"] == "Instant Merge PRs"

    # PyYAML parses bare `on:` as boolean True in YAML 1.1; our stdlib parser uses "on".
    triggers = workflow.get("on") or workflow.get(True)
    assert isinstance(triggers, dict)
    assert "pull_request" in triggers
    assert "pull_request_target" not in triggers
    assert "pull_request_target" not in raw
    assert triggers["pull_request"]["branches"] == ["main"]
    assert triggers["pull_request"]["types"] == [
        "opened",
        "reopened",
        "synchronize",
        "ready_for_review",
    ]
    assert triggers["push"]["branches"] == ["main"]
    assert "schedule" in triggers
    assert "workflow_dispatch" in triggers

    concurrency = workflow["concurrency"]
    assert concurrency["cancel-in-progress"] is False

    merge_job = workflow["jobs"]["merge"]
    assert merge_job["timeout-minutes"] == 10
    assert merge_job["permissions"] == {
        "contents": "write",
        "pull-requests": "write",
        "statuses": "write",
    }

    job_if = merge_job["if"]
    assert "github.event_name == 'pull_request'" in job_if
    assert "github.event_name == 'pull_request_target'" not in job_if
    assert "!github.event.pull_request.draft" in job_if
    assert "github.event.pull_request.base.ref == 'main'" in job_if
    assert (
        "github.event.pull_request.head.repo.full_name == github.repository" in job_if
    )

    # Security guardrail: workflow must NEVER check out PR code.
    assert "actions/checkout" not in raw
    for step in merge_job["steps"]:
        assert "uses" not in step or "checkout" not in str(step["uses"]).lower()


def test_embedded_bash_scripts_pass_syntax_check(tmp_path: Path) -> None:
    _, workflow = _load_workflow()
    scripts = _extract_embedded_scripts(workflow)
    assert scripts, "Expected at least one embedded shell script"

    bash_exe = shutil.which("bash") or "/bin/bash"
    for idx, (job_name, step_name, script) in enumerate(scripts):
        script_file = tmp_path / f"step_{idx}.sh"
        script_file.write_text(script, encoding="utf-8")
        proc = subprocess.run(  # noqa: S603
            [bash_exe, "-n", str(script_file)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, (
            f"bash -n failed for {job_name}/{step_name}: {proc.stderr}"
        )


def test_script_preserves_fork_guard_and_sweep_time_budget() -> None:
    script = _get_instant_merge_script()
    assert 'if [ "$is_cross_repo" = "true" ]; then' in script
    assert 'PR_STOP_REASON="SKIP_FORK"' in script
    assert "SWEEP_TIME_BUDGET_SECONDS=420" in script
    assert (
        'if [ "$(elapsed_seconds)" -ge "$SWEEP_TIME_BUDGET_SECONDS" ]; then' in script
    )


def test_missing_pr_number_on_pull_request_exits_nonzero(tmp_path: Path) -> None:
    proc, calls = _run_workflow_script(
        tmp_path,
        stub_config={"open_prs": [202]},
        env_overrides={
            "EVENT_NAME": "pull_request",
            "TARGET_PR_NUMBER": "",
        },
    )
    assert proc.returncode == 1
    assert "Missing PR number for pull_request event." in proc.stderr
    assert not any(call[:2] == ["pr", "list"] for call in calls)


@pytest.mark.parametrize(
    ("outcome_label", "target_pr_cfg", "allow_auto_merge", "expected_rc"),
    [
        (
            "MERGED",
            {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "CLEAN",
                "merge": "ok",
            },
            False,
            0,
        ),
        (
            "AUTO_MERGE_QUEUED",
            {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "CLEAN",
                "merge": "fail",
                "auto_merge": "queued",
            },
            True,
            0,
        ),
        (
            "SKIPPED",
            {
                "state": "OPEN",
                "isDraft": True,
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "DRAFT",
            },
            False,
            0,
        ),
        (
            "CONFLICT",
            {
                "state": "OPEN",
                "mergeable": "CONFLICTING",
                "mergeStateStatus": "DIRTY",
            },
            False,
            1,
        ),
        (
            "INVALID_BASE",
            {
                "state": "OPEN",
                "baseRefName": "develop",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "CLEAN",
            },
            False,
            1,
        ),
        (
            "FAILED",
            {
                "view_error": {
                    "stderr": "GraphQL: Could not resolve pull request",
                    "rc": 1,
                },
            },
            False,
            1,
        ),
    ],
)
def test_post_outcome_sweep_runs_for_every_targeted_outcome(
    tmp_path: Path,
    outcome_label: str,
    target_pr_cfg: dict[str, Any],
    allow_auto_merge: bool,
    expected_rc: int,
) -> None:
    stub_config = {
        "allow_auto_merge": allow_auto_merge,
        "merge_strategies": "--squash",
        "open_prs": [115, 202],
        "prs": {
            "115": target_pr_cfg,
            "202": {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "CLEAN",
                "merge": "ok",
            },
        },
    }

    proc, calls = _run_workflow_script(
        tmp_path,
        stub_config=stub_config,
        env_overrides={
            "EVENT_NAME": "pull_request",
            "TARGET_PR_NUMBER": "115",
            "TARGET_PR_URL": "https://github.com/mustafa-phd/bs/pull/115",
            "TARGET_HEAD_SHA": "abc115def000",
        },
    )

    assert proc.returncode == expected_rc, (
        f"Outcome {outcome_label}: expected rc={expected_rc}, got {proc.returncode}\n"
        f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    )

    # sweep_open_prs must always execute and drain PR #202 while excluding PR #115.
    assert any(call[:2] == ["pr", "list"] for call in calls), (
        f"Outcome {outcome_label}: expected sweep_open_prs to invoke `gh pr list`"
    )
    assert any(
        call[:2] == ["pr", "merge"] and call[2].endswith("/pull/202") for call in calls
    ), f"Outcome {outcome_label}: expected sweep_open_prs to merge PR #202"
    assert "=== Starting open PR sweep on base 'main' (exclude='115'" in proc.stdout

    if outcome_label == "CONFLICT":
        assert any(
            call[0] == "api"
            and "-X" in call
            and "POST" in call
            and any(arg.endswith("/issues/115/comments") for arg in call)
            for call in calls
        )
        assert any(
            call[0] == "api"
            and "-X" in call
            and "POST" in call
            and any("/statuses/" in arg for arg in call)
            for call in calls
        )


def test_cross_repo_fork_pr_is_skipped_without_mutations(tmp_path: Path) -> None:
    stub_config = {
        "allow_auto_merge": False,
        "merge_strategies": "--squash",
        "open_prs": [116, 202],
        "prs": {
            "116": {
                "state": "OPEN",
                "isCrossRepository": True,
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "CLEAN",
            },
            "202": {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "CLEAN",
                "merge": "ok",
            },
        },
    }

    proc, calls = _run_workflow_script(
        tmp_path,
        stub_config=stub_config,
        env_overrides={
            "EVENT_NAME": "pull_request",
            "TARGET_PR_NUMBER": "116",
            "TARGET_PR_URL": "https://github.com/mustafa-phd/bs/pull/116",
            "TARGET_HEAD_SHA": "fork116sha",
        },
    )

    assert proc.returncode == 0
    assert (
        "PR #116 is from a cross-repository fork; skipping instant merge."
        in proc.stdout
    )
    assert not any(
        call[:2] == ["pr", "merge"] and call[2].endswith("/pull/116") for call in calls
    )
    assert any(
        call[:2] == ["pr", "merge"] and call[2].endswith("/pull/202") for call in calls
    )


def test_post_commit_status_auth_error_fails_fast_on_conflict_path(
    tmp_path: Path,
) -> None:
    """POST auth error must exit 1 despite `set_commit_status ... || true`."""
    stub_config = {
        "allow_auto_merge": False,
        "merge_strategies": "--squash",
        "open_prs": [115, 202],
        "status_post_error": {
            "only_state": "failure",
            "stderr": "gh: Resource not accessible by integration (HTTP 403)",
            "rc": 1,
        },
        "prs": {
            "115": {
                "state": "OPEN",
                "mergeable": "CONFLICTING",
                "mergeStateStatus": "DIRTY",
                "headRefOid": "deadbeef115",
            },
            "202": {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "CLEAN",
                "merge": "ok",
            },
        },
    }

    proc, calls = _run_workflow_script(
        tmp_path,
        stub_config=stub_config,
        env_overrides={
            "EVENT_NAME": "pull_request",
            "TARGET_PR_NUMBER": "115",
            "TARGET_PR_URL": "https://github.com/mustafa-phd/bs/pull/115",
            "TARGET_HEAD_SHA": "deadbeef115",
        },
    )

    assert proc.returncode == 1
    assert "::error title=GitHub API authentication/permission failure::" in proc.stderr
    assert "gh api publish commit status deadbeef115 (failure)" in proc.stderr
    # Must fail fast before sweeping other PRs.
    assert not any(call[:2] == ["pr", "list"] for call in calls)


def test_post_commit_status_auth_error_fails_fast_on_success_path(
    tmp_path: Path,
) -> None:
    """POST 401 must exit 1 immediately inside `if set_commit_status`."""
    stub_config = {
        "allow_auto_merge": False,
        "merge_strategies": "--squash",
        "open_prs": [115, 202],
        "status_post_error": {
            "only_state": "success",
            "stderr": "gh: Bad credentials (HTTP 401)",
            "rc": 1,
        },
        "prs": {
            "115": {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "CLEAN",
                "headRefOid": "cafebabe115",
            },
        },
    }

    proc, calls = _run_workflow_script(
        tmp_path,
        stub_config=stub_config,
        env_overrides={
            "EVENT_NAME": "pull_request",
            "TARGET_PR_NUMBER": "115",
            "TARGET_PR_URL": "https://github.com/mustafa-phd/bs/pull/115",
            "TARGET_HEAD_SHA": "cafebabe115",
        },
    )

    assert proc.returncode == 1
    assert "::error title=GitHub API authentication/permission failure::" in proc.stderr
    assert "gh api publish commit status cafebabe115 (success)" in proc.stderr
    # Must fail fast before attempting to merge or sweep.
    assert not any(call[:2] == ["pr", "merge"] for call in calls)
    assert not any(call[:2] == ["pr", "list"] for call in calls)


def test_post_commit_status_non_auth_error_still_warns_without_aborting(
    tmp_path: Path,
) -> None:
    stub_config = {
        "allow_auto_merge": False,
        "merge_strategies": "--squash",
        "open_prs": [115, 202],
        "status_post_error": {
            "only_state": "failure",
            "stderr": "gh: Validation Failed (HTTP 422)",
            "rc": 1,
        },
        "prs": {
            "115": {
                "state": "OPEN",
                "mergeable": "CONFLICTING",
                "mergeStateStatus": "DIRTY",
                "headRefOid": "beef0000115",
            },
            "202": {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "CLEAN",
                "merge": "ok",
            },
        },
    }

    proc, calls = _run_workflow_script(
        tmp_path,
        stub_config=stub_config,
        env_overrides={
            "EVENT_NAME": "pull_request",
            "TARGET_PR_NUMBER": "115",
            "TARGET_PR_URL": "https://github.com/mustafa-phd/bs/pull/115",
            "TARGET_HEAD_SHA": "beef0000115",
        },
    )

    assert proc.returncode == 1
    assert (
        "::error title=GitHub API authentication/permission failure::"
        not in proc.stderr
    )
    assert "WARNING: Failed to publish commit status (failure)" in proc.stderr
    # Non-auth status failure does not abort; post-conflict sweep still runs.
    assert any(call[:2] == ["pr", "list"] for call in calls)
    assert any(
        call[:2] == ["pr", "merge"] and call[2].endswith("/pull/202") for call in calls
    )
