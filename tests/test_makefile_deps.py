"""Verify Makefile per-binary package closures match workspace.blood / package.blood."""

from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKSPACE_PATH = REPO_ROOT / "workspace.blood"
MAKEFILE_PATH = REPO_ROOT / "Makefile"
MK_DIR = REPO_ROOT / "mk"


def _read_all_makefiles() -> str:
    parts = [MAKEFILE_PATH.read_text(encoding="utf-8")]
    if MK_DIR.is_dir():
        for mk_file in sorted(MK_DIR.glob("*.mk")):
            parts.append(mk_file.read_text(encoding="utf-8"))
    return "\n".join(parts)

TOOL_BIN_PKGS_VARS: dict[str, str] = {
    "tools/preflight": "BS_PREFLIGHT_PKGS",
    "tools/standards_qc": "BS_STANDARDS_QC_PKGS",
    "tools/lookdev": "BS_LOOKDEV_PKGS",
    "tools/shot_qc": "BS_SHOT_QC_PKGS",
    "components/export": "BS_EXPORT_PKGS",
    "components/audio_master": "BS_AUDIO_MASTER_PKGS",
    "components/media": "BS_MEDIA_PKGS",
    "tools/seo_qc": "BS_SEO_QC_PKGS",
    "tools/brand_qc": "BS_BRAND_QC_PKGS",
    "tools/retention_qa": "BS_RETENTION_QA_PKGS",
}


def _strip_line_comments(text: str) -> str:
    return "\n".join(line.split("//", 1)[0] for line in text.splitlines())


def _extract_bracket_block(text: str, key: str) -> str:
    match = re.search(rf"\b{re.escape(key)}\s*:\s*\[", text)
    if not match:
        return ""
    idx = match.end()
    depth = 1
    while idx < len(text) and depth > 0:
        ch = text[idx]
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
        idx += 1
    return text[match.end() : idx - 1]


def _load_workspace_packages() -> tuple[dict[str, dict[str, object]], dict[str, str]]:
    ws_text = _strip_line_comments(WORKSPACE_PATH.read_text(encoding="utf-8"))
    members_block = _extract_bracket_block(ws_text, "members")
    members = re.findall(r'"([^"]+)"', members_block)
    assert members, "workspace.blood must declare members"

    pkg_info: dict[str, dict[str, object]] = {}
    name_to_dir: dict[str, str] = {}
    for member in members:
        manifest = REPO_ROOT / member / "package.blood"
        assert manifest.is_file(), f"Missing package.blood for {member}"
        text = _strip_line_comments(manifest.read_text(encoding="utf-8"))
        name_match = re.search(r'\bname\s*:\s*"([^"]+)"', text)
        assert name_match, f"Missing package name in {manifest}"
        pkg_name = name_match.group(1)

        entry_match = re.search(r'\bentry\s*:\s*"([^"]+)"', text)
        entry = entry_match.group(1) if entry_match else None

        deps_block = _extract_bracket_block(text, "deps")
        dep_names = re.findall(r'Dep\s*\{[^}]*\bname\s*:\s*"([^"]+)"', deps_block)

        pkg_info[member] = {"name": pkg_name, "entry": entry, "dep_names": dep_names}
        name_to_dir[pkg_name] = member

    return pkg_info, name_to_dir


def _transitive_closure(
    root_dir: str,
    pkg_info: dict[str, dict[str, object]],
    name_to_dir: dict[str, str],
) -> list[str]:
    visited: set[str] = set()
    stack = [root_dir]
    while stack:
        current = stack.pop()
        if current in visited:
            continue
        visited.add(current)
        dep_names = pkg_info[current]["dep_names"]
        assert isinstance(dep_names, list)
        for dep_name in dep_names:
            dep_dir = name_to_dir.get(dep_name)
            if dep_dir and dep_dir not in visited:
                stack.append(dep_dir)
    return sorted(visited)


def _parse_makefile_list_vars(makefile_text: str) -> dict[str, list[str]]:
    # Join backslash-continued lines
    logical_lines: list[str] = []
    buf = ""
    for raw_line in makefile_text.splitlines():
        if raw_line.rstrip().endswith("\\"):
            buf += raw_line.rstrip()[:-1] + " "
        else:
            buf += raw_line
            logical_lines.append(buf)
            buf = ""
    if buf:
        logical_lines.append(buf)

    result: dict[str, list[str]] = {}
    for line in logical_lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = re.match(r"^([A-Z0-9_]+)\s*:?=\s*(.*)$", stripped)
        if match:
            var_name = match.group(1)
            tokens = match.group(2).split()
            result[var_name] = tokens
    return result


