"""Regression tests for instant-merge.yml hardening (comments, budgets, retries)."""

from __future__ import annotations

import json
import os
import shlex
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
    find_dispatch_calls,
    get_job_script,
    parse_github_output,
)


def _run_job_with_custom_gh(
    tmp_path: Path,
    job_name: str,
    gh_script: str,
    env_overrides: dict[str, str],
    *,
    fake_date_epochs: list[int] | None = None,
) -> tuple[subprocess.CompletedProcess[str], list[dict[str, Any]], dict[str, str]]:
    bin_dir = tmp_path / f"bin_{job_name}"
    bin_dir.mkdir(exist_ok=True)
    log_path = tmp_path / f"{job_name}_gh_calls.jsonl"
    state_path = tmp_path / f"{job_name}_state.txt"
    output_path = tmp_path / f"{job_name}_output.txt"
    for p in (log_path, state_path, output_path):
        if p.exists():
            p.unlink()

    gh_path = bin_dir / "gh"
    gh_path.write_text(gh_script, encoding="utf-8")
    gh_path.chmod(gh_path.stat().st_mode | stat.S_IXUSR)

    sleep_path = bin_dir / "sleep"
    sleep_path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    sleep_path.chmod(sleep_path.stat().st_mode | stat.S_IXUSR)

    date_path = bin_dir / "date"
    if fake_date_epochs is not None:
        epochs_file = tmp_path / "fake_date_epochs.txt"
        epochs_file.write_text(
            "\n".join(str(e) for e in fake_date_epochs) + "\n", encoding="utf-8"
        )
        idx_file = tmp_path / "fake_date_idx.txt"
        idx_file.write_text("0\n", encoding="utf-8")
        date_script = (
            "#!/bin/sh\nset -eu\n"
            f"EPOCHS_FILE={shlex.quote(str(epochs_file))}\n"
            f"IDX_FILE={shlex.quote(str(idx_file))}\n"
            'read -r idx < "$IDX_FILE"\ni=0\nval=""\n'
            'while IFS= read -r line; do\n  val="$line"\n'
            '  [ "$i" -eq "$idx" ] && break\n  i=$((i + 1))\n'
            'done < "$EPOCHS_FILE"\n'
            'printf "%s\\n" "$((idx + 1))" > "$IDX_FILE"\n'
            'printf "%s\\n" "$val"\n'
        )
        date_path.write_text(date_script, encoding="utf-8")
        date_path.chmod(date_path.stat().st_mode | stat.S_IXUSR)
    elif date_path.exists():
        date_path.unlink()

    script_path = tmp_path / f"{job_name}_hardening.sh"
    script_path.write_text(get_job_script(job_name), encoding="utf-8")

    env = {
        **os.environ,
        "PATH": f"{bin_dir}:{os.environ.get('PATH', '')}",
        "CUSTOM_GH_LOG": str(log_path),
        "CUSTOM_GH_STATE": str(state_path),
        "GITHUB_OUTPUT": str(output_path),
        "GH_TOKEN": "auto-merge-pat",  # noqa: S105
        "COMMENT_GH_TOKEN": "github-actions-token",  # noqa: S105
        "GITHUB_REPOSITORY": "mustafa-phd/bs",
        "GITHUB_RUN_ID": "999001",
        "GITHUB_SERVER_URL": "https://github.com",
        "EVENT_NAME": "pull_request",
        "CONTINUATION_DEPTH": "0",
        "WORKFLOW_FILE": "instant-merge.yml",
        **env_overrides,
    }
    bash_exe = shutil.which("bash") or "/bin/bash"
    proc = subprocess.run(  # noqa: S603
        [bash_exe, str(script_path)],
        env=env, capture_output=True, text=True, check=False,
    )
    records = [
        json.loads(line)
        for line in (
            log_path.read_text(encoding="utf-8").splitlines()
            if log_path.exists()
            else []
        )
        if line.strip()
    ]
    return proc, records, parse_github_output(output_path)


