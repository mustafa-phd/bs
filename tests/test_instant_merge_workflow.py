"""Tests for .github/workflows/instant-merge.yml structure, syntax, and runtime."""

from __future__ import annotations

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

from instant_merge_helpers import (  # noqa: E402
    GH_STUB_SOURCE,
    REPO_ROOT,
    _extract_embedded_scripts,
    _load_workflow,
)

_DISPATCH_STUB_HOOK = r"""
    if (
        method == "POST"
        and "/actions/workflows/" in endpoint
        and endpoint.endswith("/dispatches")
    ):
        dispatch_err = config.get("dispatch_error")
        if dispatch_err:
            emit(
                stdout=dispatch_err.get("stdout", ""),
                stderr=dispatch_err.get("stderr", ""),
                rc=dispatch_err.get("rc", 1),
            )
        emit(stdout="")
"""

_EXTENDED_GH_STUB_SOURCE = GH_STUB_SOURCE.replace(
    '    if method == "DELETE" and "/git/refs/heads/" in endpoint:\n'
    '        emit(stdout="")\n',
    '    if method == "DELETE" and "/git/refs/heads/" in endpoint:\n'
    '        emit(stdout="")\n'
    + _DISPATCH_STUB_HOOK,
)


def _get_job_script(job_name: str) -> str:
    _, workflow = _load_workflow()
    scripts = [
        script
        for j_name, _, script in _extract_embedded_scripts(workflow)
        if j_name == job_name
    ]
    assert len(scripts) == 1, (
        f"Expected 1 script in job {job_name!r}, got {len(scripts)}"
    )
    return scripts[0]


def _parse_github_output(path: Path) -> dict[str, str]:
    outputs: dict[str, str] = {}
    if not path.exists():
        return outputs
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line:
            key, _, val = line.partition("=")
            outputs[key.strip()] = val.strip()
    return outputs


def _run_job_script(
    tmp_path: Path,
    job_name: str,
    stub_config: dict[str, Any],
    env_overrides: dict[str, str],
    *,
    fake_date_epochs: list[int] | None = None,
) -> tuple[subprocess.CompletedProcess[str], list[list[str]], dict[str, str]]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)

    gh_path = bin_dir / "gh"
    gh_path.write_text(
        _EXTENDED_GH_STUB_SOURCE.format(python_exe=sys.executable),
        encoding="utf-8",
    )
    gh_path.chmod(gh_path.stat().st_mode | stat.S_IXUSR)

    sleep_path = bin_dir / "sleep"
    sleep_path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    sleep_path.chmod(sleep_path.stat().st_mode | stat.S_IXUSR)

    date_path = bin_dir / "date"
    if fake_date_epochs is not None:
        epochs_file = tmp_path / "fake_date_epochs.json"
        epochs_file.write_text(json.dumps(fake_date_epochs), encoding="utf-8")
        idx_file = tmp_path / "fake_date_idx.txt"
        idx_file.write_text("0", encoding="utf-8")
        date_script = (
            f"#!{sys.executable}\n"
            "import json, sys\n"
            "from pathlib import Path\n"
            f"epochs = json.loads(Path({str(epochs_file)!r}).read_text())\n"
            f"idx_p = Path({str(idx_file)!r})\n"
            "idx = int(idx_p.read_text().strip())\n"
            "val = epochs[idx] if idx < len(epochs) else epochs[-1]\n"
            "idx_p.write_text(str(idx + 1))\n"
            "sys.stdout.write(str(val) + '\\n')\n"
        )
        date_path.write_text(date_script, encoding="utf-8")
        date_path.chmod(date_path.stat().st_mode | stat.S_IXUSR)
    elif date_path.exists():
        date_path.unlink()

    config_path = tmp_path / "gh_config.json"
    state_path = tmp_path / "gh_state.json"
    log_path = tmp_path / "gh_calls.jsonl"
    output_path = tmp_path / "github_output.txt"
    script_path = tmp_path / f"{job_name}.sh"

    config_path.write_text(json.dumps(stub_config), encoding="utf-8")
    for p in (state_path, log_path, output_path):
        if p.exists():
            p.unlink()
    script_path.write_text(_get_job_script(job_name), encoding="utf-8")

    env = os.environ.copy()
    env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"
    env["GH_STUB_CONFIG"] = str(config_path)
    env["GH_STUB_STATE"] = str(state_path)
    env["GH_STUB_LOG"] = str(log_path)
    env["GITHUB_OUTPUT"] = str(output_path)
    env["GH_TOKEN"] = "test-token"  # noqa: S105
    env["GITHUB_REPOSITORY"] = "mustafa-phd/bs"
    env["GITHUB_RUN_ID"] = "999001"
    env["GITHUB_SERVER_URL"] = "https://github.com"
    env["EVENT_NAME"] = "pull_request"
    env["TARGET_PR_NUMBER"] = ""
    env["TARGET_PR_URL"] = ""
    env["TARGET_HEAD_SHA"] = ""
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
    return proc, calls, _parse_github_output(output_path)


