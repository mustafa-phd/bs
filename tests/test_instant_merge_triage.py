"""Tests for instant-merge.yml triage job behavior and commit status handling."""

from __future__ import annotations

import base64
import sys
from pathlib import Path
from typing import Any

import pytest

_TESTS_DIR = str(Path(__file__).resolve().parent)
if _TESTS_DIR not in sys.path:
    sys.path.insert(0, _TESTS_DIR)

from instant_merge_runner import run_job_script  # noqa: E402


def test_triage_job_clean_pr_sets_should_merge_true(tmp_path: Path) -> None:
    stub_config = {
        "open_prs": [115, 202],
        "prs": {
            "115": {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "CLEAN",
                "headRefOid": "clean115sha",
            },
        },
    }
    proc, calls, outputs = run_job_script(
        tmp_path,
        "triage",
        stub_config=stub_config,
        env_overrides={
            "EVENT_NAME": "pull_request",
            "TARGET_PR_NUMBER": "115",
            "TARGET_PR_URL": "https://github.com/mustafa-phd/bs/pull/115",
            "TARGET_HEAD_SHA": "clean115sha",
        },
    )
    assert proc.returncode == 0
    assert outputs["should_merge"] == "true"
    assert outputs["head_sha"] == "clean115sha"
    assert any(
        call[0] == "api"
        and "-X" in call
        and "POST" in call
        and any("/statuses/clean115sha" in arg for arg in call)
        for call in calls
    )
    # Triage must never merge or sweep other PRs.
    assert not any(call[:2] == ["pr", "merge"] for call in calls)
    assert not any(call[:2] == ["pr", "list"] for call in calls)


def test_triage_job_conflicting_pr_posts_feedback_and_exits_nonzero(
    tmp_path: Path,
) -> None:
    stub_config = {
        "open_prs": [150, 202],
        "prs": {
            "150": {
                "state": "OPEN",
                "mergeable": "CONFLICTING",
                "mergeStateStatus": "DIRTY",
                "headRefOid": "dirty150sha",
            },
        },
    }
    proc, calls, outputs = run_job_script(
        tmp_path,
        "triage",
        stub_config=stub_config,
        env_overrides={
            "EVENT_NAME": "pull_request",
            "TARGET_PR_NUMBER": "150",
            "TARGET_PR_URL": "https://github.com/mustafa-phd/bs/pull/150",
            "TARGET_HEAD_SHA": "dirty150sha",
        },
    )
    assert proc.returncode == 1
    assert outputs["should_merge"] == "false"
    assert any(
        call[0] == "api"
        and "-X" in call
        and "POST" in call
        and any(arg.endswith("/issues/150/comments") for arg in call)
        for call in calls
    )
    assert any(
        call[0] == "api"
        and "-X" in call
        and "POST" in call
        and any("/statuses/dirty150sha" in arg for arg in call)
        for call in calls
    )
    assert not any(call[:2] == ["pr", "merge"] for call in calls)
    assert not any(call[:2] == ["pr", "list"] for call in calls)


@pytest.mark.parametrize(
    ("label", "pr_cfg"),
    [
        (
            "fork",
            {
                "state": "OPEN",
                "isCrossRepository": True,
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "CLEAN",
            },
        ),
        (
            "draft",
            {
                "state": "OPEN",
                "isDraft": True,
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "DRAFT",
            },
        ),
    ],
)
def test_triage_job_skips_fork_and_draft_without_mutations(
    tmp_path: Path,
    label: str,
    pr_cfg: dict[str, Any],
) -> None:
    proc, calls, outputs = run_job_script(
        tmp_path,
        "triage",
        stub_config={"prs": {"116": pr_cfg}},
        env_overrides={
            "EVENT_NAME": "pull_request",
            "TARGET_PR_NUMBER": "116",
            "TARGET_PR_URL": "https://github.com/mustafa-phd/bs/pull/116",
            "TARGET_HEAD_SHA": f"{label}116sha",
        },
    )
    assert proc.returncode == 0
    assert outputs["should_merge"] == "false"
    assert not any(call[:2] == ["pr", "merge"] for call in calls)
    assert not any(
        call[0] == "api" and "-X" in call and "POST" in call for call in calls
    )


