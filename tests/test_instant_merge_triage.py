"""Tests for instant-merge.yml triage job behavior and commit status handling."""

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

from instant_merge_runner import (  # noqa: E402
    get_job_script,
    parse_github_output,
    run_job_script,
)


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


def _run_triage_with_custom_gh(
    tmp_path: Path,
    gh_script: str,
    env_overrides: dict[str, str],
) -> tuple[subprocess.CompletedProcess[str], list[list[str]], dict[str, str]]:
    bin_dir = tmp_path / "custom_triage_bin"
    bin_dir.mkdir(exist_ok=True)
    log_path = tmp_path / "custom_triage_gh_calls.jsonl"
    output_path = tmp_path / "custom_triage_output.txt"
    for p in (log_path, output_path):
        if p.exists():
            p.unlink()

    gh_path = bin_dir / "gh"
    gh_path.write_text(gh_script, encoding="utf-8")
    gh_path.chmod(gh_path.stat().st_mode | stat.S_IXUSR)

    sleep_path = bin_dir / "sleep"
    sleep_path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    sleep_path.chmod(sleep_path.stat().st_mode | stat.S_IXUSR)

    script_path = tmp_path / "triage_custom.sh"
    script_path.write_text(get_job_script("triage"), encoding="utf-8")

    env = os.environ.copy()
    env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"
    env["CUSTOM_GH_LOG"] = str(log_path)
    env["GITHUB_OUTPUT"] = str(output_path)
    env["GH_TOKEN"] = "test-token"  # noqa: S105
    env["GITHUB_REPOSITORY"] = "mustafa-phd/bs"
    env["GITHUB_RUN_ID"] = "999001"
    env["GITHUB_SERVER_URL"] = "https://github.com"
    env["EVENT_NAME"] = "pull_request"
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
    return proc, calls, parse_github_output(output_path)


def test_triage_conflict_comment_ignores_non_bot_and_non_prefix_comments(
    tmp_path: Path,
) -> None:
    comments = [
        {
            "id": 101,
            "user": {"login": "alice"},
            "body": "<!-- instant-merge-status -->\nHuman comment mentioning marker",
        },
        {
            "id": 102,
            "user": {"login": "github-actions[bot]"},
            "body": "Quoted marker later:\n<!-- instant-merge-status -->",
        },
    ]
    gh_script = f"""#!/usr/bin/env python3
import json, os, sys

args = sys.argv[1:]
with open(os.environ["CUSTOM_GH_LOG"], "a", encoding="utf-8") as fh:
    fh.write(json.dumps(args) + "\\n")

if args[:2] == ["pr", "view"]:
    print("OPEN\\tfalse\\tCONFLICTING\\tDIRTY\\tdirty150sha\\tfeat/pr-150\\tmain\\tfalse")
    sys.exit(0)
if args[0] == "api":
    if any("/issues/150/comments?per_page=100" in a for a in args):
        print(json.dumps({comments!r}))
        sys.exit(0)
    sys.exit(0)
sys.exit(1)
"""
    proc, calls, outputs = _run_triage_with_custom_gh(
        tmp_path,
        gh_script,
        {
            "TARGET_PR_NUMBER": "150",
            "TARGET_PR_URL": "https://github.com/mustafa-phd/bs/pull/150",
            "TARGET_HEAD_SHA": "dirty150sha",
        },
    )

    assert proc.returncode == 1
    assert outputs["should_merge"] == "false"
    assert not any(call[0] == "api" and "PATCH" in call for call in calls)
    assert any(
        call[0] == "api"
        and "POST" in call
        and any(arg.endswith("/issues/150/comments") for arg in call)
        for call in calls
    )


def test_triage_clear_conflict_comment_only_deletes_bot_prefixed_comments(
    tmp_path: Path,
) -> None:
    comments = [
        {
            "id": 201,
            "user": {"login": "alice"},
            "body": "<!-- instant-merge-status -->\nHuman comment",
        },
        {
            "id": 202,
            "user": {"login": "github-actions[bot]"},
            "body": "Not at start:\n<!-- instant-merge-status -->",
        },
        {
            "id": 203,
            "user": {"login": "github-actions[bot]"},
            "body": "<!-- instant-merge-status -->\n### Instant Merge Blocked",
        },
    ]
    gh_script = f"""#!/usr/bin/env python3
import json, os, sys

args = sys.argv[1:]
with open(os.environ["CUSTOM_GH_LOG"], "a", encoding="utf-8") as fh:
    fh.write(json.dumps(args) + "\\n")

if args[:2] == ["pr", "view"]:
    print("OPEN\\tfalse\\tMERGEABLE\\tCLEAN\\tclean151sha\\tfeat/pr-151\\tmain\\tfalse")
    sys.exit(0)
if args[0] == "api":
    if any("/issues/151/comments?per_page=100" in a for a in args):
        print(json.dumps({comments!r}))
        sys.exit(0)
    sys.exit(0)
sys.exit(1)
"""
    proc, calls, outputs = _run_triage_with_custom_gh(
        tmp_path,
        gh_script,
        {
            "TARGET_PR_NUMBER": "151",
            "TARGET_PR_URL": "https://github.com/mustafa-phd/bs/pull/151",
            "TARGET_HEAD_SHA": "clean151sha",
        },
    )

    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert outputs["should_merge"] == "true"
    delete_calls = [call for call in calls if call[0] == "api" and "DELETE" in call]
    assert len(delete_calls) == 1
    assert any(arg.endswith("/issues/comments/203") for arg in delete_calls[0])