def _py_gh_script(
    body: str,
    *,
    repo_settings: str = "false\\t--squash",
    comments_endpoint: str | None = None,
    comments_payload: str | None = None,
) -> str:
    comments_block = ""
    if comments_endpoint is not None and comments_payload is not None:
        comments_block = (
            f"    if any({comments_endpoint!r} in a for a in args):\n"
            f"        print({comments_payload!r})\n"
            "        sys.exit(0)\n"
        )
    return (
        "#!/usr/bin/env python3\n"
        "import json, os, sys\n"
        "args = sys.argv[1:]\n"
        'rec = {"args": args, "token": os.environ.get("GH_TOKEN", "")}\n'
        'with open(os.environ["CUSTOM_GH_LOG"], "a", encoding="utf-8") as fh:\n'
        '    fh.write(json.dumps(rec) + "\\n")\n'
        'state_file = os.environ["CUSTOM_GH_STATE"]\n'
        "n = int(open(state_file).read().strip()) if os.path.exists(state_file) "
        "else 0\n"
        f"{body}\n"
        'if args[:2] == ["pr", "list"]:\n'
        "    sys.exit(0)\n"
        'if args[0] == "api":\n'
        '    if "repos/mustafa-phd/bs" in args:\n'
        f'        print("{repo_settings}")\n'
        "        sys.exit(0)\n"
        '    if "user" in args:\n'
        '        print("auto-merge-bot")\n'
        "        sys.exit(0)\n"
        f"{comments_block}"
        "    sys.exit(0)\n"
        "sys.exit(1)\n"
    )


def _pr_env(pr_num: int, sha: str) -> dict[str, str]:
    return {
        "TARGET_PR_NUMBER": str(pr_num),
        "TARGET_PR_URL": f"https://github.com/mustafa-phd/bs/pull/{pr_num}",
        "TARGET_HEAD_SHA": sha,
    }


@pytest.mark.parametrize(
    ("existing_comments", "expected_method", "expected_endpoint", "expected_token"),
    [
        (
            [], "POST", "repos/mustafa-phd/bs/issues/170/comments",
            "github-actions-token",
        ),
        (
            [{
                "id": 501,
                "user": {"login": "github-actions[bot]"},
                "body": "<!-- instant-merge-status -->\nold bot comment",
            }],
            "PATCH",
            "repos/mustafa-phd/bs/issues/comments/501",
            "github-actions-token",
        ),
        (
            [{
                "id": 502,
                "user": {"login": "auto-merge-bot"},
                "body": "<!-- instant-merge-status -->\nold legacy comment",
            }],
            "PATCH",
            "repos/mustafa-phd/bs/issues/comments/502",
            "auto-merge-pat",
        ),
    ],
)
def test_merge_upsert_conflict_comment_uses_matching_token(
    tmp_path: Path,
    existing_comments: list[dict[str, Any]],
    expected_method: str,
    expected_endpoint: str,
    expected_token: str,
) -> None:
    gh_script = _py_gh_script(
        'if args[:2] == ["pr", "view"]:\n'
        '    print("OPEN\\tfalse\\tCONFLICTING\\tDIRTY\\tdirty170sha'
        '\\tfeat/pr-170\\tmain\\tfalse")\n'
        "    sys.exit(0)",
        comments_endpoint="/issues/170/comments?per_page=100",
        comments_payload=json.dumps(existing_comments),
    )
    proc, records, _ = _run_job_with_custom_gh(
        tmp_path, "merge", gh_script, _pr_env(170, "dirty170sha")
    )
    assert proc.returncode == 1
    matching = [
        rec
        for rec in records
        if rec["args"][0] == "api"
        and expected_method in rec["args"]
        and expected_endpoint in rec["args"]
    ]
    assert len(matching) == 1
    assert matching[0]["token"] == expected_token


