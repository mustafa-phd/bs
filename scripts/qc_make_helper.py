#!/usr/bin/env python3
"""Unit-tested Makefile QC helper for JSON glue, golden manifests, and media checks."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from vlm_io import (  # noqa: E402
    atomic_write_bytes,
    atomic_write_text,
    open_regular_nofollow_bytes,
    read_bounded_json_file,
)

MAX_JSON_BYTES = 16 * 1024 * 1024
MAX_GOLDEN_PNG_BYTES = 100 * 1024 * 1024


def count_lint_defects(data: Any) -> int:
    """Compute lint defect count from episode `--lint --json` output."""
    if not isinstance(data, dict):
        raise ValueError("ERROR [LINT_JSON]: payload must be a JSON object")
    defects = data.get("defects", [])
    if not isinstance(defects, list):
        raise ValueError("ERROR [LINT_JSON]: defects must be a JSON array")
    if data.get("status") == "CLEAN":
        return len(defects)
    return max(1, len(defects))


def build_initial_preflight_report(stage_data: Any) -> dict[str, Any]:
    """Synthesize initial episode preflight_report.json from stage output."""
    if not isinstance(stage_data, dict):
        raise ValueError("ERROR [PREFLIGHT_STAGE_JSON]: payload must be a JSON object")
    return {
        "verify_ran": bool(stage_data.get("verify_ran", False)),
        "verify_clean": bool(stage_data.get("verify_clean", False)),
        "sandbox_bypass": bool(stage_data.get("sandbox_bypass", False)),
        "lint_defects": int(stage_data.get("lint_defects", 1)),
        "measure_ran": False,
        "measure_ok": False,
        "qa_ran": False,
        "qa_clean": False,
        "stills_verified": False,
        "qa_mode": "",
    }


def _read_optional_json_object(path: Path, *, label: str) -> dict[str, Any]:
    """Read an optional JSON object file; missing or empty files return `{}`."""
    try:
        raw = open_regular_nofollow_bytes(path, MAX_JSON_BYTES, label=label)
    except FileNotFoundError:
        return {}
    if not raw.strip():
        return {}
    parsed = json.loads(raw.decode("utf-8"))
    if not isinstance(parsed, dict):
        raise ValueError(f"ERROR [TELEMETRY_JSON]: {label} must be a JSON object")
    return parsed


def merge_telemetry_reports(
    pf: dict[str, Any],
    ld: dict[str, Any],
    qa: dict[str, Any],
) -> dict[str, Any]:
    """Merge preflight, lookdev, and QA telemetry dicts into final report."""
    return {
        "verify_ran": bool(pf.get("verify_ran", False)),
        "verify_clean": bool(pf.get("verify_clean", False)),
        "measure_ran": bool(ld.get("measure_ran", False)),
        "measure_ok": bool(ld.get("measure_ok", False)),
        "qa_ran": bool(qa.get("qa_ran", False)),
        "qa_clean": bool(qa.get("qa_clean", False)),
        "stills_verified": bool(qa.get("stills_verified", False)),
        "sandbox_bypass": (
            bool(pf.get("sandbox_bypass", False))
            or bool(ld.get("sandbox_bypass", False))
            or bool(qa.get("sandbox_bypass", False))
        ),
        "lint_defects": int(pf.get("lint_defects", 1)),
        "qa_mode": str(qa.get("qa_mode", "")),
    }


def update_golden_manifest(episode_dir: Path) -> Path:
    """Copy sorted `clips/*.png` into `golden/` and write `golden_manifest.json`."""
    clips_dir = episode_dir / "clips"
    clips = (
        sorted(p for p in clips_dir.glob("*.png") if p.is_file() or p.is_symlink())
        if clips_dir.is_dir()
        else []
    )
    if not clips:
        raise ValueError(f"no clips/*.png in {episode_dir}")

    golden_dir = episode_dir / "golden"
    golden_dir.mkdir(parents=True, exist_ok=True)
    entries: list[dict[str, str]] = []
    for clip in clips:
        raw = open_regular_nofollow_bytes(
            clip, MAX_GOLDEN_PNG_BYTES, label=f"clip {clip.name}"
        )
        dst = golden_dir / clip.name
        atomic_write_bytes(dst, raw)
        digest = hashlib.sha256(raw).hexdigest()
        entries.append({"file": clip.name, "sha256": digest})

    manifest_path = golden_dir / "golden_manifest.json"
    payload = {"episode": episode_dir.name, "files": entries}
    atomic_write_text(manifest_path, json.dumps(payload, indent=2) + "\n")
    return manifest_path


def resolve_perceptual_mode(
    perceptual_json: str,
    vmaf_json: str,
    xpsnr_log: str,
    ssimulacra2_out: str,
    ocr_legibility: str,
) -> str:
    """Validate perceptual QC arguments and return canonical execution mode."""
    has_p = bool(perceptual_json)
    has_v = bool(vmaf_json)
    has_x = bool(xpsnr_log)
    has_s = bool(ssimulacra2_out)
    has_o = bool(ocr_legibility)
    has_any_raw = has_v or has_x or has_s or has_o

    if has_p and has_any_raw:
        raise ValueError("ERROR [PERCEPTUAL_CONFLICT]")
    if has_p:
        return "json"
    if not has_any_raw:
        return "none"
    if has_v and has_x and has_s and has_o:
        return "full"
    if (has_v or has_x) and not (has_s or has_o):
        if has_v and has_x:
            return "video-only"
        raise ValueError("ERROR [PERCEPTUAL_VIDEO_ARGS]")
    if (has_s or has_o) and not (has_v or has_x):
        if has_s and has_o:
            return "stills-only"
        raise ValueError("ERROR [PERCEPTUAL_STILLS_ARGS]")
    raise ValueError("ERROR [PERCEPTUAL_ARGS]")


def _scan_dir_files(directory: Path, extensions: tuple[str, ...]) -> list[str]:
    """List depth-1 regular files in directory matching lowercase extensions."""
    if not directory.is_dir():
        return []
    matches: list[str] = []
    with os.scandir(directory) as it:
        for entry in it:
            if not entry.is_file(follow_symlinks=False):
                continue
            lower_name = entry.name.lower()
            if any(lower_name.endswith(ext) for ext in extensions):
                matches.append(os.path.join(os.fspath(directory), entry.name))
    matches.sort()
    return matches


def detect_episode_media(episode_dir: Path) -> dict[str, list[str]]:
    """Scan episode `clips/`, `exports/`, and `stems/` for `.mp4`, `.wav`, `.m4a`."""
    mp4s: list[str] = []
    for sub in ("clips", "exports"):
        mp4s.extend(_scan_dir_files(episode_dir / sub, (".mp4",)))
    mp4s.sort()

    wavs: list[str] = []
    stems: list[str] = []
    for sub in ("stems", "clips", "exports"):
        wavs.extend(_scan_dir_files(episode_dir / sub, (".wav",)))
        stems.extend(_scan_dir_files(episode_dir / sub, (".wav", ".m4a")))

    return {"mp4": mp4s, "wav": wavs, "stems": stems}


def _cmd_lint_defects(args: argparse.Namespace) -> int:
    data = read_bounded_json_file(
        Path(args.lint_json), MAX_JSON_BYTES, label="lint json"
    )
    print(count_lint_defects(data))
    return 0


def _cmd_init_preflight_report(args: argparse.Namespace) -> int:
    stage = read_bounded_json_file(
        Path(args.stage_json), MAX_JSON_BYTES, label="preflight stage"
    )
    report = build_initial_preflight_report(stage)
    atomic_write_text(Path(args.out_json), json.dumps(report) + "\n")
    return 0


def _cmd_merge_telemetry(args: argparse.Namespace) -> int:
    pf = _read_optional_json_object(
        Path(args.preflight_json), label="preflight report"
    )
    ld = _read_optional_json_object(Path(args.lookdev_json), label="lookdev report")
    qa = _read_optional_json_object(Path(args.qa_json), label="qa report")
    merged = merge_telemetry_reports(pf, ld, qa)
    atomic_write_text(Path(args.out_json), json.dumps(merged) + "\n")
    return 0


def _cmd_update_golden(args: argparse.Namespace) -> int:
    update_golden_manifest(Path(args.episode_dir))
    return 0


def _cmd_resolve_perceptual(args: argparse.Namespace) -> int:
    mode = resolve_perceptual_mode(
        perceptual_json=(
            args.perceptual_json
            if args.perceptual_json is not None
            else os.environ.get("PERCEPTUAL_JSON", "")
        ),
        vmaf_json=(
            args.vmaf_json
            if args.vmaf_json is not None
            else os.environ.get("VMAF_JSON", "")
        ),
        xpsnr_log=(
            args.xpsnr_log
            if args.xpsnr_log is not None
            else os.environ.get("XPSNR_LOG", "")
        ),
        ssimulacra2_out=(
            args.ssimulacra2_out
            if args.ssimulacra2_out is not None
            else os.environ.get("SSIMULACRA2_OUT", "")
        ),
        ocr_legibility=(
            args.ocr_legibility
            if args.ocr_legibility is not None
            else os.environ.get("OCR_LEGIBILITY", "")
        ),
    )
    print(mode)
    return 0


def _cmd_detect_media(args: argparse.Namespace) -> int:
    media = detect_episode_media(Path(args.episode_dir))
    if args.list_kind:
        for path in media[args.list_kind]:
            print(path)
        return 0
    has_mp4 = 1 if media["mp4"] else 0
    has_stems = 1 if media["stems"] else 0
    has_media = 1 if (has_mp4 or has_stems) else 0
    print(f"{has_mp4}\t{has_stems}\t{has_media}")
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Makefile QC helper for JSON glue, golden manifests, and media."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_lint = sub.add_parser("lint-defects", help="Count defects from --lint --json")
    p_lint.add_argument("lint_json")
    p_lint.set_defaults(func=_cmd_lint_defects)

    p_init = sub.add_parser(
        "init-preflight-report", help="Synthesize initial preflight_report.json"
    )
    p_init.add_argument("stage_json")
    p_init.add_argument("out_json")
    p_init.set_defaults(func=_cmd_init_preflight_report)

    p_merge = sub.add_parser(
        "merge-telemetry", help="Merge preflight, lookdev, and QA telemetry JSON"
    )
    p_merge.add_argument("preflight_json")
    p_merge.add_argument("lookdev_json")
    p_merge.add_argument("qa_json")
    p_merge.add_argument("out_json")
    p_merge.set_defaults(func=_cmd_merge_telemetry)

    p_golden = sub.add_parser(
        "update-golden", help="Copy clips/*.png to golden/ and write manifest"
    )
    p_golden.add_argument("episode_dir")
    p_golden.set_defaults(func=_cmd_update_golden)

    p_perc = sub.add_parser(
        "resolve-perceptual", help="Validate perceptual QC vars and emit mode"
    )
    p_perc.add_argument("--perceptual-json", default=None)
    p_perc.add_argument("--vmaf-json", default=None)
    p_perc.add_argument("--xpsnr-log", default=None)
    p_perc.add_argument("--ssimulacra2-out", default=None)
    p_perc.add_argument("--ocr-legibility", default=None)
    p_perc.set_defaults(func=_cmd_resolve_perceptual)

    p_media = sub.add_parser(
        "detect-media", help="Detect episode mp4/wav/m4a media files"
    )
    p_media.add_argument("episode_dir")
    p_media.add_argument(
        "--list",
        dest="list_kind",
        choices=("mp4", "wav", "stems"),
        default=None,
    )
    p_media.set_defaults(func=_cmd_detect_media)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
