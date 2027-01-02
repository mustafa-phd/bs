"""Unit tests for scripts/parse_audio_telemetry.py."""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_ROOT / "scripts" / "parse_audio_telemetry.py"


def _run(json_path: pathlib.Path, platform: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        [sys.executable, str(SCRIPT_PATH), str(json_path), platform],
        capture_output=True,
        text=True,
        check=False,
    )


def _base_payload() -> dict[str, object]:
    return {
        "standard": "ITU-R BS.1770-6",
        "ebu_r128_compliant": True,
        "resampler": "soxr",
        "resampler_precision": 28,
        "pre_aac_true_peak_dbtp": -1.6,
        "speech_separation_db": 22.0,
    }


def test_valid_single_and_multi_platform_json(tmp_path: pathlib.Path) -> None:
    flat = {**_base_payload(), "target_bitrate_kbps": 256}
    flat_file = tmp_path / "flat.json"
    flat_file.write_text(json.dumps(flat), encoding="utf-8")

    r_flat = _run(flat_file, "facebook")
    assert r_flat.returncode == 0
    assert r_flat.stdout.strip() == (
        "ITU-R BS.1770-6\ttrue\tsoxr\t28\t-1.6\t22.0\t256"
    )

    multi = {
        **_base_payload(),
        "ebu_r128_compliant": False,
        "target_bitrate_kbps": 384,
        "youtube_post_aac": {"target_bitrate_kbps": 384},
        "mobile_post_aac": {"integrated_lufs": -14.0},
    }
    multi_file = tmp_path / "multi.json"
    multi_file.write_text(json.dumps(multi), encoding="utf-8")

    r_yt = _run(multi_file, "youtube")
    assert r_yt.returncode == 0
    assert r_yt.stdout.strip().split("\t")[1] == "false"
    assert r_yt.stdout.strip().split("\t")[-1] == "384"

    # Missing target_bitrate_kbps emits "-" without borrowing top-level bitrate
    r_mob = _run(multi_file, "mobile_preview_720p")
    assert r_mob.returncode == 0
    assert r_mob.stdout.strip().split("\t")[-1] == "-"


def test_missing_or_null_platform_blocks_fail_closed(tmp_path: pathlib.Path) -> None:
    multi = {
        **_base_payload(),
        "target_bitrate_kbps": 384,
        "youtube_post_aac": {"target_bitrate_kbps": 384},
        "facebook_post_aac": None,
    }
    multi_file = tmp_path / "multi_null.json"
    multi_file.write_text(json.dumps(multi), encoding="utf-8")

    r_fb = _run(multi_file, "facebook")
    assert r_fb.returncode == 2
    assert "ERROR [AUDIO_TELEMETRY_PLATFORM]" in r_fb.stderr

    r_mla = _run(multi_file, "mla")
    assert r_mla.returncode == 2
    assert "ERROR [AUDIO_TELEMETRY_PLATFORM]" in r_mla.stderr


@pytest.mark.parametrize("bad_ebu", ["true", "false", 1, 0, None, ""])
def test_non_boolean_ebu_r128_compliant_fails_closed(
    tmp_path: pathlib.Path, bad_ebu: object
) -> None:
    payload = {**_base_payload(), "ebu_r128_compliant": bad_ebu}
    p = tmp_path / "bad_ebu.json"
    p.write_text(json.dumps(payload), encoding="utf-8")

    res = _run(p, "youtube")
    assert res.returncode == 2
    assert "ERROR [AUDIO_TELEMETRY_FIELDS]" in res.stderr


def test_missing_required_fields_fails_closed(tmp_path: pathlib.Path) -> None:
    payload = _base_payload()
    del payload["resampler"]
    payload["speech_separation_db"] = None
    p = tmp_path / "missing.json"
    p.write_text(json.dumps(payload), encoding="utf-8")

    res = _run(p, "youtube")
    assert res.returncode == 2
    assert "ERROR [AUDIO_TELEMETRY_FIELDS]: missing" in res.stderr
    assert "resampler" in res.stderr
    assert "speech_separation_db" in res.stderr


def test_rejects_symlink_fifo_and_oversized_telemetry_json(
    tmp_path: pathlib.Path,
) -> None:
    import os

    real_file = tmp_path / "real.json"
    real_file.write_text(json.dumps(_base_payload()), encoding="utf-8")

    # Symlink rejected via O_NOFOLLOW
    sym_file = tmp_path / "sym.json"
    os.symlink(real_file, sym_file)
    res_sym = _run(sym_file, "youtube")
    assert res_sym.returncode == 2
    assert "symlink" in res_sym.stderr.lower()

    # FIFO rejected immediately via O_NONBLOCK + S_ISREG
    fifo_file = tmp_path / "pipe.json"
    os.mkfifo(fifo_file)
    res_fifo = _run(fifo_file, "youtube")
    assert res_fifo.returncode == 2
    assert "not a regular file" in res_fifo.stderr.lower()

    # Oversized JSON exceeding 1 MiB cap rejected before reading into memory
    big_file = tmp_path / "big.json"
    with open(big_file, "wb") as f:
        f.truncate(1 * 1024 * 1024 + 16)
    res_big = _run(big_file, "youtube")
    assert res_big.returncode == 2
    assert "byte cap" in res_big.stderr.lower()