def test_merge_clear_conflict_comment_uses_matching_token_per_author(
    tmp_path: Path,
) -> None:
    comments = [
        {
            "id": 601,
            "user": {"login": "github-actions[bot]"},
            "body": "<!-- instant-merge-status -->\nbot comment",
        },
        {
            "id": 602,
            "user": {"login": "auto-merge-bot"},
            "body": "<!-- instant-merge-status -->\nlegacy comment",
        },
    ]
    gh_script = _py_gh_script(
        'if args[:2] == ["pr", "view"]:\n'
        '    print("OPEN\\tfalse\\tMERGEABLE\\tCLEAN\\tclean171sha'
        '\\tfeat/pr-171\\tmain\\tfalse")\n'
        "    sys.exit(0)\n"
        'if args[:2] == ["pr", "merge"]:\n'
        '    print("Merged pull request")\n'
        "    sys.exit(0)",
        comments_endpoint="/issues/171/comments?per_page=100",
        comments_payload=json.dumps(comments),
    )
    proc, records, _ = _run_job_with_custom_gh(
        tmp_path, "merge", gh_script, _pr_env(171, "clean171sha")
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    deletes = [
        (next(a for a in rec["args"] if "/issues/comments/" in a), rec["token"])
        for rec in records
        if rec["args"][0] == "api" and "DELETE" in rec["args"]
    ]
    assert deletes == [
        ("repos/mustafa-phd/bs/issues/comments/601", "github-actions-token"),
        ("repos/mustafa-phd/bs/issues/comments/602", "auto-merge-pat"),
    ]


@pytest.mark.parametrize("job_name", ["triage", "merge"])
@pytest.mark.parametrize("bad_payload", ["{malformed-json", '{"message": "Not Found"}'])
@pytest.mark.parametrize(
    ("mergeable", "merge_state", "expected_rc", "warn_fragment"),
    [
        ("CONFLICTING", "DIRTY", 1, "skipping conflict comment upsert"),
        ("MERGEABLE", "CLEAN", 0, "skipping conflict comment cleanup"),
    ],
)
def test_comment_helpers_warn_and_continue_on_bad_json(
    tmp_path: Path,
    job_name: str,
    bad_payload: str,
    mergeable: str,
    merge_state: str,
    expected_rc: int,
    warn_fragment: str,
) -> None:
    gh_script = _py_gh_script(
        'if args[:2] == ["pr", "view"]:\n'
        f'    print("OPEN\\tfalse\\t{mergeable}\\t{merge_state}'
        '\\tbadjson172\\tfeat/pr-172\\tmain\\tfalse")\n'
        "    sys.exit(0)\n"
        'if args[:2] == ["pr", "merge"]:\n'
        '    print("Merged pull request")\n'
        "    sys.exit(0)",
        comments_endpoint="/issues/172/comments?per_page=100",
        comments_payload=bad_payload,
    )
    proc, records, outputs = _run_job_with_custom_gh(
        tmp_path, job_name, gh_script, _pr_env(172, "badjson172")
    )
    assert proc.returncode == expected_rc, f"STDERR:\n{proc.stderr}"
    assert "WARNING: Failed to parse existing comments JSON" in proc.stderr
    assert warn_fragment in proc.stderr
    if job_name == "triage" and expected_rc == 0:
        assert outputs["should_merge"] == "true"
    if job_name == "merge" and expected_rc == 0:
        assert any(r["args"][:2] == ["pr", "merge"] for r in records)


@pytest.mark.parametrize(
    ("scenario", "fake_epochs", "expected_stage"),
    [
        ("poll_unknown", [1000, 1005, 1010, 1015, 1020, 1485],
         "poll_mergeability sleep"),
        ("behind_poll", [1000, 1005, 1010, 1015, 1020, 1025, 1485],
         "update_behind_branch_and_poll sleep"),
        ("try_merge_fallback", [1000, 1005, 1010, 1015, 1020, 1025, 1485],
         "try_merge fallback (--squash)"),
        ("retry_sleep", [1000, 1005, 1010, 1015, 1020, 1479],
         "Time budget insufficient"),
    ],
)
def test_inner_loop_time_budget_exits_and_dispatches_continuation(
    tmp_path: Path,
    scenario: str,
    fake_epochs: list[int],
    expected_stage: str,
) -> None:
    gh_script = _py_gh_script(
        f"scenario = {scenario!r}\n"
        'if args[:2] == ["pr", "list"]:\n'
        '    print("801\\n802")\n'
        "    sys.exit(0)\n"
        'if args[:2] == ["pr", "view"]:\n'
        '    if scenario == "retry_sleep":\n'
        '        sys.stderr.write("gh: Service Unavailable (HTTP 503)\\n")\n'
        "        sys.exit(1)\n"
        '    m, ms = ("UNKNOWN", "UNKNOWN") if scenario == "poll_unknown" else '
        '("MERGEABLE", "BEHIND" if scenario == "behind_poll" else "CLEAN")\n'
        '    print(f"OPEN\\tfalse\\t{m}\\t{ms}'
        '\\tsha801\\tfeat/pr-801\\tmain\\tfalse")\n'
        "    sys.exit(0)\n"
        'if args[:2] == ["pr", "merge"]:\n'
        '    sys.stderr.write("Pull request is not mergeable right now\\n")\n'
        "    sys.exit(1)",
        repo_settings="false\\t--squash --merge",
    )
    proc, records, _ = _run_job_with_custom_gh(
        tmp_path,
        "merge",
        gh_script,
        {"EVENT_NAME": "schedule", "CONTINUATION_DEPTH": "0"},
        fake_date_epochs=fake_epochs,
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert expected_stage in proc.stderr
    assert "remaining=2" in proc.stdout
    assert "reason=PR_ROUND_TIME_BUDGET_SECONDS" in proc.stdout
    calls = [r["args"] for r in records]
    dispatches = find_dispatch_calls(calls)
    assert len(dispatches) == 1
    assert "inputs[continuation_depth]=1" in dispatches[0]
    if scenario == "try_merge_fallback":
        merges = [c for c in calls if c[:2] == ["pr", "merge"]]
        assert len(merges) == 1
        assert "--delete-branch" in merges[0]


def test_try_merge_aborts_on_head_sha_change_and_repolls_next_round(
    tmp_path: Path,
) -> None:
    gh_script = _py_gh_script(
        'if args[:2] == ["pr", "view"]:\n'
        '    sha = "sha_v1" if n == 0 else "sha_v2"\n'
        '    print(f"OPEN\\tfalse\\tMERGEABLE\\tCLEAN\\t{sha}'
        '\\tfeat/pr-180\\tmain\\tfalse")\n'
        "    sys.exit(0)\n"
        'if args[:2] == ["pr", "merge"]:\n'
        '    if "sha_v1" in args:\n'
        '        open(state_file, "w").write("1")\n'
        '        sys.stderr.write("gh: Head branch was modified (HTTP 405)\\n")\n'
        "        sys.exit(1)\n"
        '    if "sha_v2" in args:\n'
        '        print("Merged pull request")\n'
        "        sys.exit(0)\n"
        "    sys.exit(1)",
        repo_settings="true\\t--squash --merge",
    )
    proc, records, _ = _run_job_with_custom_gh(
        tmp_path, "merge", gh_script, _pr_env(180, "sha_v1")
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert "aborting current try_merge to re-poll mergeability" in proc.stderr
    assert "PR #180 merged immediately on round 2." in proc.stdout
    merges = [r["args"] for r in records if r["args"][:2] == ["pr", "merge"]]
    assert len(merges) == 2
    assert "sha_v1" in merges[0] and "--delete-branch" in merges[0]
    assert "sha_v2" in merges[1] and "--delete-branch" in merges[1]
    assert not any("--auto" in m for m in merges)


def test_try_merge_head_sha_change_on_final_round_exits_unmerged(
    tmp_path: Path,
) -> None:
    gh_script = _py_gh_script(
        'if args[:2] == ["pr", "view"]:\n'
        '    print(f"OPEN\\tfalse\\tMERGEABLE\\tCLEAN\\tsha_r{n}'
        '\\tfeat/pr-181\\tmain\\tfalse")\n'
        "    sys.exit(0)\n"
        'if args[:2] == ["pr", "merge"]:\n'
        '    open(state_file, "w").write(str(n + 1))\n'
        '    sys.stderr.write("gh: Head branch was modified (HTTP 405)\\n")\n'
        "    sys.exit(1)",
        repo_settings="true\\t--squash",
    )
    proc, records, _ = _run_job_with_custom_gh(
        tmp_path, "merge", gh_script, _pr_env(181, "sha_r0")
    )
    assert proc.returncode == 1
    assert "stopping without merging unpolled commit" in proc.stderr
    merges = [r["args"] for r in records if r["args"][:2] == ["pr", "merge"]]
    assert len(merges) == 4
    assert not any("--auto" in m for m in merges)


@pytest.mark.parametrize(
    "race_msg",
    [
        "gh: Base branch was modified. Review and try the merge again. (HTTP 405)",
        "gh: Head branch was modified. Review and try the merge again. (HTTP 405)",
    ],
)
def test_http_405_branch_modified_race_retries_instead_of_permanent_reject(
    tmp_path: Path,
    race_msg: str,
) -> None:
    gh_script = _py_gh_script(
        'if args[:2] == ["pr", "view"]:\n'
        '    print("OPEN\\tfalse\\tMERGEABLE\\tCLEAN\\trace182sha'
        '\\tfeat/pr-182\\tmain\\tfalse")\n'
        "    sys.exit(0)\n"
        'if args[:2] == ["pr", "merge"]:\n'
        '    open(state_file, "w").write(str(n + 1))\n'
        "    if n < 2:\n"
        f'        sys.stderr.write({race_msg!r} + "\\n")\n'
        "        sys.exit(1)\n"
        '    print("Merged pull request")\n'
        "    sys.exit(0)",
    )
    proc, records, _ = _run_job_with_custom_gh(
        tmp_path, "merge", gh_script, _pr_env(182, "race182sha")
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert "Permanent merge rejection" not in proc.stderr
    assert "PR #182 merged immediately on round 2." in proc.stdout
    merges = [r["args"] for r in records if r["args"][:2] == ["pr", "merge"]]
    assert len(merges) == 3
