"""Tests for instant-merge.yml merge job conflict-comment actor filtering."""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

_TESTS_DIR = str(Path(__file__).resolve().parent)
if _TESTS_DIR not in sys.path:
    sys.path.insert(0, _TESTS_DIR)

from instant_merge_runner import get_job_script  # noqa: E402


def _run_merge_with_custom_gh(
    tmp_path: Path,
    gh_script: str,
    env_overrides: dict[str, str],
) -> tuple[subprocess.CompletedProcess[str], list[list[str]]]:
    bin_dir = tmp_path / "custom_merge_bin"
    bin_dir.mkdir(exist_ok=True)
    log_path = tmp_path / "custom_merge_gh_calls.jsonl"
    if log_path.exists():
        log_path.unlink()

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
    env["GH_TOKEN"] = "test-token"  # noqa: S105
    env["GITHUB_REPOSITORY"] = "mustafa-phd/bs"
    env["GITHUB_RUN_ID"] = "999001"
    env["GITHUB_SERVER_URL"] = "https://github.com"
    env["EVENT_NAME"] = "pull_request"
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


def test_merge_conflict_comment_ignores_non_bot_and_patches_token_actor(
    tmp_path: Path,
) -> None:
    comments = [
        {
            "id": 301,
            "user": {"login": "alice"},
            "body": "<!-- instant-merge-status -->\nHuman comment",
        },
        {
            "id": 302,
            "user": {"login": "auto-merge-bot"},
            "body": "<!-- instant-merge-status -->\n### Instant Merge Blocked: old",
        },
    ]
    gh_script = f"""#!/usr/bin/env python3
import json, os, sys

args = sys.argv[1:]
with open(os.environ["CUSTOM_GH_LOG"], "a", encoding="utf-8") as fh:
    fh.write(json.dumps(args) + "\\n")

if args[:2] == ["pr", "view"]:
    print("OPEN\\tfalse\\tCONFLICTING\\tDIRTY\\tdirty160sha\\tfeat/pr-160\\tmain\\tfalse")
    sys.exit(0)
if args[:2] == ["pr", "list"]:
    sys.exit(0)
if args[0] == "api":
    if "repos/mustafa-phd/bs" in args:
        print("false\\t--squash")
        sys.exit(0)
    if "user" in args:
        print("auto-merge-bot")
        sys.exit(0)
    if any("/issues/160/comments?per_page=100" in a for a in args):
        print(json.dumps({comments!r}))
        sys.exit(0)
    sys.exit(0)
sys.exit(1)
"""
    proc, calls = _run_merge_with_custom_gh(
        tmp_path,
        gh_script,
        {
            "TARGET_PR_NUMBER": "160",
            "TARGET_PR_URL": "https://github.com/mustafa-phd/bs/pull/160",
            "TARGET_HEAD_SHA": "dirty160sha",
        },
    )

    assert proc.returncode == 1
    patch_calls = [call for call in calls if call[0] == "api" and "PATCH" in call]
    assert len(patch_calls) == 1
    assert any(arg.endswith("/issues/comments/302") for arg in patch_calls[0])
    assert not any(
        any(arg.endswith("/issues/comments/301") for arg in call) for call in calls
    )


def test_merge_clear_conflict_comment_ignores_non_bot_and_deletes_allowed_actors(
    tmp_path: Path,
) -> None:
    comments = [
        {
            "id": 401,
            "user": {"login": "alice"},
            "body": "<!-- instant-merge-status -->\nHuman comment",
        },
        {
            "id": 402,
            "user": {"login": "auto-merge-bot"},
            "body": "Not a prefix:\n<!-- instant-merge-status -->",
        },
        {
            "id": 403,
            "user": {"login": "github-actions[bot]"},
            "body": "<!-- instant-merge-status -->\n### Instant Merge Blocked: triage",
        },
        {
            "id": 404,
            "user": {"login": "auto-merge-bot"},
            "body": "<!-- instant-merge-status -->\n### Instant Merge Blocked: merge",
        },
    ]
    gh_script = f"""#!/usr/bin/env python3
import json, os, sys

args = sys.argv[1:]
with open(os.environ["CUSTOM_GH_LOG"], "a", encoding="utf-8") as fh:
    fh.write(json.dumps(args) + "\\n")

if args[:2] == ["pr", "view"]:
    print("OPEN\\tfalse\\tMERGEABLE\\tCLEAN\\tclean161sha\\tfeat/pr-161\\tmain\\tfalse")
    sys.exit(0)
if args[:2] == ["pr", "list"]:
    sys.exit(0)
if args[:2] == ["pr", "merge"]:
    print("Merged pull request")
    sys.exit(0)
if args[0] == "api":
    if "repos/mustafa-phd/bs" in args:
        print("false\\t--squash")
        sys.exit(0)
    if "user" in args:
        print("auto-merge-bot")
        sys.exit(0)
    if any("/issues/161/comments?per_page=100" in a for a in args):
        print(json.dumps({comments!r}))
        sys.exit(0)
    sys.exit(0)
sys.exit(1)
"""
    proc, calls = _run_merge_with_custom_gh(
        tmp_path,
        gh_script,
        {
            "TARGET_PR_NUMBER": "161",
            "TARGET_PR_URL": "https://github.com/mustafa-phd/bs/pull/161",
            "TARGET_HEAD_SHA": "clean161sha",
        },
    )

    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    delete_calls = [call for call in calls if call[0] == "api" and "DELETE" in call]
    deleted_endpoints = [
        arg for call in delete_calls for arg in call if "/issues/comments/" in arg
    ]
    assert deleted_endpoints == [
        "repos/mustafa-phd/bs/issues/comments/403",
        "repos/mustafa-phd/bs/issues/comments/404",
    ]
