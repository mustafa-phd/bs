"""Verify Makefile generated deps, hygiene, and QC helper wiring."""

from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
MAKEFILE_PATH = REPO_ROOT / "Makefile"
MK_DIR = REPO_ROOT / "mk"
GEN_MK_DEPS_SCRIPT = REPO_ROOT / "scripts" / "gen_mk_deps.py"
QC_HELPER_SCRIPT = REPO_ROOT / "scripts" / "qc_make_helper.py"


def _read_all_makefiles() -> str:
    parts = [MAKEFILE_PATH.read_text(encoding="utf-8")]
    if MK_DIR.is_dir():
        for mk_file in sorted(MK_DIR.glob("*.mk")):
            parts.append(mk_file.read_text(encoding="utf-8"))
    return "\n".join(parts)


def test_makefile_per_binary_package_closures_match_manifests() -> None:
    res = subprocess.run(  # noqa: S603
        [sys.executable, str(GEN_MK_DEPS_SCRIPT), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, f"mk/deps.mk drifted from manifests:\n{res.stderr}"
    makefile_text = MAKEFILE_PATH.read_text(encoding="utf-8")
    assert "include mk/deps.mk" in makefile_text
    assert "BS_PREFLIGHT_PKGS :=" not in makefile_text


def test_makefile_size_no_inline_json_and_shared_blood_lint() -> None:
    makefile_bytes = MAKEFILE_PATH.read_bytes()
    assert len(makefile_bytes) < 16000, (
        f"Root Makefile must stay under 16,000 bytes (got {len(makefile_bytes)})"
    )
    for rel in ("Makefile", "mk/qc.mk", "mk/dev.mk"):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "json.load" not in text and "json.dumps" not in text, (
            f"Inline Python JSON glue must not appear in {rel}"
        )

    dev_mk = (MK_DIR / "dev.mk").read_text(encoding="utf-8")
    assert "scripts/qc_make_helper.py update-golden" in dev_mk

    test_mk = (MK_DIR / "test.mk").read_text(encoding="utf-8")
    assert "define _LOCKED_BLOOD_LINT" in test_mk
    _, check_recipe = _extract_target_recipe(test_mk, "check")
    _, test_recipe = _extract_target_recipe(test_mk, "test")
    assert "$(_LOCKED_BLOOD_LINT)" in check_recipe
    assert "$(_LOCKED_BLOOD_LINT)" in test_recipe


def test_makefile_hygiene_scoped_deps_cpu_and_schema_stamp() -> None:
    makefile_text = MAKEFILE_PATH.read_text(encoding="utf-8")

    assert "BLOOD_SHARED_SRCS" not in makefile_text, "BLOOD_SHARED_SRCS must be removed"
    assert "find \"$$ep_dir\" components pipeline standards" not in makefile_text, (
        "preflight-bins must use Make targets instead of broad shell find -newer loops"
    )
    assert re.search(
        r"^BLOOD_CPU\s*\?=\s*\$\(if \$\(filter x86_64,\$\(HOST_ARCH\)\),x86-64-v3,\)",
        makefile_text,
        re.MULTILINE,
    ), "BLOOD_CPU default must be x86-64-v3 on x86_64"
    assert "CONTRACT_SCHEMA_STAMP := target/contract.schema.stamp" in makefile_text
    stamp_rule = (
        "$(CONTRACT_SCHEMA_STAMP): "
        "standards/contract.schema.json standards/contract.v1.json"
    )
    assert stamp_rule in makefile_text
    assert "include mk/qc.mk" in makefile_text


def _extract_audio_telemetry_script(makefile_text: str) -> pathlib.Path:
    match = re.search(
        r"telem_line=\$\$\(\$\(PYTHON\) (scripts/parse_audio_telemetry\.py)"
        r' "\$\$AUDIO_TELEMETRY_JSON"',
        makefile_text,
    )
    assert match, "Makefile must invoke scripts/parse_audio_telemetry.py"
    script_path = REPO_ROOT / match.group(1)
    assert script_path.is_file(), f"Missing telemetry parser script: {script_path}"
    return script_path


def test_makefile_qc_hooks_require_mp4_and_stem_wav() -> None:
    makefile_text = _read_all_makefiles()
    assert "ERROR [VIDEO_PROBE_MP4]" in makefile_text
    assert "${VIDEO_PROBE_MP4:+--mp4" not in makefile_text
    assert '--mp4 "$$VIDEO_PROBE_MP4"' in makefile_text
    assert "ERROR [AUDIO_STEM_WAV]" in makefile_text
    assert "${AUDIO_STEM_WAV:+--stem-wav" not in makefile_text
    assert '--stem-wav "$$AUDIO_STEM_WAV"' in makefile_text


def _run_telemetry_extractor(
    script_path: pathlib.Path, json_path: pathlib.Path, platform: str
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        [sys.executable, str(script_path), str(json_path), platform],
        capture_output=True,
        text=True,
        check=False,
    )


def test_makefile_audio_telemetry_fails_closed_on_null_platform(
    tmp_path: pathlib.Path,
) -> None:
    makefile_text = _read_all_makefiles()
    script = _extract_audio_telemetry_script(makefile_text)

    multi_payload = {
        "standard": "ITU-R BS.1770-6",
        "ebu_r128_compliant": True,
        "resampler": "soxr",
        "resampler_precision": 28,
        "pre_aac_true_peak_dbtp": -1.6,
        "speech_separation_db": 22.0,
        "target_bitrate_kbps": 384,
        "youtube_post_aac": {
            "integrated_lufs": -14.0,
            "true_peak_dbtp": -1.2,
            "target_bitrate_kbps": 384,
        },
        "facebook_post_aac": None,
        "mobile_post_aac": {
            "integrated_lufs": -14.0,
            "true_peak_dbtp": -1.2,
        },
    }
    multi_file = tmp_path / "audio_telemetry_multi.json"
    multi_file.write_text(json.dumps(multi_payload), encoding="utf-8")

    # Null platform block (facebook_post_aac: null) exits 2 instead of borrowing 384
    r_fb = _run_telemetry_extractor(script, multi_file, "facebook")
    assert r_fb.returncode == 2
    assert "ERROR [AUDIO_TELEMETRY_PLATFORM]" in r_fb.stderr

    # Missing platform block (mla_post_aac omitted) in multi-platform JSON exits 2
    r_mla = _run_telemetry_extractor(script, multi_file, "mla")
    assert r_mla.returncode == 2
    assert "ERROR [AUDIO_TELEMETRY_PLATFORM]" in r_mla.stderr

    # Present YouTube block extracts 384
    r_yt = _run_telemetry_extractor(script, multi_file, "youtube")
    assert r_yt.returncode == 0
    assert r_yt.stdout.strip().split("\t")[-1] == "384"

    # Platform block without target_bitrate_kbps must not fall back to top-level 384
    r_mob = _run_telemetry_extractor(script, multi_file, "mobile")
    assert r_mob.returncode == 0
    assert r_mob.stdout.strip().split("\t")[-1] == "-"

    # Single-platform flat JSON (no *_post_aac) still reads top-level bitrate
    flat_payload = {
        "standard": "ITU-R BS.1770-6",
        "ebu_r128_compliant": True,
        "resampler": "soxr",
        "resampler_precision": 28,
        "pre_aac_true_peak_dbtp": -1.6,
        "speech_separation_db": 22.0,
        "target_bitrate_kbps": 256,
    }
    flat_file = tmp_path / "audio_telemetry_flat.json"
    flat_file.write_text(json.dumps(flat_payload), encoding="utf-8")
    r_flat = _run_telemetry_extractor(script, flat_file, "facebook")
    assert r_flat.returncode == 0
    assert r_flat.stdout.strip().split("\t")[-1] == "256"


def _extract_target_recipe(makefile_text: str, target: str) -> tuple[str, str]:
    lines = makefile_text.splitlines()
    header_re = re.compile(rf"^{re.escape(target)}:(.*)$")
    for idx, line in enumerate(lines):
        match = header_re.match(line)
        if not match:
            continue
        prereqs = match.group(1).strip()
        recipe_lines: list[str] = []
        for next_line in lines[idx + 1 :]:
            if next_line.startswith("\t"):
                recipe_lines.append(next_line)
            elif next_line.strip() == "" or next_line.startswith("#"):
                continue
            else:
                break
        return prereqs, "\n".join(recipe_lines)
    raise AssertionError(f"Makefile target '{target}:' not found")


def test_makefile_preflight_wires_audio_master_beat_grid() -> None:
    makefile_text = _read_all_makefiles()

    preflight_prereqs, preflight_recipe = _extract_target_recipe(
        makefile_text, "preflight"
    )
    assert "standards" in preflight_prereqs.split()
    assert "--dump-beat-grid-manifest" in preflight_recipe
    bg_cmd = '"$(QC_BIN_DIR)/bs_audio_master" beat-grid --manifest "$$live_beat_grid"'
    assert f'{bg_cmd} --wav "$$wf"' in preflight_recipe
    assert f"{bg_cmd} --allow-stills-only" in preflight_recipe
    assert f"{bg_cmd} >/dev/null" in preflight_recipe
    assert 'trap \'rm -f ' in preflight_recipe
    assert '"$$live_beat_grid"\' EXIT' in preflight_recipe

    qc_prereqs, qc_recipe = _extract_target_recipe(makefile_text, "qc")
    assert "preflight" in qc_prereqs.split(), (
        "qc must depend on preflight to inherit beat-grid verification"
    )
    assert "bs_audio_master" not in qc_recipe, (
        "qc must not duplicate bs_audio_master beat-grid already executed by preflight"
    )


def test_makefile_enforces_fail_closed_qc_gates_and_real_scorers() -> None:
    makefile_text = _read_all_makefiles()

    _, geom_recipe = _extract_target_recipe(makefile_text, "geom-qa")
    assert '--chapter all' in geom_recipe
    assert '${SCENE_ID:-studio_preflight}' not in geom_recipe

    _, preflight_recipe = _extract_target_recipe(makefile_text, "preflight")
    assert "ALLOW_INCOMPLETE_SANDBOX" in preflight_recipe
    assert "NON-RELEASE SANDBOX BYPASS" in preflight_recipe
    assert "ocr_flags+=(--require-ocr)" in preflight_recipe
    assert '"$(QC_BIN_DIR)/bs_preflight" preflight' in preflight_recipe

    _, qc_recipe = _extract_target_recipe(makefile_text, "qc")
    assert "ALLOW_INCOMPLETE_SANDBOX" in qc_recipe
    assert "lookdev_flags+=(--require-bloodshot-cli)" in qc_recipe
    assert '"$(QC_BIN_DIR)/bs_shot_qc" episode-gate --episode "$$ep_dir"' in qc_recipe
    assert '"$(QC_BIN_DIR)/bs_standards_qc" gate --episode "$$ep_dir"' in qc_recipe
    assert '"$(QC_BIN_DIR)/bs_preflight" qa "$$ep_media"' in qc_recipe


def test_makefile_wave3b_waiver_stills_only_and_bloodshot_cli(
    tmp_path: pathlib.Path,
) -> None:
    makefile_text = _read_all_makefiles()
    assert "scripts/vlm_scorer.py:line_count_450" not in makefile_text

    _, pf = _extract_target_recipe(makefile_text, "preflight")
    for tok in (
        "--allow-stills-only",
        "STRICT_MEDIA",
        "scripts/qc_make_helper.py detect-media",
    ):
        assert tok in pf
    assert '"$(BLOODSHOT)" measure "$$ep_bin" --at' not in pf
    assert "bloodshot measure" not in pf
    assert '"$(QC_BIN_DIR)/bs_preflight" preflight' in pf

    # Exercise stills-only media detection helper against a synthetic episode dir.
    ep_dir = tmp_path / "ep"
    for sub in ("clips", "stems", "exports"):
        (ep_dir / sub).mkdir(parents=True)
    (ep_dir / "clips" / "ch01_s01.png").write_bytes(b"png")

    def _detect() -> str:
        return subprocess.run(  # noqa: S603
            [sys.executable, str(QC_HELPER_SCRIPT), "detect-media", str(ep_dir)],
            capture_output=True, text=True, check=True,
        ).stdout.strip()

    assert _detect() == "0\t0\t0"
    (ep_dir / "exports" / "preview.mp4").write_bytes(b"mp4")
    assert _detect() == "1\t0\t1"
    (ep_dir / "exports" / "preview.mp4").unlink()
    (ep_dir / "stems" / "voice.wav").write_bytes(b"wav")
    assert _detect() == "0\t1\t1"

    # Mock BLOODSHOT binary: rejects --at on measure, accepts `verify -- <bin>`.
    log_file = tmp_path / "bloodshot_args.log"
    mock_bs = tmp_path / "bloodshot"
    mock_bs.write_text(
        "#!/usr/bin/env bash\nset -euo pipefail\n"
        f'printf "%s\\n" "$*" >> "{log_file}"\n'
        'if [ "${1:-}" = "measure" ]; then\n'
        '  for a in "$@"; do [ "$a" = "--at" ] && exit 64; done\n'
        '  printf \'{"ssim":1.0,"psnr":99.0,"delta_e":0.0}\\n\'; exit 0\nfi\n'
        'if [ "${1:-}" = "verify" ] && [ "${2:-}" = "--" ]; then\n'
        '  printf \'{"status":"CLEAN","defects":[]}\\n\'; exit 0\nfi\nexit 65\n',
        encoding="utf-8",
    )
    mock_bs.chmod(0o755)
    assert subprocess.run(  # noqa: S603
        [str(mock_bs), "measure", "ep_bin", "--at", "f0"],
        capture_output=True, text=True, check=False,
    ).returncode == 64

    bs_preflight = REPO_ROOT / "target" / "qc-bins" / "bs_preflight"
    if bs_preflight.is_file():
        dummy_ep = tmp_path / "dummy_ep"
        dummy_ep.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
        dummy_ep.chmod(0o755)
        lint_file = tmp_path / "lint.json"
        lint_file.write_text('{"status":"CLEAN","defects":[]}\n', encoding="utf-8")
        log_file.unlink(missing_ok=True)
        cmd = [
            str(bs_preflight), "preflight", str(dummy_ep), "f0", "0s", "1s",
            "--lint-file", str(lint_file), "--skip-dump-layout",
            "--report-out", str(tmp_path / "pf.json"),
        ]
        res = subprocess.run(  # noqa: S603
            cmd,
            env={"PATH": f"{tmp_path}:/usr/bin:/bin", "BLOODSHOT": str(mock_bs)},
            capture_output=True, text=True, check=False,
        )
        assert res.returncode == 0, f"bs_preflight failed: {res.stdout}\n{res.stderr}"
        recorded = log_file.read_text(encoding="utf-8")
        assert f"verify -- {dummy_ep}" in recorded and "--at" not in recorded




