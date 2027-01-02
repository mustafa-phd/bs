"""Tests for instant-merge.yml merge rejection, auto-merge, and strategy fallback."""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

_TESTS_DIR = str(Path(__file__).resolve().parent)
if _TESTS_DIR not in sys.path:
    sys.path.insert(0, _TESTS_DIR)

from instant_merge_runner import get_job_script, run_job_script  # noqa: E402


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


_POSIX_GH_LOG_PREAMBLE = r"""#!/bin/sh
set -eu
_NL='
'
_TAB='	'
_esc_rep() {
  _in="$1"; _pat="$2"; _rep="$3"; _out=""
  while :; do
    case "$_in" in
      *"$_pat"*) _out="${_out}${_in%%"$_pat"*}${_rep}"; _in="${_in#*"$_pat"}" ;;
      *) _out="${_out}${_in}"; break ;;
    esac
  done
}
_json_esc() {
  _esc_rep "$1" '\' '\\'; _esc_rep "$_out" '"' '\"'
  _esc_rep "$_out" "$_NL" '\n'; _esc_rep "$_out" "$_TAB" '\t'
  _esc="$_out"
}
_log_buf='['; _first=1
for _arg in "$@"; do
  [ "$_first" -eq 0 ] && _log_buf="${_log_buf},"
  _first=0
  _json_esc "$_arg"
  _log_buf="${_log_buf}\"${_esc}\""
done
printf '%s]\n' "$_log_buf" >> "$CUSTOM_GH_LOG"
"""


def test_strategy_not_allowed_405_advances_to_next_strategy(tmp_path: Path) -> None:
    gh_script = _POSIX_GH_LOG_PREAMBLE + r"""
merged=0
[ -f "$CUSTOM_GH_STATE" ] && merged=1
case "${1:-} ${2:-}" in
  "pr view")
    st="OPEN"; [ "$merged" -eq 1 ] && st="MERGED"
    printf '%s\tfalse\tMERGEABLE\tCLEAN\tstrat115sha\tfeat/pr-115\tmain\tfalse\n' "$st"
    exit 0 ;;
  "pr list")
    exit 0 ;;
  "pr merge")
    for _a in "$@"; do
      if [ "$_a" = "--squash" ]; then
        msg="gh: Squash merges are not allowed on this repository (HTTP 405)"
        printf '%s\n' "$msg" >&2
        exit 1
      fi
    done
    for _a in "$@"; do
      if [ "$_a" = "--merge" ]; then
        printf '%s' "merged" > "$CUSTOM_GH_STATE"
        printf '%s\n' "Merged pull request"
        exit 0
      fi
    done ;;
  api\ *)
    for _a in "$@"; do
      if [ "$_a" = "repos/mustafa-phd/bs" ]; then
        printf 'false\t--squash --merge\n'
        exit 0
      fi
    done
    exit 0 ;;
esac
exit 1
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
    gh_script = _POSIX_GH_LOG_PREAMBLE + r"""
merged=0
[ -f "$CUSTOM_GH_STATE" ] && merged=1
case "${1:-} ${2:-}" in
  "pr view")
    st="OPEN"; [ "$merged" -eq 1 ] && st="MERGED"
    printf '%s\tfalse\tMERGEABLE\tCLEAN\tdel115sha\tfeat/pr-115\tmain\tfalse\n' "$st"
    exit 0 ;;
  "pr list")
    exit 0 ;;
  "pr merge")
    printf '%s' "merged" > "$CUSTOM_GH_STATE"
    printf '%s\n' "gh: Validation Failed (HTTP 422)" >&2
    exit 1 ;;
  api\ *)
    for _a in "$@"; do
      if [ "$_a" = "repos/mustafa-phd/bs" ]; then
        printf 'false\t--squash --merge\n'
        exit 0
      fi
    done
    exit 0 ;;
esac
exit 1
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
