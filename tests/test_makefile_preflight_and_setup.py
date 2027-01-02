"""Regression tests for Makefile QC escaping, preflight waits, and Pillow setup."""

from __future__ import annotations

import os
import pathlib
import re
import shutil
import signal
import subprocess
import time

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
MAKEFILE_PATH = REPO_ROOT / "Makefile"
DEV_MK_PATH = REPO_ROOT / "mk" / "dev.mk"
MAKE_BIN = shutil.which("make") or "/usr/bin/make"


def _write_executable(path: pathlib.Path, content: str) -> pathlib.Path:
    path.write_text(content, encoding="utf-8")
    path.chmod(0o755)
    return path


def test_build_qc_bin_dry_run_escapes_tmp_inside_qc_bin_dir(
    tmp_path: pathlib.Path,
) -> None:
    qc_bin_dir = tmp_path / "qc-bin"
    target = qc_bin_dir / "bs_preflight"
    res = subprocess.run(  # noqa: S603
        [MAKE_BIN, "-n", f"QC_BIN_DIR={qc_bin_dir}", str(target)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    out = res.stdout

    assert f'tmp="{target}.tmp.$$"' in out
    assert 'trap \'rm -f "$tmp"\' EXIT' in out
    assert '"bs.preflight.main" "$tmp"' in out
    assert f'mv -f "$tmp" "{target}"' in out
    assert 'rm -f "mp"' not in out
    assert 'mv -f "mp"' not in out
    assert '"bs.preflight.main" "mp"' not in out


def test_build_qc_bin_failure_cleans_only_own_tmp_in_qc_bin_dir(
    tmp_path: pathlib.Path,
) -> None:
    qc_bin_dir = tmp_path / "qc-bin"
    qc_bin_dir.mkdir(parents=True)
    blood_db = tmp_path / "blood-db"
    sibling_tmp = qc_bin_dir / "bs_standards_qc.tmp.99999"
    sibling_tmp.write_text("keep-me", encoding="utf-8")

    # Mock blood writes partial output to -o <path>, then fails so the EXIT trap fires.
    mock_blood = _write_executable(
        tmp_path / "mock_blood",
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        "out=''\n"
        'while [ "$#" -gt 0 ]; do\n'
        '  if [ "$1" = "-o" ]; then out="$2"; shift 2; else shift; fi\n'
        "done\n"
        '[ -n "$out" ] && printf "partial" > "$out"\n'
        "exit 1\n",
    )

    target = qc_bin_dir / "bs_preflight"
    res = subprocess.run(  # noqa: S603
        [
            MAKE_BIN,
            f"QC_BIN_DIR={qc_bin_dir}",
            f"BLOOD_DB={blood_db}",
            f"BLOOD={mock_blood}",
            str(target),
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode != 0
    assert not (REPO_ROOT / "mp").exists(), "BUILD_QC_BIN must never touch ./mp"
    assert not target.exists()
    assert list(qc_bin_dir.glob("bs_preflight.tmp.*")) == []
    assert sibling_tmp.is_file()
    assert sibling_tmp.read_text(encoding="utf-8") == "keep-me"


def _setup_preflight_fixture(
    tmp_path: pathlib.Path,
    *,
    geom_rc: int = 0,
    test_rc: int = 0,
    bg_sleep: float = 0.2,
    pid_dir: pathlib.Path | None = None,
) -> tuple[pathlib.Path, pathlib.Path, pathlib.Path, pathlib.Path]:
    ep_dir = tmp_path / "videos" / "ep_fail"
    ep_dir.mkdir(parents=True)
    (ep_dir / "episode.json").write_text('{"id": "ep_fail"}\n', encoding="utf-8")
    (ep_dir / "package.blood").write_text(
        'name: "ep_fail"\nentry: "bs.test_fail.main"\n',
        encoding="utf-8",
    )

    qc_bin_dir = tmp_path / "qc-bin"
    qc_bin_dir.mkdir(parents=True)
    marker_file = tmp_path / "ep_ran_after_lint_fail.marker"

    # Failing episode binary: --lint exits 1; other invocations succeed.
    _write_executable(
        qc_bin_dir / "ep_bs_test_fail_main",
        "#!/usr/bin/env bash\n"
        'if [ "${1:-}" = "--lint" ]; then echo "EP_LINT_FAIL" >&2; exit 1; fi\n'
        'printf "ok\\n"\n',
    )
    # If set -e were silently disabled in the episode subshell, bs_lookdev would run.
    _write_executable(
        qc_bin_dir / "bs_lookdev",
        f'#!/usr/bin/env bash\ntouch "{marker_file}"\nexit 0\n',
    )
    for name in (
        "bs_audio_master",
        "bs_retention_qa",
        "bs_preflight",
        "bs_standards_qc",
        "bs_shot_qc",
    ):
        _write_executable(qc_bin_dir / name, "#!/usr/bin/env bash\nexit 0\n")

    pid_record = ""
    if pid_dir is not None:
        pid_record = f'echo "$$" > "{pid_dir}/$target.pid"\n'

    mock_make = _write_executable(
        tmp_path / "mock_make",
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        'target=""\n'
        'for a in "$@"; do\n'
        '  case "$a" in test|geom-qa) target="$a"; break ;; esac\n'
        "done\n"
        f"{pid_record}"
        f"sleep {bg_sleep}\n"
        'if [ "$target" = "geom-qa" ]; then\n'
        '  echo "GEOM_QA_BG_LOG_LINE"\n'
        f"  exit {geom_rc}\n"
        'elif [ "$target" = "test" ]; then\n'
        '  echo "MAKE_TEST_BG_LOG_LINE"\n'
        f"  exit {test_rc}\n"
        "fi\n"
        "exit 0\n",
    )

    wrapper_mk = tmp_path / "wrapper.mk"
    wrapper_mk.write_text(
        f"include {MAKEFILE_PATH}\n"
        "standards:\n"
        "\t@:\n",
        encoding="utf-8",
    )
    return wrapper_mk, qc_bin_dir, mock_make, marker_file


def test_preflight_waits_for_geom_and_test_logs_on_episode_failure(
    tmp_path: pathlib.Path,
) -> None:
    wrapper_mk, qc_bin_dir, mock_make, marker_file = _setup_preflight_fixture(
        tmp_path, geom_rc=0, test_rc=1, bg_sleep=0.2
    )
    res = subprocess.run(  # noqa: S603
        [
            MAKE_BIN,
            "-I",
            str(REPO_ROOT),
            "-f",
            str(wrapper_mk),
            f"QC_BIN_DIR={qc_bin_dir}",
            f"MAKE={mock_make}",
            "PREFLIGHT_BIN_FILES=",
            "EPISODE_BIN_FILES=",
            "CONTRACT_SCHEMA_STAMP=",
            "preflight",
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )

    assert res.returncode != 0
    assert "EP_LINT_FAIL" in res.stderr
    assert "GEOM_QA_BG_LOG_LINE" in res.stdout
    assert "=== FAIL: test ===" in res.stderr
    assert "MAKE_TEST_BG_LOG_LINE" in res.stderr
    assert not marker_file.exists(), (
        "set -e must remain active inside the episode subshell"
    )


def test_preflight_sigterm_cleans_up_background_jobs(tmp_path: pathlib.Path) -> None:
    pid_dir = tmp_path / "pids"
    pid_dir.mkdir()
    wrapper_mk, qc_bin_dir, mock_make, _ = _setup_preflight_fixture(
        tmp_path, bg_sleep=30.0, pid_dir=pid_dir
    )
    proc = subprocess.Popen(  # noqa: S603
        [
            MAKE_BIN,
            "-I",
            str(REPO_ROOT),
            "-f",
            str(wrapper_mk),
            f"QC_BIN_DIR={qc_bin_dir}",
            f"MAKE={mock_make}",
            "PREFLIGHT_BIN_FILES=",
            "EPISODE_BIN_FILES=",
            "CONTRACT_SCHEMA_STAMP=",
            "preflight",
        ],
        cwd=tmp_path,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            if (pid_dir / "test.pid").is_file() and (pid_dir / "geom-qa.pid").is_file():
                break
            time.sleep(0.05)
        assert (pid_dir / "test.pid").is_file()
        assert (pid_dir / "geom-qa.pid").is_file()
        bg_pids = [
            int((pid_dir / name).read_text(encoding="utf-8").strip())
            for name in ("test.pid", "geom-qa.pid")
        ]

        proc.send_signal(signal.SIGTERM)
        proc.wait(timeout=5.0)

        # Wait briefly for killed background processes to be reaped.
        reap_deadline = time.monotonic() + 3.0
        while time.monotonic() < reap_deadline:
            alive = []
            for pid in bg_pids:
                try:
                    os.kill(pid, 0)
                    alive.append(pid)
                except ProcessLookupError:
                    pass
            if not alive:
                break
            time.sleep(0.05)
        assert not alive, f"Background processes survived SIGTERM: {alive}"
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5.0)


def test_dev_mk_setup_checks_pil_and_installs_pillow() -> None:
    dev_mk_text = DEV_MK_PATH.read_text(encoding="utf-8")
    lines = dev_mk_text.splitlines()

    pip_idx = next(
        (
            i
            for i, line in enumerate(lines)
            if "pip install" in line and "onnxruntime" in line
        ),
        None,
    )
    assert pip_idx is not None, "mk/dev.mk setup must install ONNX VLM Python packages"
    pip_line = lines[pip_idx]

    import_match = re.search(r'import\s+([^"]+)', pip_line)
    assert import_match is not None, f"Missing import check on line: {pip_line}"
    imported_modules = {m.strip() for m in import_match.group(1).split(",")}
    assert {"onnxruntime", "numpy", "tokenizers", "PIL"} <= imported_modules

    pip_pkgs = set(pip_line.split("pip install", 1)[1].split())
    assert {"onnxruntime", "numpy", "tokenizers", "Pillow"} <= pip_pkgs

    assert pip_idx + 1 < len(lines)
    assert "scripts/vlm_onnx_backend.py --setup" in lines[pip_idx + 1]
