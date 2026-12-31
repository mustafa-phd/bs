"""Tests for .github/workflows/instant-merge.yml structure, syntax, and runtime."""

from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "instant-merge.yml"


def _parse_scalar(raw: str) -> Any:
    value = raw.strip()
    if not value:
        return ""
    if (value.startswith("'") and value.endswith("'")) or (
        value.startswith('"') and value.endswith('"')
    ):
        return value[1:-1]
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(item) for item in inner.split(",")]
    if value == "true":
        return True
    if value == "false":
        return False
    if re.fullmatch(r"-?[0-9]+", value):
        return int(value)
    return value


def _parse_workflow_yaml(text: str) -> dict[str, Any]:
    """Parse workflow YAML using PyYAML when installed, else a strict subset parser."""
    try:
        import yaml  # type: ignore[import-not-found]
    except ImportError:
        yaml = None

    if yaml is not None:
        loaded = yaml.safe_load(text)
        assert isinstance(loaded, dict)
        return loaded

    lines = text.splitlines()
    idx = 0
    total = len(lines)

    def skip_blank_and_comments(pos: int) -> int:
        while pos < total:
            stripped = lines[pos].strip()
            if not stripped or stripped.startswith("#"):
                pos += 1
                continue
            break
        return pos

    def parse_block_scalar(pos: int, parent_indent: int, style: str) -> tuple[str, int]:
        block_lines: list[str] = []
        block_indent: int | None = None
        while pos < total:
            line = lines[pos]
            if not line.strip():
                block_lines.append("")
                pos += 1
                continue
            indent = len(line) - len(line.lstrip(" "))
            if indent <= parent_indent:
                break
            if block_indent is None:
                block_indent = indent
            block_lines.append(line[block_indent:] if len(line) >= block_indent else "")
            pos += 1

        if style.startswith(">"):
            folded = " ".join(part.strip() for part in block_lines if part.strip())
            return folded, pos
        content = "\n".join(block_lines)
        if style == "|":
            content += "\n"
        return content, pos

    def parse_node(pos: int, expected_indent: int) -> tuple[Any, int]:
        pos = skip_blank_and_comments(pos)
        if pos >= total:
            return None, pos
        line = lines[pos]
        indent = len(line) - len(line.lstrip(" "))
        if indent < expected_indent:
            return None, pos
        if line[indent:].startswith("- "):
            return parse_seq(pos, indent)
        return parse_map(pos, indent)

    def parse_seq(pos: int, seq_indent: int) -> tuple[list[Any], int]:
        items: list[Any] = []
        while True:
            pos = skip_blank_and_comments(pos)
            if pos >= total:
                break
            line = lines[pos]
            indent = len(line) - len(line.lstrip(" "))
            if indent != seq_indent or not line[indent:].startswith("- "):
                break
            rest = line[indent + 2 :]
            if ":" in rest and not rest.startswith(("'", '"')):
                key, _, val = rest.partition(":")
                item: dict[str, Any] = {}
                val_stripped = val.strip()
                pos += 1
                if val_stripped in {"|", "|-", ">", ">-"}:
                    item[key.strip()], pos = parse_block_scalar(
                        pos, seq_indent + 2, val_stripped
                    )
                elif val_stripped:
                    item[key.strip()] = _parse_scalar(val_stripped)
                else:
                    child, pos = parse_node(pos, seq_indent + 4)
                    item[key.strip()] = child
                next_pos = skip_blank_and_comments(pos)
                if next_pos < total:
                    next_line = lines[next_pos]
                    next_indent = len(next_line) - len(next_line.lstrip(" "))
                    if next_indent > seq_indent and not next_line[
                        next_indent:
                    ].startswith("- "):
                        extra, pos = parse_map(next_pos, next_indent)
                        item.update(extra)
                items.append(item)
            else:
                items.append(_parse_scalar(rest))
                pos += 1
        return items, pos

    def parse_map(pos: int, map_indent: int) -> tuple[dict[str, Any], int]:
        mapping: dict[str, Any] = {}
        while True:
            pos = skip_blank_and_comments(pos)
            if pos >= total:
                break
            line = lines[pos]
            indent = len(line) - len(line.lstrip(" "))
            if indent != map_indent or line[indent:].startswith("- "):
                break
            key, sep, val = line[indent:].partition(":")
            assert sep == ":", f"Invalid YAML mapping line: {line!r}"
            key_name = key.strip()
            val_stripped = val.strip()
            pos += 1
            if val_stripped in {"|", "|-", ">", ">-"}:
                mapping[key_name], pos = parse_block_scalar(
                    pos, map_indent, val_stripped
                )
            elif val_stripped:
                mapping[key_name] = _parse_scalar(val_stripped)
            else:
                child, pos = parse_node(pos, map_indent + 1)
                mapping[key_name] = child
        return mapping, pos

    parsed, _ = parse_map(idx, 0)
    return parsed


