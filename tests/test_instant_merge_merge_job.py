"""Tests for instant-merge.yml merge job outcomes and commit status handling."""

from __future__ import annotations

import base64
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

_TESTS_DIR = str(Path(__file__).resolve().parent)
if _TESTS_DIR not in sys.path:
    sys.path.insert(0, _TESTS_DIR)

from instant_merge_runner import get_job_script, run_job_script  # noqa: E402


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


@pytest.mark.parametrize(
    "merge_error",
    [
        "gh: Base branch policy prohibits the merge (HTTP 405)",
        "gh: Validation Failed (HTTP 422)",
    ],
)
def test_permanent_merge_rejection_stops_in_single_pass_without_auto(
    tmp_path: Path,
    merge_error: str,
) -> None:
    stub_config = {
        "allow_auto_merge": False,
        "merge_strategies": "--squash --merge --rebase",
        "open_prs": [115, 202],
        "prs": {
            "115": {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "CLEAN",
                "headRefOid": "perm115sha",
                "merge": "fail",
                "merge_error": merge_error,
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
            "TARGET_HEAD_SHA": "perm115sha",
        },
    )

    assert proc.returncode == 1
    pr115_merges = [
        call
        for call in calls
        if call[:2] == ["pr", "merge"] and call[2].endswith("/pull/115")
    ]
    assert len(pr115_merges) == 1
    assert "--squash" in pr115_merges[0]
    assert "--delete-branch" in pr115_merges[0]
    # Post-outcome sweep still runs and merges PR #202.
    assert any(
        call[:2] == ["pr", "merge"] and call[2].endswith("/pull/202") for call in calls
    )


@pytest.mark.parametrize(
    ("merge_error", "auto_merge_error"),
    [
        (
            "gh: Required status check is expected. (HTTP 405)",
            "gh: Auto merge is not allowed for this repository (HTTP 422)",
        ),
        (
            "gh: Unprocessable Entity (HTTP 422)",
            "gh: Base branch policy prohibits the merge (HTTP 405)",
        ),
    ],
)
def test_permanent_merge_rejection_tries_auto_at_most_once_then_stops(
    tmp_path: Path,
    merge_error: str,
    auto_merge_error: str,
) -> None:
    stub_config = {
        "allow_auto_merge": True,
        "merge_strategies": "--squash --merge --rebase",
        "open_prs": [115, 202],
        "prs": {
            "115": {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "CLEAN",
                "headRefOid": "permauto115sha",
                "merge": "fail",
                "merge_error": merge_error,
                "auto_merge": "fail",
                "auto_merge_error": auto_merge_error,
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
            "TARGET_HEAD_SHA": "permauto115sha",
        },
    )

    assert proc.returncode == 1
    pr115_merges = [
        call
        for call in calls
        if call[:2] == ["pr", "merge"] and call[2].endswith("/pull/115")
    ]
    assert len(pr115_merges) == 2
    assert "--auto" not in pr115_merges[0]
    assert "--auto" in pr115_merges[1]
    assert any(
        call[:2] == ["pr", "merge"] and call[2].endswith("/pull/202") for call in calls
    )


def test_permanent_direct_rejection_still_queues_auto_merge_when_allowed(
    tmp_path: Path,
) -> None:
    stub_config = {
        "allow_auto_merge": True,
        "merge_strategies": "--squash --merge",
        "open_prs": [115],
        "prs": {
            "115": {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "CLEAN",
                "headRefOid": "queueauto115sha",
                "merge": "fail",
                "merge_error": "gh: Required status check is expected. (HTTP 405)",
                "auto_merge": "queued",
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
            "TARGET_HEAD_SHA": "queueauto115sha",
        },
    )

    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    pr115_merges = [
        call
        for call in calls
        if call[:2] == ["pr", "merge"] and call[2].endswith("/pull/115")
    ]
    assert len(pr115_merges) == 2
    assert "--auto" not in pr115_merges[0]
    assert "--auto" in pr115_merges[1]


def _run_merge_with_custom_gh(
    tmp_path: Path,
    gh_script: str,
    env_overrides: dict[str, str],
) -> tuple[subprocess.CompletedProcess[str], list[list[str]]]:
    bin_dir = tmp_path / "custom_bin"
    bin_dir.mkdir(exist_ok=True)
    log_path = tmp_path / "custom_gh_calls.jsonl"
    state_path = tmp_path / "custom_gh_state.txt"
    for p in (log_path, state_path):
        if p.exists():
            p.unlink()

    gh_path = bin_dir / "gh"
    gh_path.write_text(gh_script, encoding="utf-8")
    gh_path.chmod(gh_path.stat().st_mode | stat.S_IXUSR)

    sleep_path = bin_dir / "sleep"
    sleep_path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    sleep_path.chmod(sleep_path.stat().st_mode | stat.S_IXUSR)

    script_path = tmp_path / "merge_custom.sh"
    script_path.write_text(get_job_script("merge"), encoding="utf-8")

    env = os.environ.copy()
    env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"
    env["CUSTOM_GH_LOG"] = str(log_path)
    env["CUSTOM_GH_STATE"] = str(state_path)
    env["GH_TOKEN"] = "test-token"  # noqa: S105
    env["GITHUB_REPOSITORY"] = "mustafa-phd/bs"
    env["GITHUB_RUN_ID"] = "999001"
    env["GITHUB_SERVER_URL"] = "https://github.com"
    env["CONTINUATION_DEPTH"] = "0"
    env["WORKFLOW_FILE"] = "instant-merge.yml"
    env.update(env_overrides)

    bash_exe = shutil.which("bash") or "/bin/bash"
    proc = subprocess.run(  # noqa: S603
        [bash_exe, str(script_path)],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    calls: list[list[str]] = []
    if log_path.exists():
        for line in log_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                calls.append(json.loads(line))
    return proc, calls


def test_strategy_not_allowed_405_advances_to_next_strategy(tmp_path: Path) -> None:
    gh_script = r"""#!/usr/bin/env python3
import json, os, sys
from pathlib import Path

args = sys.argv[1:]
with open(os.environ["CUSTOM_GH_LOG"], "a", encoding="utf-8") as fh:
    fh.write(json.dumps(args) + "\n")

state_file = Path(os.environ["CUSTOM_GH_STATE"])
merged = state_file.exists()

if args[:2] == ["pr", "view"]:
    st = "MERGED" if merged else "OPEN"
    print(f"{st}\tfalse\tMERGEABLE\tCLEAN\tstrat115sha\tfeat/pr-115\tmain\tfalse")
    sys.exit(0)
if args[:2] == ["pr", "list"]:
    sys.exit(0)
if args[:2] == ["pr", "merge"]:
    if "--squash" in args:
        msg = "gh: Squash merges are not allowed on this repository (HTTP 405)"
        print(msg, file=sys.stderr)
        sys.exit(1)
    if "--merge" in args:
        state_file.write_text("merged", encoding="utf-8")
        print("Merged pull request")
        sys.exit(0)
if args[0] == "api":
    if "repos/mustafa-phd/bs" in args:
        print("false\t--squash --merge")
        sys.exit(0)
    sys.exit(0)
sys.exit(1)
"""
    proc, calls = _run_merge_with_custom_gh(
        tmp_path,
        gh_script,
        {
            "EVENT_NAME": "pull_request",
            "TARGET_PR_NUMBER": "115",
            "TARGET_PR_URL": "https://github.com/mustafa-phd/bs/pull/115",
            "TARGET_HEAD_SHA": "strat115sha",
        },
    )

    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    merges = [call for call in calls if call[:2] == ["pr", "merge"]]
    assert len(merges) == 2
    assert "--squash" in merges[0]
    assert "--merge" in merges[1]


def test_merge_succeeds_but_delete_branch_fails_422_still_verifies_merged_and_cleans_up(
    tmp_path: Path,
) -> None:
    gh_script = r"""#!/usr/bin/env python3
import json, os, sys
from pathlib import Path

args = sys.argv[1:]
with open(os.environ["CUSTOM_GH_LOG"], "a", encoding="utf-8") as fh:
    fh.write(json.dumps(args) + "\n")

state_file = Path(os.environ["CUSTOM_GH_STATE"])
merged = state_file.exists()

if args[:2] == ["pr", "view"]:
    st = "MERGED" if merged else "OPEN"
    print(f"{st}\tfalse\tMERGEABLE\tCLEAN\tdel115sha\tfeat/pr-115\tmain\tfalse")
    sys.exit(0)
if args[:2] == ["pr", "list"]:
    sys.exit(0)
if args[:2] == ["pr", "merge"]:
    state_file.write_text("merged", encoding="utf-8")
    print("gh: Validation Failed (HTTP 422)", file=sys.stderr)
    sys.exit(1)
if args[0] == "api":
    if "repos/mustafa-phd/bs" in args:
        print("false\t--squash --merge")
        sys.exit(0)
    sys.exit(0)
sys.exit(1)
"""
    proc, calls = _run_merge_with_custom_gh(
        tmp_path,
        gh_script,
        {
            "EVENT_NAME": "pull_request",
            "TARGET_PR_NUMBER": "115",
            "TARGET_PR_URL": "https://github.com/mustafa-phd/bs/pull/115",
            "TARGET_HEAD_SHA": "del115sha",
        },
    )

    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    merges = [call for call in calls if call[:2] == ["pr", "merge"]]
    assert len(merges) == 1
    assert any(
        call[0] == "api"
        and "-X" in call
        and "DELETE" in call
        and any("git/refs/heads/feat/pr-115" in arg for arg in call)
        for call in calls
    )

