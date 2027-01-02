"""Tests for .github/workflows/instant-merge.yml sweep budget and continuations."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_TESTS_DIR = str(Path(__file__).resolve().parent)
if _TESTS_DIR not in sys.path:
    sys.path.insert(0, _TESTS_DIR)

from instant_merge_runner import (  # noqa: E402
    find_dispatch_calls,
    make_clean_prs_config,
    run_job_script,
)


def test_sweep_dispatches_continuation_when_max_sweep_prs_reached(
    tmp_path: Path,
) -> None:
    pr_numbers = [301, 302, 303]  # 3 PRs -> 2 processed, 1 remaining
    proc, calls, _ = run_job_script(
        tmp_path,
        "merge",
        stub_config=make_clean_prs_config(pr_numbers),
        env_overrides={
            "EVENT_NAME": "schedule",
            "CONTINUATION_DEPTH": "0",
            "MAX_SWEEP_PRS": "2",
        },
    )

    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    merged_calls = [call for call in calls if call[:2] == ["pr", "merge"]]
    assert len(merged_calls) == 2
    assert "remaining=1" in proc.stdout

    dispatches = find_dispatch_calls(calls)
    assert len(dispatches) == 1
    assert "ref=main" in dispatches[0]
    assert "inputs[continuation_depth]=1" in dispatches[0]


def test_sweep_does_not_dispatch_continuation_at_exact_max_sweep_prs(
    tmp_path: Path,
) -> None:
    pr_numbers = [401, 402]  # Exactly 2 PRs -> 0 remaining
    proc, calls, _ = run_job_script(
        tmp_path,
        "merge",
        stub_config=make_clean_prs_config(pr_numbers),
        env_overrides={
            "EVENT_NAME": "schedule",
            "CONTINUATION_DEPTH": "0",
            "MAX_SWEEP_PRS": "2",
        },
    )

    assert proc.returncode == 0
    merged_calls = [call for call in calls if call[:2] == ["pr", "merge"]]
    assert len(merged_calls) == 2
    assert "remaining=0" in proc.stdout
    assert find_dispatch_calls(calls) == []


def test_sweep_dispatches_continuation_when_time_budget_reached(
    tmp_path: Path,
) -> None:
    pr_numbers = [501, 502, 503, 504]
    # Sequence of `date +%s` calls:
    # 1: RUN_START_EPOCH = 1000
    # 2: sweep header elapsed = 1005 (5s)
    # 3: loop PR #501 budget check = 1010 (10s < 420s)
    # 4: process_pr #501 header = 1015 (15s)
    # 5: round 1 check before poll_mergeability = 1020 (20s < 480s)
    # 6: round 1 check before try_merge = 1025 (25s < 480s)
    # 7+: loop PR #502 budget check = 1500 (500s >= 420s) -> stops with 3 remaining
    proc, calls, _ = run_job_script(
        tmp_path,
        "merge",
        stub_config=make_clean_prs_config(pr_numbers),
        env_overrides={
            "EVENT_NAME": "workflow_dispatch",
            "CONTINUATION_DEPTH": "1",
        },
        fake_date_epochs=[1000, 1005, 1010, 1015, 1020, 1025, 1500],
    )

    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    merged_calls = [call for call in calls if call[:2] == ["pr", "merge"]]
    assert len(merged_calls) == 1
    assert "remaining=3" in proc.stdout
    assert "reason=SWEEP_TIME_BUDGET_SECONDS" in proc.stdout

    dispatches = find_dispatch_calls(calls)
    assert len(dispatches) == 1
    assert "ref=main" in dispatches[0]
    assert "inputs[continuation_depth]=2" in dispatches[0]


def test_sweep_stops_dispatching_at_continuation_depth_cap(tmp_path: Path) -> None:
    pr_numbers = [601, 602, 603]  # 3 PRs -> 2 processed, 1 remaining
    proc, calls, _ = run_job_script(
        tmp_path,
        "merge",
        stub_config=make_clean_prs_config(pr_numbers),
        env_overrides={
            "EVENT_NAME": "workflow_dispatch",
            "CONTINUATION_DEPTH": "3",
            "MAX_SWEEP_PRS": "2",
        },
    )

    assert proc.returncode == 0
    assert "remaining=1" in proc.stdout
    assert "::warning title=Sweep continuation cap reached::" in proc.stderr
    assert find_dispatch_calls(calls) == []


def test_sweep_clamps_invalid_continuation_depth_without_dispatch(
    tmp_path: Path,
) -> None:
    pr_numbers = [701, 702, 703]
    proc, calls, _ = run_job_script(
        tmp_path,
        "merge",
        stub_config=make_clean_prs_config(pr_numbers),
        env_overrides={
            "EVENT_NAME": "workflow_dispatch",
            "CONTINUATION_DEPTH": "not-a-number",
            "MAX_SWEEP_PRS": "2",
        },
    )

    assert proc.returncode == 0
    assert "::warning title=Invalid continuation_depth::" in proc.stderr
    assert "::warning title=Sweep continuation cap reached::" in proc.stderr
    assert find_dispatch_calls(calls) == []


def test_continuation_dispatch_auth_error_fails_fast(tmp_path: Path) -> None:
    stub_config = make_clean_prs_config([801, 802, 803])
    stub_config["dispatch_error"] = {
        "stderr": "gh: Resource not accessible by integration (HTTP 403)",
        "rc": 1,
    }
    proc, calls, _ = run_job_script(
        tmp_path,
        "merge",
        stub_config=stub_config,
        env_overrides={
            "EVENT_NAME": "schedule",
            "CONTINUATION_DEPTH": "0",
            "MAX_SWEEP_PRS": "2",
        },
    )

    assert proc.returncode == 1
    assert "::error title=GitHub API authentication/permission failure::" in proc.stderr
    assert "gh api workflow dispatch instant-merge.yml" in proc.stderr
    assert len(find_dispatch_calls(calls)) == 1


@pytest.mark.parametrize(
    ("stage_label", "fake_epochs"),
    [
        (
            "poll_mergeability (round 1)",
            # 1: start=1000, 2: sweep header=1400, 3: loop check=1410 (<420),
            # 4: process_pr header=1415, 5+: before poll_mergeability=1485 (>=480)
            [1000, 1400, 1410, 1415, 1485],
        ),
        (
            "try_merge (round 1)",
            # 1: start=1000, 2: sweep header=1400, 3: loop check=1410 (<420),
            # 4: process_pr header=1415, 5: before poll_mergeability=1450 (<480),
            # 6+: before try_merge=1485 (>=480)
            [1000, 1400, 1410, 1415, 1450, 1485],
        ),
    ],
)
def test_sweep_round_1_pr_time_budget_exits_early_and_dispatches_continuation(
    tmp_path: Path,
    stage_label: str,
    fake_epochs: list[int],
) -> None:
    proc, calls, _ = run_job_script(
        tmp_path,
        "merge",
        stub_config=make_clean_prs_config([951, 952]),
        env_overrides={
            "EVENT_NAME": "schedule",
            "CONTINUATION_DEPTH": "0",
        },
        fake_date_epochs=fake_epochs,
    )

    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert not any(call[:2] == ["pr", "merge"] for call in calls)
    assert f"before {stage_label}" in proc.stderr
    assert "remaining=2" in proc.stdout
    assert "reason=PR_ROUND_TIME_BUDGET_SECONDS" in proc.stdout

    dispatches = find_dispatch_calls(calls)
    assert len(dispatches) == 1
    assert "ref=main" in dispatches[0]
    assert "inputs[continuation_depth]=1" in dispatches[0]


def test_sweep_conflict_prs_count_toward_max_sweep_prs(tmp_path: Path) -> None:
    stub_config = {
        "allow_auto_merge": False,
        "merge_strategies": "--squash",
        "open_prs": [961, 962, 963],
        "prs": {
            str(num): {
                "state": "OPEN",
                "mergeable": "CONFLICTING",
                "mergeStateStatus": "DIRTY",
                "headRefOid": f"conflict{num}sha",
            }
            for num in (961, 962, 963)
        },
    }

    proc, calls, _ = run_job_script(
        tmp_path,
        "merge",
        stub_config=stub_config,
        env_overrides={
            "EVENT_NAME": "schedule",
            "CONTINUATION_DEPTH": "0",
            "MAX_SWEEP_PRS": "2",
        },
    )

    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert "Reached MAX_SWEEP_PRS=2; stopping sweep cleanly." in proc.stdout
    assert "processed=2, merged=0, conflicts=2" in proc.stdout
    assert "remaining=1" in proc.stdout
    assert not any(
        call[:2] == ["pr", "view"] and call[2].endswith("/pull/963") for call in calls
    )

    dispatches = find_dispatch_calls(calls)
    assert len(dispatches) == 1
    assert "ref=main" in dispatches[0]
    assert "inputs[continuation_depth]=1" in dispatches[0]