def _load_workflow() -> tuple[str, dict[str, Any]]:
    raw = WORKFLOW_PATH.read_text(encoding="utf-8")
    parsed = _parse_workflow_yaml(raw)
    return raw, parsed


def _extract_embedded_scripts(workflow: dict[str, Any]) -> list[tuple[str, str, str]]:
    scripts: list[tuple[str, str, str]] = []
    jobs = workflow.get("jobs") or {}
    for job_name, job_cfg in jobs.items():
        for step in job_cfg.get("steps") or []:
            run_script = step.get("run")
            if isinstance(run_script, str):
                step_name = str(step.get("name", "<unnamed>"))
                scripts.append((job_name, step_name, run_script))
    return scripts


def _get_instant_merge_script() -> str:
    _, workflow = _load_workflow()
    scripts = _extract_embedded_scripts(workflow)
    assert len(scripts) == 1
    return scripts[0][2]


GH_STUB_SOURCE = r"""#!{python_exe}
import json
import os
import re
import sys
from pathlib import Path

config = json.loads(Path(os.environ["GH_STUB_CONFIG"]).read_text(encoding="utf-8"))
state_path = Path(os.environ["GH_STUB_STATE"])
log_path = Path(os.environ["GH_STUB_LOG"])

if state_path.exists():
    state = json.loads(state_path.read_text(encoding="utf-8"))
else:
    state = {{"merged_prs": [], "call_counts": {{}}}}

args = sys.argv[1:]
with log_path.open("a", encoding="utf-8") as fh:
    fh.write(json.dumps(args) + "\n")


def save_state() -> None:
    state_path.write_text(json.dumps(state), encoding="utf-8")


def emit(stdout: str = "", stderr: str = "", rc: int = 0) -> None:
    if stdout:
        sys.stdout.write(stdout)
        if not stdout.endswith("\n"):
            sys.stdout.write("\n")
    if stderr:
        sys.stderr.write(stderr)
        if not stderr.endswith("\n"):
            sys.stderr.write("\n")
    save_state()
    sys.exit(rc)


if len(args) >= 2 and args[0] == "pr" and args[1] == "view":
    url = args[2]
    m = re.search(r"/pull/([0-9]+)$", url)
    pr_num = m.group(1) if m else url
    pr_cfg = config.get("prs", {{}}).get(pr_num)
    if pr_cfg is None:
        emit(
            stderr=(
                "GraphQL: Could not resolve to a PullRequest "
                f"with the number of {{pr_num}}"
            ),
            rc=1,
        )
    if pr_cfg.get("view_error"):
        err = pr_cfg["view_error"]
        emit(
            stdout=err.get("stdout", ""),
            stderr=err.get("stderr", "view failed"),
            rc=err.get("rc", 1),
        )
    pr_state = (
        "MERGED" if pr_num in state["merged_prs"] else pr_cfg.get("state", "OPEN")
    )
    fields = [
        pr_state,
        "true" if pr_cfg.get("isDraft", False) else "false",
        pr_cfg.get("mergeable", "MERGEABLE"),
        pr_cfg.get("mergeStateStatus", "CLEAN"),
        pr_cfg.get("headRefOid", f"sha{{pr_num}}0000000000"),
        pr_cfg.get("headRefName", f"feat/pr-{{pr_num}}"),
        pr_cfg.get("baseRefName", "main"),
        "true" if pr_cfg.get("isCrossRepository", False) else "false",
    ]
    emit(stdout="\t".join(fields))

if len(args) >= 2 and args[0] == "pr" and args[1] == "list":
    open_prs = [str(p) for p in config.get("open_prs", [])]
    emit(stdout="\n".join(open_prs))

if len(args) >= 2 and args[0] == "pr" and args[1] == "merge":
    url = args[2]
    m = re.search(r"/pull/([0-9]+)$", url)
    pr_num = m.group(1) if m else url
    is_auto = "--auto" in args
    pr_cfg = config.get("prs", {{}}).get(pr_num, {{}})
    if is_auto:
        auto_mode = pr_cfg.get("auto_merge", "queued")
        if auto_mode == "queued":
            emit(stdout="Auto-merge enabled")
        if auto_mode == "merged":
            state["merged_prs"].append(pr_num)
            emit(stdout="Merged via auto-merge")
        emit(stderr=pr_cfg.get("auto_merge_error", "auto-merge failed"), rc=1)
    merge_mode = pr_cfg.get("merge", "ok")
    if merge_mode == "ok":
        state["merged_prs"].append(pr_num)
        emit(stdout="Merged pull request")
    emit(
        stderr=pr_cfg.get("merge_error", "Pull request is not mergeable right now"),
        rc=1,
    )

if len(args) >= 2 and args[0] == "api":
    method = "GET"
    endpoint = ""
    fields_map = {{}}
    i = 1
    while i < len(args):
        tok = args[i]
        if tok == "-X" and i + 1 < len(args):
            method = args[i + 1].upper()
            i += 2
            continue
        if tok == "-f" and i + 1 < len(args):
            k, _, v = args[i + 1].partition("=")
            fields_map[k] = v
            i += 2
            continue
        if tok in ("--jq",):
            i += 2
            continue
        if tok == "--paginate":
            i += 1
            continue
        if not tok.startswith("-") and not endpoint:
            endpoint = tok
        i += 1

    repo = os.environ.get("GITHUB_REPOSITORY", "mustafa-phd/bs")
    if method == "GET" and endpoint == f"repos/{{repo}}":
        allow_auto = "true" if config.get("allow_auto_merge", False) else "false"
        strategies = config.get("merge_strategies", "--squash")
        emit(stdout=f"{{allow_auto}}\t{{strategies}}")

    if method == "GET" and "/commits/" in endpoint and endpoint.endswith("/status"):
        get_err = config.get("status_get_error")
        if get_err:
            emit(
                stdout=get_err.get("stdout", ""),
                stderr=get_err.get("stderr", ""),
                rc=get_err.get("rc", 1),
            )
        emit(stdout="")

    if method == "POST" and "/statuses/" in endpoint:
        post_err = config.get("status_post_error")
        if post_err:
            target_state = post_err.get("only_state")
            if not target_state or fields_map.get("state") == target_state:
                emit(
                    stdout=post_err.get("stdout", ""),
                    stderr=post_err.get("stderr", ""),
                    rc=post_err.get("rc", 1),
                )
        emit(stdout='{{"state": "ok"}}')

    if method == "GET" and "/issues/" in endpoint and "/comments" in endpoint:
        emit(stdout="")

    if (
        method in ("POST", "PATCH", "DELETE")
        and "/issues/" in endpoint
        and "comments" in endpoint
    ):
        emit(stdout='{{"id": 1}}')

    if method == "DELETE" and "/git/refs/heads/" in endpoint:
        emit(stdout="")

emit(stderr=f"Unhandled gh stub invocation: {{args!r}}", rc=1)
"""


