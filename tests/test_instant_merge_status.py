"""Tests for instant-merge.yml merge job commit status publishing and auth handling."""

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


def test_merge_job_deduplicates_matching_success_commit_status(
    tmp_path: Path,
) -> None:
    desc = "PR is mergeable with main."
    desc_b64 = base64.b64encode(desc.encode("utf-8")).decode("ascii")
    stub_config = {
        "allow_auto_merge": False,
        "merge_strategies": "--squash",
        "open_prs": [115],
        "status_get_error": {
            "stdout": f"success\t{desc_b64}",
            "rc": 0,
        },
        "prs": {
            "115": {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "CLEAN",
                "headRefOid": "dedup115sha",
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
            "TARGET_HEAD_SHA": "dedup115sha",
        },
    )

    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert "already up to date; skipping duplicate POST." in proc.stdout
    status_posts = [
        call
        for call in calls
        if call[0] == "api"
        and "-X" in call
        and "POST" in call
        and any("/statuses/dedup115sha" in arg for arg in call)
    ]
    # Matching "PR is mergeable with main." is skipped; distinct post-merge
    # description posts once.
    assert len(status_posts) == 1
    assert any(
        "description=PR merged cleanly into main." in arg for arg in status_posts[0]
    )


@pytest.mark.parametrize("error_key", ["status_get_error", "status_post_error"])
def test_merge_job_fine_grained_pat_403_fails_fast(
    tmp_path: Path,
    error_key: str,
) -> None:
    stub_config: dict[str, Any] = {
        "allow_auto_merge": False,
        "merge_strategies": "--squash",
        "open_prs": [115, 202],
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
                "headRefOid": "pat403merge115",
                "merge": "ok",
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
            "TARGET_HEAD_SHA": "pat403merge115",
        },
    )

    assert proc.returncode == 1
    assert "::error title=GitHub API authentication/permission failure::" in proc.stderr
    assert not any(call[:2] == ["pr", "merge"] for call in calls)
    assert not any(call[:2] == ["pr", "list"] for call in calls)