def test_only_instant_merge_workflow_file_exists() -> None:
    workflows_dir = REPO_ROOT / ".github" / "workflows"
    files = sorted(p.name for p in workflows_dir.iterdir() if p.is_file())
    assert files == ["instant-merge.yml"]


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
    assert triggers["schedule"] == [{"cron": "*/5 * * * *"}]
    assert "workflow_dispatch" in triggers
    dispatch_inputs = triggers["workflow_dispatch"]["inputs"]
    assert "pr_number" in dispatch_inputs
    assert "continuation_depth" in dispatch_inputs
    assert str(dispatch_inputs["continuation_depth"]["default"]) == "0"

    # Top-level concurrency must be replaced by job-level concurrency groups.
    assert "concurrency" not in workflow

    jobs = workflow["jobs"]
    assert set(jobs.keys()) == {"triage", "merge"}

    triage_job = jobs["triage"]
    triage_conc = triage_job["concurrency"]
    assert triage_conc["cancel-in-progress"] is False
    assert "github.repository" in triage_conc["group"]
    assert "github.event.pull_request.number" in triage_conc["group"]
    assert triage_job["permissions"] == {
        "contents": "read",
        "pull-requests": "write",
        "statuses": "write",
    }
    triage_if = triage_job["if"]
    assert "github.event_name == 'pull_request'" in triage_if
    assert "github.event_name == 'pull_request_target'" not in triage_if
    assert "!github.event.pull_request.draft" in triage_if
    assert "github.event.pull_request.base.ref == 'main'" in triage_if
    assert (
        "github.event.pull_request.head.repo.full_name == github.repository"
        in triage_if
    )

    merge_job = jobs["merge"]
    assert merge_job["needs"] == ["triage"]
    assert merge_job["timeout-minutes"] == 10
    merge_conc = merge_job["concurrency"]
    assert merge_conc["cancel-in-progress"] is False
    assert "github.repository" in merge_conc["group"]
    assert merge_conc["group"].endswith("-main")
    assert merge_job["permissions"] == {
        "actions": "write",
        "contents": "write",
        "pull-requests": "write",
        "statuses": "write",
    }

    job_if = merge_job["if"]
    assert "!cancelled()" in job_if
    assert "github.event_name == 'workflow_dispatch'" in job_if
    assert "github.event_name == 'push'" in job_if
    assert "github.event_name == 'schedule'" in job_if
    assert "github.event_name == 'pull_request'" in job_if
    assert "github.event_name == 'pull_request_target'" not in job_if
    assert "needs.triage.result == 'success'" in job_if
    assert "needs.triage.outputs.should_merge == 'true'" in job_if
    assert "!github.event.pull_request.draft" in job_if
    assert "github.event.pull_request.base.ref == 'main'" in job_if
    assert (
        "github.event.pull_request.head.repo.full_name == github.repository" in job_if
    )

    # Security guardrail: workflow must NEVER check out PR code.
    assert "actions/checkout" not in raw
    for job_cfg in jobs.values():
        for step in job_cfg["steps"]:
            assert "uses" not in step or "checkout" not in str(step["uses"]).lower()


