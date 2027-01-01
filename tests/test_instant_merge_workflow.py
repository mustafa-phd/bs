"""Tests for .github/workflows/instant-merge.yml structure, syntax, and triage."""

from __future__ import annotations

import base64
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
    REPO_ROOT,
    _extract_embedded_scripts,
    _load_workflow,
)
from instant_merge_runner import (  # noqa: E402
    get_job_script,
    make_clean_prs_config,
    run_job_script,
)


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
    triage_script = get_job_script("triage")
    merge_script = get_job_script("merge")

    for script in (triage_script, merge_script):
        assert 'if [ "$is_cross_repo" = "true" ]; then' in script
        assert 'PR_STOP_REASON="SKIP_FORK"' in script

    assert "SWEEP_TIME_BUDGET_SECONDS=420" in merge_script
    assert (
        'if [ "$(elapsed_seconds)" -ge "$SWEEP_TIME_BUDGET_SECONDS" ]; then'
        in merge_script
    )
    assert 'MAX_SWEEP_PRS="${MAX_SWEEP_PRS:-10}"' in merge_script
    assert "MAX_SWEEP_PRS=10" in merge_script
    assert "MAX_CONTINUATION_DEPTH=3" in merge_script


def test_missing_pr_number_on_pull_request_exits_nonzero(tmp_path: Path) -> None:
    for job_name in ("triage", "merge"):
        proc, calls, outputs = run_job_script(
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


@pytest.mark.parametrize("invalid_val", ["0", "not-a-number"])
def test_invalid_max_sweep_prs_warns_and_falls_back_to_default_ten(
    tmp_path: Path,
    invalid_val: str,
) -> None:
    proc, calls, _ = run_job_script(
        tmp_path,
        "merge",
        stub_config=make_clean_prs_config([901]),
        env_overrides={
            "EVENT_NAME": "schedule",
            "CONTINUATION_DEPTH": "0",
            "MAX_SWEEP_PRS": invalid_val,
        },
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert "::warning title=Invalid MAX_SWEEP_PRS::" in proc.stderr
    assert "falling back to 10" in proc.stderr
    merged_calls = [call for call in calls if call[:2] == ["pr", "merge"]]
    assert len(merged_calls) == 1
    assert "remaining=0" in proc.stdout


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