def _run_workflow_script(
    tmp_path: Path,
    stub_config: dict[str, Any],
    env_overrides: dict[str, str],
) -> tuple[subprocess.CompletedProcess[str], list[list[str]]]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)

    gh_path = bin_dir / "gh"
    gh_path.write_text(
        GH_STUB_SOURCE.format(python_exe=sys.executable),
        encoding="utf-8",
    )
    gh_path.chmod(gh_path.stat().st_mode | stat.S_IXUSR)

    sleep_path = bin_dir / "sleep"
    sleep_path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    sleep_path.chmod(sleep_path.stat().st_mode | stat.S_IXUSR)

    config_path = tmp_path / "gh_config.json"
    state_path = tmp_path / "gh_state.json"
    log_path = tmp_path / "gh_calls.jsonl"
    script_path = tmp_path / "instant_merge.sh"

    config_path.write_text(json.dumps(stub_config), encoding="utf-8")
    if state_path.exists():
        state_path.unlink()
    if log_path.exists():
        log_path.unlink()
    script_path.write_text(_get_instant_merge_script(), encoding="utf-8")

    env = os.environ.copy()
    env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"
    env["GH_STUB_CONFIG"] = str(config_path)
    env["GH_STUB_STATE"] = str(state_path)
    env["GH_STUB_LOG"] = str(log_path)
    env["GH_TOKEN"] = "test-token"  # noqa: S105
    env["GITHUB_REPOSITORY"] = "mustafa-phd/bs"
    env["GITHUB_RUN_ID"] = "999001"
    env["GITHUB_SERVER_URL"] = "https://github.com"
    env["EVENT_NAME"] = "pull_request"
    env["TARGET_PR_NUMBER"] = ""
    env["TARGET_PR_URL"] = ""
    env["TARGET_HEAD_SHA"] = ""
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
    assert "schedule" in triggers
    assert "workflow_dispatch" in triggers

    concurrency = workflow["concurrency"]
    assert concurrency["cancel-in-progress"] is False

    merge_job = workflow["jobs"]["merge"]
    assert merge_job["timeout-minutes"] == 10
    assert merge_job["permissions"] == {
        "contents": "write",
        "pull-requests": "write",
        "statuses": "write",
    }

    job_if = merge_job["if"]
    assert "github.event_name == 'pull_request'" in job_if
    assert "github.event_name == 'pull_request_target'" not in job_if
    assert "!github.event.pull_request.draft" in job_if
    assert "github.event.pull_request.base.ref == 'main'" in job_if
    assert (
        "github.event.pull_request.head.repo.full_name == github.repository" in job_if
    )

    # Security guardrail: workflow must NEVER check out PR code.
    assert "actions/checkout" not in raw
    for step in merge_job["steps"]:
        assert "uses" not in step or "checkout" not in str(step["uses"]).lower()


