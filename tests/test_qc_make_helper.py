"""Unit tests for scripts/qc_make_helper.py."""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import subprocess
import sys

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_ROOT / "scripts" / "qc_make_helper.py"


def _run(
    *args: str,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    run_env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin")}
    if env is not None:
        run_env.update(env)
    return subprocess.run(  # noqa: S603
        [sys.executable, str(SCRIPT_PATH), *args],
        env=run_env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_lint_defects_clean_and_dirty(tmp_path: pathlib.Path) -> None:
    clean_empty = tmp_path / "clean_empty.json"
    clean_empty.write_text('{"status": "CLEAN", "defects": []}\n', encoding="utf-8")
    r1 = _run("lint-defects", str(clean_empty))
    assert r1.returncode == 0
    assert r1.stdout.strip() == "0"

    dirty_empty = tmp_path / "dirty_empty.json"
    dirty_empty.write_text('{"status": "FAIL", "defects": []}\n', encoding="utf-8")
    r2 = _run("lint-defects", str(dirty_empty))
    assert r2.returncode == 0
    assert r2.stdout.strip() == "1"

    dirty_two = tmp_path / "dirty_two.json"
    dirty_two.write_text(
        '{"status": "FAIL", "defects": ["d1", "d2"]}\n', encoding="utf-8"
    )
    r3 = _run("lint-defects", str(dirty_two))
    assert r3.returncode == 0
    assert r3.stdout.strip() == "2"

    bad = tmp_path / "bad.json"
    bad.write_text('["not-an-object"]\n', encoding="utf-8")
    r4 = _run("lint-defects", str(bad))
    assert r4.returncode == 2
    assert "ERROR [LINT_JSON]" in r4.stderr


def test_init_preflight_report_synthesizes_schema(tmp_path: pathlib.Path) -> None:
    stage = tmp_path / "stage.json"
    out = tmp_path / "preflight_report.json"
    stage.write_text(
        json.dumps(
            {
                "verify_ran": True,
                "verify_clean": True,
                "sandbox_bypass": False,
                "lint_defects": 0,
            }
        ),
        encoding="utf-8",
    )
    res = _run("init-preflight-report", str(stage), str(out))
    assert res.returncode == 0
    assert json.loads(out.read_text(encoding="utf-8")) == {
        "verify_ran": True,
        "verify_clean": True,
        "sandbox_bypass": False,
        "lint_defects": 0,
        "measure_ran": False,
        "measure_ok": False,
        "qa_ran": False,
        "qa_clean": False,
        "stills_verified": False,
        "qa_mode": "",
    }


def test_merge_telemetry_combines_and_handles_missing_empty(
    tmp_path: pathlib.Path,
) -> None:
    pf = tmp_path / "pf.json"
    ld = tmp_path / "ld.json"
    qa = tmp_path / "qa.json"
    out = tmp_path / "merged.json"

    pf.write_text(
        json.dumps({"verify_ran": True, "verify_clean": True, "lint_defects": 0}),
        encoding="utf-8",
    )
    ld.write_text(
        json.dumps({"measure_ran": True, "measure_ok": True, "sandbox_bypass": True}),
        encoding="utf-8",
    )
    qa.write_text(
        json.dumps(
            {
                "qa_ran": True,
                "qa_clean": True,
                "stills_verified": True,
                "qa_mode": "stills",
            }
        ),
        encoding="utf-8",
    )

    res = _run("merge-telemetry", str(pf), str(ld), str(qa), str(out))
    assert res.returncode == 0
    assert json.loads(out.read_text(encoding="utf-8")) == {
        "verify_ran": True,
        "verify_clean": True,
        "measure_ran": True,
        "measure_ok": True,
        "qa_ran": True,
        "qa_clean": True,
        "stills_verified": True,
        "sandbox_bypass": True,
        "lint_defects": 0,
        "qa_mode": "stills",
    }

    # Missing/empty inputs default safely (lint_defects defaults to 1)
    empty_file = tmp_path / "empty.json"
    empty_file.write_text("", encoding="utf-8")
    missing_file = tmp_path / "missing.json"
    res2 = _run(
        "merge-telemetry",
        str(missing_file),
        str(empty_file),
        str(missing_file),
        str(out),
    )
    assert res2.returncode == 0
    merged = json.loads(out.read_text(encoding="utf-8"))
    assert merged["lint_defects"] == 1
    assert merged["sandbox_bypass"] is False
    assert merged["qa_mode"] == ""


def test_update_golden_copies_pngs_and_hashes(tmp_path: pathlib.Path) -> None:
    ep = tmp_path / "demo-ep"
    clips = ep / "clips"
    clips.mkdir(parents=True)
    b_bytes = b"\x89PNG-b"
    a_bytes = b"\x89PNG-a"
    (clips / "shot_02.png").write_bytes(b_bytes)
    (clips / "shot_01.png").write_bytes(a_bytes)
    (clips / "ignore.txt").write_text("x", encoding="utf-8")

    res = _run("update-golden", str(ep))
    assert res.returncode == 0

    manifest_path = ep / "golden" / "golden_manifest.json"
    assert manifest_path.is_file()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest == {
        "episode": "demo-ep",
        "files": [
            {
                "file": "shot_01.png",
                "sha256": hashlib.sha256(a_bytes).hexdigest(),
            },
            {
                "file": "shot_02.png",
                "sha256": hashlib.sha256(b_bytes).hexdigest(),
            },
        ],
    }
    assert (ep / "golden" / "shot_01.png").read_bytes() == a_bytes
    assert (ep / "golden" / "shot_02.png").read_bytes() == b_bytes


def test_update_golden_fails_closed_when_empty_or_symlink(
    tmp_path: pathlib.Path,
) -> None:
    empty_ep = tmp_path / "empty-ep"
    (empty_ep / "clips").mkdir(parents=True)
    r_empty = _run("update-golden", str(empty_ep))
    assert r_empty.returncode == 2
    assert "no clips/*.png" in r_empty.stderr

    sym_ep = tmp_path / "sym-ep"
    (sym_ep / "clips").mkdir(parents=True)
    target = tmp_path / "outside.png"
    target.write_bytes(b"png")
    os.symlink(target, sym_ep / "clips" / "s01.png")
    r_sym = _run("update-golden", str(sym_ep))
    assert r_sym.returncode == 2
    assert "symlink" in r_sym.stderr.lower()


@pytest.mark.parametrize(
    ("env", "expected_mode"),
    [
        ({}, "none"),
        ({"PERCEPTUAL_JSON": "p.json"}, "json"),
        (
            {
                "VMAF_JSON": "v.json",
                "XPSNR_LOG": "x.log",
                "SSIMULACRA2_OUT": "s.txt",
                "OCR_LEGIBILITY": "o.json",
            },
            "full",
        ),
        ({"VMAF_JSON": "v.json", "XPSNR_LOG": "x.log"}, "video-only"),
        ({"SSIMULACRA2_OUT": "s.txt", "OCR_LEGIBILITY": "o.json"}, "stills-only"),
    ],
)
def test_resolve_perceptual_valid_modes(
    env: dict[str, str], expected_mode: str
) -> None:
    res = _run("resolve-perceptual", env=env)
    assert res.returncode == 0
    assert res.stdout.strip() == expected_mode


@pytest.mark.parametrize(
    ("env", "expected_code"),
    [
        (
            {"PERCEPTUAL_JSON": "p.json", "VMAF_JSON": "v.json"},
            "PERCEPTUAL_CONFLICT",
        ),
        (
            {"PERCEPTUAL_JSON": "p.json", "OCR_LEGIBILITY": "o.json"},
            "PERCEPTUAL_CONFLICT",
        ),
        ({"VMAF_JSON": "v.json"}, "PERCEPTUAL_VIDEO_ARGS"),
        ({"XPSNR_LOG": "x.log"}, "PERCEPTUAL_VIDEO_ARGS"),
        ({"SSIMULACRA2_OUT": "s.txt"}, "PERCEPTUAL_STILLS_ARGS"),
        ({"OCR_LEGIBILITY": "o.json"}, "PERCEPTUAL_STILLS_ARGS"),
        (
            {"VMAF_JSON": "v.json", "SSIMULACRA2_OUT": "s.txt"},
            "PERCEPTUAL_ARGS",
        ),
        (
            {
                "VMAF_JSON": "v.json",
                "XPSNR_LOG": "x.log",
                "SSIMULACRA2_OUT": "s.txt",
            },
            "PERCEPTUAL_ARGS",
        ),
    ],
)
def test_resolve_perceptual_error_codes(
    env: dict[str, str], expected_code: str
) -> None:
    res = _run("resolve-perceptual", env=env)
    assert res.returncode == 2
    assert f"ERROR [{expected_code}]" in res.stderr


def test_detect_media_flags_and_lists(tmp_path: pathlib.Path) -> None:
    ep = tmp_path / "ep"
    for sub in ("clips", "exports", "stems"):
        (ep / sub).mkdir(parents=True)
    (ep / "clips" / "s01.png").write_bytes(b"png")
    # Nested subdirs (depth > 1) must be ignored
    nested = ep / "clips" / "nested"
    nested.mkdir()
    (nested / "deep.mp4").write_bytes(b"mp4")

    r_stills = _run("detect-media", str(ep))
    assert r_stills.returncode == 0
    assert r_stills.stdout.strip() == "0\t0\t0"

    (ep / "exports" / "Preview.MP4").write_bytes(b"mp4")
    r_mp4 = _run("detect-media", str(ep))
    assert r_mp4.returncode == 0
    assert r_mp4.stdout.strip() == "1\t0\t1"

    r_list_mp4 = _run("detect-media", str(ep), "--list", "mp4")
    assert r_list_mp4.returncode == 0
    assert r_list_mp4.stdout.strip().splitlines() == [
        str(ep / "exports" / "Preview.MP4")
    ]

    (ep / "exports" / "Preview.MP4").unlink()
    (ep / "stems" / "voice.WAV").write_bytes(b"wav")
    (ep / "clips" / "bed.m4a").write_bytes(b"m4a")
    r_stems = _run("detect-media", str(ep))
    assert r_stems.returncode == 0
    assert r_stems.stdout.strip() == "0\t1\t1"

    r_list_wav = _run("detect-media", str(ep), "--list", "wav")
    assert r_list_wav.returncode == 0
    assert r_list_wav.stdout.strip().splitlines() == [str(ep / "stems" / "voice.WAV")]