def test_triage_job_deduplicates_matching_success_commit_status(
    tmp_path: Path,
) -> None:
    desc = "PR is mergeable with main."
    desc_b64 = base64.b64encode(desc.encode("utf-8")).decode("ascii")
    stub_config = {
        "status_get_error": {
            "stdout": f"success\t{desc_b64}",
            "rc": 0,
        },
        "prs": {
            "115": {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "CLEAN",
                "headRefOid": "clean115sha",
            },
        },
    }
    proc, calls, outputs = run_job_script(
        tmp_path,
        "triage",
        stub_config=stub_config,
        env_overrides={
            "EVENT_NAME": "pull_request",
            "TARGET_PR_NUMBER": "115",
            "TARGET_PR_URL": "https://github.com/mustafa-phd/bs/pull/115",
            "TARGET_HEAD_SHA": "clean115sha",
        },
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert outputs["should_merge"] == "true"
    assert "already up to date; skipping duplicate POST." in proc.stdout
    assert any(
        call[0] == "api"
        and any("/commits/clean115sha/status" in arg for arg in call)
        for call in calls
    )
    assert not any(
        call[0] == "api"
        and "-X" in call
        and "POST" in call
        and any("/statuses/clean115sha" in arg for arg in call)
        for call in calls
    )


def test_triage_job_success_status_falls_back_to_post_on_non_auth_get_error(
    tmp_path: Path,
) -> None:
    stub_config = {
        "status_get_error": {
            "stderr": "gh: Not Found (HTTP 404)",
            "rc": 1,
        },
        "prs": {
            "115": {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "CLEAN",
                "headRefOid": "clean115sha",
            },
        },
    }
    proc, calls, outputs = run_job_script(
        tmp_path,
        "triage",
        stub_config=stub_config,
        env_overrides={
            "EVENT_NAME": "pull_request",
            "TARGET_PR_NUMBER": "115",
            "TARGET_PR_URL": "https://github.com/mustafa-phd/bs/pull/115",
            "TARGET_HEAD_SHA": "clean115sha",
        },
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert outputs["should_merge"] == "true"
    assert "falling back to posting status." in proc.stderr
    assert any(
        call[0] == "api"
        and "-X" in call
        and "POST" in call
        and any("/statuses/clean115sha" in arg for arg in call)
        for call in calls
    )


@pytest.mark.parametrize("error_key", ["status_get_error", "status_post_error"])
def test_triage_job_fine_grained_pat_403_fails_fast(
    tmp_path: Path,
    error_key: str,
) -> None:
    stub_config: dict[str, Any] = {
        error_key: {
            "stderr": (
                "gh: Resource not accessible by personal access token (HTTP 403)"
            ),
            "rc": 1,
        },
        "prs": {
            "115": {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "CLEAN",
                "headRefOid": "pat403sha115",
            },
        },
    }
    proc, calls, outputs = run_job_script(
        tmp_path,
        "triage",
        stub_config=stub_config,
        env_overrides={
            "EVENT_NAME": "pull_request",
            "TARGET_PR_NUMBER": "115",
            "TARGET_PR_URL": "https://github.com/mustafa-phd/bs/pull/115",
            "TARGET_HEAD_SHA": "pat403sha115",
        },
    )
    assert proc.returncode == 1
    assert outputs.get("should_merge") == "false"
    assert "::error title=GitHub API authentication/permission failure::" in proc.stderr
    if error_key == "status_get_error":
        assert not any(
            call[0] == "api"
            and "-X" in call
            and "POST" in call
            and any("/statuses/" in arg for arg in call)
            for call in calls
        )