def _episode_var_name(entry: str) -> str:
    slug = re.sub(r"[.-]", "_", entry).upper()
    return f"EP_{slug}_PKGS"


def test_makefile_per_binary_package_closures_match_manifests() -> None:
    pkg_info, name_to_dir = _load_workspace_packages()
    makefile_text = MAKEFILE_PATH.read_text(encoding="utf-8")
    mk_vars = _parse_makefile_list_vars(makefile_text)

    for pkg_dir, var_name in TOOL_BIN_PKGS_VARS.items():
        assert var_name in mk_vars, f"Makefile is missing {var_name} for {pkg_dir}"
        expected = _transitive_closure(pkg_dir, pkg_info, name_to_dir)
        actual = sorted(mk_vars[var_name])
        assert actual == expected, (
            f"{var_name} drifted from package.blood transitive closure for {pkg_dir}:\n"
            f"  missing: {sorted(set(expected) - set(actual))}\n"
            f"  extra:   {sorted(set(actual) - set(expected))}"
        )

    episode_pkgs = [
        (member, info["entry"])
        for member, info in pkg_info.items()
        if member.startswith("videos/") and info["entry"]
    ]
    assert episode_pkgs, "Expected at least one episode binary package under videos/"

    for member, entry in episode_pkgs:
        assert isinstance(entry, str)
        var_name = _episode_var_name(entry)
        assert var_name in mk_vars, (
            f"Makefile is missing {var_name} for episode {member}"
        )
        expected = _transitive_closure(member, pkg_info, name_to_dir)
        actual = sorted(mk_vars[var_name])
        assert actual == expected, (
            f"{var_name} drifted from package.blood transitive closure for {member}:\n"
            f"  missing: {sorted(set(expected) - set(actual))}\n"
            f"  extra:   {sorted(set(actual) - set(expected))}"
        )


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
    for tok in ("--allow-stills-only", "STRICT_MEDIA", "*.mp4", "*.wav", "*.m4a"):
        assert tok in pf
    assert '"$(BLOODSHOT)" measure "$$ep_bin" --at' not in pf
    assert "bloodshot measure" not in pf
    assert '"$(QC_BIN_DIR)/bs_preflight" preflight' in pf

    # Exercise stills-only media detection logic against a synthetic episode dir.
    ep_dir = tmp_path / "ep"
    for sub in ("clips", "stems", "exports"):
        (ep_dir / sub).mkdir(parents=True)
    (ep_dir / "clips" / "ch01_s01.png").write_bytes(b"png")

    probe_sh = (
        'set -euo pipefail; ep="$1"; f=(); '
        'if [ "${STRICT_MEDIA:-0}" != "1" ]; then m=0; '
        'for d in "$ep/clips" "$ep/exports"; do '
        '[ -d "$d" ] && find "$d" -maxdepth 1 -type f -name "*.mp4" '
        '-print -quit | grep -q . && m=1; done; '
        'for d in "$ep/stems" "$ep/clips" "$ep/exports"; do '
        '[ -d "$d" ] && find "$d" -maxdepth 1 -type f '
        '\\( -name "*.wav" -o -name "*.m4a" \\) '
        '-print -quit | grep -q . && m=1; done; '
        '[ "$m" -eq 0 ] && f+=(--allow-stills-only); '
        'fi; printf "%s" "${f[*]:-}"'
    )

    def _run_probe(env: dict[str, str] | None = None) -> str:
        return subprocess.run(  # noqa: S603
            ["/bin/bash", "-c", probe_sh, "_", str(ep_dir)],
            env=env, capture_output=True, text=True, check=True,
        ).stdout

    assert _run_probe() == "--allow-stills-only"
    assert _run_probe({"PATH": "/usr/bin:/bin", "STRICT_MEDIA": "1"}) == ""
    (ep_dir / "exports" / "preview.mp4").write_bytes(b"mp4")
    assert _run_probe() == ""
    (ep_dir / "exports" / "preview.mp4").unlink()
    (ep_dir / "stems" / "voice.wav").write_bytes(b"wav")
    assert _run_probe() == ""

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




