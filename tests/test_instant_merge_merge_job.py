"""Tests for instant-merge.yml merge job outcomes and commit status handling."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

_TESTS_DIR = str(Path(__file__).resolve().parent)
if _TESTS_DIR not in sys.path:
    sys.path.insert(0, _TESTS_DIR)

from instant_merge_runner import run_job_script  # noqa: E402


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

    proc, calls, _ = run_job_script(
        tmp_path,
        "merge",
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

    proc, calls, _ = run_job_script(
        tmp_path,
        "merge",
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

    proc, calls, _ = run_job_script(
        tmp_path,
        "merge",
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

    proc, calls, _ = run_job_script(
        tmp_path,
        "merge",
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

    proc, calls, _ = run_job_script(
        tmp_path,
        "merge",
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