def test_embedded_bash_scripts_pass_syntax_check(tmp_path: Path) -> None:
    _, workflow = _load_workflow()
    scripts = _extract_embedded_scripts(workflow)
    assert scripts, "Expected at least one embedded shell script"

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
    script = _get_instant_merge_script()
    assert 'if [ "$is_cross_repo" = "true" ]; then' in script
    assert 'PR_STOP_REASON="SKIP_FORK"' in script
    assert "SWEEP_TIME_BUDGET_SECONDS=420" in script
    assert (
        'if [ "$(elapsed_seconds)" -ge "$SWEEP_TIME_BUDGET_SECONDS" ]; then' in script
    )


def test_missing_pr_number_on_pull_request_exits_nonzero(tmp_path: Path) -> None:
    proc, calls = _run_workflow_script(
        tmp_path,
        stub_config={"open_prs": [202]},
        env_overrides={
            "EVENT_NAME": "pull_request",
            "TARGET_PR_NUMBER": "",
        },
    )
    assert proc.returncode == 1
    assert "Missing PR number for pull_request event." in proc.stderr
    assert not any(call[:2] == ["pr", "list"] for call in calls)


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

    proc, calls = _run_workflow_script(
        tmp_path,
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

    proc, calls = _run_workflow_script(
        tmp_path,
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

    proc, calls = _run_workflow_script(
        tmp_path,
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

    proc, calls = _run_workflow_script(
        tmp_path,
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

    proc, calls = _run_workflow_script(
        tmp_path,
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
