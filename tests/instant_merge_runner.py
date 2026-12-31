"""Shared subprocess runner and stub helpers for instant-merge workflow tests."""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any

_TESTS_DIR = str(Path(__file__).resolve().parent)
if _TESTS_DIR not in sys.path:
    sys.path.insert(0, _TESTS_DIR)

from instant_merge_helpers import (  # noqa: E402
    GH_STUB_SOURCE,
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


def get_job_script(job_name: str) -> str:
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


def parse_github_output(path: Path) -> dict[str, str]:
    outputs: dict[str, str] = {}
    if not path.exists():
        return outputs
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line:
            key, _, val = line.partition("=")
            outputs[key.strip()] = val.strip()
    return outputs


def run_job_script(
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
    script_path.write_text(get_job_script(job_name), encoding="utf-8")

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
    return proc, calls, parse_github_output(output_path)


def make_clean_prs_config(pr_numbers: list[int]) -> dict[str, Any]:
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


def find_dispatch_calls(calls: list[list[str]]) -> list[list[str]]:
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
