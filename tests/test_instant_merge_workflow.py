"""Tests for .github/workflows/instant-merge.yml structure, syntax, and guards."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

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


def test_triage_uses_github_token_only_and_merge_keeps_auto_merge_token() -> None:
    _, workflow = _load_workflow()
    jobs = workflow["jobs"]

    triage_steps = jobs["triage"]["steps"]
    assert len(triage_steps) == 1
    triage_env = triage_steps[0]["env"]
    assert triage_env["GH_TOKEN"] == "${{ secrets.GITHUB_TOKEN }}"  # noqa: S105
    for val in triage_env.values():
        assert "AUTO_MERGE_TOKEN" not in str(val)
    assert "AUTO_MERGE_TOKEN" not in triage_steps[0]["run"]

    merge_steps = jobs["merge"]["steps"]
    assert len(merge_steps) == 1
    merge_env = merge_steps[0]["env"]
    assert (
        merge_env["GH_TOKEN"]
        == "${{ secrets.AUTO_MERGE_TOKEN || secrets.GITHUB_TOKEN }}"  # noqa: S105
    )
    assert merge_env["COMMENT_GH_TOKEN"] == "${{ secrets.GITHUB_TOKEN }}"  # noqa: S105


def _extract_shared_helper_block(script: str, job_name: str) -> str:
    begin_marker = "# BEGIN SHARED INSTANT-MERGE HELPERS"
    end_marker = "# END SHARED INSTANT-MERGE HELPERS"
    assert script.count(begin_marker) == 1, (
        f"Expected exactly 1 {begin_marker!r} in {job_name}"
    )
    assert script.count(end_marker) == 1, (
        f"Expected exactly 1 {end_marker!r} in {job_name}"
    )
    start = script.index(begin_marker)
    end = script.index(end_marker) + len(end_marker)
    assert start < end
    return script[start:end]


def test_shared_helper_blocks_match_byte_for_byte_and_zero_checkout() -> None:
    raw, workflow = _load_workflow()
    assert "actions/checkout" not in raw
    for job_cfg in workflow["jobs"].values():
        for step in job_cfg["steps"]:
            assert "uses" not in step or "checkout" not in str(step["uses"]).lower()

    triage_block = _extract_shared_helper_block(get_job_script("triage"), "triage")
    merge_block = _extract_shared_helper_block(get_job_script("merge"), "merge")

    assert triage_block == merge_block
    for fn_name in (
        "flatten_msg()",
        "is_transient_error()",
        "is_auth_error()",
        "fail_auth_error()",
        "run_gh_with_retry()",
        "run_gh_with_token()",
        "set_commit_status()",
        "ensure_success_status()",
        "upsert_conflict_comment()",
        "clear_conflict_comment()",
        "fetch_pr_state()",
        "check_terminal_or_benign_state()",
        "poll_mergeability()",
    ):
        assert fn_name in triage_block