def test_embedded_bash_scripts_pass_syntax_check(tmp_path: Path) -> None:
    _, workflow = _load_workflow()
    scripts = _extract_embedded_scripts(workflow)
    assert len(scripts) == 2
    assert {job_name for job_name, _, _ in scripts} == {"triage", "merge"}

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
    triage_script = _get_job_script("triage")
    merge_script = _get_job_script("merge")

    for script in (triage_script, merge_script):
        assert 'if [ "$is_cross_repo" = "true" ]; then' in script
        assert 'PR_STOP_REASON="SKIP_FORK"' in script

    assert "SWEEP_TIME_BUDGET_SECONDS=420" in merge_script
    assert (
        'if [ "$(elapsed_seconds)" -ge "$SWEEP_TIME_BUDGET_SECONDS" ]; then'
        in merge_script
    )
    assert "MAX_CONTINUATION_DEPTH=3" in merge_script


def test_missing_pr_number_on_pull_request_exits_nonzero(tmp_path: Path) -> None:
    for job_name in ("triage", "merge"):
        proc, calls, outputs = _run_job_script(
            tmp_path,
            job_name,
            stub_config={"open_prs": [202]},
            env_overrides={
                "EVENT_NAME": "pull_request",
                "TARGET_PR_NUMBER": "",
            },
        )
        assert proc.returncode == 1
        assert "Missing PR number for pull_request event." in proc.stderr
        assert not any(call[:2] == ["pr", "list"] for call in calls)
        if job_name == "triage":
            assert outputs.get("should_merge") == "false"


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
    proc, calls, outputs = _run_job_script(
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
    proc, calls, outputs = _run_job_script(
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
    proc, calls, outputs = _run_job_script(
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

    proc, calls, _ = _run_job_script(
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

    proc, calls, _ = _run_job_script(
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

    proc, calls, _ = _run_job_script(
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

    proc, calls, _ = _run_job_script(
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

    proc, calls, _ = _run_job_script(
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


def _make_clean_prs_config(pr_numbers: list[int]) -> dict[str, Any]:
    return {
        "allow_auto_merge": False,
        "merge_strategies": "--squash",
        "open_prs": pr_numbers,
        "prs": {
            str(num): {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "CLEAN",
                "merge": "ok",
            }
            for num in pr_numbers
        },
    }


def _find_dispatch_calls(calls: list[list[str]]) -> list[list[str]]:
    return [
        call
        for call in calls
        if call[0] == "api"
        and "-X" in call
        and "POST" in call
        and any(
            arg.endswith("/actions/workflows/instant-merge.yml/dispatches")
            for arg in call
        )
    ]


def test_sweep_dispatches_continuation_when_max_sweep_prs_reached(
    tmp_path: Path,
) -> None:
    pr_numbers = list(range(301, 313))  # 12 PRs -> 10 processed, 2 remaining
    proc, calls, _ = _run_job_script(
        tmp_path,
        "merge",
        stub_config=_make_clean_prs_config(pr_numbers),
        env_overrides={
            "EVENT_NAME": "schedule",
            "CONTINUATION_DEPTH": "0",
        },
    )

    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    merged_calls = [call for call in calls if call[:2] == ["pr", "merge"]]
    assert len(merged_calls) == 10
    assert "remaining=2" in proc.stdout

    dispatches = _find_dispatch_calls(calls)
    assert len(dispatches) == 1
    assert "ref=main" in dispatches[0]
    assert "inputs[continuation_depth]=1" in dispatches[0]


def test_sweep_does_not_dispatch_continuation_at_exact_max_sweep_prs(
    tmp_path: Path,
) -> None:
    pr_numbers = list(range(401, 411))  # Exactly 10 PRs -> 0 remaining
    proc, calls, _ = _run_job_script(
        tmp_path,
        "merge",
        stub_config=_make_clean_prs_config(pr_numbers),
        env_overrides={
            "EVENT_NAME": "schedule",
            "CONTINUATION_DEPTH": "0",
        },
    )

    assert proc.returncode == 0
    merged_calls = [call for call in calls if call[:2] == ["pr", "merge"]]
    assert len(merged_calls) == 10
    assert "remaining=0" in proc.stdout
    assert _find_dispatch_calls(calls) == []


def test_sweep_dispatches_continuation_when_time_budget_reached(
    tmp_path: Path,
) -> None:
    pr_numbers = [501, 502, 503, 504]
    # Sequence of `date +%s` calls:
    # 1: RUN_START_EPOCH = 1000
    # 2: sweep header elapsed = 1005 (5s)
    # 3: loop PR #501 budget check = 1010 (10s < 420s)
    # 4: process_pr #501 header = 1015 (15s)
    # 5+: loop PR #502 budget check = 1500 (500s >= 420s) -> stops with 3 remaining
    proc, calls, _ = _run_job_script(
        tmp_path,
        "merge",
        stub_config=_make_clean_prs_config(pr_numbers),
        env_overrides={
            "EVENT_NAME": "workflow_dispatch",
            "CONTINUATION_DEPTH": "1",
        },
        fake_date_epochs=[1000, 1005, 1010, 1015, 1500],
    )

    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    merged_calls = [call for call in calls if call[:2] == ["pr", "merge"]]
    assert len(merged_calls) == 1
    assert "remaining=3" in proc.stdout
    assert "reason=SWEEP_TIME_BUDGET_SECONDS" in proc.stdout

    dispatches = _find_dispatch_calls(calls)
    assert len(dispatches) == 1
    assert "ref=main" in dispatches[0]
    assert "inputs[continuation_depth]=2" in dispatches[0]


def test_sweep_stops_dispatching_at_continuation_depth_cap(tmp_path: Path) -> None:
    pr_numbers = list(range(601, 613))  # 12 PRs -> 10 processed, 2 remaining
    proc, calls, _ = _run_job_script(
        tmp_path,
        "merge",
        stub_config=_make_clean_prs_config(pr_numbers),
        env_overrides={
            "EVENT_NAME": "workflow_dispatch",
            "CONTINUATION_DEPTH": "3",
        },
    )

    assert proc.returncode == 0
    assert "remaining=2" in proc.stdout
    assert "::warning title=Sweep continuation cap reached::" in proc.stderr
    assert _find_dispatch_calls(calls) == []


def test_sweep_clamps_invalid_continuation_depth_without_dispatch(
    tmp_path: Path,
) -> None:
    pr_numbers = list(range(701, 713))
    proc, calls, _ = _run_job_script(
        tmp_path,
        "merge",
        stub_config=_make_clean_prs_config(pr_numbers),
        env_overrides={
            "EVENT_NAME": "workflow_dispatch",
            "CONTINUATION_DEPTH": "not-a-number",
        },
    )

    assert proc.returncode == 0
    assert "::warning title=Invalid continuation_depth::" in proc.stderr
    assert "::warning title=Sweep continuation cap reached::" in proc.stderr
    assert _find_dispatch_calls(calls) == []


def test_continuation_dispatch_auth_error_fails_fast(tmp_path: Path) -> None:
    stub_config = _make_clean_prs_config(list(range(801, 813)))
    stub_config["dispatch_error"] = {
        "stderr": "gh: Resource not accessible by integration (HTTP 403)",
        "rc": 1,
    }
    proc, calls, _ = _run_job_script(
        tmp_path,
        "merge",
        stub_config=stub_config,
        env_overrides={
            "EVENT_NAME": "schedule",
            "CONTINUATION_DEPTH": "0",
        },
    )

    assert proc.returncode == 1
    assert "::error title=GitHub API authentication/permission failure::" in proc.stderr
    assert "gh api workflow dispatch instant-merge.yml" in proc.stderr
    assert len(_find_dispatch_calls(calls)) == 1
